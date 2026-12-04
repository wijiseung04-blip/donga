import json
import threading
import urllib.error
import urllib.request

import pytest

from donga_app import analytics
from donga_app.server import create_server


@pytest.fixture
def base_url():
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def call(method, url, body=None, user=None):
    headers = {"Content-Type": "application/json"}
    if user:
        headers["X-User-Id"] = user
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_track_writes_json_line(tmp_path, monkeypatch, capsys):
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    analytics.track("todo_added", "persona-01", {"length": 5}, variant="A")

    record = json.loads(log.read_text(encoding="utf-8").strip())
    assert record["type"] == "analytics_event"
    assert record["event"] == "todo_added"
    assert record["user"] == "persona-01"
    assert record["variant"] == "A"
    assert record["props"] == {"length": 5}
    assert json.loads(capsys.readouterr().out.strip()) == record


def test_track_rejects_unknown_event():
    with pytest.raises(ValueError):
        analytics.track("clicked_somewhere", "u1")


def test_track_endpoint_records_event(base_url, tmp_path, monkeypatch):
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    status, body = call("POST", f"{base_url}/track", {"event": "todo_completed", "props": {"id": 1}}, user="u1")
    assert (status, body) == (202, {"recorded": "todo_completed"})
    assert json.loads(log.read_text(encoding="utf-8"))["user"] == "u1"


@pytest.mark.parametrize("body, user", [
    ({"event": "todo_added"}, None),                    # 사용자 없음
    ({"event": "nope"}, "u1"),                          # 정의되지 않은 이벤트
    ({"event": "todo_added", "props": [1, 2]}, "u1"),   # props 형식 오류
])
def test_track_endpoint_rejects_bad_requests(base_url, body, user):
    assert call("POST", f"{base_url}/track", body, user=user)[0] == 400


def test_each_user_has_separate_todos(base_url):
    call("POST", f"{base_url}/todos", {"title": "민지의 과제"}, user="minji")
    call("POST", f"{base_url}/todos", {"title": "준호의 회의"}, user="junho")

    assert [t["title"] for t in call("GET", f"{base_url}/todos", user="minji")[1]["todos"]] == ["민지의 과제"]
    assert [t["title"] for t in call("GET", f"{base_url}/todos", user="junho")[1]["todos"]] == ["준호의 회의"]
    assert call("GET", f"{base_url}/todos")[1]["todos"] == []   # 사용자 없는 요청은 공용 저장소


def test_user_cannot_touch_other_users_todo(base_url):
    call("POST", f"{base_url}/todos", {"title": "내 것"}, user="owner")
    assert call("DELETE", f"{base_url}/todos/1", user="someone-else")[0] == 404
    assert call("GET", f"{base_url}/todos/1", user="owner")[0] == 200
