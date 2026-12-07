import pytest

from donga_app import flags


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in flags.FLAGS:
        for suffix in ("", "_USERS", "_PERCENT"):
            monkeypatch.delenv(f"FLAG_{name.upper()}{suffix}", raising=False)


def test_default_values():
    assert flags.evaluate_all("someone") == {
        "greeting_v2": False,
        "beta_stats": False,
        "maintenance_mode": False,
        "todo_focus_experiment": False,  # 14일 실험 종료 후 꺼 둠 (docs/lean/04-decision.md)
    }


def test_env_forces_flag_for_everyone(monkeypatch):
    monkeypatch.setenv("FLAG_MAINTENANCE_MODE", "on")
    assert flags.is_enabled("maintenance_mode", "a")
    assert flags.is_enabled("maintenance_mode", None)


def test_env_off_beats_target_users(monkeypatch):
    monkeypatch.setenv("FLAG_BETA_STATS", "off")
    assert not flags.is_enabled("beta_stats", "tester")


def test_default_target_user():
    assert flags.is_enabled("beta_stats", "tester")
    assert not flags.is_enabled("beta_stats", "other")


def test_env_target_users_replace_default(monkeypatch):
    monkeypatch.setenv("FLAG_BETA_STATS_USERS", "alice, bob")
    assert flags.is_enabled("beta_stats", "bob")
    assert not flags.is_enabled("beta_stats", "tester")


def test_bucket_is_stable():
    assert flags.bucket("flag:x", "user-1") == flags.bucket("flag:x", "user-1")


def test_percent_rollout_share(monkeypatch):
    monkeypatch.setenv("FLAG_GREETING_V2_PERCENT", "10")
    users = [f"user-{i}" for i in range(5000)]
    share = sum(flags.is_enabled("greeting_v2", u) for u in users) / len(users)
    assert 0.08 < share < 0.12


def test_percent_rollout_keeps_earlier_users(monkeypatch):
    users = [f"user-{i}" for i in range(2000)]
    enabled_before = set()
    for percent in (1, 10, 50, 100):
        monkeypatch.setenv("FLAG_GREETING_V2_PERCENT", str(percent))
        enabled = {u for u in users if flags.is_enabled("greeting_v2", u)}
        assert enabled_before <= enabled
        enabled_before = enabled
    assert enabled_before == set(users)


def test_invalid_percent_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("FLAG_GREETING_V2_PERCENT", "abc")
    assert not flags.is_enabled("greeting_v2", "user-1")


def test_explicit_percent_limits_default_on_flag(monkeypatch):
    # 기본값이 켜짐인 플래그도 비율을 명시하면 버킷 밖 사용자는 꺼진다
    monkeypatch.setitem(flags.FLAGS, "todo_focus_experiment",
                        flags.Flag("todo_focus_experiment", "테스트용 기본 켜짐", default=True))
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT_PERCENT", "0")
    assert flags.is_enabled("todo_focus_experiment", "user-1") is False
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT_PERCENT", "100")
    assert flags.is_enabled("todo_focus_experiment", "user-1") is True
