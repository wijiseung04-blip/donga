# 테스트 커버리지와 레거시 코드 리팩터링 리포트

- 측정 도구: `pytest-cov` (Coverage.py), 대상: `src/`, `scripts/` (설정: [`.coveragerc`](../../.coveragerc))
- CI 기준: 전체 커버리지 **80% 미만이면 테스트 단계 실패** ([`reusable-test.yml`](../../.github/workflows/reusable-test.yml))
- 관련 문서: [TDD 사이클 기록](tdd-log.md)

## 1. 요약

| 시점 | 테스트 수 | 전체 커버리지 |
|---|---|---|
| 과제 시작 전 | 40 | 59% |
| TDD로 Todo 구현 후 (PR #91) | 77 | 65% |
| **레거시 테스트 보강 후 (이번 PR)** | **100** | **96%** |

## 2. 파일별 커버리지

| 파일 | 전 (PR #91 머지 후) | 후 | 추가한 테스트 |
|---|---|---|---|
| `scripts/collect_dora_metrics.py` | 54% | **99%** | [`test_dora_collect.py`](../../tests/test_dora_collect.py) 캐릭터라이제이션 10개 |
| `scripts/analyze_experiment.py` | 0% | **100%** | [`test_experiment_scripts.py`](../../tests/test_experiment_scripts.py) |
| `scripts/simulate_experiment.py` | 0% | **100%** | 같은 파일 (실제 서버로 가상 사용자 40명 실행) |
| `scripts/project_analysis.py` | 85% | 86% | (변경 없음) |
| `src/donga_app/todos.py` | 100% | 100% | TDD로 작성 |
| `src/donga_app/server.py` | 94% | 95% | |
| `src/donga_app/flags.py`, `experiments.py` | 100% | 100% | |
| **전체** | **65%** | **96%** | |

`if __name__ == "__main__":` 블록은 측정에서 제외했습니다. 그래서 "후" 값은 이 블록을 뺀 기준입니다.

## 3. 레거시 코드: `collect_dora_metrics.collect()`

### 분석
매주 DORA 대시보드 데이터(`docs/images/docs/dora-metrics.json`)를 만드는 실제 실행 경로지만, 테스트가 하나도 없었습니다.

| 문제 | 내용 |
|---|---|
| 긴 함수 | `collect()` 165줄, 순환 복잡도 17 |
| 관심사 혼합 | GitHub API 호출과 주별 집계 계산이 한 함수에 섞여 있어, API 없이 테스트할 수 없음 |
| 중복 | 테스트가 있는 `build_metrics()`(131줄, 복잡도 20)와 배포 판정·주별 집계 코드가 복사돼 있음 |
| 불필요한 조건 | 리드 타임 계산에서 이미 걸러진 환경 조건을 다시 확인 |

### 1단계: 캐릭터라이제이션 테스트 (리팩터링 전)
"올바른 동작"이 아니라 **지금 코드가 실제로 내놓는 결과**를 고정했습니다.

- 가짜 GitHub API에 경계 사례를 담은 배포 9건과 PR 8건을 넣었습니다. 사례는 환경 필터, 집계 기간 밖, 완료되지 않은 배포, 실패 후 재시도, `error` 상태, merge SHA 일치·불일치·없음, 병합보다 먼저 끝난 배포입니다.
- `collect()` 결과 전체를 스냅샷([`fixtures/dora_collect_expected.json`](../../tests/fixtures/dora_collect_expected.json))으로 저장하고 비교했습니다.
- 스냅샷이 실수로 갱신되는 경우에 대비해, 사람이 직접 계산한 핵심 값도 따로 검증했습니다. 리드 타임 2.04시간·48.08시간, 실패율 50%가 그 예입니다.
- `GitHubAPI`(페이지 넘김, 비정상 응답, HTTP 오류)와 `main()`(환경 변수 확인, 파일 저장)도 테스트했습니다.

### 2단계: 리팩터링 (테스트는 그대로)

| 추출한 함수 | 역할 | 사용처 |
|---|---|---|
| `completed_deployment()` | 최종 완료 상태로 배포 정리 | `collect`, `build_metrics` |
| `count_deployments()` | 주별 배포 수, 성공·실패, 변경 실패율 | `collect`, `build_metrics` |
| `add_hours()`, `set_averages()` | 주별 시간 표본 추가와 평균 | 리드 타임, 복구 시간 |
| `fetch_completed_deployments()` | API로 배포 상태 수집 (범위 밖 배포는 요청하지 않음) | `collect` |
| `merge_sha_lead_times()` | PR 병합부터 같은 SHA의 첫 성공 배포까지 | `collect` |

| 지표 | 전 | 후 |
|---|---|---|
| `collect()` 길이 / 순환 복잡도 | 165줄 / 17 | 34줄 / 1 |
| `build_metrics()` 길이 / 순환 복잡도 | 131줄 / 20 | 72줄 / 9 |
| 파일 전체 | 562줄 | 491줄 |
| flake8 경고 | 6개 | 0개 |

### 3단계: 안정성 확인
- 리팩터링 전후 모두 **스냅샷 테스트 통과**: `collect()` 출력이 한 글자도 바뀌지 않았습니다.
- 기존 `build_metrics()` 테스트(`test_dora_metrics.py`)도 그대로 통과했습니다.
- 전체 100개 테스트 통과, 커버리지 기준 80% 충족 (96%).

## 4. 직접 실행하기

```bash
pip install -r requirements.txt
pytest --cov --cov-report=term-missing   # 80% 미만이면 실패
pytest --cov --cov-report=html           # htmlcov/index.html에서 줄 단위로 확인
```

CI에서는 매 실행의 **Summary**에 커버리지 표가 남고, `coverage-report` 아티팩트(HTML·XML 리포트)를 내려받을 수 있습니다.
