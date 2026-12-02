import pytest

from donga_app.todos import MAX_TITLE_LENGTH, TodoStore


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
