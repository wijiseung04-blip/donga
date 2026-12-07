# StudyMate — 스터디 모집 및 관리 웹 서비스

## 1. 프로젝트 소개

StudyMate는 스터디를 효율적으로 모집하고 관리할 수 있도록 지원하는 웹 서비스

스터디 모집, 일정 관리, 학습 기록 등을 하나의 서비스에서 관리하여 스터디 활동을 보다 편리하게 진행할 수 있도록 하는 것을 목표로 한다.

---

## 2. 문제 정의

온라인이나 오프라인으로 스터디를 진행할 때 스터디원 모집, 일정 관리, 학습 기록 등을 여러 플랫폼에서 따로 관리해야 하는 불편함이 있다.

StudyMate는 이러한 문제를 해결하기 위해 스터디 모집부터 일정 관리, 학습 기록까지 하나의 웹 서비스에서 관리할 수 있도록 한다.

---

## 3. 핵심 기능

### 1) 스터디 생성 및 모집

- 스터디 생성
- 스터디 제목 및 내용 등록
- 모집 인원 설정
- 스터디 참여 신청
- 스터디 참여자 관리

### 2) 스터디 일정 관리

- 스터디 일정 등록
- 일정 조회
- 일정 수정 및 삭제
- 스터디 참여 일정 확인

### 3) 학습 기록 관리

- 학습 내용 기록
- 학습 시간 기록
- 스터디별 학습 기록 조회
- 누적 학습 기록 확인

---

## 4. 기술 스택

### Backend

- Java
- Spring Boot

### Database

- MySQL

### Frontend

- HTML
- CSS
- JavaScript

### Development & Collaboration

- Git
- GitHub

---

## 5. 16주 마일스톤 계획

| 주차 | 마일스톤 |
|---|---|
| **1주차** | 프로젝트 주제 선정 및 문제 정의 |
| **2주차** | 요구사항 분석 및 핵심 기능 선정 |
| **3주차** | 서비스 구조 및 화면 설계 |
| **4주차** | 데이터베이스 구조 설계 |
| **5주차** | Spring Boot 개발 환경 구축 |
| **6주차** | 회원가입 및 로그인 기능 구현 |
| **7주차** | 스터디 생성 및 조회 기능 구현 |
| **8주차** | 스터디 수정 및 삭제 기능 구현 |
| **9주차** | 스터디 모집 및 참여 신청 기능 구현 |
| **10주차** | 스터디 일정 관리 기능 구현 |
| **11주차** | 학습 기록 등록 기능 구현 |
| **12주차** | 학습 기록 조회 및 통계 기능 구현 |
| **13주차** | 검색 및 필터 기능 구현 |
| **14주차** | 예외 처리 및 테스트 |
| **15주차** | UI 개선 및 기능 보완 |
| **16주차** | 최종 테스트 및 프로젝트 완성 |

## DORA 대시보드

![DORA Metrics Dashboard](docs/images/dashboard-preview.png)

## 프로젝트 작업 지표

GitHub Actions의 **Project Metrics** 워크플로가 매주 일요일 00:00 UTC에 닫힌 이슈를 수집해 Cycle Time과 주별 Velocity를 계산합니다. 저장소의 **Actions → Project Metrics**에서 실행 결과의 **Summary**를 확인하거나 `project-metrics` 아티팩트를 내려받을 수 있습니다. 수동 실행 시 스프린트 시작일, 종료일, 계획 작업량(수집된 이슈당 1 sizing unit)을 입력하면 Burndown도 계산됩니다.

## 프로젝트 코드
https://github.com/wijiseung04-blip/StudyMateProject 에서 확인 가능합니다.

---

## 시작하기 (Installation)

이 저장소는 수업 실습용 Python 예제 앱, DORA 지표 수집 스크립트, GitHub Actions 워크플로를 포함합니다.

```bash
git clone https://github.com/wijiseung04-blip/donga.git
cd donga
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt flake8
```

## 사용법 (Usage)

```bash
# 테스트 실행 (자세한 내용은 아래 "테스트" 절)
pytest

# 예제 앱 실행
python src/donga_app/main.py
# 출력: Hello, world!

# DORA 지표 수집 (GitHub 토큰 필요)
GITHUB_REPOSITORY=wijiseung04-blip/donga GITHUB_TOKEN=<토큰> python scripts/collect_dora_metrics.py
```

자세한 내용은 [Wiki](https://github.com/wijiseung04-blip/donga/wiki)의 Getting Started를 참고하세요.

## 테스트 (Shift-Left Testing)

```bash
pytest --cov --cov-report=term-missing   # 단위 테스트 + 커버리지 (80% 미만이면 실패)
pytest --cov --cov-report=html           # htmlcov/index.html에서 줄 단위 커버리지 확인
```

| 항목 | 내용 |
|---|---|
| 단위 테스트 | pytest 101개, 커버리지 **96%** (`src/`, `scripts/`) |
| CI | 모든 PR에서 3 OS × Python 3.10·3.12·3.13으로 실행. 커버리지 80% 미만이면 실패하고, 실행 Summary와 `coverage-report` 아티팩트에 리포트가 남음 |
| TDD | 할 일(Todo) CRUD 5기능과 REST API를 Red → Green → Refactor 커밋 17개로 구현 → [TDD 사이클 기록](docs/testing/tdd-log.md) |
| 레거시 코드 | DORA 수집 스크립트에 캐릭터라이제이션 테스트를 먼저 추가한 뒤 리팩터링 → [커버리지·리팩터링 리포트](docs/testing/coverage-report.md) |
| E2E | Playwright로 할 일 화면(`/app`) 시나리오 3개 검증, 실패하면 스크린샷·영상·트레이스를 아티팩트로 저장 → [E2E 테스트](docs/testing/e2e.md) |

```bash
pip install -r requirements-e2e.txt && python -m playwright install chromium
pytest e2e --screenshot only-on-failure   # E2E (브라우저 필요)
```

## Lean Startup 실험

할 일 앱에 Build → Measure → Learn 사이클을 적용했습니다 → [실험 기록](docs/lean/README.md)

| 단계 | 내용 |
|---|---|
| MVP와 사용자 10명 | LLM 페르소나 10명이 실제 브라우저로 사용, 사용성 ✅ 가치 ❌ → [리포트](docs/lean/usability/report.md) |
| A/B 테스트 | Feature Flag `todo_focus_experiment`로 집중 모드 실험, 사용자 200명 × 14일 → [누적 리포트](docs/lean/experiment/report.md) |
| 자동화 | 실험 이슈 템플릿, 일일 지표 수집과 주간 리포트 워크플로 |
| 결정 | 전체 효과 없음, 집중을 원한 사용자군에서만 효과 → **Customer Segment Pivot** → [결정 기록](docs/lean/04-decision.md) |

## 배포 (Deployment)

| 대상 | 주소 |
|---|---|
| DORA 대시보드 (Vercel) | https://donga-two.vercel.app |
| API 서버 (Cloud Run) | https://donga-4z36kbbboa-uc.a.run.app/health |

로컬에서 서버를 실행하려면:

```bash
docker compose up   # 또는 docker run --rm -p 8080:8080 ghcr.io/wijiseung04-blip/donga:latest
curl http://localhost:8080/health
```

배포 구조, 헬스체크, 롤백 방법은 [Docker 배포 파이프라인 전략](docs/deploy/docker-pipeline-strategy.md)을 참고하세요.

## 기여하기 (Contributing)

기여 방법은 [CONTRIBUTING.md](CONTRIBUTING.md)를 따릅니다. 모든 참여자는 [행동 강령(CODE_OF_CONDUCT.md)](CODE_OF_CONDUCT.md)을 지켜 주세요.

## 라이선스 (License)

이 프로젝트는 [MIT License](LICENSE)로 배포됩니다.
