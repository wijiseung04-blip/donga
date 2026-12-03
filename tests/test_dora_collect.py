"""collect_dora_metrics.collect()의 캐릭터라이제이션 테스트.

collect()는 매주 DORA 대시보드 데이터를 만드는 실제 실행 경로지만 테스트가 없었다.
리팩터링 전에 "지금 코드가 내놓는 결과"를 스냅샷(fixtures/dora_collect_expected.json)으로 고정해,
리팩터링 뒤에도 결과가 한 글자도 바뀌지 않았는지 확인한다.

스냅샷 갱신이 꼭 필요할 때만: UPDATE_SNAPSHOT=1 pytest tests/test_dora_collect.py
"""

import io
import json
import os
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import collect_dora_metrics as dora  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
SNAPSHOT = FIXTURES / "dora_collect_expected.json"
NOW = datetime(2026, 10, 7, 9, 30, tzinfo=timezone.utc)  # 수요일


def deployment(id, env, created, sha):
    return {"id": id, "environment": env, "created_at": created, "sha": sha}


def status(state, created):
    return {"state": state, "created_at": created}


DEPLOYMENTS = [
    deployment(1, "production", "2026-09-01T10:00:00Z", "sha-a"),   # 성공, PR a와 SHA 일치
    deployment(2, "production", "2026-09-02T10:00:00Z", "sha-b"),   # 실패 후 재시도 성공 → 최신 상태(성공)만 반영
    deployment(3, "production", "2026-09-09T10:00:00Z", "sha-c"),   # 실패
    deployment(4, "production", "2026-09-10T10:00:00Z", "sha-c"),   # 같은 SHA 재배포 성공
    deployment(5, "staging", "2026-09-10T10:00:00Z", "sha-c"),      # 환경 필터로 제외
    deployment(6, "production", "2026-09-15T10:00:00Z", "sha-d"),   # 완료 상태 없음(진행 중) → 제외
    deployment(7, "production", "2026-06-01T10:00:00Z", "sha-old"),  # 집계 기간(12주) 이전 → 제외
    deployment(8, "production", "2026-09-22T10:00:00Z", "sha-e"),   # error 상태 → 실패로 집계
    deployment(9, "production", "2026-09-29T10:00:00Z", "sha-f"),   # 성공, 일치하는 PR 없음
]

STATUSES = {
    1: [status("in_progress", "2026-09-01T10:01:00Z"), status("success", "2026-09-01T10:05:00Z")],
    2: [status("failure", "2026-09-02T10:05:00Z"), status("success", "2026-09-02T11:00:00Z")],
    3: [status("failure", "2026-09-09T10:05:00Z")],
    4: [status("success", "2026-09-10T10:05:00Z")],
    5: [status("success", "2026-09-10T10:05:00Z")],
    6: [status("in_progress", "2026-09-15T10:01:00Z")],
    7: [status("success", "2026-06-01T10:05:00Z")],
    8: [status("error", "2026-09-22T10:05:00Z")],
    9: [status("success", "2026-09-29T10:05:00Z")],
}

PULLS = [
    {"merged_at": "2026-09-01T08:00:00Z", "merge_commit_sha": "sha-a"},   # 2시간 뒤 배포 1
    {"merged_at": "2026-09-02T09:00:00Z", "merge_commit_sha": "sha-b"},   # 2시간 뒤 배포 2
    {"merged_at": "2026-09-08T10:00:00Z", "merge_commit_sha": "sha-c"},   # 배포 3 실패 → 배포 4 성공까지 48.08시간
    {"merged_at": "2026-09-20T10:00:00Z", "merge_commit_sha": "sha-zzz"},  # 일치하는 배포 없음 → 제외
    {"merged_at": "2026-09-21T10:00:00Z", "merge_commit_sha": None},      # SHA 없음 → 제외
    {"merged_at": None, "merge_commit_sha": "sha-x"},                     # 병합 안 됨 → 제외
    {"merged_at": "2026-05-01T10:00:00Z", "merge_commit_sha": "sha-old"},  # 기간 이전 → 제외
    {"merged_at": "2026-09-30T10:00:00Z", "merge_commit_sha": "sha-f"},   # 배포가 병합보다 먼저 → 제외
]


class FakeGitHubAPI:
    calls = []

    def __init__(self, repository, token):
        assert (repository, token) == ("owner/repo", "token")

    def list_all(self, path):
        FakeGitHubAPI.calls.append(path)
        if path.startswith("/pulls"):
            return PULLS
        if path.startswith("/deployments"):
            return DEPLOYMENTS
        raise AssertionError(path)

    def deployment_statuses(self, deployment_id):
        FakeGitHubAPI.calls.append(f"statuses:{deployment_id}")
        return STATUSES[deployment_id]


@pytest.fixture
def fake_api(monkeypatch):
    FakeGitHubAPI.calls = []
    monkeypatch.setattr(dora, "GitHubAPI", FakeGitHubAPI)
    monkeypatch.delenv("DORA_ENVIRONMENTS", raising=False)
    return FakeGitHubAPI


def test_collect_matches_snapshot(fake_api):
    result = dora.collect("owner/repo", "token", NOW)
    if os.environ.get("UPDATE_SNAPSHOT") == "1":
        SNAPSHOT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert result == json.loads(SNAPSHOT.read_text(encoding="utf-8"))


def test_collect_snapshot_highlights(fake_api):
    """스냅샷 중 사람이 직접 검산한 값. 스냅샷이 실수로 갱신돼도 핵심 동작은 지킨다."""
    weeks = {w["week"]: w for w in dora.collect("owner/repo", "token", NOW)["weeks"]}
    assert weeks["2026-08-31"]["deployments"] == 2           # 배포 1, 2 (2는 최종 상태 성공)
    assert weeks["2026-08-31"]["leadTimeHours"] == 2.04       # (2.0833 + 2.0) / 2
    assert weeks["2026-09-07"]["changeFailureRate"] == 50.0   # 배포 3 실패, 4 성공
    assert weeks["2026-09-07"]["leadTimeHours"] == 48.08
    assert weeks["2026-09-21"]["failures"] == 1               # error 상태도 실패
    assert weeks["2026-09-28"]["leadTimeSamples"] == 0        # 병합 전 배포는 리드 타임에서 제외
    assert sum(w["deployments"] for w in weeks.values()) == 6  # staging·진행 중·기간 이전 제외


def test_collect_does_not_fetch_statuses_outside_scope(fake_api):
    dora.collect("owner/repo", "token", NOW)
    fetched = {c for c in fake_api.calls if c.startswith("statuses:")}
    assert "statuses:5" not in fetched   # 다른 환경
    assert "statuses:7" not in fetched   # 기간 이전


def test_collect_respects_environment_setting(fake_api, monkeypatch):
    monkeypatch.setenv("DORA_ENVIRONMENTS", "staging, production")
    result = dora.collect("owner/repo", "token", NOW)
    assert result["environments"] == ["production", "staging"]
    assert sum(w["deployments"] for w in result["weeks"]) == 7


# --- GitHubAPI: HTTP 호출부 ---

class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_github_api_list_all_follows_pages(monkeypatch):
    requested = []

    def fake_urlopen(request, timeout):
        requested.append(request.full_url)
        page = int(request.full_url.rsplit("page=", 1)[1])
        items = [{"n": i} for i in range(100 if page == 1 else 3)]
        return FakeResponse(json.dumps(items).encode())

    monkeypatch.setattr(dora.urllib.request, "urlopen", fake_urlopen)
    api = dora.GitHubAPI("owner/repo", "token")
    assert len(api.list_all("/pulls?state=closed")) == 103
    assert requested == [
        "https://api.github.com/repos/owner/repo/pulls?state=closed&per_page=100&page=1",
        "https://api.github.com/repos/owner/repo/pulls?state=closed&per_page=100&page=2",
    ]


def test_github_api_deployment_statuses_path(monkeypatch):
    monkeypatch.setattr(dora.urllib.request, "urlopen", lambda request, timeout: FakeResponse(b"[]"))
    assert dora.GitHubAPI("owner/repo", "token").deployment_statuses(42) == []


def test_github_api_rejects_non_list_response(monkeypatch):
    monkeypatch.setattr(dora.urllib.request, "urlopen", lambda request, timeout: FakeResponse(b'{"message": "x"}'))
    with pytest.raises(RuntimeError, match="예상하지 못한 API 응답"):
        dora.GitHubAPI("owner/repo", "token").list_all("/deployments")


def test_github_api_wraps_http_error(monkeypatch):
    def fail(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b"rate limited"))

    monkeypatch.setattr(dora.urllib.request, "urlopen", fail)
    with pytest.raises(RuntimeError, match="HTTP 403"):
        dora.GitHubAPI("owner/repo", "token").get("/pulls")


# --- main(): 환경 변수 확인과 파일 저장 ---

def test_main_requires_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        dora.main()


def test_main_writes_metrics_and_report(fake_api, monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "token")
    monkeypatch.setattr(dora, "OUTPUT_PATH", tmp_path / "out" / "dora-metrics.json")
    monkeypatch.setattr(dora, "REPORT_PATH", tmp_path / "out" / "report.md")
    dora.main()
    metrics = json.loads((tmp_path / "out" / "dora-metrics.json").read_text(encoding="utf-8"))
    assert metrics["rangeWeeks"] == dora.WEEK_COUNT
    assert (tmp_path / "out" / "report.md").read_text(encoding="utf-8").strip()
