import pytest

from donga_app.todos import MAX_TITLE_LENGTH, TodoNotFound, TodoStore


@pytest.fixture
def store():
    return TodoStore()


# 1. 생성 (Create)

def test_create_assigns_id_and_starts_not_done(store):
    todo = store.create("과제 제출")
    assert todo.id == 1
    assert todo.title == "과제 제출"
    assert todo.done is False


def test_create_assigns_increasing_ids(store):
    first = store.create("하나")
    second = store.create("둘")
    assert second.id == first.id + 1


def test_create_strips_whitespace(store):
    assert store.create("  스터디 준비  ").title == "스터디 준비"


@pytest.mark.parametrize("title", ["", "   ", None, 123])
def test_create_rejects_empty_or_non_text_title(store, title):
    with pytest.raises(ValueError):
        store.create(title)


def test_create_rejects_too_long_title(store):
    store.create("가" * MAX_TITLE_LENGTH)
    with pytest.raises(ValueError):
        store.create("가" * (MAX_TITLE_LENGTH + 1))


# 2. 목록 조회 (Read: list)

def test_list_is_empty_at_first(store):
    assert store.list() == []


def test_list_returns_todos_in_creation_order(store):
    titles = ["하나", "둘", "셋"]
    for title in titles:
        store.create(title)
    assert [todo.title for todo in store.list()] == titles


def test_list_filters_by_done(store):
    store.create("안 끝남")
    finished = store.create("끝남")
    finished.done = True
    assert [todo.title for todo in store.list(done=True)] == ["끝남"]
    assert [todo.title for todo in store.list(done=False)] == ["안 끝남"]


# 3. 단건 조회 (Read: get)

def test_get_returns_todo_by_id(store):
    created = store.create("읽을 책")
    assert store.get(created.id) is created


def test_get_unknown_id_raises_not_found(store):
    with pytest.raises(TodoNotFound):
        store.get(999)


def test_todo_to_dict(store):
    assert store.create("직렬화").to_dict() == {"id": 1, "title": "직렬화", "done": False}


# 4. 수정 (Update)

def test_update_changes_title(store):
    todo = store.create("초안")
    store.update(todo.id, title="  최종본 ")
    assert store.get(todo.id).title == "최종본"


def test_update_marks_done_and_undone(store):
    todo = store.create("운동")
    assert store.update(todo.id, done=True).done is True
    assert store.update(todo.id, done=False).done is False


def test_update_with_invalid_title_changes_nothing(store):
    todo = store.create("그대로")
    with pytest.raises(ValueError):
        store.update(todo.id, title="   ", done=True)
    assert store.get(todo.id).title == "그대로"
    assert store.get(todo.id).done is False


def test_update_rejects_non_bool_done(store):
    todo = store.create("완료 여부")
    with pytest.raises(ValueError):
        store.update(todo.id, done="yes")


def test_update_unknown_id_raises_not_found(store):
    with pytest.raises(TodoNotFound):
        store.update(999, title="없음")


# 5. 삭제 (Delete)

def test_delete_removes_todo(store):
    todo = store.create("지울 것")
    store.delete(todo.id)
    assert store.list() == []
    with pytest.raises(TodoNotFound):
        store.get(todo.id)


def test_delete_unknown_id_raises_not_found(store):
    with pytest.raises(TodoNotFound):
        store.delete(999)


def test_deleted_id_is_not_reused(store):
    first = store.create("하나")
    store.delete(first.id)
    assert store.create("둘").id == first.id + 1
