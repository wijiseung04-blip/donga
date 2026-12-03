import json
import os
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

WEEK_COUNT = 12
API_BASE = "https://api.github.com"

OUTPUT_PATH = Path("docs/images/docs/dora-metrics.json")
REPORT_PATH = Path("docs/images/docs/dora-weekly-report.md")

SUCCESS_STATES = {"success"}
FAILURE_STATES = {"failure", "error"}
COMPLETED_STATES = SUCCESS_STATES | FAILURE_STATES


def parse_time(value):
    if not value:
        return None

    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    ).astimezone(timezone.utc)


def iso_time(value):
    return value.astimezone(timezone.utc).isoformat().replace(
        "+00:00", "Z"
    )


class GitHubAPI:
    def __init__(self, repository, token):
        self.repository = repository
        self.token = token

    def get(self, path):
        url = f"{API_BASE}/repos/{self.repository}{path}"

        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "dora-metrics-collector",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"GitHub API 요청 실패: {path} "
                f"(HTTP {exc.code}): {body}"
            ) from exc

    def list_all(self, path):
        results = []
        page = 1

        while True:
            separator = "&" if "?" in path else "?"
            page_path = (
                f"{path}{separator}per_page=100&page={page}"
            )
            data = self.get(page_path)

            if not isinstance(data, list):
                raise RuntimeError(
                    f"예상하지 못한 API 응답: {page_path}"
                )

            results.extend(data)

            if len(data) < 100:
                break

            page += 1

        return results

    def deployment_statuses(self, deployment_id):
        return self.list_all(
            f"/deployments/{deployment_id}/statuses"
        )


def week_start(value):
    monday = value.date() - timedelta(days=value.weekday())
    return datetime(
        monday.year,
        monday.month,
        monday.day,
        tzinfo=timezone.utc,
    )


def build_weeks(now):
    current_monday = week_start(now)

    return [
        {
            "week": (
                current_monday - timedelta(weeks=offset)
            ).date().isoformat(),
            "deployments": 0,
            "successfulDeployments": 0,
            "failures": 0,
            "changeFailureRate": None,
            "leadTimeHours": None,
            "leadTimeSamples": 0,
            "restoreHours": None,
            "restoreSamples": 0,
        }
        for offset in reversed(range(1, WEEK_COUNT + 1))
    ]


def latest_status(statuses):
    """완료된 배포 상태 중 가장 최근 이벤트를 반환한다."""
    dated = [
        status
        for status in statuses
        if status.get("state") in COMPLETED_STATES
        and parse_time(status.get("created_at"))
    ]

    if not dated:
        return None

    return max(
        dated,
        key=lambda status: parse_time(status["created_at"]),
    )


def completed_deployment(deployment, statuses):
    """배포의 최종 완료 상태를 정리한다. 완료되지 않은 배포는 None."""
    final_status = latest_status(statuses)

    if final_status is None:
        return None

    return {
        "id": deployment.get("id"),
        "sha": deployment.get("sha"),
        "environment": deployment.get("environment", "unknown"),
        "state": final_status["state"],
        "created_at": parse_time(deployment.get("created_at")),
        "completed_at": parse_time(final_status["created_at"]),
    }


def count_deployments(by_week, completed):
    """주별 배포 수, 성공·실패 수, 변경 실패율을 채운다."""
    for deployment in completed:
        item = by_week.get(week_start(deployment["completed_at"]).date().isoformat())

        if item is None:
            continue

        item["deployments"] += 1

        if deployment["state"] == "success":
            item["successfulDeployments"] += 1
        else:
            item["failures"] += 1

    for item in by_week.values():
        if item["deployments"]:
            item["changeFailureRate"] = round(item["failures"] / item["deployments"] * 100, 2)


def add_hours(by_week, samples, at, hours):
    """at이 속한 주에 시간 표본을 추가한다. 집계 기간 밖이면 버린다."""
    key = week_start(at).date().isoformat()

    if key in by_week:
        samples[key].append(hours)


def set_averages(by_week, samples, hours_key, samples_key):
    for key, values in samples.items():
        by_week[key][hours_key] = round(sum(values) / len(values), 2)
        by_week[key][samples_key] = len(values)


def hours_between(start, end):
    return (end - start).total_seconds() / 3600


def build_metrics(pulls, deployments, now, environments=None):
    weeks = build_weeks(now)
    by_week = {item["week"]: item for item in weeks}
    allowed = set(environments) if environments is not None else None

    observed_environments = set()
    completed = []

    for deployment in deployments:
        environment = deployment.get("environment", "unknown")

        if allowed is not None and environment not in allowed:
            continue

        observed_environments.add(environment)
        item = completed_deployment(deployment, deployment.get("statuses", []))

        if item is not None:
            completed.append(item)

    count_deployments(by_week, completed)

    # 테스트에서 정의한 리드 타임: PR 생성부터 병합까지
    lead_samples = defaultdict(list)

    for pull in pulls:
        created_at = parse_time(pull.get("created_at"))
        merged_at = parse_time(pull.get("merged_at"))

        if created_at is None or merged_at is None or merged_at < created_at:
            continue

        add_hours(by_week, lead_samples, merged_at, hours_between(created_at, merged_at))

    set_averages(by_week, lead_samples, "leadTimeHours", "leadTimeSamples")

    # 복구 시간: 실패 배포 이후 같은 환경에서 처음 성공한 배포까지
    restore_samples = defaultdict(list)

    for failed in completed:
        if failed["state"] not in FAILURE_STATES:
            continue

        recoveries = [
            deployment["completed_at"]
            for deployment in completed
            if deployment["environment"] == failed["environment"]
            and deployment["state"] == "success"
            and deployment["completed_at"] > failed["completed_at"]
        ]

        if recoveries:
            add_hours(
                by_week,
                restore_samples,
                failed["completed_at"],
                hours_between(failed["completed_at"], min(recoveries)),
            )

    set_averages(by_week, restore_samples, "restoreHours", "restoreSamples")

    result = {
        "generatedAt": iso_time(now),
        "rangeWeeks": WEEK_COUNT,
        "environments": sorted(observed_environments),
        "weekly": weeks,
    }

    # 기존 collect() 및 보고서 코드와의 호환성 유지
    result["weeks"] = weeks

    return result


def configured_environments():
    """DORA_ENVIRONMENTS(쉼표 구분, 기본 production)에서 집계할 환경을 읽는다."""
    return {
        value.strip()
        for value in os.getenv("DORA_ENVIRONMENTS", "production").split(",")
        if value.strip()
    }


def fetch_completed_deployments(api, deployments, environments, start_time):
    """집계 대상 배포의 상태를 API로 받아 완료된 배포만 돌려준다.

    다른 환경이거나 집계 기간 이전에 만든 배포는 상태를 요청하지 않는다.
    """
    completed = []

    for deployment in deployments:
        if environments and deployment.get("environment", "unknown") not in environments:
            continue

        created_at = parse_time(deployment.get("created_at"))

        if not created_at or created_at < start_time:
            continue

        item = completed_deployment(deployment, api.deployment_statuses(deployment["id"]))

        if item is not None:
            completed.append(item)

    return completed


def merge_sha_lead_times(by_week, pulls, completed, start_time):
    """리드 타임의 대리 지표: PR 병합부터 같은 merge SHA의 첫 성공 배포까지.

    정확한 DORA 리드 타임에는 배포된 변경 사항과 PR의 연결이 필요하다.
    SHA가 없거나 일치하는 배포가 없으면 임의로 다른 배포를 고르지 않고 제외한다.
    """
    samples = defaultdict(list)

    for pull in pulls:
        merged_at = parse_time(pull.get("merged_at"))
        merge_sha = pull.get("merge_commit_sha")

        if merged_at is None or merged_at < start_time or not merge_sha:
            continue

        deployed_at = [
            deployment["completed_at"]
            for deployment in completed
            if deployment["state"] == "success"
            and deployment["sha"] == merge_sha
            and deployment["completed_at"] >= merged_at
        ]

        if deployed_at:
            add_hours(by_week, samples, merged_at, hours_between(merged_at, min(deployed_at)))

    set_averages(by_week, samples, "leadTimeHours", "leadTimeSamples")


def collect(repository, token, now):
    api = GitHubAPI(repository, token)

    weeks = build_weeks(now)
    by_week = {item["week"]: item for item in weeks}
    start_time = parse_time(weeks[0]["week"] + "T00:00:00Z")
    environments = configured_environments()

    pulls = api.list_all("/pulls?state=closed&sort=updated&direction=desc")
    deployments = api.list_all("/deployments?per_page=100")
    completed = fetch_completed_deployments(api, deployments, environments, start_time)

    count_deployments(by_week, completed)
    merge_sha_lead_times(by_week, pulls, completed, start_time)

    return {
        "generatedAt": iso_time(now),
        "rangeWeeks": WEEK_COUNT,
        "environments": sorted(environments),
        "weeks": weeks,
        "metricNotes": {
            "leadTimeHours": (
                "PR 병합 시각부터 동일 merge SHA를 사용하는 "
                "성공 배포까지의 시간. SHA 연결이 불가능하면 제외."
            ),
            "changeFailureRate": (
                "완료된 배포 중 최종 완료 상태가 failure 또는 error인 비율. "
                "실제 서비스 장애율과 반드시 같지는 않음."
            ),
            "restoreHours": (
                "장애 발생 및 복구 시각을 기록하는 데이터가 없어 계산하지 않음."
            ),
        },
    }


def render_weekly_report(metrics):
    weeks = metrics.get("weekly", metrics.get("weeks", []))

    failures = sum(w["failures"] for w in weeks)
    total = sum(w["deployments"] for w in weeks)

    lead_values = [
        (w["leadTimeHours"], w["leadTimeSamples"])
        for w in weeks
        if w["leadTimeHours"] is not None and w["leadTimeSamples"] > 0
    ]
    lead_samples = sum(count for _, count in lead_values)
    average_lead = (
        sum(hours * count for hours, count in lead_values) / lead_samples
        if lead_samples else None
    )

    restore_values = [
        (w["restoreHours"], w["restoreSamples"])
        for w in weeks
        if w["restoreHours"] is not None and w["restoreSamples"] > 0
    ]
    restore_samples = sum(count for _, count in restore_values)
    average_restore = (
        sum(hours * count for hours, count in restore_values) / restore_samples
        if restore_samples else None
    )

    failure_rate = failures / total * 100 if total else None

    def format_hours(value):
        if value is None:
            return "데이터 없음"
        return f"{value:g}시간"

    lines = [
        "# DORA 주간 보고서",
        "",
        f"- 생성 시각(UTC): {metrics.get('generatedAt', 'N/A')}",
        f"- 집계 기간: 최근 {metrics.get('rangeWeeks', WEEK_COUNT)}주",
        "",
        "## 요약",
        "",
        "| 지표 | 결과 |",
        "|---|---|",
        (
            f"| 변경 리드 타임 | {format_hours(average_lead)} "
            f"({lead_samples}개 PR) |"
            if average_lead is not None
            else "| 변경 리드 타임 | 데이터 없음 |"
        ),
        (
            f"| 변경 실패율 | {failure_rate:g}% ({failures}/{total}건) |"
            if failure_rate is not None
            else "| 변경 실패율 | 데이터 없음 |"
        ),
        (
            f"| 평균 복구 시간 | {format_hours(average_restore)} "
            f"({restore_samples}건) |"
            if average_restore is not None
            else "| 평균 복구 시간 | 데이터 없음 |"
        ),
        "",
        "## 주별 지표",
        "",
        "| 주 시작 | 성공 배포 | 실패 배포 | 실패율 | 리드 타임 | 복구 시간 |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    for week in weeks:
        rate = week["changeFailureRate"]
        rate_text = f"{rate:g}%" if rate is not None else "데이터 없음"

        lead = format_hours(week["leadTimeHours"])
        restore = format_hours(week["restoreHours"])

        lines.append(
            f"| {week['week']} "
            f"| {week['successfulDeployments']} "
            f"| {week['failures']} "
            f"| {rate_text} "
            f"| {lead} "
            f"| {restore} |"
        )

    return "\n".join(lines) + "\n"


def write_report(metrics):
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        render_weekly_report(metrics),
        encoding="utf-8",
    )


def main():
    repository = os.getenv("GITHUB_REPOSITORY")
    token = os.getenv("GITHUB_TOKEN")

    if not repository or not token:
        raise SystemExit(
            "GITHUB_REPOSITORY와 GITHUB_TOKEN 환경 변수가 필요합니다."
        )

    now = datetime.now(timezone.utc)
    metrics = collect(repository, token, now)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    write_report(metrics)

    print(f"DORA 지표 저장 완료: {OUTPUT_PATH}")
    print(f"주간 보고서 저장 완료: {REPORT_PATH}")


if __name__ == "__main__":
    main()
