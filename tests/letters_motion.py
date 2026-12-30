"""Paired-screen letter motion and gestures, with synthetic messages only."""

from secrets import token_hex
from time import monotonic

from letters import change, moving_target
from support import Lab


LONG = "长信测试。\n" * 19 + "末行示例文字"
GUEST = "等候区的书架旁能否增加一盏灯？"
PRIVATE = "仅院内查看的测试建议"


def seed(lab):
    for text, consent in ((PRIVATE, False), (GUEST, True)):
        response = lab.tv.request.post("/api/letters/submit", headers={"X-Display": "1"},
                                       data=dict(text=text, consent=consent, requestId=token_hex(16)))
        assert response.ok
    guest = next(row for row in lab.get("letters")["records"] if row["data"][2] == GUEST)
    change(lab, "status", id=guest["id"], status="已发布")
    change(lab, "save", status="已发布", data=["医院寄语", "给今天抽出时间来这里陪伴亲人或朋友的你", LONG, "虚构署名"])
    items = lab.tv.request.get("/api/letters/display").json()["items"]
    assert [item["data"][2] for item in items[:2]] == [LONG, GUEST]
    return items


def swipe(page, start, end, *, cancel=False):
    # Dispatch touch input through Edge so vertical pans use the native scroll container.
    rect = page.locator("#letterReading").bounding_box()
    cdp = page.context.new_cdp_session(page)
    try:
        for i in range(9):
            x, y = [a + (b - a) * i / 8 for a, b in zip(start, end)]
            point = dict(x=rect["x"] + x * rect["width"], y=rect["y"] + y * rect["height"])
            cdp.send("Input.dispatchTouchEvent", dict(type="touchMove" if i else "touchStart",
                                                      touchPoints=[point]))
        cdp.send("Input.dispatchTouchEvent", dict(type="touchCancel" if cancel else "touchEnd", touchPoints=[]))
    finally:
        cdp.detach()


def settle(page):
    page.wait_for_function("""() => !document.querySelector('#letterDialog').getAnimations({subtree:true})
        .some(a => a.playState === 'running' && Number.isFinite(a.effect.getComputedTiming().endTime))""")


def reading(page, item):
    page.locator("#letterReading").wait_for()
    page.locator("#letterFlight").wait_for(state="hidden")
    settle(page)
    assert page.locator("#letterText").text_content() == item["data"][2]
    assert page.locator("#letterPaper").evaluate("""el => {
      const ids = Array.from(el.querySelectorAll('[id]'), node => node.id);
      return new Set(ids).size === ids.length && !el.inert && getComputedStyle(el).pointerEvents !== 'none';
    }""")


def back(page):
    page.tap("#letterBack")
    page.locator("#letterDialog").wait_for(state="hidden")
    # A second, synthesized touch on the player would request fullscreen.
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    assert page.evaluate("!document.fullscreenElement")


def turn_pages(page, items):
    page.tap("#letterRead")
    page.locator("#letterFlight").wait_for()
    duration = page.locator("#letterPaper").evaluate("""paper => Math.max(
        ...paper.getAnimations().map(anim => anim.effect.getComputedTiming().endTime))""")
    assert 1100 <= duration <= 1500, duration
    reading(page, items[0])
    back(page)
    page.tap("#letterRead")
    reading(page, items[1])
    left, right = (.2, .55), (.8, .55)
    swipe(page, right, left, cancel=True)
    reading(page, items[1])
    swipe(page, right, left)
    reading(page, items[2])
    swipe(page, left, right)
    reading(page, items[1])
    # Hit the actual button during each unfinished turn, allowing the sheet height to change.
    for _ in range(3):
        rect = page.locator("#letterNext").bounding_box()
        page.touchscreen.tap(rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
        page.wait_for_timeout(65)
    reading(page, items[4 % len(items)])
    assert not page.locator("#letterPaper .old").count()
    page.keyboard.press("ArrowRight")
    reading(page, items[5 % len(items)])
    page.keyboard.press("ArrowLeft")
    reading(page, items[4 % len(items)])
    print(f"Sequential opening ({duration:.0f}ms), swipe, cancellation, keyboard and rapid taps PASS")


def wall_and_layout(page, items):
    page.tap("#letterAll")
    buttons = page.locator("#letterWall button")
    buttons.first.wait_for()
    assert buttons.count() == len(items)
    assert PRIVATE not in page.locator("#letterWall").inner_text()
    summary = page.locator(f'#letterWall button[data-id="{items[1]["id"]}"]')
    assert summary.locator("strong").inner_text() == GUEST[:12] + "…"
    summary.tap()
    reading(page, items[1])
    page.tap("#letterAll")
    page.locator(f'#letterWall button[data-id="{items[0]["id"]}"]').tap()
    reading(page, items[0])
    page.evaluate("document.fonts.ready")
    for width, height in ((1920, 1080), (800, 480), (844, 390), (720, 1280), (390, 844), (320, 640)):
        page.set_viewport_size(dict(width=width, height=height))
        assert page.locator("#letterPaper").evaluate("""paper => {
          const scroll = [paper, ...paper.querySelectorAll('*')].filter(el =>
            /auto|scroll/.test(getComputedStyle(el).overflowY) && el.scrollHeight > el.clientHeight + 1);
          const inside = el => {
            const b = el.getBoundingClientRect();
            return b.width >= 44 && b.left >= -1 && b.right <= innerWidth + 1
              && b.top >= -1 && b.bottom <= innerHeight + 1;
          };
          const close = document.querySelector('#letterClose').getBoundingClientRect();
          return close.left > paper.getBoundingClientRect().left + paper.clientWidth * .70 &&
            inside(document.querySelector('#letterClose')) && scroll.length === 1 && scroll[0].id === 'letterReading' &&
            paper.scrollWidth <= paper.clientWidth + 1 && inside(paper) &&
            ['Back','Next','All','Reply'].every(id => inside(document.getElementById('letter' + id)));
        }"""), (width, height)
    swipe(page, (.5, .8), (.5, .2))
    page.wait_for_function("document.querySelector('#letterReading').scrollTop > 5")
    assert page.locator("#letterText").text_content() == LONG
    page.tap("#letterNext")
    reading(page, items[1])
    assert page.locator("#letterReading").evaluate("el => el.scrollTop") == 0
    print("Public summary, six viewports, single vertical scroll and pinned controls PASS")


def write(lab, page):
    page.tap("#letterReply")
    page.wait_for_function("document.activeElement.id === 'letterMessage'")
    # A Chinese input method can transiently exceed the limit before committing.
    # Keep the text following the insertion, even when the caret follows an emoji.
    original = "微笑😊" * 39 + "结尾"
    page.fill("#letterMessage", original)
    page.locator("#letterMessage").evaluate("el => el.setSelectionRange(4, 4)")
    cdp = page.context.new_cdp_session(page)
    try:
        cdp.send("Input.imeSetComposition", dict(text="平安", selectionStart=2, selectionEnd=2))
        assert page.input_value("#letterMessage") == original[:3] + "平安" + original[3:]
        cdp.send("Input.insertText", dict(text="平安"))
        assert page.input_value("#letterMessage") == original[:3] + "平" + original[3:]
    finally:
        cdp.detach()
    text = "微笑😊" * 40
    page.fill("#letterMessage", text + "超出")
    assert page.input_value("#letterMessage") == text and page.inner_text("#letterCount") == "120 / 120"
    page.tap("#letterConsent")
    assert page.is_checked("#letterConsent")
    with page.expect_response("**/api/letters/submit") as receipt:
        page.tap("#letterSend")
    assert receipt.value.ok
    accepted = monotonic()
    page.locator("#letterFlight").wait_for()
    assert page.is_hidden("#letterDone")
    page.locator("#letterDone").wait_for()
    assert monotonic() - accepted > .75
    assert not page.input_value("#letterMessage") and not page.is_checked("#letterConsent")
    page.tap("#letterFinish")
    page.locator("#letterDialog").wait_for(state="hidden")
    assert page.is_hidden("#sceneEntry")
    [record] = [r for r in lab.get("letters")["records"] if r["data"][2] == text]
    assert record["status"] == "待审核"
    print("Chinese composition, emoji count, delivery motion and one unmodified pending message PASS")


def interrupts(lab, page):
    page.set_viewport_size(dict(width=1280, height=720))
    page.tap("#letterRead")
    page.locator("#letterFlight").wait_for()
    lab.post("control", dict(action="switch", id=1, minutes=5))
    page.locator("#letterDialog").wait_for(state="hidden")
    lab.post("control", dict(action="auto"))
    page.tap("#letterWrite")
    page.fill("#letterMessage", "投递中切换画面测试")
    page.tap("#letterSend")
    page.locator("#letterFlight").wait_for()
    lab.post("control", dict(action="exhibit", target="close"))
    page.locator("#letterDialog").wait_for(state="hidden")
    page.wait_for_timeout(1400)  # Wait past the old confirmation timer; it must not reopen the dialog.
    assert page.is_hidden("#letterDialog") and page.is_hidden("#letterFlight")
    assert not page.input_value("#letterMessage") and not page.is_checked("#letterConsent")
    print("Takeover during opening and staff return during sending clear stale callbacks PASS")


def reduced(page):
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    # A stationary envelope dropped on the protected poster area must move back out.
    cdp = page.context.new_cdp_session(page)
    try:
        x, y = moving_target(page)
        cdp.send("Input.dispatchTouchEvent", dict(type="touchStart", touchPoints=[dict(x=x, y=y)]))
        cdp.send("Input.dispatchTouchEvent", dict(type="touchMove", touchPoints=[dict(x=640, y=320)]))
        assert page.evaluate("!!document.elementFromPoint(640, 320)?.closest('.mail')")
        cdp.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    finally:
        cdp.detach()
    assert not page.evaluate("!!document.elementFromPoint(640, 320)?.closest('.mail')")
    assert page.is_hidden("#letterDialog")
    page.tap("#letterRead")
    page.locator("#letterReading").wait_for()
    assert page.is_hidden("#letterFlight")
    before = page.text_content("#letterText")
    page.tap("#letterNext")
    assert page.text_content("#letterText") != before
    page.tap("#letterReply")
    page.fill("#letterMessage", "减少动态效果测试")
    with page.expect_response("**/api/letters/submit") as receipt:
        page.tap("#letterSend")
    assert receipt.value.ok
    page.locator("#letterDone").wait_for(timeout=800)
    assert page.is_hidden("#letterFlight") and not page.input_value("#letterMessage")
    page.tap("#letterFinish")
    page.locator("#letterDialog").wait_for(state="hidden")
    print("Safe drag release, reading and submission under reduced motion PASS")


def run(lab):
    lab.tv.goto("about:blank")
    items = seed(lab)
    page = lab.browser.new_page(base_url=lab.url, storage_state=lab.tv.context.storage_state(),
                                has_touch=True, viewport=dict(width=1280, height=720))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(10000)
    page.goto(lab.url + "/display")
    page.locator("#letterRead").wait_for()
    turn_pages(page, items)
    wall_and_layout(page, items)
    write(lab, page)
    interrupts(lab, page)
    reduced(page)
    assert not errors, errors


if __name__ == "__main__":
    test = Lab(8932)
    try:
        run(test)
    finally:
        test.close()
