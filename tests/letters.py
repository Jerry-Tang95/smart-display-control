"""Touch and playback regressions for the paired screen, with synthetic messages only."""

from hall import guest
from support import Lab


def change(lab, action, **fields):
    state = lab.get("letters")
    if action == "settings":
        for key in ("enabled", "falling", "tapMode", "skin"):
            fields.setdefault(key, state[key])
    lab.post("letters", dict(action=action, version=state["version"], **fields))


def controls(lab, page):
    assert page.locator("#letterWrite, #touchEntry").evaluate_all("""buttons => {
      const styles = buttons.map(button => getComputedStyle(button));
      return styles.length === 2 && ['font', 'background', 'border', 'color', 'padding'].every(
        key => styles[0][key] === styles[1][key]);
    }""")
    assert not page.get_by_text("换信封").count()
    change(lab, "settings", falling=False, tapMode=True)
    for selector in ("#letterRead", "#letterWrite", "#letterSky"):
        page.locator(selector).wait_for(state="hidden")
    assert page.locator("#touchEntry").is_visible()
    page.touchscreen.tap(640, 360)
    page.locator("#letterRead").wait_for()
    assert page.locator("#letterWrite").is_visible()
    assert page.locator("#letterRead").inner_text().strip() == "寄语"
    page.locator("#letterRead").wait_for(state="hidden", timeout=8000)
    assert page.locator("#letterWrite").is_hidden()
    page.touchscreen.tap(640, 360)
    page.locator("#letterWrite").wait_for()
    page.touchscreen.tap(640, 360)
    page.locator("#letterWrite").wait_for(state="hidden", timeout=1800)
    change(lab, "settings", tapMode=False)
    page.tap("#letterRead")
    page.locator("#letterText").wait_for()
    first = page.locator("#letterText").inner_text()
    page.tap("#letterNext")
    page.wait_for_function("text => document.querySelector('#letterText').innerText !== text", arg=first)
    page.tap("#letterAll")
    page.locator("#letterWall button").first.wait_for()
    page.tap("#letterBack")
    page.locator("#letterDialog").wait_for(state="hidden")
    print("Tap to reveal, automatic and manual hiding, reading without falling envelopes PASS")


def moving_target(page):
    # Use a fresh hit-tested center. Locator.tap() waits for an animated target to stop.
    return page.wait_for_function("""() => {
      for (const button of document.querySelectorAll('#letterSky .mail')) {
        const rect = button.getBoundingClientRect();
        const x = Math.round(rect.left + rect.width / 2);
        const y = Math.round(rect.top + rect.height / 2);
        if (x < 24 || x > innerWidth - 24 || y < 24 || y > innerHeight - 80) continue;
        if (getComputedStyle(button).opacity > .7 && button.contains(document.elementFromPoint(x, y)))
          return [x, y];
      }
    }""").json_value()


def motion(lab, page):
    change(lab, "settings", falling=True, skin=0)
    page.locator('#letterSky[data-letter-skin="0"] .mail').first.wait_for()
    assert not page.locator("#letterSky").inner_text().strip()
    # Comparing displacements, rather than positions, catches a single rigid repeating grid.
    assert page.evaluate("""async () => {
      const buttons = [...document.querySelectorAll('#letterSky .mail')];
      const before = buttons.map(button => button.getBoundingClientRect());
      await new Promise(resolve => setTimeout(resolve, 750));
      const shifts = buttons.map((button, i) => {
        const rect = button.getBoundingClientRect();
        return [rect.x - before[i].x, rect.y - before[i].y];
      }).filter(([dx,dy]) => dy > 1 && dy < innerHeight / 2);
      return shifts.length > 1 && shifts.some(([x,y]) =>
        Math.hypot(x - shifts[0][0], y - shifts[0][1]) > 1);
    }""")
    x, y = moving_target(page)
    session = page.context.new_cdp_session(page)
    step = 90 if x < 640 else -90
    for event, dx in (("touchStart", 0), ("touchMove", step), ("touchMove", 0)):
        session.send("Input.dispatchTouchEvent", dict(type=event, touchPoints=[dict(x=x + dx, y=y)]))
        if dx:
            assert page.evaluate("""([x,y]) => {
              const active = document.elementFromPoint(x,y)?.closest('.mail');
              if (!active) return false;
              const box = active.getBoundingClientRect();
              return Math.hypot(box.left + box.width/2 - x, box.top + box.height/2 - y) < 4;
            }""", [x + dx, y])
    session.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    session.detach()
    page.wait_for_timeout(350)
    assert page.locator("#letterFlight, #letterDialog[open]").count() == 0
    for skin in range(4):
        if skin:
            change(lab, "settings", skin=skin)
        if skin == 2:
            page.set_viewport_size(dict(width=720, height=1280))
        page.locator(f'#letterSky[data-letter-skin="{skin}"] .mail').first.wait_for()
        page.touchscreen.tap(*moving_target(page))
        # Sample both layers in the same animation frame. A locator can resolve
        # while the front is already being detached at the end of the lift.
        page.wait_for_function("""skin => {
          const flight = document.querySelector('#letterFlight.open');
          const pocket = document.querySelector('#letterPocket');
          if (!flight || !pocket || flight.dataset.letterSkin !== String(skin)) return false;
          const front = getComputedStyle(flight.querySelector('.face'));
          const layer = getComputedStyle(pocket);
          return front.backgroundImage.includes('/' + skin + '.png') &&
            front.backgroundImage === layer.backgroundImage && layer.clipPath !== 'none' &&
            front.clipPath === layer.clipPath;
        }""", arg=skin)
        page.locator("#letterText").wait_for()
        assert page.locator("#letterText").inner_text()
        page.wait_for_function("""() => !document.querySelector('#letterPaper').getAnimations().length""")
        assert page.locator("#letterPaper").evaluate("""el => {
          const b = el.getBoundingClientRect();
          return b.left >= -1 && b.right <= innerWidth + 1 && b.top >= -1 && b.bottom <= innerHeight + 1;
        }""")
        page.tap("#letterBack")
        page.locator("#letterDialog").wait_for(state="hidden")
    print("Independent paths, touch drag, four envelope skins and landscape/portrait opening PASS")


def lose_receipt(route):
    # Commit the first request without delivering its receipt to the player.
    assert route.fetch().ok
    route.abort()


def submissions(lab, page):
    private = "请在等候区多放几把椅子。"
    shared = "谢谢接待台的耐心指引。"
    page.tap("#letterRead")
    page.tap("#letterReply")
    for text, consent in ((private, False), (shared, True)):
        if consent:
            page.tap("#letterWrite")
        assert not page.input_value("#letterMessage")
        assert not page.is_checked("#letterConsent")
        page.fill("#letterMessage", text)
        if consent:
            page.check("#letterConsent")
            page.route("**/api/letters/submit", lose_receipt, times=1)
            page.tap("#letterSend")
            page.locator("#letterError").wait_for()
            assert page.input_value("#letterMessage") == text and page.is_checked("#letterConsent")
            # Changing consent after a lost receipt cannot silently create a second
            # message or imply that the first one has been made private.
            page.uncheck("#letterConsent")
            page.tap("#letterSend")
            page.locator("#letterError").filter(has_text="原留言已收到").wait_for()
            assert page.is_hidden("#letterDone")
            page.check("#letterConsent")
        page.tap("#letterSend")
        page.tap("#letterFinish")
        page.locator("#letterDialog").wait_for(state="hidden")

    records = lab.get("letters")["records"]
    [internal] = [row for row in records if row["data"][2] == private]
    [pending] = [row for row in records if row["data"][2] == shared]
    assert internal["status"] == "仅院内查看" and pending["status"] == "待审核"
    public = page.request.get("/api/letters/display")
    assert public.ok
    assert all(item["data"][2] not in (private, shared) for item in public.json()["items"])
    page.tap("#letterRead")
    page.tap("#letterAll")
    wall_item = page.locator(f'#letterWall button[data-id="{pending["id"]}"]')
    assert wall_item.count() == 0
    change(lab, "status", id=pending["id"], status="已发布")
    wall_item.tap()
    page.locator("#letterText").wait_for()
    assert page.locator("#letterText").inner_text() == shared
    change(lab, "status", id=pending["id"], status="已撤下")
    page.locator("#letterDialog").wait_for(state="hidden")
    print("Private and pending submissions, lost receipt retry, approval and live withdrawal PASS")


def reduced_motion(page):
    page.emulate_media(reduced_motion="reduce")
    # The media query regenerates the sky. A stable button is now expected.
    page.locator('#letterSky .mail[aria-hidden="false"]').first.tap()
    page.locator("#letterText").wait_for()
    assert not page.locator("#letterFlight").count()
    page.keyboard.press("Escape")
    page.locator("#letterDialog").wait_for(state="hidden")
    page.emulate_media(reduced_motion="no-preference")
    print("Reduced motion opens the letter immediately, Escape restores playback PASS")


def interruptions(lab, page):
    page.set_viewport_size(dict(width=1280, height=720))
    page.tap("#letterWrite")
    page.fill("#letterMessage", "导览结束测试")
    lab.post("control", dict(action="exhibit", target="close"))
    page.locator("#letterDialog").wait_for(state="hidden")
    assert not page.input_value("#letterMessage")
    for action in ("exhibit", "switch"):
        page.tap("#letterWrite")
        page.fill("#letterMessage", "本轮未提交的虚构文字")
        page.check("#letterConsent")
        if action == "exhibit":
            lab.post("control", dict(action=action, target="doctors"))
            page.locator("#hall .g-shell").wait_for()
        else:
            lab.post("control", dict(action=action, id=3, minutes=5))
            page.locator("#touchEntry").wait_for(state="hidden")
        page.locator("#letterDialog").wait_for(state="hidden")
        assert not page.input_value("#letterMessage") and not page.is_checked("#letterConsent")
        assert page.locator("#letterRead, #letterWrite, #letterSky").evaluate_all(
            "elements => elements.every(el => !el.getClientRects().length)"
        )
        if action == "exhibit":
            guest(page, "finish")
        else:
            lab.post("control", dict(action="auto"))
        page.locator("#letterWrite").wait_for()
    page.tap("#letterWrite")
    page.fill("#letterMessage", "管理员关闭寄语测试")
    change(lab, "settings", enabled=False)
    page.locator("#letterDialog").wait_for(state="hidden")
    assert not page.input_value("#letterMessage")
    page.locator("#letterRead").wait_for(state="hidden")
    assert page.locator("#letterWrite").is_hidden()
    page.tap("#touchEntry")
    page.locator(".g-hero").wait_for()
    guest(page, "finish")
    print("Guide, manual takeover and return, clearing input and independent exhibit access PASS")


def outage(page):
    page.tap("#letterRead")
    url = "**/api/letters/display?*"
    page.route(url, lambda route: route.fulfill(status=503, body="Unavailable"))
    page.locator("#letterDialog").wait_for(state="hidden")
    assert page.is_hidden("#letterRead") and page.is_visible("#touchEntry")
    assert page.evaluate("!!active && !busy && !exhibit.fallback")
    page.unroute(url)
    page.locator("#letterRead").wait_for()
    print("Lost contact hides old letters, ordinary playback continues and new data recovers PASS")


def empty_and_idle(lab, page):
    for record in lab.get("letters")["records"]:
        if record["status"] == "已发布":
            change(lab, "status", id=record["id"], status="已撤下")
    change(lab, "settings", enabled=True)
    page.locator("#letterWrite").wait_for()
    assert page.locator("#letterRead").is_hidden() and page.locator("#letterSky").is_hidden()
    page.clock.install()
    page.tap("#letterWrite")
    page.fill("#letterMessage", "临时输入")
    page.check("#letterConsent")
    page.clock.fast_forward(61_000)
    page.tap("#letterContinue")
    assert page.input_value("#letterMessage") == "临时输入"
    page.clock.fast_forward(61_000)
    page.locator("#letterIdle").wait_for()
    page.clock.fast_forward(16_000)
    page.locator("#letterDialog").wait_for(state="hidden")
    assert not page.input_value("#letterMessage") and not page.is_checked("#letterConsent")
    print("Empty wall retains writing, idle warning, continue and full form reset PASS")


def missing_assets(page):
    # A missing optional script must not prevent the player and exhibit from starting.
    for script in ("motion", "effects", "display"):
        url = f"**/hall/letters/{script}.js"
        page.route(url, lambda route: route.abort())
        page.reload()
        page.locator("#touchEntry").wait_for()
        page.wait_for_function("() => !!active && !busy")
        assert page.is_hidden("#letterWrite")
        page.tap("#touchEntry")
        page.locator("#hall .g-shell").wait_for()
        guest(page, "finish")
        page.unroute(url)
    print("Missing letter scripts still allow the regular player and exhibit to start PASS")


def run(lab):
    state = lab.get("letters")
    assert state["enabled"] and state["falling"] and not state["tapMode"]
    change(lab, "save", data=["医院寄语", "欢迎到院", "愿你今天一切顺利。", "广大医院"], status="已发布")
    change(lab, "save", data=["员工祝福", "给等候的你", "愿你有个好心情。", "接待台员工"], status="已发布")
    page = lab.browser.new_page(
        base_url=lab.url, storage_state=lab.tv.context.storage_state(),
        has_touch=True, viewport=dict(width=1280, height=720),
    )
    lab.tv.goto("about:blank")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(10000)
    page.goto(lab.url + "/display")
    page.locator("#letterRead").wait_for()
    controls(lab, page)
    motion(lab, page)
    submissions(lab, page)
    reduced_motion(page)
    outage(page)
    interruptions(lab, page)
    missing_assets(page)
    page.reload()
    empty_and_idle(lab, page)
    assert not errors, errors


if __name__ == "__main__":
    test = Lab(8896)
    try:
        run(test)
    finally:
        test.close()
