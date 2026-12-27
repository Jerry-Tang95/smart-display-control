"""Mobile queue control, connection recovery and capability boundaries on an isolated player."""

import secrets

from acceptance import ack, command, wait
from support import Lab, ROOT


def jump(lab, slot):
    status = lab.get("status")
    state = status["state"]
    report = status["screen"]["report"]
    position = report["order"][slot] if state.get("shuffle") else slot
    return dict(action="jump", id=state["scene"]["items"][position]["id"], index=position,
                slot=slot, version=state["version"], cursor=state["cursor"])


def operator(lab):
    account = dict(name=secrets.token_hex(5), password=secrets.token_urlsafe(24))
    lab.post("users", dict(account, role="operator", enabled=1))
    staff = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    assert staff.post("/api/login", data=account).ok
    return staff


def setup(lab):
    scene = lab.get("catalog")["scenes"][0]
    items = [dict(id=i % 3 + 1, seconds=90 + i) for i in range(40)]
    lab.post("scenes", dict(scene, items=items, name="院内迎宾轮播"))
    for label in ("候诊区", "接待大厅", "午间轮播"):
        lab.post("scenes", dict(scene, id=0, items=items[:3], name=label))
    command(lab, "auto")
    return items


def browser(lab, items):
    errors = []
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), has_touch=True,
                                viewport=dict(width=390, height=844))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/wordmark.png", lambda route: route.abort())
    page.add_init_script("""AbortSignal.any = AbortSignal.timeout = window.structuredClone = undefined;""")
    page.set_default_timeout(8000)
    page.route("**/api/status*", lambda route: route.abort())
    page.goto(lab.url + "/admin")
    page.wait_for_selector("#login button")
    page.unroute("**/api/status*")
    page.tap("#login button")
    page.wait_for_selector(".queue .playing")
    page.add_style_tag(content="#profile{visibility:hidden!important}")
    folder = lab.data / "screenshots"
    folder.mkdir(exist_ok=True)
    for width, height in [(320, 660), (360, 740), (768, 1024), (1440, 1040), (390, 844)]:
        page.set_viewport_size(dict(width=width, height=height))
        assert page.evaluate("document.body.scrollWidth <= innerWidth"), width
        if width in (390, 1440):
            page.screenshot(path=folder / f"console-{width}.png")
    page.select_option("#minutes", "30")
    page.fill("#sceneSearch", "午间")
    assert page.locator(".cards button:visible").count() == 1
    page.fill("#queueSearch", "３５")
    assert page.locator(".queue .items button:visible").count() == 1
    page.fill("#queueSearch", "没有此条")
    assert page.is_visible("#noItem")
    page.fill("#queueSearch", "")
    page.evaluate("""() => {
        const items = document.querySelector(".queue .items");
        items.scrollTop = 380;
        window.held = { items, y: items.scrollTop, search: document.activeElement };
    }""")
    lab.tv.evaluate("advance()")
    page.wait_for_selector('.queue [data-number="2"].playing')
    assert page.evaluate("""held.y > 0 && held.items.isConnected && held.items.scrollTop === held.y &&
        document.activeElement === held.search""")
    assert page.input_value("#minutes") == "30" and page.input_value("#sceneSearch") == "午间"
    page.tap("#locate")
    assert page.evaluate("document.activeElement.matches('.queue .playing')")
    page.wait_for_timeout(350)  # Let the native tap flash fade before capturing the queue.
    page.screenshot(path=folder / "queue.png")
    page.tap('.queue [data-number="5"]')
    page.wait_for_selector(".queue-footer")
    version = lab.get("status")["version"]
    wait(lambda: page.locator("dialog img").evaluate("el => el.naturalWidth > 0"))
    assert lab.get("status")["screen"]["report"]["index"] == 1
    assert lab.get("status")["version"] == version
    page.wait_for_timeout(350)
    page.screenshot(path=folder / "preview.png")
    page.tap(".queue-footer button")
    page.wait_for_selector('.queue [data-number="5"].playing')
    actual = lab.get("status")["screen"]["report"]
    assert actual["id"] == items[4]["id"] and actual["duration"] == items[4]["seconds"]
    assert page.evaluate("held.items.isConnected")
    print("Mobile filter, full-width digits, stable scroll, duplicate durations, preview and jump PASS")
    page.tap('.queue [data-number="8"]')
    command(lab, "pause")
    page.tap(".queue-footer button")
    page.wait_for_selector(".queue-footer [role=alert]")
    assert lab.get("status")["screen"]["report"]["index"] == 4
    page.tap('dialog [data-action=close]')
    page.route("**/api/status*", lambda route: route.abort())
    page.wait_for_selector("#networkNotice")
    page.tap('.queue [data-number="7"]')
    assert page.is_disabled(".queue-footer button")
    page.tap('dialog [data-action=close]')
    page.unroute("**/api/status*")
    page.tap("#retryService")
    page.wait_for_selector("#networkNotice", state="hidden")
    page.wait_for_selector(".queue .playing")
    assert not errors, errors
    page.close()
    print("Concurrent command prevents stale jump, startup and in-session reconnection PASS")


def boundaries(lab, staff):
    def denied(body, expected=409):
        before = lab.get("status")["version"]
        response = staff.post("/api/control", data=body)
        assert response.status == expected, response.status
        assert lab.get("status")["version"] == before

    assert staff.get("/api/catalog?view=media").status == 403
    assert staff.get("/api/catalog?view=scenes").status == 403
    assert staff.get("/api/scenes/0").status == 403
    assert staff.get("/api/agenda?day=2030-01-01").status == 403
    assert "media" not in staff.get("/api/catalog?view=dashboard").json()
    target = jump(lab, 7)
    for key in ("cursor", "version", "id", "index", "slot"):
        denied(dict(target, **{key: target[key] + 1}))
    denied(dict(target, index=True), 400)
    report = command(lab, "shuffle", enabled=1, cursor=target["cursor"])
    target = jump(lab, 21)
    response = staff.post("/api/control", data=target)
    assert response.ok
    new = ack(lab, response.json()["version"])
    assert new["order"] == report["order"] and new["index"] == report["order"][21]
    denied(target)
    command(lab, "exhibit", target="home")
    denied(jump(lab, 0))
    command(lab, "exhibit", target="close")
    command(lab, "switch", id=lab.get("catalog")["standby"], minutes=5, confirm=True)
    denied(jump(lab, 0))
    command(lab, "insert", id=1, minutes=5)
    denied(jump(lab, 0))
    command(lab, "auto")
    lab.tv.route("**/api/report", lambda route: route.abort())
    wait(lambda: not lab.get("status")["screen"]["online"], 12)
    denied(jump(lab, 1))
    lab.tv.unroute("**/api/report")
    wait(lambda: lab.get("status")["screen"]["online"])
    print("Version, cursor, source index, item ID, order slot, shuffle, hall, standby, insert and offline guards PASS")

    data = lab.get("catalog")
    playing = data["scenes"][0]
    old = lab.upload(ROOT / "demo/0.jpg", "独立素材.jpg", "image/jpeg")
    extra = lab.upload(ROOT / "demo/1.jpg", "未编排素材.jpg", "image/jpeg")
    lab.post("scenes", dict(playing, items=[dict(id=old, seconds=90), dict(id=1, seconds=90)]))
    command(lab, "auto")
    current = lab.get("catalog")["scenes"][0]
    lab.post("scenes", dict(current, items=[dict(id=1, seconds=90)]))
    assert staff.get(f"/media/{old}").ok and staff.get(f"/media/{extra}").status == 403
    denied(dict(jump(lab, 0), id=extra))
    command(lab, "auto")
    assert staff.get(f"/media/{old}").status == 403
    print("Operator can preview the playing snapshot, no arbitrary ID or expired snapshot access PASS")


def revalidation(lab):
    local = lab.admin.get("/assets/live.js")
    assert "no-cache" in local.headers["cache-control"]
    assert lab.admin.get("/assets/live.js", headers={"If-None-Match": local.headers["etag"]}).status == 304
    for path in ("/admin", "/api/status", "/media/1", "/thumb/1", "/assets/hall/wordmark.png"):
        assert lab.admin.get(path).headers["cache-control"] == "no-store"
    print("Static asset revalidation, local logo, APIs and protected media no-store PASS")


if __name__ == "__main__":
    lab = Lab(8826)
    try:
        items = setup(lab)
        browser(lab, items)
        boundaries(lab, operator(lab))
        revalidation(lab)
    finally:
        lab.close()
