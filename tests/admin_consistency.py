"""Concurrent office and operator workflows, only in a disposable player."""
from secrets import token_hex

from acceptance import ack, login, wait
from support import Lab


def nav(page, index):
    page.locator(f'#nav [data-id="{index}"]').click()
    page.locator(f'#nav .selected[data-id="{index}"]').wait_for()


def plan_race(lab, page):
    lab.post("schedules", dict(
        name="原计划", scene=3, priority=1, first="2025-01-01", last="2099-01-01",
        start="00:00", end="00:00", days="0123456", enabled=0, special=0,
    ))
    nav(page, 3)
    original = lab.get("catalog")["plans"][0]
    pid = original["id"]
    page.locator(f'[data-action=editPlan][data-id="{pid}"]').click()
    # A second administrator edits the same record while the first form is still open.
    lab.post("schedules", dict(original, name="新计划", scene=4))
    updated = lab.get("catalog")["plans"][0]
    with page.expect_response(lab.url + "/api/schedules") as response:
        page.locator("dialog form > button.primary").click()
    assert response.value.status == 409 and page.locator("dialog").is_visible()
    page.locator("dialog [data-action=close]").click()
    with page.expect_response(lab.url + "/api/schedules") as response:
        page.locator("[data-action=togglePlan]").click()
    assert response.value.status == 409
    with page.expect_response(lambda r: r.request.method == "DELETE") as response:
        page.locator("[data-action=deletePlan]").click()
    assert response.value.status == 409
    old_form = {k: v for k, v in original.items() if k != "revision"}
    assert lab.admin.post("/api/schedules", data=old_form).status == 409
    assert lab.get("catalog")["plans"][0] == updated
    assert lab.get("status")["state"]["scene"]["id"] == 1

    nav(page, 3)
    page.locator(".listrow h3").filter(has_text="新计划").wait_for()
    with page.expect_response(lab.url + "/api/schedules") as response:
        page.locator("[data-action=togglePlan]").click()
    assert response.value.ok
    assert response.value.request.post_data_json == dict(id=pid, enabled=1, revision=updated["revision"])
    assert lab.get("status")["state"]["scene"]["id"] == 4
    page.locator("[data-action=togglePlan]").filter(has_text="关闭").wait_for()
    page.locator("[data-action=deletePlan]").click()
    wait(lambda: not lab.get("catalog")["plans"])
    page.locator("[data-action=deletePlan]").wait_for(state="detached")
    print("Concurrent edit, toggle, delete and versionless plan rejected, fresh toggle PASS")


def stale_scene(lab, page):
    operator = dict(name=token_hex(6), password=token_hex(16))
    lab.post("users", dict(**operator, role="operator"))
    phone = lab.browser.new_page(viewport={"width": 390, "height": 844}, has_touch=True)
    phone.set_default_timeout(7000)
    phone.goto(lab.url + "/admin")
    phone.fill("[name=name]", operator["name"])
    phone.fill("[name=password]", operator["password"])
    phone.click("form button")
    card = phone.locator('.cards [data-id="2"]')
    card.wait_for()
    assert not phone.locator(".play-actions [data-action=switch]").count()
    assert card.locator("img").get_attribute("src") == "/thumb/2"
    phone.select_option("#minutes", "5")
    # Hold the phone between polls and leave the desktop's scene list open.
    phone.evaluate("clearInterval(refreshTimer)")
    nav(page, 2)
    scene = lab.get("catalog")["scenes"][1]
    initial = lab.get("status")["state"]["version"]
    lab.post("scenes", dict(scene, name="替换封面", items=list(reversed(scene["items"]))))
    for browser, button in ((phone, card), (page, page.locator('[data-action=switch][data-id="2"]'))):
        with browser.expect_response(lab.url + "/api/control") as response:
            button.click()
        assert response.value.status == 409
        assert response.value.request.post_data_json["revision"] == scene["revision"]
    assert lab.get("status")["state"]["version"] == initial
    phone.evaluate("refreshTimer = setInterval(refresh, 650)")
    card.filter(has_text="替换封面").wait_for()
    assert card.locator("img").get_attribute("src") == "/thumb/4"
    assert phone.locator("#minutes").input_value() == "5"
    with phone.expect_response(lab.url + "/api/control") as response:
        card.tap()
    assert response.value.ok
    assert ack(lab, response.value.json()["version"])["id"] == 4
    with phone.expect_response(lab.url + "/api/control") as response:
        phone.tap("[data-action=auto]")
    assert ack(lab, response.value.json()["version"])["id"] == 1

    nav(page, 0)
    standby = page.locator(".play-actions [data-action=switch]")
    standby.wait_for()
    page.evaluate("clearInterval(refreshTimer)")
    lab.post("settings", dict(name="演示屏", volume=80, default=1, standby=6))
    with page.expect_response(lab.url + "/api/control") as response:
        standby.click()
    assert response.value.status == 409
    page.evaluate("refreshTimer = setInterval(refresh, 650)")
    page.locator('.play-actions [data-id="6"]').wait_for()
    phone.locator('.cards [data-id="6"]').wait_for(state="detached")
    phone.locator('.cards [data-id="7"]').wait_for()
    phone.close()
    print("Stale phone and scene editor, live operator refresh and standby reassignment PASS")


def insert_without_music(lab, page):
    assert not lab.get("catalog")["music"]
    nav(page, 1)
    initial = lab.get("status")["state"]["version"]
    button = page.locator('[data-action=insert][data-id="1"]')
    button.click()
    assert page.locator("dialog [name=minutes]").input_value() == "15"
    assert page.locator("dialog [name=music_id]").input_value() == "0"
    page.locator("dialog [data-action=close]").click()
    assert lab.get("status")["state"]["version"] == initial
    button.click()
    page.select_option("dialog [name=minutes]", "5")
    with page.expect_response(lab.url + "/api/control") as response:
        page.get_by_role("button", name="立即播放").click()
    assert ack(lab, response.value.json()["version"])["id"] == 1
    current = lab.get("status")
    assert current["state"]["manual"]["insert"]
    assert 280 < current["state"]["manual"]["until"] - current["now"] <= 300
    print("Empty music library still offers cancel and timed insertion PASS")


def fallback(lab, page):
    nav(page, 0)
    page.locator(".queue .playing").wait_for()
    lab.tv.route("**/media/**", lambda route: route.abort())
    try:
        version = lab.post("control", dict(action="insert", id=2, minutes=5))["version"]
        assert ack(lab, version)["fallback"]
        page.locator(".monitor").filter(has_text="故障保底").wait_for()
        assert page.locator(".queue .item").count() == 1
        assert not page.locator(".monitor .preview img, .queue .playing, .cards .active").count()
        assert not page.locator("#times").inner_text()
    finally:
        lab.tv.unroute("**/media/**")
    version = lab.post("control", dict(action="auto"))["version"]
    assert not ack(lab, version).get("fallback")
    page.locator(".queue .playing").wait_for()
    page.locator(".monitor .preview img").wait_for()
    print("Player fallback clears live thumbnail and queue indicator, normal playback restores both PASS")


if __name__ == "__main__":
    lab = Lab(8812)
    try:
        page = login(lab)
        page.set_default_timeout(7000)
        page.on("dialog", lambda dialog: dialog.accept())
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        plan_race(lab, page)
        stale_scene(lab, page)
        insert_without_music(lab, page)
        fallback(lab, page)
        assert not errors, errors
    finally:
        lab.close()
