"""할 일 집중 모드 A/B 실험(todo_focus)과 이를 제어하는 Feature Flag."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from donga_app import experiments
from donga_app.server import create_server


@pytest.fixture
def base_url():
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


@pytest.fixture(autouse=True)
def clean_flag(monkeypatch):
    for suffix in ("", "_USERS", "_PERCENT"):
        monkeypatch.delenv(f"FLAG_TODO_FOCUS_EXPERIMENT{suffix}", raising=False)


def test_experiment_is_off_by_default_after_conclusion():
    # 14일 실험 종료 후 기본으로 꺼져 있어 모두 대조군(A)을 본다
    assert {experiments.assign_with_flag("todo_focus", f"u{i}") for i in range(50)} == {("A", False)}


def test_assignment_is_consistent_and_balanced(monkeypatch):
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "on")
    users = [f"user-{i}" for i in range(2000)]
    first = [experiments.assign_with_flag("todo_focus", u) for u in users]
    assert first == [experiments.assign_with_flag("todo_focus", u) for u in users]
    share_b = sum(v == "B" for v, _ in first) / len(users)
    assert 0.45 < share_b < 0.55
    assert all(enrolled for _, enrolled in first)


def test_target_users_can_reenable_for_segment(monkeypatch):
    # 후속 세그먼트 실험: 지정한 사용자만 다시 실험에 참여시킨다
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT_USERS", "seg-1,seg-2")
    assert experiments.assign_with_flag("todo_focus", "seg-1")[1] is True
    assert experiments.assign_with_flag("todo_focus", "other")[1] is False


def test_flag_off_sends_everyone_to_control(monkeypatch):
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "off")
    assert {experiments.assign_with_flag("todo_focus", f"u{i}") for i in range(50)} == {("A", False)}


def test_flag_percent_limits_enrollment(monkeypatch):
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT_PERCENT", "20")
    enrolled = sum(experiments.assign_with_flag("todo_focus", f"u{i}")[1] for i in range(3000)) / 3000
    assert 0.16 < enrolled < 0.24


def test_experiment_without_flag_always_enrolls():
    assert experiments.assign_with_flag("cta_text", "anyone")[1] is True


def test_assign_endpoint_records_exposure(base_url, tmp_path, monkeypatch):
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "on")
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    status, body = get(f"{base_url}/assign?experiment=todo_focus&user=u1")
    assert status == 200
    assert body == {"experiment": "todo_focus", "variant": experiments.assign("todo_focus", "u1"), "enrolled": True}
    record = json.loads(log.read_text(encoding="utf-8"))
    assert (record["event"], record["experiment"], record["user"]) == ("exposure", "todo_focus", "u1")


def test_assign_endpoint_skips_exposure_when_flag_off(base_url, tmp_path, monkeypatch):
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "off")
    assert get(f"{base_url}/assign?experiment=todo_focus&user=u1")[1]["enrolled"] is False
    assert not log.exists()


@pytest.mark.parametrize("query", ["experiment=todo_focus", "experiment=nope&user=u1"])
def test_assign_endpoint_requires_user_and_known_experiment(base_url, query):
    assert get(f"{base_url}/assign?{query}")[0] == 400
