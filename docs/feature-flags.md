# Feature Flags와 A/B 테스트

코드: [`src/donga_app/flags.py`](../src/donga_app/flags.py), [`src/donga_app/experiments.py`](../src/donga_app/experiments.py)

## 1. 플래그 목록

| 플래그 | 용도 | 기본값 | 주로 쓰는 제어 방식 |
|---|---|---|---|
| `greeting_v2` | 새 인사말 형식 (`👋 Hello, world!`) | 꺼짐 | 비율 롤아웃 `FLAG_GREETING_V2_PERCENT` |
| `beta_stats` | 베타 통계 API `GET /stats` | `tester`에게만 켜짐 | 대상 사용자 `FLAG_BETA_STATS_USERS` |
| `maintenance_mode` | 점검 모드. 켜면 `GET /`가 503 (헬스체크는 정상) | 꺼짐 | 킬 스위치 `FLAG_MAINTENANCE_MODE` |

## 2. 평가 규칙 (먼저 맞는 규칙이 이긴다)

| 순서 | 환경 변수 | 효과 |
|---|---|---|
| 1 | `FLAG_<이름>=on` / `off` | 모든 사용자에게 강제 (킬 스위치) |
| 2 | `FLAG_<이름>_USERS=alice,bob` | 목록의 사용자에게 켜짐 (코드의 기본 대상 목록을 대체) |
| 3 | `FLAG_<이름>_PERCENT=0~100` | 사용자 해시 버킷(0~99)이 비율보다 작으면 켜짐 |
| 4 | (없음) | 코드에 정의된 기본값 |

- 사용자는 `?user=<id>` 쿼리 또는 `X-User-Id` 헤더로 구분합니다.
- 버킷은 `sha256("flag:<이름>:<사용자>")`로 정하므로, 비율을 1 → 10 → 50 → 100으로 올려도 **앞 단계에서 켜진 사용자는 계속 켜진 상태**입니다 (`tests/test_flags.py`에서 검증).

## 3. 사용 예

```bash
# 로컬
FLAG_GREETING_V2_PERCENT=10 python -m donga_app.server
curl "http://localhost:8080/flags?user=alice"
curl "http://localhost:8080/stats?user=tester"

# Cloud Run (재배포 없이 새 리비전으로 설정만 변경)
gcloud run services update donga --region us-central1 --update-env-vars FLAG_GREETING_V2_PERCENT=10
gcloud run services update donga --region us-central1 --update-env-vars FLAG_MAINTENANCE_MODE=on
```

## 4. A/B 테스트 `cta_text`

| 변형 | 문구 |
|---|---|
| A (대조군) | 스터디 둘러보기 |
| B (실험군) | 지금 스터디 시작하기 |

- **할당:** `sha256("exp:cta_text:<사용자>")` 버킷의 홀짝으로 A/B를 정합니다. 같은 사용자는 항상 같은 변형을 봅니다.
- **이벤트:** `GET /?user=`가 `exposure`, `POST /convert?user=&experiment=cta_text`가 `conversion`을 JSON 한 줄로 남깁니다. Cloud Run에서는 Cloud Logging에 구조화 로그로 쌓입니다.
- **분석:** `scripts/analyze_experiment.py`가 변형별 전환율, 할당 일관성, 표본 비율(SRM), 두 비율 z-검정을 계산합니다.
- **실험 로그:** 가상 사용자 4,000명 시뮬레이션 결과 → [`docs/experiments/cta_text-report.md`](experiments/cta_text-report.md)

```bash
python scripts/simulate_experiment.py --users 4000 --seed 42   # 로그와 리포트 생성
python scripts/analyze_experiment.py docs/experiments/cta_text-events.jsonl
```
