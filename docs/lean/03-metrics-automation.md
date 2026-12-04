# 과제 3: 실험 백로그·지표 수집·주간 리포트 자동화

강의 자료의 "Metrics Dashboard" 과제를 GitHub Issues, Projects, Actions로 구성했습니다.

| 요구사항 | 구현 |
|---|---|
| Issues로 실험 가설과 성공 지표 관리 | 이슈 템플릿 [`🧪 실험 가설`](../../.github/ISSUE_TEMPLATE/experiment.yml): 가설, 근거, 핵심·가드레일 지표, 변형과 Feature Flag, 성공 기준, 기간, 단계. 제목은 `[실험]`, 라벨 `experiment` |
| Projects 보드로 진행 단계 추적 (Backlog~Shipped) | `[실험]` 이슈를 실험 보드에 자동 추가 ([`project-automation.yml`](../../.github/workflows/project-automation.yml)의 `add-experiment-to-board`). 보드 주소는 저장소 변수 `LEAN_PROJECT_URL` |
| Actions로 지표 자동 수집 | [`lean-experiment.yml`](../../.github/workflows/lean-experiment.yml): 실행마다 운영 서비스에 하루치 트래픽 → 이벤트 데이터 커밋 → [누적 리포트](experiment/report.md) 재계산 |
| 매주 월요일 주간 리포트 | [`lean-weekly-report.yml`](../../.github/workflows/lean-weekly-report.yml): 매주 월요일 09:00(KST) 지표 리포트를 `📈 월요일 실험 지표 리포트` 이슈로 등록. 압축 운영 중에는 7일차·14일차마다 `📊 주간 실험 리포트` 이슈도 등록 |

## 흐름

```
[실험] 이슈 등록 ──▶ 보드 Backlog
        │ 실험 시작 (Flag 켜기)
        ▼
   보드 Running ◀── lean-experiment.yml: 하루치 트래픽 → data/day-NN.jsonl → report.md
        │ 14일 완료                     └─ 7·14일차: 주간 리포트 이슈
        ▼                                  월요일: lean-weekly-report.yml 리포트 이슈
   보드 Analyzing ── 결정 기록 (04-decision.md)
        ▼
   보드 Shipped (채택한 변형 배포 또는 Pivot)
```
