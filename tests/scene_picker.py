"""Paired display controls on a running video and on the guest exhibit."""

from secrets import token_hex

from acceptance import ack, command, wait
from hall import guest, report
from hall_layout import drag
from support import Lab, ROOT

PICKER = "/api/scene-picker"
HEADERS = {"X-Display": "1"}


def choice(page, name):
    return page.locator(".scene-list").get_by_role("button", name=name, exact=True)


def expect_entry(page):
    assert page.is_visible("#sceneEntry") and page.is_hidden("#scenePicker")
    assert page.locator("#sceneEntry").inner_text().strip() == "切换场景"
    assert not page.locator(".scene-list button").count()


def show(page):
    if page.is_visible("#hall"):
        guest(page, "scenes")
    else:
        page.mouse.click(120, 160)
        expect_entry(page)
        page.click("#sceneEntry")
    page.wait_for_selector(".scene-list button")
    page.locator(".scene-options").evaluate("row => Promise.all(row.getAnimations().map(a => a.finished))")


def entry_gestures(page):
    requests = []

    def track(request):
        if request.url.endswith(PICKER):
            requests.append(request.method)

    page.on("request", track)
    page.mouse.move(400, 300)
    page.wait_for_selector("#sceneEntry", state="hidden")
    # Keep the mouse still so a pointer move cannot make a broken click look successful.
    for _ in range(2):
        page.mouse.down()
        page.mouse.up()
        expect_entry(page)
    assert not requests
    page.click("#sceneEntry")
    page.wait_for_selector(".scene-list button")
    assert requests == ["GET"] and page.is_hidden("#sceneEntry")
    page.mouse.click(400, 300)
    assert page.is_hidden("#scenePicker")

    # A touch tap has no mouse hover. It must only reveal the button, even on repeat taps.
    for _ in range(2):
        drag(page, "#safe", [[(.5, .4)]])
        expect_entry(page)
    assert requests == ["GET"]
    drag(page, "#sceneEntry", [[(.5, .5)]])
    page.wait_for_selector(".scene-list button")
    assert requests == ["GET", "GET"]
    drag(page, "#safe", [[(.5, .4)]])
    assert page.is_hidden("#scenePicker")
    page.remove_listener("request", track)
    print("Mouse and touch on playback reveal only the shortcut. Only the button fetches scenes PASS")


def controls(lab):
    page = lab.tv
    page.set_default_timeout(7500)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    actor = dict(name=token_hex(6), password=token_hex(12), role="operator")
    lab.post("users", actor)
    device = page.request
    assert lab.admin.get(PICKER).status == 401
    listing = device.get(PICKER).json()
    assert not listing["unlocked"] and len(listing["scenes"]) == 6
    assert all(set(s) == {"id", "name", "revision"} and s["id"] != 7 for s in listing["scenes"])
    switch = dict(action="switch", id=2, revision=1, version=listing["version"])
    assert device.post(PICKER, headers=HEADERS, data=switch).status == 401
    assert device.post(PICKER, headers=HEADERS, data=dict(switch, **actor, id=7, confirm=True)).status == 409
    assert device.post(PICKER, headers=HEADERS, data=dict(switch, **actor, action="pause")).status == 400
    assert device.post(PICKER, headers=HEADERS, data=dict(switch, **actor, revision=True)).status == 409
    assert not device.get(PICKER).json()["unlocked"]
    print("Pairing, minimal directory, staff check and standby isolation PASS")

    entry_gestures(page)
    video = lab.upload(ROOT / "demo/tour.mp4", "showroom.mp4", "video/mp4")
    scene = lab.get("catalog")["scenes"][0]
    lab.post("scenes", dict(scene, items=[dict(id=video, seconds=10)]))
    command(lab, "auto")
    wait(lambda: page.evaluate("active.tagName === 'VIDEO' && position() > .25"))
    assert page.locator("#touchEntry").inner_text().strip() == "轻触探索"
    size = page.locator("#touchEntry").bounding_box()
    assert 44 <= size["height"] < 60 and size["width"] < 170
    page.evaluate("window.originalVideo = active")
    original = page.evaluate("[position(), state.version, active.getBoundingClientRect().toJSON()]")
    show(page)
    assert page.evaluate("""() => {
        const list = document.querySelector(".scene-list");
        const row = list.parentElement.getBoundingClientRect();
        const entry = document.querySelector("#touchEntry").getBoundingClientRect();
        if (row.right > entry.left || Math.abs(row.bottom - entry.bottom) > 1) return false;
        return [...list.children].every(button => {
            const style = getComputedStyle(button);
            const fill = style.backgroundColor;
            return fill.startsWith("rgba") && parseFloat(fill.split(",").pop()) < .3 &&
                style.backdropFilter === "none" && button.offsetHeight >= 44;
        });
    }""")
    page.wait_for_selector("#scenePicker", state="hidden")
    assert page.evaluate("active === originalVideo && !active.paused")
    after = page.evaluate("[position(), state.version, active.getBoundingClientRect().toJSON()]")
    assert after[0] > original[0] + 4 and after[1:] == original[1:]
    print("Compact explore entry, transparent controls, idle dismissal and full-frame video continuity PASS")

    page.click("#touchEntry")
    report(lab, "home")
    for section in ("cases", "projects", "hospital", "doctors"):
        guest(page, section)
        report(lab, section)
        show(page)
        assert page.evaluate("""() => {
            const row = document.querySelector(".scene-options").getBoundingClientRect();
            const toolbar = document.querySelector(".g-top").getBoundingClientRect();
            return row.top >= toolbar.top - 1 && row.bottom <= toolbar.bottom + 1;
        }""")
        page.keyboard.press("Escape")
        assert page.is_hidden("#scenePicker") and page.is_visible("#hall")
    guest(page, "detail:0", "bookmark")
    show(page)
    choice(page, "领导参观").click()
    page.fill(".scene-auth [name=name]", actor["name"])
    page.fill(".scene-auth [name=password]", token_hex(12))
    page.click(".scene-auth [type=submit]")
    page.wait_for_selector(".scene-message")
    assert page.is_visible(".g-ask em")
    assert not page.input_value(".scene-auth [name=password]")
    page.fill(".scene-auth [name=password]", actor["password"])
    page.click(".scene-auth [type=submit]")
    wait(lambda: page.evaluate("state.scene.id === 2 && applied === state.version"))
    report(lab, "")
    status = lab.get("status")
    assert 885 < status["state"]["manual"]["until"] - status["now"] <= 900
    assert device.get(PICKER).json()["unlocked"]
    assert device.get("/api/status").status == 401 and device.get("/api/catalog").status == 401
    assert device.post("/api/control", data={"action": "auto"}, headers=HEADERS).status == 401
    assert device.post(PICKER, headers=HEADERS, data=switch).status == 409
    assert page.is_hidden("#hall") and page.is_hidden("#scenePicker")
    assert page.is_visible("#sceneEntry"), "A fresh scene should briefly offer another selection"
    print("All four sections, staff verification, 15-minute takeover and stale version protection PASS")

    page.click("#sceneEntry")
    choice(page, "恢复自动").click()
    wait(lambda: page.evaluate("!state.manual && applied === state.version"))
    page.click("#touchEntry")
    report(lab, "home")
    assert not page.locator(".g-ask em").count()
    show(page)
    choice(page, "日常营业").click()
    report(lab, "")
    assert page.is_hidden("#scenePicker")
    show(page)
    old = lab.get("catalog")["scenes"][1]
    lab.post("scenes", dict(old, enabled=0))
    choice(page, "领导参观").click()
    page.wait_for_selector(".scene-message")
    assert not lab.get("status")["state"]["manual"]
    page.keyboard.press("Escape")
    show(page)
    assert not choice(page, "领导参观").count()
    choice(page, "客户接待").click()
    wait(lambda: page.evaluate("state.scene.id === 3 && applied === state.version"))
    user_id = next(u["id"] for u in lab.get("catalog")["users"] if u["name"] == actor["name"])
    lab.post("users", dict(actor, id=user_id, enabled=0))
    assert not device.get(PICKER).json()["unlocked"]
    command(lab, "auto")
    print("Resume automatic, return from exhibit, visitor cleanup, disabled scene and staff revocation PASS")

    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#touchEntry")
    guest(page, "doctors")
    show(page)
    page.click(".scene-next")
    wait(lambda: page.evaluate("document.querySelector('.scene-list').scrollLeft > 1"))
    page.click(".scene-prev")
    wait(lambda: page.evaluate("document.querySelector('.scene-list').scrollLeft < 1"))
    drag(page, ".scene-list", [[(.93, .5)], [(.68, .5)], [(.42, .5)], [(.05, .5)]])
    wait(lambda: page.evaluate("document.querySelector('.scene-list').scrollLeft > 1"))
    assert page.is_hidden(".scene-auth")
    report(lab, "doctors")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    version = lab.post("control", dict(action="switch", id=4, minutes=5))["version"]
    assert not ack(lab, version)["hall"]
    assert page.is_hidden("#scenePicker") and page.is_hidden("#hall")
    assert not errors, errors
    print("Touch scrolling, no accidental selection, remote command priority PASS")


def long_names(lab):
    page = lab.tv
    base = lab.get("catalog")["scenes"][0]
    names = [f"展厅宣传片 · 迎宾接待第一组 · {n:02d}" for n in range(1, 9)]
    for name in names:
        lab.post("scenes", dict(base, id=0, name=name))
    command(lab, "switch", id=lab.get("catalog")["scenes"][-1]["id"], minutes=5)
    for width, height in ((320, 568), (1366, 768), (3840, 2160)):
        page.set_viewport_size(dict(width=width, height=height))
        show(page)
        last = choice(page, names[-1])
        assert last.get_attribute("aria-current") == "true"
        assert last.evaluate("""button => {
            const viewport = button.parentElement.getBoundingClientRect();
            const rect = button.getBoundingClientRect();
            const text = button.querySelector(".scene-name");
            const range = document.createRange();
            range.selectNodeContents(text.lastChild);
            const end = range.getBoundingClientRect();
            return rect.left >= viewport.left - 1 && rect.right <= viewport.right + 1 &&
                end.width > 0 && end.right <= rect.right && text.lastChild.textContent === "08";
        }""")
        page.keyboard.press("Escape")
    print("Current item and distinguishing number visible for long names at three sizes PASS")


if __name__ == "__main__":
    test = Lab(8815)
    try:
        controls(test)
        long_names(test)
    finally:
        test.close()
