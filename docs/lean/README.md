# Lean Startup 실험: 할 일 앱

Build → Measure → Learn 사이클을 할 일 앱(`/app`)에 적용한 기록입니다. 강의 18주차 실습 과제 4개를 따릅니다.

| 과제 | 문서 | 데이터·코드 |
|---|---|---|
| 1. MVP 구축과 사용자 10명 테스트 | [01-mvp.md](01-mvp.md) | [페르소나](personas.json) · [생성 프롬프트](personas-prompt.md) · [실행 기록](usability/results.json) · [피드백](usability/feedback.json) · [리포트](usability/report.md) |
| 2. Feature Flag A/B 테스트 (14일) | [02-ab-test.md](02-ab-test.md) | [일별 데이터](experiment/data/) · [누적 리포트](experiment/report.md) · [주간 리포트](experiment/weekly/) |
| 3. 실험 백로그·지표 수집·주간 리포트 자동화 | [03-metrics-automation.md](03-metrics-automation.md) | 이슈 템플릿, Actions 워크플로 2개 |
| 4. Pivot / Persevere 결정 | [04-decision.md](04-decision.md) | 실험 이슈 [#95](https://github.com/wijiseung04-blip/donga/issues/95) · 주간 리포트 이슈 [#98](https://github.com/wijiseung04-blip/donga/issues/98) [#99](https://github.com/wijiseung04-blip/donga/issues/99) [#106](https://github.com/wijiseung04-blip/donga/issues/106) |

## 사이클 요약

| 단계 | 한 일 |
|---|---|
| **Build** | 핵심 기능만 있는 할 일 MVP + 행동 이벤트 기록 (`/track`) |
| **Measure** | LLM 페르소나 10명이 실제 브라우저로 사용 → 실행 기록과 피드백 |
| **Learn** | 사용성은 검증(성공률 100%), 가치는 기각(NPS -50). "무엇부터 할지"가 가장 큰 요구 |
| **Build** | 집중 모드(진행률 + 지금 할 일)를 Feature Flag 뒤에 구현 |
| **Measure** | 사용자 200명 × 14일 A/B 테스트를 운영 서비스에서 자동 실행 |
| **Learn** | 전체 효과 없음(+1.2%p, p=0.15), '집중을 원한 사용자'에서만 +5.5%p(p<0.0001) → **Customer Segment Pivot** |

## 다시 실행하기

```bash
pip install -r requirements.txt -r requirements-e2e.txt
python -m playwright install chromium
python scripts/lean/usability_test.py        # 과제 1: 페르소나 사용성 테스트 (브라우저)
python scripts/lean/analyze_usability.py     # 과제 1: 리포트
python scripts/lean/run_experiment_day.py    # 과제 2: 다음 하루치 트래픽 (로컬 서버)
python scripts/lean/analyze_ab.py            # 과제 2: 누적 리포트
```
