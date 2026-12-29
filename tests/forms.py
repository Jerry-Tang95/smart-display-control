import re
import sys
from datetime import datetime

from acceptance import login, wait
from support import ROOT, Lab

sys.path.insert(0, str(ROOT))
from scheduler import CST


def forms(lab):
    page = login(lab)
    heading = (ROOT / "portable/Player.md").read_text(encoding="utf-8-sig").splitlines()[0]
    version = re.search(r"\bv\d+\.\d+\.\d+\b", heading)[0]
    edition = "光影展厅 " + version
    assert page.title() == f"广大医院 · {edition} · 播控中心"
    assert page.locator("#sidebar .brand small").inner_text() == edition
    assert lab.admin.get("/").body() == lab.admin.get("/admin").body()
    page.set_default_timeout(3500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())

    def click(action, mid=None):
        selector = f'[data-action="{action}"]'
        if mid is not None:
            selector += f'[data-id="{mid}"]'
        page.locator(selector).first.click()

    def save():
        page.locator("dialog form > button.primary").click()
        page.wait_for_selector("dialog", state="hidden")

    click("nav", 2)
    click("copy", 2)
    page.fill("dialog [name=name]", "测试复制")
    click("down", 0)
    page.locator("dialog #items input").first.fill("12")
    # Hold only the first read after saving. Users must not see a stale list
    # while the saved scene is already available on the server.
    page.evaluate("""() => {
        const original = window.fetch;
        window.fetch = async (...args) => {
            if (args[0] === "/api/catalog?view=scenes") {
                window.fetch = original;
                await new Promise(resolve => window.resumeRead = resolve);
            }
            return original(...args);
        };
    }""")
    page.locator("dialog form > button.primary").click()
    wait(lambda: page.evaluate("typeof window.resumeRead === 'function'"))
    assert page.locator("dialog[open] form[inert]").count() == 1
    page.keyboard.press("Escape")
    assert page.locator("dialog").is_visible()
    page.evaluate("window.resumeRead()")
    page.wait_for_selector("dialog", state="hidden")
    assert page.get_by_text("测试复制", exact=True).first.is_visible()
    print("Delayed catalogue refresh, duplicate-save guard and immediate post-save actions PASS")
    scene = lab.get("catalog")["scenes"][-1]
    assert scene["name"] == "测试复制"
    assert [item["id"] for item in scene["items"]] == [5, 2, 4]
    assert scene["items"][1]["seconds"] == 12
    click("previewScene", scene["id"])
    page.wait_for_selector("dialog video")
    page.click("dialog [data-action=following]")
    click("close")
    click("editScene", scene["id"])
    page.uncheck("dialog [name=enabled]")
    save()
    assert not lab.get("catalog")["scenes"][-1]["enabled"]
    print("Create, copy, preview, reorder, duration, disable PASS")
    click("nav", 3)
    click("editPlan", 0)
    page.fill("dialog [name=name]", "测试计划")
    page.select_option("dialog [name=scene]", "2")
    page.fill("dialog [name=start]", "00:00")
    page.fill("dialog [name=end]", "23:59")
    click("once")
    save()
    assert lab.get("status")["state"]["scene"]["id"] == 2
    click("togglePlan")
    wait(lambda: lab.get("status")["state"]["scene"]["id"] == 1)
    click("deletePlan")
    wait(lambda: not lab.get("catalog")["plans"])
    print("Plan create, activate, disable, delete PASS")
    click("nav", 5)
    click("account", 0)
    page.fill("dialog [name=name]", "测试员")
    page.fill("dialog [name=password]", "AccountTest" + str(datetime.now(CST).timestamp()))
    save()
    assert len(lab.get("catalog")["users"]) == 2
    page.fill("main [name=volume]", "75")
    page.locator("main form button").click()
    wait(lambda: lab.get("status")["state"]["master"] == 75)
    print("Accounts, settings PASS")
    click("nav", 1)
    click("metadata", 1)
    page.fill("dialog [name=name]", "<script>alert(1)</script>")
    page.fill("dialog [name=category]", "公开")
    page.fill("dialog [name=tags]", "文档")
    save()
    page.fill("#search", "文档")
    assert page.locator(".tiles article").count() == 1
    assert page.locator(".tiles h3").inner_text() == "<script>alert(1)</script>"
    print("Metadata, filter, text escaping PASS")
    click("nav", 0)
    click("switch", 7)
    wait(lambda: lab.get("status")["screen"]["report"]["scene"] == "待机模式")
    click("auto")
    wait(lambda: lab.get("status")["screen"]["report"]["scene"] == "日常营业")
    print("Standby confirmation PASS")
    for width in (320, 390, 768, 1024, 1366):
        page.set_viewport_size(dict(width=width, height=800))
        for p in range(9):
            if width <= 980:
                page.click("#menu")
            click("nav", p)
            page.wait_for_timeout(150)
            actual = page.evaluate("document.documentElement.scrollWidth")
            assert actual <= width, (width, p, actual)
    print("Layout sweep complete")
    # Expired sessions still require exactly one new form, even if several
    # in-flight requests discover the expiry together.
    page.evaluate("clearInterval(refreshTimer); performance.clearResourceTimings()")
    page.context.clear_cookies()
    page.evaluate("Promise.allSettled([api('status'),api('catalog'),api('status')])")
    page.locator("#login form").wait_for()
    assert page.locator("#login .edition").inner_text() == edition
    print("Admin tab title, sidebar and signed-out label match the player release PASS")
    assert page.evaluate("performance.getEntriesByName(location.origin + '/api/setup').length") == 1
    print("Single initial login and concurrent session expiry PASS")
    assert not errors, errors


if __name__ == "__main__":
    lab = Lab(8771)
    try:
        forms(lab)
    finally:
        lab.close()
