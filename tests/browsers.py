"""Employee controls and example directory on multiple engines against a real paired Edge."""

import sys

from acceptance import wait
from hall import admin_page, guest, report
from support import EDGE, Lab


def layout(page, surface):
    for width, height in ((320, 610), (390, 844), (768, 1024), (1366, 850)):
        page.set_viewport_size(dict(width=width, height=height))
        extra = page.evaluate("Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - innerWidth")
        assert extra <= 1, (surface, width, extra)
    page.set_viewport_size(dict(width=390, height=844))


def check(lab, engine):
    options = dict(headless=True)
    kind = engine
    if engine == "edge":
        kind = "chromium"
        options["executable_path"] = EDGE
    browser = getattr(lab.pw, kind).launch(**options)
    print(engine, browser.version, flush=True)
    try:
        phone = browser.new_page(viewport=dict(width=390, height=844), has_touch=True, reduced_motion="reduce")
        errors = []
        phone.on("pageerror", lambda error: errors.append(str(error)))
        phone.set_default_timeout(12000)
        phone.route("**/wordmark.png", lambda route: route.abort())
        phone.goto(lab.url + "/admin")
        phone.wait_for_selector("#login form")
        for name, value in lab.credentials.items():
            phone.fill(f"#login [name={name}]", value)
        phone.click("#login form button")
        phone.wait_for_selector(".queue .playing")
        layout(phone, "console")
        version = lab.get("status")["version"]
        phone.locator(".queue .item").first.click()
        phone.wait_for_selector(".queue-footer")
        phone.click('dialog [data-action="close"]')
        assert lab.get("status")["version"] == version
        phone.click('[data-action="guide"]')
        phone.fill(".he-guide input", "整形外科医生")
        phone.click("[data-guide]")
        report(lab, "doctors")
        phone.click('[data-action="exhibit"][data-id="7"]')
        report(lab, "")
        print(engine, "employee login, preview, doctor guide and return on paired Edge PASS")
        for idx, element in ((1, "#search"), (2, "#sceneFilter"), (3, ".agenda-spans button"),
                             (4, "#checkPlayer"), (5, "[data-action=verifyArchive]"),
                             (6, "#main h1"), (7, "[data-action=uploadMusic]"), (8, "#he-settings")):
            admin_page(phone, idx)
            phone.wait_for_selector(element)
            if idx == 2:
                phone.click('[data-action="editScene"][data-id="1"]')
                phone.wait_for_selector("#bulkSeconds")
                phone.click("[data-action=append]")
                phone.click('.sm-kinds [data-kind=image]')
                phone.locator(".sm-grid .scene-thumb").first.tap()
                wait(lambda: phone.evaluate("document.querySelector('.sm-stage img')?.naturalWidth === 1600"))
                phone.click(".sm-select")
                phone.click(".sm-back")
                layout(phone, "scene media")
                phone.click(".sm-add")
                assert phone.locator("#items .listrow").count() == 4
                phone.click("[data-action=undoList]")
                assert phone.locator("#items .listrow").count() == 3
                phone.click('dialog [data-action="close"]')
            if idx == 3:
                phone.click('[data-day="1"]')
                phone.wait_for_selector(".agenda-spans button")
            if idx == 4:
                phone.click("#checkPlayer")
                phone.wait_for_selector(".check-metrics")
            layout(phone, idx)
        print(engine, "nine admin sections, four widths, scene editor, agenda and preflight PASS")
        phone.goto(lab.url + "/assets/hall/index.html")
        guest(phone, "find")
        phone.wait_for_selector(".gf-result")
        layout(phone, "directory")
        search = phone.locator(".gf-search input")
        search.fill("形态 颏成型")
        wait(lambda: phone.locator(".gf-result").count() == 1)
        phone.locator(".gf-result").click()
        phone.wait_for_selector(".g-detail h1")
        guest(phone, "back")
        assert search.input_value() == "形态 颏成型"
        assert not errors, errors
        print(engine, "guest sample, search, detail and preserved results without JS errors PASS")
    finally:
        browser.close()


if __name__ == "__main__":
    test = Lab(8833)
    try:
        for name in sys.argv[1:] or ("edge", "firefox", "webkit"):
            check(test, name)
    finally:
        test.close()
