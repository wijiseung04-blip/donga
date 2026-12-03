# TDD 사이클 기록: 할 일(Todo) 관리

[`src/donga_app/todos.py`](../../src/donga_app/todos.py)와 `/todos` REST API([`server.py`](../../src/donga_app/server.py))를 **Red → Green → Refactor** 순서로 구현한 기록입니다. 모든 단계가 커밋 하나이고, 커밋 메시지 앞머리로 단계를 구분합니다.

| 접두어 | TDD 단계 | 의미 |
|---|---|---|
| `test:` | 🔴 Red | 아직 없는 기능의 테스트를 먼저 쓰고, 실패하는 것을 확인 |
| `feat:` / `fix:` | 🟢 Green | 테스트를 통과시키는 최소한의 코드 |
| `refactor:` | 🔵 Refactor | 테스트는 그대로 두고 중복을 정리. 전체 테스트가 계속 통과 |

PR: [#91](https://github.com/wijiseung04-blip/donga/pull/91) (merge commit으로 머지해 커밋 기록을 그대로 남김)

## 1. 핵심 기능 5개 (CRUD)

| # | 기능 | 메서드 | API |
|---|---|---|---|
| 1 | 생성 | `create(title)` | `POST /todos` → 201 |
| 2 | 목록 조회 (완료 여부 필터) | `list(done=None)` | `GET /todos?done=true` |
| 3 | 단건 조회 | `get(id)` | `GET /todos/<id>` |
| 4 | 수정 (제목·완료 여부) | `update(id, title=, done=)` | `PATCH /todos/<id>` |
| 5 | 삭제 | `delete(id)` | `DELETE /todos/<id>` → 204 |

## 2. 단계별 기록

테스트 결과는 각 단계에서 실제로 실행한 출력입니다. Red는 해당 테스트 파일만, Green·Refactor는 전체 테스트를 실행했습니다.

| # | 단계 | 커밋 | 테스트 결과 |
|---|---|---|---|
| 1 | 🔴 Red | [`a512600`](https://github.com/wijiseung04-blip/donga/commit/a512600) test(todo): 할 일 생성 테스트 추가 | 1 error (모듈 없음) |
| 2 | 🟢 Green | [`71c4362`](https://github.com/wijiseung04-blip/donga/commit/71c4362) feat(todo): 할 일 생성 구현 | 48 passed |
| 3 | 🔴 Red | [`422bb7f`](https://github.com/wijiseung04-blip/donga/commit/422bb7f) test(todo): 목록 조회와 완료 여부 필터 테스트 추가 | 3 failed, 8 passed |
| 4 | 🟢 Green | [`4a41c69`](https://github.com/wijiseung04-blip/donga/commit/4a41c69) feat(todo): 목록 조회와 완료 여부 필터 구현 | 51 passed |
| 5 | 🔴 Red | [`3d43142`](https://github.com/wijiseung04-blip/donga/commit/3d43142) test(todo): 단건 조회와 없는 ID 오류 테스트 추가 | 1 error (`TodoNotFound` 없음) |
| 6 | 🟢 Green | [`f22a6ba`](https://github.com/wijiseung04-blip/donga/commit/f22a6ba) feat(todo): 단건 조회 구현 | 54 passed |
| 7 | 🔴 Red | [`b1a29f3`](https://github.com/wijiseung04-blip/donga/commit/b1a29f3) test(todo): 제목·완료 여부 수정 테스트 추가 | 5 failed, 14 passed |
| 8 | 🟢 Green | [`f564b3e`](https://github.com/wijiseung04-blip/donga/commit/f564b3e) feat(todo): 제목·완료 여부 수정 구현 | 59 passed |
| 9 | 🔵 Refactor | [`41d5534`](https://github.com/wijiseung04-blip/donga/commit/41d5534) refactor(todo): 제목 검증을 `_clean_title`로 추출해 생성·수정 중복 제거 | 59 passed |
| 10 | 🔴 Red | [`e75dcc1`](https://github.com/wijiseung04-blip/donga/commit/e75dcc1) test(todo): 삭제 테스트 추가 | 3 failed, 19 passed |
| 11 | 🟢 Green | [`3d4809e`](https://github.com/wijiseung04-blip/donga/commit/3d4809e) feat(todo): 삭제 구현 | 62 passed |
| 12 | 🔵 Refactor | [`075b640`](https://github.com/wijiseung04-blip/donga/commit/075b640) refactor(todo): 수정·삭제의 ID 확인을 `get()`으로 통일 | 62 passed |
| 13 | 🔴 Red | [`2eb4826`](https://github.com/wijiseung04-blip/donga/commit/2eb4826) test(api): /todos REST API 테스트 추가 | 12 failed, 2 passed |
| 14 | 🟢 Green | [`b5403df`](https://github.com/wijiseung04-blip/donga/commit/b5403df) feat(api): /todos REST API 구현 | 76 passed |
| 15 | 🔵 Refactor | [`4786169`](https://github.com/wijiseung04-blip/donga/commit/4786169) refactor(api): 할 일 API의 JSON 읽기·ID 처리 중복을 헬퍼로 추출 | 76 passed |
| 16 | 🔴 Red | [`ebe061e`](https://github.com/wijiseung04-blip/donga/commit/ebe061e) test(server): 서버 시작 시 역방향 DNS 조회를 하지 않는지 검증 | 1 failed |
| 17 | 🟢 Green | [`8275867`](https://github.com/wijiseung04-blip/donga/commit/8275867) fix(server): 역방향 DNS 조회를 건너뛰어 macOS CI 테스트 지연 해결 | 77 passed |

## 3. Refactor 단계에서 정리한 것

| 단계 | Green에서 남긴 중복 | Refactor 후 |
|---|---|---|
| 9 | `create()`와 `update()`에 제목 검증(빈 값, 공백 제거, 100자 제한)이 똑같이 들어 있음 | `_clean_title()` 하나로 모음 |
| 12 | `update()`와 `delete()`가 각자 `if todo_id not in ...: raise TodoNotFound` | 둘 다 `get()`을 호출해 같은 오류를 냄 |
| 15 | GET·POST·PATCH·DELETE 핸들러마다 JSON 본문 읽기, ID 파싱, 404·400 변환이 복사돼 있음 | `_read_json()`, `_todo_item()` 헬퍼로 추출 |

## 4. 16~17단계: CI에서 발견한 문제도 같은 방식으로

PR #91의 첫 CI에서 macOS 테스트만 15분 시간 초과로 취소됐습니다. Python `HTTPServer`가 서버를 열 때마다 하는 역방향 DNS 조회(`socket.getfqdn`)가 macOS 러너에서 30초가량 걸렸기 때문입니다. 이 문제도 "DNS 조회를 하면 실패하는 테스트"를 먼저 쓰고(Red) 고쳤습니다(Green). macOS 테스트 시간이 **178초에서 13초**로 줄었습니다.

## 5. 다시 실행해 보기

```bash
pytest tests/test_todos.py tests/test_todo_api.py -v
```
