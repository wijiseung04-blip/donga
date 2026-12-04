# 과제 2: Feature Flag 기반 A/B 테스트 (14일)

## 1. 실험 설계

| 항목 | 내용 |
|---|---|
| 가설 | 할 일이 많아 무엇부터 할지 모르는 사용자는 **진행률과 '지금 할 일'** 을 보면 할 일을 더 많이 끝낸다 |
| 근거 | [과제 1](01-mvp.md) 사용성 테스트에서 10명 중 4명이 "무엇부터 할지·진행 상황"을 가장 원함 |
| 위험 | 장식을 싫어하는 사용자(최다은)는 화면이 복잡해지면 떠날 수 있음 → 가드레일로 감시 |
| 실험 이름 | `todo_focus` ([`experiments.py`](../../src/donga_app/experiments.py)) |
| A (대조군) | 기본 목록 |
| B (실험군) | 집중 모드: 진행률 막대 + "오늘 N개 중 M개 완료 (%)" + 가장 먼저 적은 미완료 항목을 "지금 할 일"로 강조 |
| 배정 | 사용자 ID 해시로 50:50. 같은 사용자는 항상 같은 변형 (`GET /assign`) |
| 노출 제어 | Feature Flag `todo_focus_experiment` ([`flags.py`](../../src/donga_app/flags.py)): 기본 켜짐. `FLAG_TODO_FOCUS_EXPERIMENT=off`면 즉시 모두 A(킬 스위치), `_PERCENT=20`이면 20%만 실험 참여 |
| 핵심 지표 | **할 일 완료율** = 완료한 할 일 / 추가한 할 일 |
| 보조 지표 | 7일 재방문율 (가입 7일 이후에도 방문한 사용자 비율) |
| 가드레일 | 페르소나별 활동 일수, 입력 실패율 |
| 판정 | 유의수준 0.05 두 비율 z-검정. 완료율이 유의하게 오르고 재방문율이 유의하게 떨어지지 않으면 B 채택 ([`analyze_ab.py`](../../scripts/lean/analyze_ab.py)의 `decide`) |

| A (기본 목록) | B (집중 모드) |
|---|---|
| ![변형 A](images/variant-a.png) | ![변형 B](images/variant-b.png) |

## 2. 운영 방식

| 항목 | 내용 |
|---|---|
| 트래픽 | 과제 1의 페르소나 10종 × 20명 = **사용자 200명**. 각자 `personas.json`의 `usage_pattern`(방문 빈도, 추가 개수, 완료율, 실수율 등)대로 행동 |
| 실행 | [`run_experiment_day.py`](../../scripts/lean/run_experiment_day.py)가 **운영 서비스(Cloud Run)** 의 실제 API(`/assign`, `/todos`, `/track`)를 호출. 변형 배정과 Flag 판단은 서버가 함 |
| 자동화 | [`lean-experiment.yml`](../../.github/workflows/lean-experiment.yml)이 실행마다 하루치를 돌리고, 데이터(`experiment/data/day-NN.jsonl`)와 [누적 리포트](experiment/report.md)를 main에 커밋 |
| 가입·이탈 | 1~5일차에 나눠 가입, 3일 연속 방문하지 않으면 이탈 |
| B의 효과 | 페르소나마다 LLM이 예측한 반응(`focus_mode_response`)만큼 완료율·재방문율이 달라짐. 예: 윤하늘 완료율 +20%p, 최다은 재방문율 -15%p |

### 기간 압축 (중요)
과제 마감(12월 13일)까지 실제 14일을 운영할 수 없어서, **"하루"를 2시간마다 한 번씩 실행**해 14일치를 약 28시간에 진행합니다. 각 데이터의 `sim_day`는 실험상 날짜이고, `ran_at`은 실제 실행 시각입니다.

## 3. 결과

자동으로 갱신되는 [누적 리포트](experiment/report.md)와 [주간 리포트](experiment/weekly/)에 있습니다. 14일차가 끝나면 결론과 결정을 과제 4 결정 기록(`04-decision.md`)에 남깁니다.

## 한계

- 트래픽은 실제 사람이 아니라 LLM이 만든 행동 모델입니다. B의 효과 크기도 LLM의 예측값이므로, 이 실험은 **"집중 모드가 실제로 효과가 있다"를 증명하지 않습니다.** 측정, 분석, 의사결정이 데이터로 이뤄지는 과정을 검증합니다.
- 완료율은 할 일 단위로 계산하므로, 같은 사용자의 할 일끼리 상관이 있어 p-value가 실제보다 작게 나올 수 있습니다.
