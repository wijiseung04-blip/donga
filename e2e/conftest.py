"""E2E 테스트 공통 설정: 테스트마다 실제 서버를 새로 띄운다 (할 일 저장소가 비어 있는 상태에서 시작)."""

import threading

import pytest

from donga_app.server import create_server


@pytest.fixture
def server_url(monkeypatch):
    # 시나리오 1~3은 대조군(A) 화면을 검증한다. 집중 모드(B)는 focus_url로 따로 검증한다
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "off")
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def app_url(server_url):
    return f"{server_url}/app"


@pytest.fixture
def focus_url(server_url, monkeypatch):
    # e2e-0은 todo_focus 실험에서 B로 배정되는 사용자 ID다 (해시 기반이라 항상 같다)
    monkeypatch.setenv("FLAG_TODO_FOCUS_EXPERIMENT", "on")
    return f"{server_url}/app?user=e2e-0"
