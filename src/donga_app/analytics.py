"""사용 행동 이벤트 기록 (Lean Startup의 Measure 단계).

할 일 화면에서 일어난 행동(todo_added, todo_completed 등)을 JSON 한 줄로 남긴다.
- 표준 출력: Cloud Run에서는 Cloud Logging이 구조화 로그로 수집한다.
- EVENT_LOG_PATH 환경 변수가 있으면 같은 줄을 파일에도 추가한다 (실험 데이터 수집용).
"""

import json
import os
import threading
from datetime import datetime, timezone

EVENTS = {
    "session_started",
    "todo_added",
    "todo_add_failed",
    "todo_completed",
    "todo_reopened",
    "todo_deleted",
    "filter_changed",
}

_lock = threading.Lock()


def track(event, user, props=None, variant=None):
    """이벤트를 기록하고 기록한 내용을 돌려준다. 정의되지 않은 이벤트는 ValueError."""
    if event not in EVENTS:
        raise ValueError(f"알 수 없는 이벤트: {event}")
    record = {
        "type": "analytics_event",
        "event": event,
        "user": user,
        "variant": variant,
        "props": props or {},
        "version": os.environ.get("APP_VERSION", "dev"),
        "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    }
    line = json.dumps(record, ensure_ascii=False)
    with _lock:
        print(line, flush=True)
        path = os.environ.get("EVENT_LOG_PATH")
        if path:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    return record
