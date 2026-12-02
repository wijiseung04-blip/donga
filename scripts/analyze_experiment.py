"""A/B 테스트 이벤트 로그(JSON Lines)를 분석해 Markdown 리포트를 만든다.

사용법:
    python scripts/analyze_experiment.py docs/experiments/cta_text-events.jsonl --output report.md

- 변형별 노출 사용자 수, 전환 사용자 수, 전환율
- 할당 일관성: 한 사용자가 두 변형에 노출된 경우가 있는지
- 표본 비율 불일치(SRM): 50:50 배정이 지켜졌는지
- 두 비율 z-검정으로 전환율 차이의 유의성(양측, 유의수준 0.05)
"""

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ALPHA = 0.05


def load_events(path, experiment):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            if record.get("type") == "experiment_event" and record.get("experiment") == experiment:
                yield record


def p_value_from_z(z):
    return math.erfc(abs(z) / math.sqrt(2))


def analyze(events):
    exposed = defaultdict(set)
    converted = defaultdict(set)
    variants_by_user = defaultdict(set)
    exposure_events = 0

    for e in events:
        variants_by_user[e["user"]].add(e["variant"])
        if e["event"] == "exposure":
            exposed[e["variant"]].add(e["user"])
            exposure_events += 1
        elif e["event"] == "conversion":
            converted[e["variant"]].add(e["user"])

    rows = {}
    for variant in sorted(exposed):
        users = exposed[variant]
        conv = converted[variant] & users
        rows[variant] = {"exposed": len(users), "converted": len(conv), "rate": len(conv) / len(users)}

    inconsistent = sorted(u for u, vs in variants_by_user.items() if len(vs) > 1)
    result = {"rows": rows, "inconsistent_users": inconsistent, "exposure_events": exposure_events}

    if len(rows) == 2:
        (va, a), (vb, b) = sorted(rows.items())
        n = a["exposed"] + b["exposed"]
        srm_z = (a["exposed"] - n / 2) / math.sqrt(n / 4)
        pooled = (a["converted"] + b["converted"]) / n
        se = math.sqrt(pooled * (1 - pooled) * (1 / a["exposed"] + 1 / b["exposed"]))
        z = (b["rate"] - a["rate"]) / se if se else 0.0
        result.update({
            "control": va,
            "treatment": vb,
            "srm_p": p_value_from_z(srm_z),
            "lift_pp": (b["rate"] - a["rate"]) * 100,
            "relative_lift": (b["rate"] / a["rate"] - 1) * 100 if a["rate"] else float("nan"),
            "z": z,
            "p": p_value_from_z(z),
        })
    return result


def to_markdown(experiment, result, source):
    lines = [
        f"# A/B 테스트 결과: `{experiment}`",
        "",
        f"- 이벤트 로그: [`{Path(source).name}`]({Path(source).name})",
        f"- 노출 이벤트 수: {result['exposure_events']}",
        "",
        "## 변형별 결과",
        "",
        "| 변형 | 노출 사용자 | 전환 사용자 | 전환율 |",
        "|---|---|---|---|",
    ]
    for variant, row in result["rows"].items():
        lines.append(f"| {variant} | {row['exposed']} | {row['converted']} | {row['rate'] * 100:.2f}% |")

    lines += ["", "## 검증", ""]
    n_bad = len(result["inconsistent_users"])
    lines.append(f"- 할당 일관성: 두 변형에 모두 노출된 사용자 **{n_bad}명** " + ("✅" if n_bad == 0 else "❌"))
    if "p" in result:
        srm_ok = result["srm_p"] >= 0.01
        lines.append(f"- 표본 비율(SRM): p = {result['srm_p']:.3f} " + ("✅ 50:50 배정 정상" if srm_ok else "❌ 배정 비율 이상"))
        lines += [
            "",
            "## 통계 검정 (두 비율 z-검정, 양측)",
            "",
            "| 항목 | 값 |",
            "|---|---|",
            f"| 대조군 / 실험군 | {result['control']} / {result['treatment']} |",
            f"| 전환율 차이 | {result['lift_pp']:+.2f}%p (상대 {result['relative_lift']:+.1f}%) |",
            f"| z | {result['z']:.3f} |",
            f"| p-value | {result['p']:.4f} |",
            f"| 유의수준 | {ALPHA} |",
            "",
        ]
        if result["p"] < ALPHA:
            winner = result["treatment"] if result["lift_pp"] > 0 else result["control"]
            lines.append(f"**결론: 차이가 통계적으로 유의합니다. 변형 {winner}를 채택합니다.**")
        else:
            lines.append("**결론: 차이가 유의하지 않습니다. 표본을 늘리거나 실험을 연장합니다.**")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("events", help="이벤트 로그(JSON Lines) 경로")
    parser.add_argument("--experiment", default="cta_text")
    parser.add_argument("--output", help="리포트 저장 경로 (없으면 표준 출력)")
    args = parser.parse_args(argv)

    result = analyze(load_events(args.events, args.experiment))
    if not result["rows"]:
        print(f"{args.experiment} 실험의 이벤트가 없습니다.", file=sys.stderr)
        return 1
    report = to_markdown(args.experiment, result, args.events)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"리포트 저장: {args.output}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
