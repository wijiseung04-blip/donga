"""가상 사용자 트래픽으로 A/B 테스트를 실행하고 이벤트 로그와 리포트를 만든다.

실제 서버 코드(donga_app.server)를 로컬에서 띄우고 HTTP로 요청을 보낸다.
각 사용자는 첫 화면(GET /)을 두 번 보고, 변형별 전환 확률에 따라 POST /convert를 보낸다.
두 번의 응답에서 변형이 다르면 할당 일관성 오류로 집계한다.

사용법:
    python scripts/simulate_experiment.py --users 4000 --seed 42
"""

import argparse
import json
import os
import random
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import analyze_experiment  # noqa: E402
from donga_app.server import create_server  # noqa: E402

# 가상 사용자의 전환 확률 (시뮬레이션 가정)
CONVERSION_RATE = {"A": 0.10, "B": 0.13}


def request(url, method="GET"):
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.loads(response.read())


def main(argv=None):
    parser = argparse.ArgumentParser(description="A/B 테스트 시뮬레이션")
    parser.add_argument("--users", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", default=str(ROOT / "docs" / "experiments"))
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    events_path = out_dir / "cta_text-events.jsonl"
    report_path = out_dir / "cta_text-report.md"
    events_path.unlink(missing_ok=True)

    os.environ["EVENT_LOG_PATH"] = str(events_path)
    os.environ["ACCESS_LOG"] = "off"
    os.environ.setdefault("APP_VERSION", "simulation")

    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    rng = random.Random(args.seed)
    mismatches = 0

    stdout = sys.stdout
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # 서버의 이벤트 출력을 숨긴다
    try:
        for i in range(args.users):
            user = f"sim-{i:05d}"
            first = request(f"{base}/?user={user}")["experiment"]["variant"]
            second = request(f"{base}/?user={user}")["experiment"]["variant"]
            mismatches += first != second
            if rng.random() < CONVERSION_RATE[first]:
                request(f"{base}/convert?user={user}&experiment=cta_text", method="POST")
    finally:
        sys.stdout.close()
        sys.stdout = stdout
        server.shutdown()

    print(f"가상 사용자 {args.users}명, 재방문 시 변형 불일치 {mismatches}건")
    print(f"이벤트 로그: {events_path}")
    return analyze_experiment.main([str(events_path), "--output", str(report_path)])


if __name__ == "__main__":
    sys.exit(main())
