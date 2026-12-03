"""할 일(Todo) 관리 도메인 로직."""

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


class TodoStore:
    def __init__(self):
        self._todos = {}
        self._next_id = 1

    def create(self, title):
        if not isinstance(title, str) or not title.strip():
            raise ValueError("제목을 입력하세요")
        title = title.strip()
        if len(title) > MAX_TITLE_LENGTH:
            raise ValueError(f"제목은 {MAX_TITLE_LENGTH}자 이하여야 합니다")
        todo = Todo(id=self._next_id, title=title)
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
        if todo_id not in self._todos:
            raise TodoNotFound(todo_id)
        todo = self._todos[todo_id]
        new_title = todo.title
        if title is not None:
            if not isinstance(title, str) or not title.strip():
                raise ValueError("제목을 입력하세요")
            new_title = title.strip()
            if len(new_title) > MAX_TITLE_LENGTH:
                raise ValueError(f"제목은 {MAX_TITLE_LENGTH}자 이하여야 합니다")
        if done is not None and not isinstance(done, bool):
            raise ValueError("done은 true 또는 false여야 합니다")
        todo.title = new_title
        if done is not None:
            todo.done = done
        return todo
