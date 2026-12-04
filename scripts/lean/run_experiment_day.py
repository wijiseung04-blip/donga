"""A/B 실험(todo_focus)의 하루치 트래픽을 실행한다 (Lean Startup 과제 2).

페르소나 10종 × 20명(기본)의 가상 사용자가 personas.json의 usage_pattern대로 할 일 앱을 쓴다.
실제 HTTP API(/assign, /todos, /track)를 호출하므로, 변형 배정과 Feature Flag는 서버가 정한다.
변형 B 사용자는 focus_mode_response만큼 완료·재방문 확률이 달라진다 (LLM이 예측한 가정값).

- 날짜(day)마다 난수 시드가 정해져 있어, 같은 날을 다시 돌리면 같은 행동이 나온다.
- 사용자는 1~5일차에 나눠 가입하고, 3일 연속 방문하지 않으면 이탈한 것으로 본다.
- 결과는 docs/lean/experiment/data/day-NN.jsonl에 이벤트 한 줄씩 저장한다.

사용법:
    python scripts/lean/run_experiment_day.py --day 1                     # 로컬 서버를 띄워 실행
    python scripts/lean/run_experiment_day.py --base-url https://...      # 운영 서비스에 실행
    python scripts/lean/run_experiment_day.py                             # 다음 날짜를 자동으로 선택
"""

import argparse
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

PERSONAS = ROOT / "docs" / "lean" / "personas.json"
DATA = ROOT / "docs" / "lean" / "experiment" / "data"
TOTAL_DAYS = 14
JOIN_DAYS = 5
CHURN_AFTER_MISSED = 3
EXPERIMENT = "todo_focus"


def load_personas():
    return json.loads(PERSONAS.read_text(encoding="utf-8"))["personas"]


def users(personas, per_persona, seed):
    """(user_id, persona, join_day) 목록. 가입일은 시드로 고정된다."""
    for persona in personas:
        for k in range(per_persona):
            uid = f"{persona['id']}-{k:02d}"
            yield uid, persona, random.Random(f"{seed}:join:{uid}").randint(1, JOIN_DAYS)


def effective(persona, variant):
    """변형에 따라 조정한 행동 확률."""
    pattern = dict(persona["usage_pattern"])
    if variant == "B":
        delta = persona["focus_mode_response"]
        pattern["complete_rate"] = min(1.0, max(0.0, pattern["complete_rate"] + delta["complete_rate_delta"]))
        pattern["daily_return_rate"] = min(1.0, max(0.0, pattern["daily_return_rate"] + delta["daily_return_rate_delta"]))
    return pattern


def visits_on(uid, join_day, return_rate, day, seed):
    """그 날 방문하는지. 가입일은 항상 방문하고, 3일 연속 빠지면 이탈해 다시 오지 않는다."""
    if day < join_day:
        return False
    missed = 0
    for d in range(join_day, day + 1):
        came = d == join_day or random.Random(f"{seed}:visit:{uid}:{d}").random() < return_rate
        if d == day:
            return came and missed < CHURN_AFTER_MISSED
        missed = 0 if came else missed + 1
        if missed >= CHURN_AFTER_MISSED:
            return False
    return False


class Client:
    """운영 서비스 호출. 일시적인 오류(429, 5xx, 연결 실패, JSON이 아닌 응답)는 간격을 늘려 다시 시도한다."""

    RETRIES = 5
    RETRY_STATUSES = {429, 500, 502, 503, 504}

    def __init__(self, base_url, user, sleep=time.sleep):
        self.base_url, self.user = base_url.rstrip("/"), user
        self.sleep = sleep
        self.retried = 0

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        last = (0, {})
        for attempt in range(self.RETRIES):
            request = urllib.request.Request(self.base_url + path, data=data, method=method,
                                             headers={"Content-Type": "application/json", "X-User-Id": self.user})
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = response.read()
                    return response.status, json.loads(payload) if payload else None
            except urllib.error.HTTPError as exc:
                status, payload = exc.code, exc.read()
                try:
                    parsed = json.loads(payload or b"{}")
                except ValueError:
                    parsed = None   # Cloud Run 앞단의 HTML 오류 페이지 등
                if status not in self.RETRY_STATUSES and parsed is not None:
                    return status, parsed
                last = (status, parsed or {})
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as exc:
                last = (0, {"error": str(exc)})
            self.retried += 1
            self.sleep(min(30, 2 ** attempt))
        return last


def simulate_user_day(client, persona, variant, pattern, day, rng, log):
    """한 사용자의 하루. 보낸 요청과 응답을 이벤트로 log에 남긴다."""
    def record(event, **props):
        client.call("POST", "/track", {"event": event, "variant": variant, "props": {"sim_day": day, **props}})
        log({"event": event, "props": props})

    sessions = max(1, round(rng.gauss(pattern["sessions_per_day"], 0.5)))
    today = set()  # 오늘 추가한 할 일만 완료·삭제 대상으로 본다 ("오늘 할 일" 목록)
    for session in range(sessions):
        record("session_started", session=session)
        low, high = pattern["todos_per_session"]
        for _ in range(rng.randint(low, high)):
            if rng.random() < pattern["input_mistake_rate"]:
                status, _ = client.call("POST", "/todos", {"title": "  "})
                record("todo_add_failed", status=status)
            else:
                status, todo = client.call("POST", "/todos", {"title": f"할 일 {day}-{rng.randint(1, 9999)}"})
                if status == 201:
                    today.add(todo["id"])
                    record("todo_added", id=todo["id"])
        _, body = client.call("GET", "/todos?done=false")
        for todo in (body or {}).get("todos", []):
            if todo["id"] in today and rng.random() < pattern["complete_rate"] / sessions:
                if client.call("PATCH", f"/todos/{todo['id']}", {"done": True})[0] == 200:
                    record("todo_completed", id=todo["id"])
        if rng.random() < pattern["filter_rate"]:
            record("filter_changed", filter=rng.choice(["true", "false"]))
        _, body = client.call("GET", "/todos?done=true")
        for todo in (body or {}).get("todos", []):
            if todo["id"] in today and rng.random() < pattern["delete_rate"]:
                if client.call("DELETE", f"/todos/{todo['id']}")[0] == 204:
                    record("todo_deleted", id=todo["id"])


def run_day(day, base_url, per_persona, seed, out_dir):
    personas = load_personas()
    out = Path(out_dir) / f"day-{day:02d}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    summary = {"A": {"visitors": 0}, "B": {"visitors": 0}, "retried": 0}

    for uid, persona, join_day in users(personas, per_persona, seed):
        client = Client(base_url, uid)
        status, assigned = client.call("GET", f"/assign?experiment={EXPERIMENT}&user={uid}")
        if status != 200:
            raise RuntimeError(f"/assign 실패 ({status}): {assigned}")
        variant = assigned["variant"] if assigned["enrolled"] else "A"
        pattern = effective(persona, variant)
        if not visits_on(uid, join_day, pattern["daily_return_rate"], day, seed):
            continue
        summary[variant]["visitors"] += 1
        base = {"type": "experiment_day", "sim_day": day, "user": uid, "persona": persona["id"],
                "variant": variant, "enrolled": assigned["enrolled"], "join_day": join_day}
        lines.append({**base, "event": "exposure", "props": {}})
        rng = random.Random(f"{seed}:act:{uid}:{day}")
        simulate_user_day(client, persona, variant, pattern, day, rng, lambda e: lines.append({**base, **e}))
        summary["retried"] += client.retried

    ran_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with out.open("w", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps({**line, "ran_at": ran_at}, ensure_ascii=False) + "\n")
    return out, summary, len(lines)


def next_day(out_dir):
    done = sorted(Path(out_dir).glob("day-*.jsonl"))
    return len(done) + 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="A/B 실험 하루치 트래픽 실행")
    parser.add_argument("--day", type=int, help="실행할 날짜 (1~14). 없으면 다음 날짜")
    parser.add_argument("--base-url", help="대상 서비스 주소. 없으면 로컬 서버를 띄운다")
    parser.add_argument("--users-per-persona", type=int, default=20)
    parser.add_argument("--seed", default="lean-2026")
    parser.add_argument("--out-dir", default=str(DATA))
    args = parser.parse_args(argv)

    day = args.day or next_day(args.out_dir)
    if day > TOTAL_DAYS:
        print(f"{TOTAL_DAYS}일 실험이 이미 끝났습니다.")
        return 0

    server = None
    base_url = args.base_url
    if not base_url:
        from donga_app.server import create_server
        os.environ["ACCESS_LOG"] = "off"
        server = create_server(0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base_url = f"http://127.0.0.1:{server.server_address[1]}"

    stdout = sys.stdout
    if server:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # 로컬 서버의 이벤트 출력 숨기기
    try:
        started = time.monotonic()
        out, summary, count = run_day(day, base_url, args.users_per_persona, args.seed, args.out_dir)
    finally:
        if server:
            sys.stdout.close()
            sys.stdout = stdout
            server.shutdown()
            server.server_close()

    print(f"{day}일차 완료: 방문 A {summary['A']['visitors']}명 / B {summary['B']['visitors']}명, "
          f"이벤트 {count}건, 재시도 {summary['retried']}회, {time.monotonic() - started:.0f}초 → {out}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"day={day}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
