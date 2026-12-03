import json
import threading
import urllib.error
import urllib.request

import pytest

from donga_app.server import create_server


@pytest.fixture
def base_url():
    server = create_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, json.loads(response.read())


def test_healthz_returns_ok(base_url):
    status, body = get_json(f"{base_url}/healthz")
    assert status == 200
    assert body["status"] == "ok"


def test_health_alias_returns_ok(base_url):
    status, body = get_json(f"{base_url}/health")
    assert status == 200
    assert body["status"] == "ok"


def test_root_returns_greeting(base_url):
    status, body = get_json(f"{base_url}/")
    assert status == 200
    assert body["message"] == "Hello, world!"


def test_unknown_path_returns_404(base_url):
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{base_url}/nope", timeout=5)
    assert exc_info.value.code == 404


def post_json(url):
    request = urllib.request.Request(url, method="POST")
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read())


def test_root_with_user_includes_experiment(base_url):
    status, body = get_json(f"{base_url}/?user=user-1")
    assert status == 200
    assert body["experiment"]["variant"] in ("A", "B")
    _, again = get_json(f"{base_url}/?user=user-1")
    assert again["experiment"]["variant"] == body["experiment"]["variant"]


def test_flags_endpoint(base_url):
    status, body = get_json(f"{base_url}/flags?user=tester")
    assert status == 200
    assert body["flags"]["beta_stats"] is True


def test_stats_hidden_for_non_target_user(base_url):
    status, _ = get_json(f"{base_url}/stats?user=tester")
    assert status == 200
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{base_url}/stats?user=other", timeout=5)
    assert exc_info.value.code == 404


def test_maintenance_mode_returns_503(base_url, monkeypatch):
    monkeypatch.setenv("FLAG_MAINTENANCE_MODE", "on")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{base_url}/", timeout=5)
    assert exc_info.value.code == 503
    status, _ = get_json(f"{base_url}/health")
    assert status == 200


def test_greeting_v2_for_rollout_users(base_url, monkeypatch):
    monkeypatch.setenv("FLAG_GREETING_V2", "on")
    _, body = get_json(f"{base_url}/")
    assert body["message"] == "👋 Hello, world!"


def test_convert_records_event(base_url, tmp_path, monkeypatch):
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    status, body = post_json(f"{base_url}/convert?user=user-1&experiment=cta_text")
    assert status == 200
    assert body["recorded"] == "conversion"
    assert json.loads(log.read_text(encoding="utf-8").strip())["event"] == "conversion"


def test_convert_requires_user(base_url):
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        post_json(f"{base_url}/convert")
    assert exc_info.value.code == 400


def test_fault_injection(base_url, monkeypatch):
    monkeypatch.setenv("FAULT_RATE", "1")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(f"{base_url}/", timeout=5)
    assert exc_info.value.code == 500


def test_create_server_skips_reverse_dns_lookup(monkeypatch):
    # HTTPServer는 기본적으로 socket.getfqdn()으로 역방향 DNS 조회를 하는데,
    # macOS CI 러너에서는 이 조회가 테스트마다 30초가량 걸렸다.
    def fail(*args):
        raise AssertionError("서버 시작 시 역방향 DNS 조회를 하면 안 됩니다")

    monkeypatch.setattr("socket.getfqdn", fail)
    server = create_server(0)
    try:
        assert server.server_port == server.server_address[1]
    finally:
        server.server_close()
