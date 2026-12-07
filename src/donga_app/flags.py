"""Feature Flag 정의와 평가.

플래그 값은 아래 순서로 결정한다. 먼저 맞는 규칙이 이긴다.

1. 환경 변수 강제값    FLAG_<이름>=on|off          → 모든 사용자에게 같은 값 (킬 스위치)
2. 대상 사용자 목록    FLAG_<이름>_USERS=a,b       → 목록에 있는 사용자는 켜짐
3. 점진적 롤아웃 비율  FLAG_<이름>_PERCENT=10       → 사용자 버킷(0~99)이 비율보다 작으면 켜짐.
                                                     비율을 명시하면 버킷 밖 사용자는 꺼짐 (기본값이 켜짐인 플래그도 제한)
4. 코드에 정의된 기본값

사용자 버킷은 사용자 ID의 해시로 정하므로 같은 사용자는 항상 같은 결과를 받는다.
비율을 1 → 10 → 50 → 100으로 올리면 앞 단계에서 켜진 사용자는 다음 단계에서도 켜진 상태로 남는다.
"""

import hashlib
import os
from dataclasses import dataclass

TRUE_VALUES = {"1", "true", "on", "yes"}
FALSE_VALUES = {"0", "false", "off", "no"}


@dataclass(frozen=True)
class Flag:
    name: str
    description: str
    default: bool = False
    users: tuple = ()
    percent: int = 0


FLAGS = {
    flag.name: flag
    for flag in (
        Flag("greeting_v2", "새 인사말 형식 (점진적 롤아웃 대상)"),
        Flag("beta_stats", "베타 통계 API /stats (대상 사용자에게만 공개)", users=("tester",)),
        Flag("maintenance_mode", "점검 모드 킬 스위치 (켜면 / 가 503 응답)"),
        # 2026-12-07 실험 종료: 전체 효과 없음(결론 보류) → 전체 배포하지 않고 끈다.
        # 집중을 원한 사용자군 대상 후속 실험에서 FLAG_TODO_FOCUS_EXPERIMENT_USERS로 다시 켠다 (docs/lean/04-decision.md)
        Flag("todo_focus_experiment", "할 일 집중 모드 A/B 실험 (끄면 모두 대조군 A)"),
    )
}


def bucket(key, user):
    """사용자를 0~99 버킷 중 하나에 고르게 배정한다. 같은 입력이면 항상 같은 버킷."""
    digest = hashlib.sha256(f"{key}:{user}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 100


def _env(name, suffix=""):
    return os.environ.get(f"FLAG_{name.upper()}{suffix}")


def _percent(flag):
    raw = _env(flag.name, "_PERCENT")
    if raw is None:
        return flag.percent
    try:
        return max(0, min(100, int(raw)))
    except ValueError:
        return flag.percent


def _explicit_percent(name):
    raw = _env(name, "_PERCENT")
    return raw is not None and raw.strip().isdigit()


def is_enabled(name, user=None):
    """플래그가 이 사용자에게 켜져 있는지 반환한다. user가 없으면 익명 사용자로 본다."""
    flag = FLAGS[name]

    forced = (_env(name) or "").strip().lower()
    if forced in TRUE_VALUES:
        return True
    if forced in FALSE_VALUES:
        return False

    users_raw = _env(name, "_USERS")
    allow = set(flag.users) if users_raw is None else {u.strip() for u in users_raw.split(",") if u.strip()}
    if user and user in allow:
        return True

    percent = _percent(flag)
    if percent >= 100:
        return True
    if user and bucket(f"flag:{name}", user) < percent:
        return True
    if _explicit_percent(name):
        return False

    return flag.default


def evaluate_all(user=None):
    return {name: is_enabled(name, user) for name in FLAGS}
