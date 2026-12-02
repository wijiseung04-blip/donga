import json

from donga_app import experiments


def test_assignment_is_consistent():
    for i in range(200):
        user = f"user-{i}"
        assert experiments.assign("cta_text", user) == experiments.assign("cta_text", user)


def test_assignment_is_roughly_even():
    users = [f"user-{i}" for i in range(4000)]
    share_b = sum(experiments.assign("cta_text", u) == "B" for u in users) / len(users)
    assert 0.45 < share_b < 0.55


def test_record_event_writes_json_line(tmp_path, monkeypatch, capsys):
    log = tmp_path / "events.jsonl"
    monkeypatch.setenv("EVENT_LOG_PATH", str(log))
    experiments.record_event("exposure", "cta_text", "A", "user-1")

    record = json.loads(log.read_text(encoding="utf-8").strip())
    assert record["event"] == "exposure"
    assert record["variant"] == "A"
    assert record["user"] == "user-1"
    assert json.loads(capsys.readouterr().out.strip()) == record
