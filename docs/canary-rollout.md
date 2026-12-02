# Canary 점진적 배포와 자동 롤백

워크플로: [`.github/workflows/canary-rollout.yml`](../.github/workflows/canary-rollout.yml) (Actions → **Canary Rollout** → Run workflow)

## 1. 롤아웃 설정

| 항목 | 값 |
|---|---|
| 대상 | Cloud Run 서비스 `donga` (us-central1) |
| 카나리 리비전 | 운영 중인 이미지 + 입력한 환경 변수 (기본 `FLAG_GREETING_V2=on`) |
| 단계 | 1% → 10% → 50% → 100% (`STAGES`) |
| 단계 사이 관찰 시간 | 30초 (`stage_wait` 입력) |
| 헬스체크 | 단계마다 카나리 태그 주소로 `GET /`와 `GET /health`를 20번씩 (`CHECKS`) |
| 롤백 기준 | 카나리 오류율 5% 초과 (`MAX_ERROR_RATE`) |
| 승인 | `production` 환경 승인 후 시작 |

## 2. 동작 순서

1. 지금 트래픽을 받는 리비전을 **안정 리비전**으로 기록합니다.
2. 같은 이미지에 설정만 바꾼 **카나리 리비전**을 트래픽 0%, 태그 `canary`로 배포합니다.
3. 단계마다 트래픽 비율을 바꾸고(`gcloud run services update-traffic --to-revisions`), 카나리 태그 주소(`https://canary---…run.app`)로 헬스체크를 보냅니다. 서비스 주소로도 50번 요청해 실제로 카나리가 응답한 횟수를 기록합니다.
4. 결과
   - **모든 단계 통과:** 카나리를 100%로 승격하고 `canary` 태그를 지웁니다.
   - **오류율 초과:** 그 자리에서 멈추고 안정 리비전으로 트래픽 100%를 되돌린 뒤, 카나리 리비전을 삭제합니다.

단계별 결과는 실행 화면의 **Summary**에 표로 남습니다.

## 3. 검증 시나리오

| 시나리오 | 입력 | 기대 결과 |
|---|---|---|
| 정상 롤아웃 | `fault_rate=0` | 4단계 모두 통과, 카나리가 100%로 승격 |
| 자동 롤백 | `fault_rate=0.5` | 카나리의 `GET /` 중 약 절반이 500, 1% 단계에서 롤백 |

`FAULT_RATE`는 `GET /` 요청 중 그 비율만큼 500을 돌려주는 오류 주입용 환경 변수입니다 (`src/donga_app/server.py`). 카나리 리비전에만 설정되고, 롤백되면 리비전째 삭제됩니다.

## 4. 참고

- 일반 배포(`Deploy to Cloud Run`)와 같은 동시 실행 그룹이라 두 작업이 동시에 트래픽을 바꾸지 않습니다.
- 카나리가 승격된 뒤 다음 일반 배포가 실행되면 `--set-env-vars`로 환경 변수를 새로 지정하므로, 카나리에서 켠 설정은 사라집니다.
