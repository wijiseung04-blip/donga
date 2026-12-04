"""페르소나 10명의 사용성 테스트를 실제 브라우저로 실행한다 (Lean Startup 과제 1).

docs/lean/personas.json의 각 페르소나 usability_scenario를 Playwright로 할 일 화면(/app)에서 실행하고,
단계별 결과와 화면을 docs/lean/usability/에 저장한다. 서버는 페르소나마다 새로 띄운다.

사용법:
    pip install -r requirements.txt -r requirements-e2e.txt
    python scripts/lean/usability_test.py                 # Chromium (CI)
    python scripts/lean/usability_test.py --channel msedge  # 설치된 Edge 사용
"""

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from donga_app.server import create_server  # noqa: E402

PERSONAS = ROOT / "docs" / "lean" / "personas.json"
OUT = ROOT / "docs" / "lean" / "usability"
CORE_ACTIONS = {"add", "rapid_add", "complete", "delete", "filter"}


def row(page, title):
    return page.locator("#todos li").filter(has=page.locator(".title", has_text=title)).first


def add(page, title, method="click", delay=0):
    box = page.get_by_placeholder("할 일을 입력하세요")
    box.fill("")
    box.press_sequentially(title, delay=delay) if delay else box.fill(title)
    if method == "enter":
        box.press("Enter")
    else:
        page.get_by_role("button", name="추가").click()
    page.wait_for_timeout(250)
    error = page.get_by_role("alert").inner_text().strip()
    titles = page.locator("#todos .title").all_inner_texts()
    # 입력창은 maxlength=100이라 브라우저가 100자에서 자르고, 서버가 앞뒤 공백을 다시 지운다
    expected = title[:100].strip()
    shown = next((t for t in titles if t == expected), None)
    if error:
        return False, f"오류: {error}"
    if shown is None:
        return False, "목록에 보이지 않음"
    if len(title.strip()) > 100:
        return True, f"100자를 넘는 입력이 경고 없이 잘려 저장됨 ({len(title.strip())}자 → {len(shown)}자)"
    return True, "추가됨"


def run_step(page, step, delay):
    action = step["action"]
    if action == "add":
        return add(page, step["title"], step.get("method", "click"), delay)
    if action == "rapid_add":
        box = page.get_by_placeholder("할 일을 입력하세요")
        for title in step["titles"]:
            box.fill(title)
            box.press("Enter")  # 앞 요청을 기다리지 않고 바로 다음 입력
        page.wait_for_timeout(800)
        titles = page.locator("#todos .title").all_inner_texts()
        missing = [t for t in step["titles"] if t not in titles]
        return not missing, ("모두 추가됨" if not missing else f"누락: {missing}")
    if action == "add_empty":
        page.get_by_placeholder("할 일을 입력하세요").fill("   ")
        page.get_by_role("button", name="추가").click()
        page.wait_for_timeout(250)
        message = page.get_by_role("alert").inner_text().strip()
        return True, f"빈 입력 안내 문구: '{message}'"
    if action in ("complete", "reopen"):
        box = row(page, step["title"]).get_by_role("checkbox")
        box.check() if action == "complete" else box.uncheck()
        page.wait_for_timeout(250)
        done = "done" in (row(page, step["title"]).get_attribute("class") or "")
        return done == (action == "complete"), "완료 표시됨" if done else "완료 아님"
    if action == "delete":
        row(page, step["title"]).get_by_role("button", name="삭제").click()
        page.wait_for_timeout(250)
        gone = step["title"] not in page.locator("#todos .title").all_inner_texts()
        return gone, "삭제됨" if gone else "남아 있음"
    if action == "filter":
        page.get_by_role("button", name=step["name"], exact=True).click()
        page.wait_for_timeout(250)
        return True, f"{step['name']} 보기: {page.locator('#todos .title').all_inner_texts()}"
    if action == "reload":
        before = page.locator("#todos .title").all_inner_texts()
        page.reload()
        page.wait_for_timeout(400)
        after = page.locator("#todos .title").all_inner_texts()
        return before == after, "새로고침 후 유지됨" if before == after else f"달라짐: {before} → {after}"
    if action == "try_edit":
        row(page, step["title"]).locator(".title").dblclick()
        page.wait_for_timeout(250)
        editable = row(page, step["title"]).locator("input[type=text], [contenteditable=true]").count() > 0
        return editable, "수정할 수 있음" if editable else "수정 기능 없음 (더블클릭해도 반응 없음)"
    if action == "look_for":
        text = page.locator("body").inner_text()
        found = [k for k in step["keywords"] if k in text]
        return bool(found), (f"'{step['feature']}' 관련 요소 있음: {found}" if found
                             else f"'{step['feature']}' 기능을 찾지 못함")
    if action == "read_summary":
        return True, f"요약 문구: '{page.locator('#summary').inner_text()}'"
    if action == "screenshot":
        return True, "화면 저장"
    raise ValueError(f"알 수 없는 행동: {action}")


def test_persona(browser, persona, out_dir):
    scenario = persona["usability_scenario"]
    server = create_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/app?user={persona['id']}"
    viewport = scenario.get("viewport") or (
        {"width": 390, "height": 844} if persona["device"] == "mobile" else {"width": 1280, "height": 800})
    context = browser.new_context(viewport=viewport, is_mobile=persona["device"] == "mobile",
                                  has_touch=persona["device"] == "mobile", locale="ko-KR")
    page = context.new_page()
    console_errors = []
    page.on("console", lambda msg: msg.type == "error" and console_errors.append(msg.text))
    steps = []
    started = time.monotonic()
    try:
        page.goto(url)
        page.wait_for_selector("#summary:not(:empty)")
        for step in scenario["steps"]:
            t0 = time.monotonic()
            try:
                ok, detail = run_step(page, step, scenario.get("typing_delay_ms", 0))
            except PlaywrightTimeout as exc:
                ok, detail = False, f"시간 초과: {exc.message.splitlines()[0]}"
            steps.append({**step, "ok": ok, "detail": detail, "ms": round((time.monotonic() - t0) * 1000)})
        page.screenshot(path=out_dir / f"{persona['id']}.png", full_page=True)
        final = page.locator("#todos .title").all_inner_texts()
        summary = page.locator("#summary").inner_text()
    finally:
        context.close()
        server.shutdown()
        server.server_close()

    core = [s for s in steps if s["action"] in CORE_ACTIONS]
    return {
        "id": persona["id"],
        "name": persona["name"],
        "device": persona["device"],
        "viewport": viewport,
        "goal": scenario["goal"],
        "steps": steps,
        "core_tasks": len(core),
        "core_tasks_succeeded": sum(s["ok"] for s in core),
        "missing_features": [s["feature"] for s in steps if s["action"] == "look_for" and not s["ok"]],
        "final_todos": final,
        "final_summary": summary,
        "console_errors": console_errors,
        "duration_s": round(time.monotonic() - started, 1),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="페르소나 사용성 테스트")
    parser.add_argument("--channel", help="설치된 브라우저 채널 (예: msedge, chrome)")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args(argv)

    os.environ["ACCESS_LOG"] = "off"
    os.environ["FLAG_TODO_FOCUS_EXPERIMENT"] = "off"  # 사용성 테스트는 실험 전 MVP 화면(A)으로 한다
    os.environ.setdefault("EVENT_LOG_PATH", str(OUT / "events.jsonl"))
    personas = json.loads(PERSONAS.read_text(encoding="utf-8"))["personas"]
    screens = OUT / "screens"
    screens.mkdir(parents=True, exist_ok=True)
    Path(os.environ["EVENT_LOG_PATH"]).unlink(missing_ok=True)

    stdout = sys.stdout
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=args.channel, headless=not args.headed)
        results = []
        for persona in personas:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")  # 서버 이벤트 출력 숨기기
            try:
                result = test_persona(browser, persona, screens)
            finally:
                sys.stdout.close()
                sys.stdout = stdout
            results.append(result)
            print(f"{persona['id']} {persona['name']}: 핵심 작업 {result['core_tasks_succeeded']}/{result['core_tasks']}"
                  f", 못 찾은 기능 {result['missing_features']}")
        browser.close()

    (OUT / "results.json").write_text(json.dumps(
        {"browser": args.channel or "chromium", "results": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"결과 저장: {OUT / 'results.json'}")


if __name__ == "__main__":
    main()
