"""A/B 실험(todo_focus) 데이터를 분석해 누적 리포트와 주간 리포트를 만든다 (Lean Startup 과제 2·3).

입력: docs/lean/experiment/data/day-NN.jsonl
출력: docs/lean/experiment/report.md (누적), --week K 이면 weekly/week-K.md

지표
- 핵심(Primary): 할 일 완료율 = 완료한 할 일 / 추가한 할 일 (두 비율 z-검정)
- 보조(Secondary): 7일 재방문율 = 가입 7일 이후에도 방문한 사용자 비율 (7일차까지 가입한 사용자 대상)
- 가드레일(Guardrail): 페르소나별 활동 일수 (특정 사용자군이 B에서 떠나지 않는지), 입력 실패율

사용법:
    python scripts/lean/analyze_ab.py              # 누적 리포트
    python scripts/lean/analyze_ab.py --week 1     # 1주차(1~7일) 주간 리포트
"""

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "docs" / "lean" / "experiment"
PERSONAS = ROOT / "docs" / "lean" / "personas.json"
ALPHA = 0.05
TOTAL_DAYS = 14

# 실험 전에 정한 세그먼트 (docs/lean/01-mvp.md 4절: 사용성 테스트에서 '무엇부터 할지·진행 상황'을 가장 원한 4명)
SEGMENTS = {
    "집중을 원한 사용자": {"p02", "p05", "p08", "p10"},
    "그 외 사용자": {"p01", "p03", "p04", "p06", "p07", "p09"},
}


def load(data_dir, days=None):
    events = []
    for path in sorted(Path(data_dir).glob("day-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                if days is None or e["sim_day"] in days:
                    events.append(e)
    return events


def p_value(z):
    return math.erfc(abs(z) / math.sqrt(2))


def two_proportion(x_a, n_a, x_b, n_b):
    if not n_a or not n_b:
        return None
    pooled = (x_a + x_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (x_b / n_b - x_a / n_a) / se if se else 0.0
    return {"a": x_a / n_a, "b": x_b / n_b, "lift_pp": (x_b / n_b - x_a / n_a) * 100, "z": z, "p": p_value(z)}


def analyze(events, last_day):
    users = {}
    counts = defaultdict(lambda: defaultdict(int))
    daily = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    active_days = defaultdict(set)
    for e in events:
        v, day = e["variant"], e["sim_day"]
        users[e["user"]] = {"variant": v, "persona": e["persona"], "join_day": e["join_day"]}
        if e["event"] == "exposure":
            active_days[e["user"]].add(day)
            daily[day][v]["users"] += 1
        counts[v][e["event"]] += 1
        daily[day][v][e["event"]] += 1

    result = {"variants": {}, "daily": {}, "personas": {}, "last_day": last_day}
    for v in ("A", "B"):
        members = [u for u, info in users.items() if info["variant"] == v]
        eligible = [u for u in members if users[u]["join_day"] + 7 <= last_day]
        retained = [u for u in eligible if any(d >= users[u]["join_day"] + 7 for d in active_days[u])]
        attempts = counts[v]["todo_added"] + counts[v]["todo_add_failed"]
        result["variants"][v] = {
            "users": len(members),
            "visits": sum(len(active_days[u]) for u in members),
            "added": counts[v]["todo_added"],
            "completed": counts[v]["todo_completed"],
            "completion": counts[v]["todo_completed"] / counts[v]["todo_added"] if counts[v]["todo_added"] else 0,
            "eligible_d7": len(eligible),
            "retained_d7": len(retained),
            "add_failed_rate": counts[v]["todo_add_failed"] / attempts if attempts else 0,
            "days_per_user": sum(len(active_days[u]) for u in members) / len(members) if members else 0,
        }
    a, b = result["variants"]["A"], result["variants"]["B"]
    result["completion_test"] = two_proportion(a["completed"], a["added"], b["completed"], b["added"])
    result["retention_test"] = two_proportion(a["retained_d7"], a["eligible_d7"], b["retained_d7"], b["eligible_d7"])
    n = a["users"] + b["users"]
    result["srm_p"] = p_value((a["users"] - n / 2) / math.sqrt(n / 4)) if n else None

    for day in sorted(daily):
        result["daily"][day] = {
            v: {"users": daily[day][v]["users"],
                "completion": daily[day][v]["todo_completed"] / daily[day][v]["todo_added"]
                if daily[day][v]["todo_added"] else None}
            for v in ("A", "B")
        }
    for persona in sorted({info["persona"] for info in users.values()}):
        row = {}
        for v in ("A", "B"):
            members = [u for u, info in users.items() if info["persona"] == persona and info["variant"] == v]
            added = sum(1 for e in events if e["persona"] == persona and e["variant"] == v and e["event"] == "todo_added")
            done = sum(1 for e in events if e["persona"] == persona and e["variant"] == v and e["event"] == "todo_completed")
            row[v] = {"users": len(members), "completion": done / added if added else None,
                      "days": sum(len(active_days[u]) for u in members) / len(members) if members else None}
        result["personas"][persona] = row
    result["segments"] = {}
    for name, members in SEGMENTS.items():
        seg = [e for e in events if e["persona"] in members]
        added = {v: sum(1 for e in seg if e["variant"] == v and e["event"] == "todo_added") for v in ("A", "B")}
        done = {v: sum(1 for e in seg if e["variant"] == v and e["event"] == "todo_completed") for v in ("A", "B")}
        seg_users = {v: [u for u, info in users.items() if info["persona"] in members and info["variant"] == v]
                     for v in ("A", "B")}
        result["segments"][name] = {
            "test": two_proportion(done["A"], added["A"], done["B"], added["B"]),
            "users": {v: len(seg_users[v]) for v in ("A", "B")},
            "days": {v: sum(len(active_days[u]) for u in seg_users[v]) / len(seg_users[v]) if seg_users[v] else None
                     for v in ("A", "B")},
        }
    result["decision"] = decide(result)
    return result


def decide(r):
    c, ret = r["completion_test"], r["retention_test"]
    if r["last_day"] < TOTAL_DAYS:
        return "진행 중", f"{r['last_day']}/{TOTAL_DAYS}일차. 결론은 14일차 이후에 냅니다."
    if c is None:
        return "판단 불가", "데이터가 없습니다."
    retention_hurt = ret is not None and ret["p"] < ALPHA and ret["lift_pp"] < 0
    if c["p"] < ALPHA and c["lift_pp"] > 0 and not retention_hurt:
        return "B 채택", "완료율이 유의하게 올랐고 재방문율은 나빠지지 않았습니다. 집중 모드를 전체 배포합니다."
    if c["p"] < ALPHA and c["lift_pp"] < 0:
        return "A 유지", "집중 모드에서 완료율이 유의하게 떨어졌습니다."
    if retention_hurt:
        return "A 유지", "완료율 개선보다 재방문율 하락이 더 큽니다."
    return "결론 보류", "차이가 통계적으로 유의하지 않습니다. 표본을 늘리거나 변형을 바꿉니다."


def fmt_pct(x):
    return "-" if x is None else f"{x * 100:.1f}%"


def to_markdown(r, title, personas_by_id):
    a, b = r["variants"]["A"], r["variants"]["B"]
    c, ret = r["completion_test"], r["retention_test"]
    decision, reason = r["decision"]
    lines = [
        f"# {title}",
        "",
        "- 실험: `todo_focus` (A 기본 목록 / B 집중 모드: 진행률 + 지금 할 일), Feature Flag `todo_focus_experiment`",
        f"- 기간: 시뮬레이션 1~{r['last_day']}일차 (전체 {TOTAL_DAYS}일)",
        f"- **판정: {decision}** — {reason}",
        "",
        "## 핵심 지표",
        "",
        "| 지표 | A (대조군) | B (집중 모드) | 차이 | p-value |",
        "|---|---|---|---|---|",
    ]
    if c:
        lines.append(f"| 할 일 완료율 (핵심) | {fmt_pct(c['a'])} ({a['completed']}/{a['added']}) "
                     f"| {fmt_pct(c['b'])} ({b['completed']}/{b['added']}) | {c['lift_pp']:+.1f}%p | {c['p']:.4f} |")
    if ret:
        lines.append(f"| 7일 재방문율 (보조) | {fmt_pct(ret['a'])} ({a['retained_d7']}/{a['eligible_d7']}) "
                     f"| {fmt_pct(ret['b'])} ({b['retained_d7']}/{b['eligible_d7']}) "
                     f"| {ret['lift_pp']:+.1f}%p | {ret['p']:.4f} |")
    else:
        lines.append("| 7일 재방문율 (보조) | - | - | - | 8일차 이후 계산 |")
    lines += [
        f"| 사용자당 활동 일수 | {a['days_per_user']:.2f}일 | {b['days_per_user']:.2f}일 | "
        f"{b['days_per_user'] - a['days_per_user']:+.2f}일 | |",
        f"| 입력 실패율 (가드레일) | {fmt_pct(a['add_failed_rate'])} | {fmt_pct(b['add_failed_rate'])} | | |",
        "",
        f"- 사용자: A {a['users']}명 / B {b['users']}명, 배정 비율(SRM) p = "
        f"{r['srm_p']:.3f} {'✅' if r['srm_p'] is not None and r['srm_p'] >= 0.01 else '❌'}",
        f"- 유의수준 {ALPHA}, 두 비율 z-검정 (양측)",
        "",
        "## 일별 추이",
        "",
        "| 일차 | A 방문 | B 방문 | A 완료율 | B 완료율 |",
        "|---|---|---|---|---|",
    ]
    for day, row in r["daily"].items():
        lines.append(f"| {day} | {row['A']['users']} | {row['B']['users']} "
                     f"| {fmt_pct(row['A']['completion'])} | {fmt_pct(row['B']['completion'])} |")
    lines += ["", "## 사전 정의 세그먼트", "",
              "실험 전에 정한 그룹입니다 (사용성 테스트에서 '무엇부터 할지·진행 상황'을 가장 원한 4명의 유형).", "",
              "| 세그먼트 | 사용자 A/B | A 완료율 | B 완료율 | 차이 | p-value | 활동 일수 A → B |",
              "|---|---|---|---|---|---|---|"]
    for name, seg in r.get("segments", {}).items():
        t, d = seg["test"], seg["days"]
        if t is None:
            continue
        lines.append(f"| {name} | {seg['users']['A']}/{seg['users']['B']} | {fmt_pct(t['a'])} | {fmt_pct(t['b'])} "
                     f"| {t['lift_pp']:+.1f}%p | {t['p']:.4f} | {d['A']:.1f} → {d['B']:.1f} |")
    lines += ["", "## 페르소나별 (가드레일)", "",
              "| 페르소나 | A 완료율 | B 완료율 | A 활동 일수 | B 활동 일수 |", "|---|---|---|---|---|"]
    for pid, row in r["personas"].items():
        days = [row[v]["days"] for v in ("A", "B")]
        warn = " ⚠️" if None not in days and days[1] < days[0] - 1 else ""
        lines.append(f"| {pid} {personas_by_id.get(pid, '')} | {fmt_pct(row['A']['completion'])} "
                     f"| {fmt_pct(row['B']['completion'])} | "
                     + " | ".join("-" if d is None else f"{d:.1f}" for d in days) + f"{warn} |")
    lines += ["", "⚠️: B에서 활동 일수가 하루 넘게 줄어든 페르소나", "",
              "> 트래픽은 LLM이 만든 페르소나 행동 모델(`personas.json`)로 생성한 시뮬레이션입니다. "
              "B의 효과 크기도 페르소나별 예측값(`focus_mode_response`)에서 나오므로, "
              "이 실험은 측정·분석 파이프라인과 의사결정 과정을 검증합니다."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default=str(EXP / "data"))
    parser.add_argument("--out-dir", default=str(EXP))
    parser.add_argument("--week", type=int, help="주간 리포트 (1: 1~7일, 2: 8~14일)")
    args = parser.parse_args(argv)

    personas = {p["id"]: p["name"] for p in json.loads(PERSONAS.read_text(encoding="utf-8"))["personas"]}
    if args.week:
        days = set(range((args.week - 1) * 7 + 1, args.week * 7 + 1))
        events = load(args.data_dir, days)
        if not events:
            print(f"{args.week}주차 데이터가 없습니다.")
            return 1
        result = analyze(load(args.data_dir, set(range(1, args.week * 7 + 1))), max(e["sim_day"] for e in events))
        week_only = analyze(events, max(e["sim_day"] for e in events))
        result["daily"] = week_only["daily"]
        out = Path(args.out_dir) / "weekly" / f"week-{args.week}.md"
        title = f"주간 실험 리포트: {args.week}주차 ({min(days)}~{max(days)}일차)"
    else:
        events = load(args.data_dir)
        if not events:
            print("데이터가 없습니다.")
            return 1
        result = analyze(events, max(e["sim_day"] for e in events))
        out = Path(args.out_dir) / "report.md"
        title = "A/B 실험 누적 리포트: todo_focus"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_markdown(result, title, personas), encoding="utf-8")
    (Path(args.out_dir) / "summary.json").write_text(json.dumps({
        "last_day": result["last_day"], "decision": result["decision"],
        "completion_test": result["completion_test"], "retention_test": result["retention_test"],
        "variants": result["variants"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"리포트 저장: {out} — 판정: {result['decision'][0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
