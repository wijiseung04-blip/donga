"""donga 예제 앱의 HTTP 서버.

Cloud Run 같은 컨테이너 플랫폼에서 실행하기 위한 최소 서버로, 표준 라이브러리만 사용한다.
사용자는 쿼리 ?user=<id> 또는 X-User-Id 헤더로 구분한다.

- GET  /         인사말, 배포 버전, A/B 테스트 문구(JSON). 사용자가 있으면 노출 이벤트를 기록
- GET  /flags    이 사용자에게 적용된 Feature Flag 값
- GET  /stats    베타 통계 API (beta_stats 플래그가 켜진 사용자만, 아니면 404)
- POST /convert  A/B 테스트 전환 이벤트 기록 (?experiment=cta_text)
- GET    /todos       할 일 목록 (?done=true|false로 거르기)
- POST   /todos       할 일 생성 {"title": "..."} → 201
- GET    /todos/<id>  할 일 한 건
- PATCH  /todos/<id>  제목·완료 여부 수정 {"title": "...", "done": true}
- DELETE /todos/<id>  삭제 → 204
- GET    /app         할 일 화면(HTML). 위 /todos API를 사용한다 (E2E 테스트 대상)
- GET    /assign      실험 변형 배정 (?experiment=todo_focus&user=) → {variant, enrolled}. 참여 시 노출 기록
- POST   /track       사용 행동 이벤트 기록 {"event": "todo_added", "props": {...}} → 202

/todos 계열은 사용자(?user= 또는 X-User-Id)마다 저장소가 따로 있다. 사용자가 없으면 공용 저장소를 쓴다.
- GET  /healthz  헬스체크용 상태(JSON). 컨테이너 내부 probe용
- GET  /health   /healthz와 같은 응답. Cloud Run은 z로 끝나는 일부 경로를
                 외부에서 받지 않으므로 외부 헬스체크는 이 경로를 사용한다

FAULT_RATE(0~1) 환경 변수를 주면 / 요청이 그 비율로 500을 반환한다. 카나리 롤백 검증용이다.
"""

import json
import os
import random
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from donga_app import analytics, experiments, flags
from donga_app.main import greet
from donga_app.todos import TodoNotFound, TodoStore

APP_VERSION = os.environ.get("APP_VERSION", "dev")
STARTED_AT = time.time()
EXPERIMENT = "cta_text"
TODO_PAGE = Path(__file__).with_name("static") / "todo.html"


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
        path, query, user = self._parse()
        version = os.environ.get("APP_VERSION", APP_VERSION)

        if path in ("/healthz", "/health"):
            self._send_json(200, {"status": "ok", "version": version})
        elif path == "/":
            self._root(user, version)
        elif path == "/flags":
            self._send_json(200, {"user": user, "flags": flags.evaluate_all(user)})
        elif path == "/stats" and flags.is_enabled("beta_stats", user):
            self._send_json(200, {"uptime_seconds": round(time.time() - STARTED_AT), "version": version})
        elif path == "/todos":
            self._list_todos(query)
        elif path.startswith("/todos/"):
            self._todo_item(path, lambda todo_id: self._store().get(todo_id), 200)
        elif path == "/assign":
            self._assign(query, user)
        elif path == "/app":
            self._send_body(200, TODO_PAGE.read_bytes(), "text/html; charset=utf-8")
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        path, query, user = self._parse()
        if path == "/todos":
            self._create_todo()
            return
        if path == "/track":
            self._track(user)
            return
        experiment = (query.get("experiment") or [EXPERIMENT])[0]
        if path != "/convert":
            self._send_json(404, {"error": "not found"})
        elif not user or experiment not in experiments.EXPERIMENTS:
            self._send_json(400, {"error": "user와 올바른 experiment가 필요합니다"})
        else:
            variant = experiments.assign(experiment, user)
            experiments.record_event("conversion", experiment, variant, user)
            self._send_json(200, {"recorded": "conversion", "experiment": experiment, "variant": variant})

    def do_PATCH(self):
        path, _, _ = self._parse()
        body = self._read_json()
        if body is None:
            return
        fields = {key: body[key] for key in ("title", "done") if key in body}
        self._todo_item(path, lambda todo_id: self._store().update(todo_id, **fields), 200)

    def do_DELETE(self):
        path, _, _ = self._parse()
        self._todo_item(path, self._store().delete, 204)

    # --- 할 일 API ---

    def _store(self):
        """요청한 사용자의 할 일 저장소. 사용자가 없으면 서버 공용 저장소."""
        _, _, user = self._parse()
        if user is None:
            return self.server.todos
        with self.server.stores_lock:
            return self.server.user_todos.setdefault(user, TodoStore())

    def _assign(self, query, user):
        experiment = (query.get("experiment") or [""])[0]
        if not user or experiment not in experiments.EXPERIMENTS:
            self._send_json(400, {"error": "user와 올바른 experiment가 필요합니다"})
            return
        variant, enrolled = experiments.assign_with_flag(experiment, user)
        if enrolled:
            experiments.record_event("exposure", experiment, variant, user)
        self._send_json(200, {"experiment": experiment, "variant": variant, "enrolled": enrolled})

    def _track(self, user):
        body = self._read_json()
        if body is None:
            return
        if not user:
            self._send_json(400, {"error": "user가 필요합니다 (?user= 또는 X-User-Id)"})
            return
        props = body.get("props") or {}
        if not isinstance(props, dict):
            self._send_json(400, {"error": "props는 JSON 객체여야 합니다"})
            return
        try:
            analytics.track(body.get("event"), user, props, variant=body.get("variant"))
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        self._send_json(202, {"recorded": body["event"]})

    def _list_todos(self, query):
        done = (query.get("done") or [None])[0]
        if done not in (None, "true", "false"):
            self._send_json(400, {"error": "done은 true 또는 false여야 합니다"})
            return
        todos = self._store().list(done=None if done is None else done == "true")
        self._send_json(200, {"todos": [todo.to_dict() for todo in todos]})

    def _create_todo(self):
        body = self._read_json()
        if body is None:
            return
        try:
            todo = self._store().create(body.get("title"))
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        self._send_json(201, todo.to_dict())

    def _todo_item(self, path, action, status):
        """/todos/<id> 요청에서 ID를 꺼내 action을 실행하고, 오류를 HTTP 상태로 바꾼다."""
        try:
            todo_id = int(path.removeprefix("/todos/"))
        except ValueError:
            self._send_json(404, {"error": "not found"})
            return
        try:
            todo = action(todo_id)
        except TodoNotFound:
            self._send_json(404, {"error": f"할 일 {todo_id}이(가) 없습니다"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        else:
            if status == 204:
                self._send_empty(204)
            else:
                self._send_json(status, todo.to_dict())

    def _read_json(self):
        """요청 본문을 JSON 객체로 읽는다. 형식이 틀리면 400을 보내고 None을 돌려준다."""
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            self._send_json(400, {"error": "본문은 JSON 객체여야 합니다"})
            return None
        return body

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
        self._send_body(status, data, "application/json; charset=utf-8")

    def _send_body(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_empty(self, status):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format, *args):
        # 기본 접근 로그 대신 한 줄 형식으로 표준 출력에 남긴다 (Cloud Logging에서 수집)
        if os.environ.get("ACCESS_LOG", "on") != "off":
            print(f"{self.command} {self.path} {args[1] if len(args) > 1 else ''}", flush=True)


class Server(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer.server_bind()는 socket.getfqdn()으로 역방향 DNS 조회를 하는데,
        # macOS CI 러너에서는 이 조회가 서버를 열 때마다 30초가량 걸린다.
        # 이 앱은 서버 호스트 이름을 쓰지 않으므로 조회를 건너뛴다.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def create_server(port, todos=None):
    server = Server(("0.0.0.0", port), Handler)
    server.todos = todos if todos is not None else TodoStore()
    server.user_todos = {}
    server.stores_lock = threading.Lock()
    return server


def main():
    port = int(os.environ.get("PORT", "8080"))
    server = create_server(port)
    print(f"donga server listening on :{port} (version {APP_VERSION})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
