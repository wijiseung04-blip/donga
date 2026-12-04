"""할 일 화면(/app)의 핵심 사용자 시나리오 E2E 테스트 (Playwright).

실행:
    pip install -r requirements.txt -r requirements-e2e.txt
    python -m playwright install chromium
    pytest e2e --screenshot only-on-failure --video retain-on-failure --output test-results

E2E_FORCE_FAILURE=1 이면 시나리오 1의 기대값을 일부러 틀리게 해서,
실패할 때 스크린샷·영상·트레이스가 아티팩트로 남는지 확인할 수 있다.
"""

import os

from playwright.sync_api import Page, expect

FORCE_FAILURE = os.environ.get("E2E_FORCE_FAILURE") == "1"


def add_todo(page: Page, title: str):
    page.get_by_placeholder("할 일을 입력하세요").fill(title)
    page.get_by_role("button", name="추가").click()


def titles(page: Page):
    return page.get_by_role("list", name="할 일").locator(".title")


def summary(page: Page):
    return page.locator("#summary")


def test_scenario_1_add_todos(page: Page, app_url):
    """사용자가 할 일을 추가한다. 빈 제목은 오류 메시지와 함께 거부된다."""
    page.goto(app_url)
    expect(page.get_by_text("할 일이 없습니다")).to_be_visible()

    add_todo(page, "   ")
    expect(page.get_by_role("alert")).to_have_text("제목을 입력하세요")

    add_todo(page, "우유 사기")
    add_todo(page, "과제 제출")

    expected = ["우유 사기", "과제 제출"]
    if FORCE_FAILURE:
        expected = ["우유 사기", "일부러 틀린 기대값"]
    expect(titles(page)).to_have_text(expected)
    expect(page.get_by_role("alert")).to_have_text("")
    expect(page.get_by_placeholder("할 일을 입력하세요")).to_be_empty()
    expect(summary(page)).to_have_text("남은 할 일 2개 / 전체 2개")


def test_scenario_2_complete_and_filter(page: Page, app_url):
    """사용자가 할 일을 완료 처리하고, 진행 중·완료 보기로 걸러 본다."""
    page.goto(app_url)
    add_todo(page, "운동하기")
    add_todo(page, "책 읽기")

    page.get_by_role("checkbox", name="완료: 운동하기").check()
    expect(page.locator("li.done .title")).to_have_text(["운동하기"])
    expect(summary(page)).to_have_text("남은 할 일 1개 / 전체 2개")

    page.get_by_role("button", name="완료", exact=True).click()
    expect(titles(page)).to_have_text(["운동하기"])

    page.get_by_role("button", name="진행 중", exact=True).click()
    expect(titles(page)).to_have_text(["책 읽기"])

    page.get_by_role("button", name="전체", exact=True).click()
    page.get_by_role("checkbox", name="완료: 운동하기").uncheck()
    expect(summary(page)).to_have_text("남은 할 일 2개 / 전체 2개")


def test_scenario_3_delete_and_reload(page: Page, app_url):
    """사용자가 할 일을 삭제한다. 새로고침해도 삭제 결과가 유지된다 (서버에 반영됨)."""
    page.goto(app_url)
    add_todo(page, "지울 일")
    add_todo(page, "남길 일")

    page.get_by_role("button", name="삭제: 지울 일").click()
    expect(titles(page)).to_have_text(["남길 일"])

    page.reload()
    expect(titles(page)).to_have_text(["남길 일"])

    page.get_by_role("button", name="삭제: 남길 일").click()
    expect(page.get_by_text("할 일이 없습니다")).to_be_visible()
    expect(summary(page)).to_have_text("남은 할 일 0개 / 전체 0개")


def test_scenario_4_focus_mode_variant(page: Page, focus_url):
    """실험군(B) 사용자는 진행률과 '지금 할 일'을 보고, 완료할 때마다 다음 할 일로 넘어간다."""
    page.goto(focus_url)
    focus = page.get_by_role("region", name="집중 모드")
    expect(focus).to_be_visible()
    expect(focus).to_contain_text("할 일을 하나 적어 보세요")

    add_todo(page, "보고서 초안")
    add_todo(page, "메일 답장")
    expect(page.locator("#next-todo")).to_have_text("지금 할 일: 보고서 초안")
    expect(page.locator("#progress-text")).to_have_text("오늘 2개 중 0개 완료 (0%)")

    page.get_by_role("checkbox", name="완료: 보고서 초안").check()
    expect(page.locator("#next-todo")).to_have_text("지금 할 일: 메일 답장")
    expect(page.get_by_role("progressbar", name="오늘 진행률")).to_have_attribute("aria-valuenow", "50")

    page.get_by_role("checkbox", name="완료: 메일 답장").check()
    expect(page.locator("#next-todo")).to_have_text("모두 끝냈어요! 🎉")


def test_control_group_has_no_focus_panel(page: Page, app_url):
    """대조군(A)에는 집중 모드 영역이 보이지 않는다."""
    page.goto(app_url)
    add_todo(page, "하나")
    expect(page.locator("#focus")).to_be_hidden()
