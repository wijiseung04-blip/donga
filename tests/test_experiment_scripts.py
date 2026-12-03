"""A/B 실험 분석·시뮬레이션 스크립트 테스트."""

import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import analyze_experiment as analyze  # noqa: E402
import simulate_experiment as simulate  # noqa: E402


def event(kind, variant, user, experiment="cta_text"):
    return {"type": "experiment_event", "event": kind, "experiment": experiment, "variant": variant, "user": user}


def write_events(path, events):
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n\n", encoding="utf-8")


def sample_events(conv_a, conv_b, n=1000):
    events = []
    for i in range(n):
        events.append(event("exposure", "A", f"a{i}"))
        events.append(event("exposure", "B", f"b{i}"))
    events += [event("conversion", "A", f"a{i}") for i in range(conv_a)]
    events += [event("conversion", "B", f"b{i}") for i in range(conv_b)]
    return events


def test_load_events_filters_experiment_and_type(tmp_path):
    log = tmp_path / "events.jsonl"
    write_events(log, [
        event("exposure", "A", "u1"),
        event("exposure", "A", "u2", experiment="other"),
        {"type": "access_log", "path": "/"},
    ])
    assert [e["user"] for e in analyze.load_events(log, "cta_text")] == ["u1"]


def test_p_value_from_z():
    assert analyze.p_value_from_z(0) == pytest.approx(1.0)
    assert analyze.p_value_from_z(1.96) == pytest.approx(0.05, abs=0.001)
    assert analyze.p_value_from_z(-1.96) == analyze.p_value_from_z(1.96)


def test_analyze_counts_rates_and_significance():
    result = analyze.analyze(sample_events(conv_a=100, conv_b=150))
    assert result["rows"]["A"] == {"exposed": 1000, "converted": 100, "rate": 0.10}
    assert result["rows"]["B"]["rate"] == 0.15
    assert result["lift_pp"] == pytest.approx(5.0)
    assert result["relative_lift"] == pytest.approx(50.0)
    assert result["srm_p"] == pytest.approx(1.0)
    assert result["p"] < 0.01
    assert result["inconsistent_users"] == []


def test_analyze_ignores_conversion_without_exposure_and_flags_inconsistency():
    events = [
        event("exposure", "A", "u1"),
        event("exposure", "B", "u1"),      # 같은 사용자가 두 변형에 노출
        event("conversion", "A", "ghost"),  # 노출 없이 전환
    ]
    result = analyze.analyze(events)
    assert result["inconsistent_users"] == ["u1"]
    assert result["rows"]["A"]["converted"] == 0


def test_analyze_single_variant_skips_statistics():
    result = analyze.analyze([event("exposure", "A", "u1")])
    assert "p" not in result


def test_analyze_zero_control_rate():
    result = analyze.analyze(sample_events(conv_a=0, conv_b=10))
    assert math.isnan(result["relative_lift"])


@pytest.mark.parametrize("conv_b, conclusion", [(150, "변형 B를 채택"), (100, "유의하지 않습니다")])
def test_report_conclusion(conv_b, conclusion):
    result = analyze.analyze(sample_events(conv_a=100, conv_b=conv_b))
    report = analyze.to_markdown("cta_text", result, "/tmp/dir/cta_text-events.jsonl")
    assert conclusion in report
    assert "[`cta_text-events.jsonl`](cta_text-events.jsonl)" in report  # 절대 경로를 남기지 않는다


def test_report_marks_problems():
    events = sample_events(conv_a=100, conv_b=150, n=1000)
    events += [event("exposure", "A", f"extra{i}") for i in range(300)]  # 배정 비율 이상
    events.append(event("exposure", "B", "a0"))                          # 할당 일관성 위반
    report = analyze.to_markdown("cta_text", analyze.analyze(events), "events.jsonl")
    assert "❌ 배정 비율 이상" in report
    assert "**1명** ❌" in report


def test_report_prefers_control_when_it_wins():
    result = analyze.analyze(sample_events(conv_a=150, conv_b=100))
    assert "변형 A를 채택" in analyze.to_markdown("cta_text", result, "e.jsonl")


def test_main_writes_report(tmp_path, capsys):
    log, out = tmp_path / "events.jsonl", tmp_path / "report.md"
    write_events(log, sample_events(conv_a=100, conv_b=150))
    assert analyze.main([str(log), "--output", str(out)]) == 0
    assert out.read_text(encoding="utf-8").startswith("# A/B 테스트 결과")
    assert analyze.main([str(log)]) == 0
    assert "## 변형별 결과" in capsys.readouterr().out


def test_main_without_events_fails(tmp_path):
    log = tmp_path / "empty.jsonl"
    log.write_text("", encoding="utf-8")
    assert analyze.main([str(log)]) == 1


def test_simulation_end_to_end(tmp_path, monkeypatch):
    # 실제 서버를 띄워 가상 사용자 40명으로 실험을 돌리고, 로그와 리포트가 만들어지는지 확인한다
    # 스크립트가 os.environ을 직접 바꾸므로, monkeypatch에 먼저 등록해 테스트가 끝나면 원래대로 돌린다
    for name in ("EVENT_LOG_PATH", "ACCESS_LOG", "APP_VERSION"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    assert simulate.main(["--users", "40", "--seed", "1", "--out-dir", str(tmp_path)]) == 0

    events = [json.loads(line) for line in (tmp_path / "cta_text-events.jsonl").read_text(encoding="utf-8").splitlines()]
    exposures = [e for e in events if e["event"] == "exposure"]
    assert len(exposures) == 80  # 사용자마다 두 번씩 방문
    assert {e["version"] for e in events} == {"simulation"}
    assert "할당 일관성" in (tmp_path / "cta_text-report.md").read_text(encoding="utf-8")
