"""E2E 테스트 공통 설정: 테스트마다 실제 서버를 새로 띄운다 (할 일 저장소가 비어 있는 상태에서 시작)."""

import threading

import pytest

from donga_app.server import create_server


@pytest.fixture
def app_url():
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/app"
    server.shutdown()
    server.server_close()
