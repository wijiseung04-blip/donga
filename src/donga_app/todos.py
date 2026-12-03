"""할 일(Todo) 관리 도메인 로직. TDD(Red → Green → Refactor)로 구현했다.

- create  할 일 생성 (제목 앞뒤 공백 제거, 빈 제목·100자 초과 거부)
- list    전체 목록 또는 완료 여부로 걸러 낸 목록 (생성 순서)
- get     ID로 한 건 조회
- update  제목·완료 여부 수정 (검증에 실패하면 아무것도 바꾸지 않음)
- delete  삭제 (삭제한 ID는 다시 쓰지 않음)
"""

from dataclasses import asdict, dataclass

MAX_TITLE_LENGTH = 100


class TodoNotFound(LookupError):
    """요청한 ID의 할 일이 없다."""


@dataclass
class Todo:
    id: int
    title: str
    done: bool = False

    def to_dict(self):
        return asdict(self)


def _clean_title(title):
    if not isinstance(title, str) or not title.strip():
        raise ValueError("제목을 입력하세요")
    title = title.strip()
    if len(title) > MAX_TITLE_LENGTH:
        raise ValueError(f"제목은 {MAX_TITLE_LENGTH}자 이하여야 합니다")
    return title


class TodoStore:
    def __init__(self):
        self._todos = {}
        self._next_id = 1

    def create(self, title):
        todo = Todo(id=self._next_id, title=_clean_title(title))
        self._todos[todo.id] = todo
        self._next_id += 1
        return todo

    def list(self, done=None):
        return [todo for todo in self._todos.values() if done is None or todo.done == done]

    def get(self, todo_id):
        try:
            return self._todos[todo_id]
        except KeyError:
            raise TodoNotFound(todo_id) from None

    def update(self, todo_id, *, title=None, done=None):
        todo = self.get(todo_id)
        new_title = _clean_title(title) if title is not None else todo.title
        if done is not None and not isinstance(done, bool):
            raise ValueError("done은 true 또는 false여야 합니다")
        todo.title = new_title
        if done is not None:
            todo.done = done
        return todo

    def delete(self, todo_id):
        self.get(todo_id)
        del self._todos[todo_id]
