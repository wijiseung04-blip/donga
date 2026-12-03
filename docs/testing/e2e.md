# E2E 테스트 (Playwright)

할 일 화면(`/app`)의 핵심 사용자 시나리오를 실제 브라우저로 검증합니다. 화면은 [TDD로 만든](tdd-log.md) `/todos` REST API를 사용하므로, 사용자 조작부터 서버 저장까지 처음부터 끝까지 확인합니다.

- 테스트: [`e2e/test_todo_e2e.py`](../../e2e/test_todo_e2e.py), 서버 준비: [`e2e/conftest.py`](../../e2e/conftest.py)
- 화면: [`src/donga_app/static/todo.html`](../../src/donga_app/static/todo.html) (`GET /app`)
- 워크플로: [`.github/workflows/e2e.yml`](../../.github/workflows/e2e.yml)

## 1. 시나리오

테스트마다 실제 서버를 새로 띄워, 빈 목록에서 시작합니다.

| # | 시나리오 | 확인하는 것 |
|---|---|---|
| 1 | 할 일 추가 | 빈 제목은 "제목을 입력하세요" 오류로 거부, 두 건 추가 후 순서·입력창 비우기·남은 개수 |
| 2 | 완료 처리와 보기 전환 | 체크하면 취소선(완료 표시), "완료"·"진행 중" 보기로 거르기, 체크 해제 |
| 3 | 삭제와 새로고침 | 삭제 후 목록에서 사라짐, **새로고침해도 유지**(서버에 반영됨), 모두 지우면 빈 목록 안내 |

요소는 CSS 클래스보다 사용자가 보는 기준(역할, 이름, placeholder)으로 찾습니다. 예를 들어 `get_by_role("checkbox", name="완료: 운동하기")`처럼 씁니다. 그래서 화면 디자인이 바뀌어도 테스트가 덜 깨집니다.

### E2E가 잡아낸 버그
처음 작성한 화면에서는 시나리오 1이 간헐적으로 실패했습니다(3번 중 2번). 두 번째 할 일이 사라지는 문제였습니다.

| 순서 | 일어난 일 |
|---|---|
| 1 | "우유 사기"를 추가 → 서버 요청이 진행 중 |
| 2 | 그사이 사용자(테스트)가 "과제 제출"을 입력 |
| 3 | 첫 요청이 끝나며 화면이 입력창을 비움 → **방금 입력한 "과제 제출"까지 삭제** |
| 4 | 두 번째 추가가 빈 제목으로 전송되어 거부됨 |

사람이 빠르게 연달아 입력해도 생기는 실제 버그라, 테스트를 느슨하게 바꾸지 않고 화면 코드를 고쳤습니다.
- 요청을 보낸 제목과 입력창 내용이 같을 때만 입력창을 비웁니다.
- 목록 조회가 겹치면 마지막 응답만 그려, 오래된 목록이 덮어쓰지 않게 했습니다.

수정 후 E2E를 10번 연속 실행해 30개 모두 통과했습니다.

## 2. 실패 시 아티팩트

| 옵션 | 남는 것 |
|---|---|
| `--screenshot only-on-failure` | 실패 순간의 화면 (`test-failed-1.png`) |
| `--video retain-on-failure` | 테스트 전체 과정 영상 (`.webm`) |
| `--tracing retain-on-failure` | 단계별 DOM·네트워크·콘솔 기록 (`trace.zip`, https://trace.playwright.dev 에서 열기) |

CI에서 실패하면 이 파일들이 `playwright-results` 아티팩트(14일 보관)로 올라갑니다. 통과하면 아무것도 남기지 않습니다.

### 일부러 실패시켜 확인하기
**Actions → E2E Tests → Run workflow**에서 `force_failure`를 체크하면, 시나리오 1의 기대값이 "일부러 틀린 기대값"으로 바뀌어 실패합니다. 아래는 로컬에서 같은 방식으로 실패시켰을 때 저장된 스크린샷입니다. 기대값과 달리 화면에는 "과제 제출"이 보입니다.

![E2E 실패 시 자동 저장된 스크린샷](images/e2e-failure-screenshot.png)

```
AssertionError: Locator expected to have text '['우유 사기', '일부러 틀린 기대값']'
Actual value: ['우유 사기', '과제 제출']
```

## 3. 실행 방법

```bash
pip install -r requirements.txt -r requirements-e2e.txt
python -m playwright install chromium        # 처음 한 번
pytest e2e --screenshot only-on-failure --video retain-on-failure --tracing retain-on-failure --output test-results

# 브라우저를 띄워서 보기
pytest e2e --headed --slowmo 300

# Chromium을 받을 수 없는 환경이면 설치된 Edge·Chrome 사용
pytest e2e --browser-channel msedge
```

- `pytest`만 실행하면 단위 테스트(`tests/`)만 돕니다. E2E는 브라우저가 필요해 `pytest e2e`로 따로 실행합니다 (`pytest.ini`의 `testpaths`).
- CI에서는 `src/`, `e2e/`, `requirements*.txt`가 바뀐 PR과 main 푸시에서 자동으로 실행됩니다.
