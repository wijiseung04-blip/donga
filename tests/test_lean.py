"""Lean Startup 실험 스크립트 테스트: 사용성 분석, 하루치 트래픽, A/B 분석."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "lean"))

import analyze_ab  # noqa: E402
import analyze_usability  # noqa: E402
import run_experiment_day as sim  # noqa: E402


# --- 사용성 테스트 분석 ---

def test_nps():
    assert analyze_usability.nps([10, 9, 8, 7, 3]) == 20   # 추천 2, 비추천 1 / 5명
    assert analyze_usability.nps([0, 6]) == -100


@pytest.mark.parametrize("request_text, theme", [
    ("우선순위 또는 '다음 할 일' 표시", "집중·우선순위 (무엇부터 할지)"),
    ("하루 달성률(진행률) 크게 보기", "진행률·동기부여"),
    ("전혀 다른 요청", "기타"),
])
def test_theme_of(request_text, theme):
    assert analyze_usability.theme_of(request_text) == theme


def test_usability_analysis_and_report(tmp_path):
    results = [
        {"id": "p1", "device": "desktop", "core_tasks": 4, "core_tasks_succeeded": 4, "missing_features": ["마감일"]},
        {"id": "p2", "device": "mobile", "core_tasks": 4, "core_tasks_succeeded": 3, "missing_features": []},
    ]
    feedback = [
        {"id": "p1", "name": "가", "ease": 5, "usefulness": 4, "return_intent": 4, "nps": 9,
         "liked": ["빠름"], "disliked": ["마감일 없음"], "top_request": "마감일"},
        {"id": "p2", "name": "나", "ease": 4, "usefulness": 2, "return_intent": 2, "nps": 4,
         "liked": ["간단"], "disliked": ["지루함"], "top_request": "진행률"},
    ]
    a = analyze_usability.analyze(results, feedback)
    assert a["summary"]["task_success"] == 7 / 8
    assert a["verdict"] == {"H1": True, "H2": False}   # 쉬움 4.5 / 재사용 3.0, NPS 0
    (tmp_path / "results.json").write_text(json.dumps({"results": results}), encoding="utf-8")
    (tmp_path / "feedback.json").write_text(json.dumps({"feedback": feedback}), encoding="utf-8")
    assert analyze_usability.main(["--dir", str(tmp_path)]) == 0
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "✅ 검증" in report and "❌ 기각" in report and "| 마감일 | 1 |" in report


# --- 하루치 트래픽 시뮬레이터 ---

PERSONA = {
    "id": "px",
    "usage_pattern": {"sessions_per_day": 1, "todos_per_session": [2, 3], "complete_rate": 0.5, "delete_rate": 0.2,
                      "input_mistake_rate": 0.1, "filter_rate": 0.5, "daily_return_rate": 0.5},
    "focus_mode_response": {"complete_rate_delta": 0.6, "daily_return_rate_delta": -0.6, "reason": ""},
}


def test_effective_applies_focus_response_only_to_b_and_clamps():
    assert sim.effective(PERSONA, "A")["complete_rate"] == 0.5
    b = sim.effective(PERSONA, "B")
    assert b["complete_rate"] == 1.0 and b["daily_return_rate"] == 0.0


def test_visits_on_join_day_and_churn():
    assert sim.visits_on("u", 3, 0.0, 2, "s") is False      # 가입 전
    assert sim.visits_on("u", 3, 0.0, 3, "s") is True       # 가입일은 항상 방문
    assert sim.visits_on("u", 3, 0.0, 7, "s") is False      # 3일 연속 미방문 → 이탈
    assert all(sim.visits_on("u", 1, 1.0, d, "s") for d in range(1, 15))
    assert sim.visits_on("u", 1, 0.5, 6, "s") == sim.visits_on("u", 1, 0.5, 6, "s")  # 같은 시드면 같은 결과


def test_run_days_and_analyze(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sim, "JOIN_DAYS", 1)
    data = tmp_path / "data"
    for _ in range(7):
        assert sim.main(["--users-per-persona", "1", "--out-dir", str(data)]) == 0
    assert sim.next_day(data) == 8
    assert "7일차 완료" in capsys.readouterr().out

    lines = [json.loads(x) for x in (data / "day-01.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {e["event"] for e in lines} >= {"exposure", "session_started", "todo_added"}
    assert {e["variant"] for e in lines} <= {"A", "B"}

    out = tmp_path / "out"
    assert analyze_ab.main(["--data-dir", str(data), "--out-dir", str(out)]) == 0
    assert "진행 중" in (out / "report.md").read_text(encoding="utf-8")
    assert analyze_ab.main(["--data-dir", str(data), "--out-dir", str(out), "--week", "1"]) == 0
    assert (out / "weekly" / "week-1.md").exists()
    assert analyze_ab.main(["--data-dir", str(data), "--out-dir", str(out), "--week", "2"]) == 1


def test_simulator_stops_after_14_days(tmp_path, capsys):
    for day in range(1, 15):
        (tmp_path / f"day-{day:02d}.jsonl").write_text("", encoding="utf-8")
    assert sim.main(["--out-dir", str(tmp_path)]) == 0
    assert "이미 끝났습니다" in capsys.readouterr().out


# --- A/B 분석 ---

def test_two_proportion():
    t = analyze_ab.two_proportion(100, 1000, 150, 1000)
    assert t["lift_pp"] == pytest.approx(5.0)
    assert t["p"] < 0.01
    assert analyze_ab.two_proportion(1, 0, 1, 10) is None


def events_for(variant, users, added, completed, day=14, join_day=1):
    out = []
    for u in range(users):
        user = f"{variant}{u}"
        base = {"variant": variant, "persona": "p01", "join_day": join_day, "user": user}
        for d in (1, day):
            out.append({**base, "sim_day": d, "event": "exposure"})
        out += [{**base, "sim_day": day, "event": "todo_added"}] * added
        out += [{**base, "sim_day": day, "event": "todo_completed"}] * completed
    return out


@pytest.mark.parametrize("b_completed, decision", [(9, "B 채택"), (1, "A 유지"), (4, "결론 보류")])
def test_decision(b_completed, decision):
    events = events_for("A", 50, 10, 4) + events_for("B", 50, 10, b_completed)
    result = analyze_ab.analyze(events, 14)
    assert result["decision"][0] == decision
    report = analyze_ab.to_markdown(result, "t", {"p01": "김민지"})
    assert decision in report and "p01 김민지" in report


def test_decision_retention_guardrail():
    events = events_for("A", 50, 10, 5) + events_for("B", 50, 10, 6, day=3)   # B는 7일 이후 방문 없음
    assert analyze_ab.analyze(events, 14)["decision"][0] == "A 유지"


def test_decision_in_progress_and_empty():
    assert analyze_ab.analyze(events_for("A", 5, 2, 1), 7)["decision"][0] == "진행 중"
    assert analyze_ab.decide({"last_day": 14, "completion_test": None, "retention_test": None})[0] == "판단 불가"


def test_analyze_ab_without_data(tmp_path):
    assert analyze_ab.main(["--data-dir", str(tmp_path), "--out-dir", str(tmp_path)]) == 1


# --- 운영 서비스 호출 재시도 ---

class FakeResponse:
    def __init__(self, status, body):
        self.status, self.body = status, body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(responses):
    import io
    import urllib.error

    def urlopen(request, timeout):
        status, body = responses.pop(0)
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "err", {}, io.BytesIO(body))
        return FakeResponse(status, body)
    return urlopen


def test_client_retries_transient_errors(monkeypatch):
    responses = [(503, b"<html>Service Unavailable</html>"), (429, b"Rate exceeded."), (200, b'{"ok": true}')]
    monkeypatch.setattr(sim.urllib.request, "urlopen", fake_urlopen(responses))
    client = sim.Client("http://x", "u1", sleep=lambda s: None)
    assert client.call("GET", "/todos") == (200, {"ok": True})
    assert client.retried == 2


def test_client_returns_client_errors_without_retry(monkeypatch):
    monkeypatch.setattr(sim.urllib.request, "urlopen", fake_urlopen([(400, b'{"error": "bad"}')]))
    client = sim.Client("http://x", "u1", sleep=lambda s: None)
    assert client.call("POST", "/todos", {"title": " "}) == (400, {"error": "bad"})
    assert client.retried == 0


def test_client_gives_up_after_retries(monkeypatch):
    monkeypatch.setattr(sim.urllib.request, "urlopen", fake_urlopen([(503, b"<html>")] * sim.Client.RETRIES))
    client = sim.Client("http://x", "u1", sleep=lambda s: None)
    assert client.call("GET", "/todos") == (503, {})
    assert client.retried == sim.Client.RETRIES


def test_segment_analysis_in_report():
    def persona_events(persona, variant, added, completed):
        base = {"variant": variant, "persona": persona, "join_day": 1, "user": f"{persona}-{variant}", "sim_day": 14}
        return ([{**base, "event": "exposure"}] + [{**base, "event": "todo_added"}] * added
                + [{**base, "event": "todo_completed"}] * completed)
    events = (persona_events("p08", "A", 100, 20) + persona_events("p08", "B", 100, 45)
              + persona_events("p04", "A", 100, 50) + persona_events("p04", "B", 100, 48))
    result = analyze_ab.analyze(events, 14)
    focus, others = result["segments"]["집중을 원한 사용자"], result["segments"]["그 외 사용자"]
    assert focus["test"]["lift_pp"] == pytest.approx(25.0) and focus["test"]["p"] < 0.001
    assert others["test"]["p"] > 0.05
    assert "## 사전 정의 세그먼트" in analyze_ab.to_markdown(result, "t", {})
