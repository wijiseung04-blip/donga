"""donga 예제 앱의 HTTP 서버.

Cloud Run 같은 컨테이너 플랫폼에서 실행하기 위한 최소 서버로, 표준 라이브러리만 사용한다.
사용자는 쿼리 ?user=<id> 또는 X-User-Id 헤더로 구분한다.

- GET  /         인사말, 배포 버전, A/B 테스트 문구(JSON). 사용자가 있으면 노출 이벤트를 기록
- GET  /flags    이 사용자에게 적용된 Feature Flag 값
- GET  /stats    베타 통계 API (beta_stats 플래그가 켜진 사용자만, 아니면 404)
- POST /convert  A/B 테스트 전환 이벤트 기록 (?experiment=cta_text)
- GET  /healthz  헬스체크용 상태(JSON). 컨테이너 내부 probe용
- GET  /health   /healthz와 같은 응답. Cloud Run은 z로 끝나는 일부 경로를
                 외부에서 받지 않으므로 외부 헬스체크는 이 경로를 사용한다

FAULT_RATE(0~1) 환경 변수를 주면 / 요청이 그 비율로 500을 반환한다. 카나리 롤백 검증용이다.
"""

import json
import os
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from donga_app import experiments, flags
from donga_app.main import greet

APP_VERSION = os.environ.get("APP_VERSION", "dev")
STARTED_AT = time.time()
EXPERIMENT = "cta_text"


def fault_rate():
    try:
        return max(0.0, min(1.0, float(os.environ.get("FAULT_RATE", "0"))))
    except ValueError:
        return 0.0


class Handler(BaseHTTPRequestHandler):
    def _parse(self):
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        user = (query.get("user") or [self.headers.get("X-User-Id") or ""])[0].strip() or None
        return parts.path, query, user

    def do_GET(self):
        path, _, user = self._parse()
        version = os.environ.get("APP_VERSION", APP_VERSION)

        if path in ("/healthz", "/health"):
            self._send_json(200, {"status": "ok", "version": version})
        elif path == "/":
            self._root(user, version)
        elif path == "/flags":
            self._send_json(200, {"user": user, "flags": flags.evaluate_all(user)})
        elif path == "/stats" and flags.is_enabled("beta_stats", user):
            self._send_json(200, {"uptime_seconds": round(time.time() - STARTED_AT), "version": version})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path, query, user = self._parse()
        experiment = (query.get("experiment") or [EXPERIMENT])[0]
        if path != "/convert":
            self._send_json(404, {"error": "not found"})
        elif not user or experiment not in experiments.EXPERIMENTS:
            self._send_json(400, {"error": "user와 올바른 experiment가 필요합니다"})
        else:
            variant = experiments.assign(experiment, user)
            experiments.record_event("conversion", experiment, variant, user)
            self._send_json(200, {"recorded": "conversion", "experiment": experiment, "variant": variant})

    def _root(self, user, version):
        if flags.is_enabled("maintenance_mode", user):
            self._send_json(503, {"error": "점검 중입니다. 잠시 후 다시 시도해 주세요."})
            return
        if random.random() < fault_rate():
            self._send_json(500, {"error": "injected fault"})
            return

        greeting_v2 = flags.is_enabled("greeting_v2", user)
        body = {"message": greet(), "version": version}
        if greeting_v2:
            body["message"] = "👋 " + greet()
        if user:
            variant = experiments.assign(EXPERIMENT, user)
            experiments.record_event("exposure", EXPERIMENT, variant, user)
            body["experiment"] = {
                "name": EXPERIMENT,
                "variant": variant,
                "cta": experiments.variant_content(EXPERIMENT, variant),
            }
        self._send_json(200, body)

    def _send_json(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        # 기본 접근 로그 대신 한 줄 형식으로 표준 출력에 남긴다 (Cloud Logging에서 수집)
        if os.environ.get("ACCESS_LOG", "on") != "off":
            print(f"{self.command} {self.path} {args[1] if len(args) > 1 else ''}", flush=True)


def create_server(port):
    return ThreadingHTTPServer(("0.0.0.0", port), Handler)


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = create_server(port)
    print(f"donga server listening on :{port} (version {APP_VERSION})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
