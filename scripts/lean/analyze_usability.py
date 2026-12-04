"""사용성 테스트 결과와 페르소나 피드백을 집계해 가설 검증 리포트를 만든다 (Lean Startup 과제 1).

입력: docs/lean/usability/results.json (실행 기록), docs/lean/usability/feedback.json (피드백)
출력: docs/lean/usability/report.md

사용법:
    python scripts/lean/analyze_usability.py
"""

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "docs" / "lean" / "usability"

# 가설 판정 기준 (docs/lean/01-mvp.md와 같다)
CRITERIA = {
    "H1": {"name": "사용성: 처음 써도 핵심 작업을 해낼 수 있다", "task_success": 0.8, "ease": 4.0},
    "H2": {"name": "가치: 다시 쓰고 싶을 만큼 유용하다", "return_intent": 3.5, "nps": 0},
}

# 가장 원하는 개선(top_request)을 주제로 묶는 기준
THEMES = {
    "집중·우선순위 (무엇부터 할지)": ["우선순위", "다음 할 일", "지금 할 일"],
    "진행률·동기부여": ["진행률", "축하", "달성률"],
    "마감일": ["마감"],
    "반복 항목": ["반복"],
    "제목 수정·입력 안내": ["수정"],
    "접근성 (큰 글씨)": ["글씨"],
    "완료 항목 일괄 삭제": ["한꺼번에"],
    "단순함 유지": ["단순"],
}


def nps(scores):
    promoters = sum(s >= 9 for s in scores)
    detractors = sum(s <= 6 for s in scores)
    return round((promoters - detractors) / len(scores) * 100)


def theme_of(request):
    return next((name for name, words in THEMES.items() if any(w in request for w in words)), "기타")


def analyze(results, feedback):
    by_id = {r["id"]: r for r in results}
    rows = []
    for f in feedback:
        r = by_id[f["id"]]
        rows.append({**f, "core": f"{r['core_tasks_succeeded']}/{r['core_tasks']}", "device": r["device"],
                     "missing": r["missing_features"], "theme": theme_of(f["top_request"])})

    n = len(rows)
    done = sum(by_id[f["id"]]["core_tasks_succeeded"] for f in feedback)
    total = sum(by_id[f["id"]]["core_tasks"] for f in feedback)
    summary = {
        "users": n,
        "task_success": done / total,
        "ease": sum(r["ease"] for r in rows) / n,
        "usefulness": sum(r["usefulness"] for r in rows) / n,
        "return_intent": sum(r["return_intent"] for r in rows) / n,
        "nps": nps([r["nps"] for r in rows]),
        "promoters": sum(r["nps"] >= 9 for r in rows),
        "detractors": sum(r["nps"] <= 6 for r in rows),
    }
    verdict = {
        "H1": summary["task_success"] >= CRITERIA["H1"]["task_success"] and summary["ease"] >= CRITERIA["H1"]["ease"],
        "H2": summary["return_intent"] >= CRITERIA["H2"]["return_intent"] and summary["nps"] >= CRITERIA["H2"]["nps"],
    }
    themes = Counter(r["theme"] for r in rows)
    missing = Counter(m for r in rows for m in r["missing"])
    return {"rows": rows, "summary": summary, "verdict": verdict, "themes": themes, "missing": missing}


def to_markdown(a):
    s, v = a["summary"], a["verdict"]
    mark = {True: "✅ 검증", False: "❌ 기각"}
    lines = [
        "# 사용성 테스트 결과: 페르소나 10명",
        "",
        "- 실행 기록: [`results.json`](results.json) / 피드백: [`feedback.json`](feedback.json) / 화면: [`screens/`](screens/)",
        "- 페르소나와 피드백은 LLM으로 생성 ([생성 기록](../personas-prompt.md))",
        "",
        "## 가설 검증",
        "",
        "| 가설 | 기준 | 결과 | 판정 |",
        "|---|---|---|---|",
        f"| H1 {CRITERIA['H1']['name']} | 핵심 작업 성공률 ≥ 80%, 쉬움 ≥ 4.0 "
        f"| {s['task_success'] * 100:.0f}%, {s['ease']:.1f} | {mark[v['H1']]} |",
        f"| H2 {CRITERIA['H2']['name']} | 다시 쓸 의향 ≥ 3.5, NPS ≥ 0 "
        f"| {s['return_intent']:.1f}, {s['nps']:+d} | {mark[v['H2']]} |",
        "",
        f"- 유용함 평균 {s['usefulness']:.1f} / 5, NPS {s['nps']:+d} "
        f"(추천 {s['promoters']}명, 비추천 {s['detractors']}명, 중립 {s['users'] - s['promoters'] - s['detractors']}명)",
        "",
        "## 페르소나별 결과",
        "",
        "| 페르소나 | 기기 | 핵심 작업 | 쉬움 | 유용함 | 재사용 | NPS | 가장 원하는 개선 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in a["rows"]:
        lines.append(f"| {r['id']} {r['name']} | {r['device']} | {r['core']} | {r['ease']} | {r['usefulness']} "
                     f"| {r['return_intent']} | {r['nps']} | {r['top_request']} |")
    lines += ["", "## 개선 요구 주제", "", "| 주제 | 인원 |", "|---|---|"]
    for theme, count in a["themes"].most_common():
        lines.append(f"| {theme} | {count} |")
    lines += ["", "## 찾았지만 없던 기능 (실행 기록 기준)", "", "| 기능 | 인원 |", "|---|---|"]
    for feature, count in a["missing"].most_common():
        lines.append(f"| {feature} | {count} |")
    lines += ["", "## 페르소나의 말", ""]
    for r in a["rows"]:
        lines.append(f"- **{r['name']}**: 👍 {r['liked'][0]} / 👎 {r['disliked'][0]}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(DIR))
    args = parser.parse_args(argv)
    d = Path(args.dir)
    results = json.loads((d / "results.json").read_text(encoding="utf-8"))["results"]
    feedback = json.loads((d / "feedback.json").read_text(encoding="utf-8"))["feedback"]
    report = to_markdown(analyze(results, feedback))
    (d / "report.md").write_text(report, encoding="utf-8")
    print(f"리포트 저장: {d / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
