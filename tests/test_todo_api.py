import json
import threading
import urllib.error
import urllib.request

import pytest

from donga_app.server import create_server


@pytest.fixture
def base_url():
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def call(method, url, body=None, raw=None):
    """요청을 보내고 (상태 코드, JSON 본문 또는 None)을 돌려준다. 4xx도 예외 없이 돌려준다."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_create_todo_returns_201(base_url):
    status, body = call("POST", f"{base_url}/todos", {"title": "API로 만들기"})
    assert status == 201
    assert body == {"id": 1, "title": "API로 만들기", "done": False}


def test_create_todo_with_empty_title_returns_400(base_url):
    status, body = call("POST", f"{base_url}/todos", {"title": "  "})
    assert status == 400
    assert "error" in body


def test_create_todo_with_invalid_json_returns_400(base_url):
    status, _ = call("POST", f"{base_url}/todos", raw=b"not json")
    assert status == 400


def test_list_todos_and_filter_by_done(base_url):
    call("POST", f"{base_url}/todos", {"title": "하나"})
    call("POST", f"{base_url}/todos", {"title": "둘"})
    call("PATCH", f"{base_url}/todos/2", {"done": True})

    assert [t["title"] for t in call("GET", f"{base_url}/todos")[1]["todos"]] == ["하나", "둘"]
    assert [t["title"] for t in call("GET", f"{base_url}/todos?done=true")[1]["todos"]] == ["둘"]
    assert [t["title"] for t in call("GET", f"{base_url}/todos?done=false")[1]["todos"]] == ["하나"]


def test_list_todos_with_invalid_filter_returns_400(base_url):
    assert call("GET", f"{base_url}/todos?done=maybe")[0] == 400


def test_get_todo_by_id(base_url):
    call("POST", f"{base_url}/todos", {"title": "조회"})
    assert call("GET", f"{base_url}/todos/1") == (200, {"id": 1, "title": "조회", "done": False})


@pytest.mark.parametrize("path", ["/todos/999", "/todos/abc"])
def test_get_unknown_todo_returns_404(base_url, path):
    assert call("GET", f"{base_url}{path}")[0] == 404


def test_patch_todo_updates_fields(base_url):
    call("POST", f"{base_url}/todos", {"title": "초안"})
    status, body = call("PATCH", f"{base_url}/todos/1", {"title": "최종본", "done": True})
    assert status == 200
    assert body == {"id": 1, "title": "최종본", "done": True}


def test_patch_todo_with_invalid_done_returns_400(base_url):
    call("POST", f"{base_url}/todos", {"title": "완료 여부"})
    assert call("PATCH", f"{base_url}/todos/1", {"done": "yes"})[0] == 400


def test_patch_unknown_todo_returns_404(base_url):
    assert call("PATCH", f"{base_url}/todos/999", {"done": True})[0] == 404


def test_delete_todo_returns_204_and_removes_it(base_url):
    call("POST", f"{base_url}/todos", {"title": "지울 것"})
    assert call("DELETE", f"{base_url}/todos/1") == (204, None)
    assert call("GET", f"{base_url}/todos/1")[0] == 404


def test_delete_unknown_todo_returns_404(base_url):
    assert call("DELETE", f"{base_url}/todos/999")[0] == 404


def test_each_server_has_its_own_store():
    first, second = create_server(0), create_server(0)
    try:
        first.todos.create("첫 번째 서버")
        assert second.todos.list() == []
    finally:
        first.server_close()
        second.server_close()


def test_app_page_is_served(base_url):
    with urllib.request.urlopen(f"{base_url}/app", timeout=5) as response:
        assert response.status == 200
        assert response.headers["Content-Type"].startswith("text/html")
        assert "할 일 목록" in response.read().decode("utf-8")
