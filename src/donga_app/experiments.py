"""A/B 테스트: 사용자 할당과 이벤트 기록.

- 할당: 사용자 ID 해시로 변형(A/B)을 정하므로 같은 사용자는 언제나 같은 변형을 본다.
- 이벤트: exposure(노출)와 conversion(전환)을 JSON 한 줄로 표준 출력에 남긴다.
  Cloud Run에서는 Cloud Logging이 이 줄을 구조화 로그로 수집한다.
  EVENT_LOG_PATH 환경 변수를 지정하면 같은 내용을 파일에도 추가한다 (시뮬레이션·분석용).
"""

import json
import os
import threading
from datetime import datetime, timezone

from donga_app.flags import bucket

EXPERIMENTS = {
    "cta_text": {
        "description": "첫 화면 행동 유도(CTA) 문구 비교",
        "variants": {
            "A": "스터디 둘러보기",
            "B": "지금 스터디 시작하기",
        },
    },
}

_lock = threading.Lock()


def assign(experiment, user):
    """사용자에게 변형을 배정한다. 변형 이름 순서대로 버킷을 고르게 나눈다."""
    variants = sorted(EXPERIMENTS[experiment]["variants"])
    return variants[bucket(f"exp:{experiment}", user) % len(variants)]


def variant_content(experiment, variant):
    return EXPERIMENTS[experiment]["variants"][variant]


def record_event(event, experiment, variant, user):
    record = {
        "type": "experiment_event",
        "event": event,
        "experiment": experiment,
        "variant": variant,
        "user": user,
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
