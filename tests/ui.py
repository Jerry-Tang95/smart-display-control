"""Capture synthetic screens only, keeping credentials and real assets out of documentation."""

from acceptance import wait
from support import Lab

lab = Lab(8767)
try:
    out = lab.data / "screenshots"
    out.mkdir(exist_ok=True)
    page = lab.browser.new_page(viewport={"width": 1440, "height": 960})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    lab.tv.on("pageerror", lambda e: errors.append(str(e)))

    def capture(name, full=True):
        page.screenshot(path=out / name, full_page=full, style="#profile { visibility:hidden !important; }")

    page.goto(lab.url + "/admin")
    page.fill("[name=name]", lab.credentials["name"])
    page.fill("[name=password]", lab.credentials["password"])
    page.click("form button")
    page.wait_for_selector(".cards")
    page.wait_for_timeout(2300)
    page.wait_for_selector(".hall-controls [data-action=guide]")
    capture("dashboard.png")
    for i in range(1, 9):
        page.click(f'nav button[data-id="{i}"]')
        page.wait_for_timeout(350)
        # Account and operation history views have no place in customer examples.
        if i not in (4, 5, 6):
            capture(f"page-{i}.png")
    page.click('nav button[data-id="0"]')
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    capture("mobile.png")
    page.locator("[data-action=guide]").click()
    page.locator(".he-guide [name=kind]").select_option("doctors")
    assert page.locator("[data-guide]").count() == 4
    capture("phone-guide.png", full=False)
    page.locator("dialog [data-action=close]").click()
    print("Desktop admin, mobile control and four doctor examples PASS")
    assert lab.tv.locator("#welcomeMark").is_visible()
    lab.tv.screenshot(path=out / "display.png")
    for width, height in [(3840, 2160), (1080, 1920)]:
        lab.tv.set_viewport_size(dict(width=width, height=height))
        rect = lab.tv.evaluate("() => active.getBoundingClientRect().toJSON()")
        assert rect["width"] == width and rect["height"] == height
        assert lab.tv.evaluate("active.style.objectFit") == "contain"
        if height > width:
            wait(lambda: lab.tv.evaluate("getComputedStyle(active).content.includes('/portrait/')"))
            lab.tv.wait_for_timeout(300)
            lab.tv.screenshot(path=out / "portrait.png")
        else:
            assert lab.tv.evaluate("getComputedStyle(active).content") == "normal"
        print("Display", width, height, "PASS")
    lab.tv.set_viewport_size(dict(width=1920, height=1080))
    assert lab.tv.evaluate("getComputedStyle(active).content") == "normal"
    page.locator('.cards [data-id="2"]').click()
    page.wait_for_selector('.cards .active[data-id="2"]')
    page.wait_for_timeout(500)
    capture("mobile-reception.png")
    assert lab.tv.locator("#touchEntry").is_hidden()
    lab.tv.screenshot(path=out / "reception.png")
    lab.tv.wait_for_selector("video", timeout=20000)
    lab.tv.wait_for_timeout(1300)
    assert lab.tv.evaluate("active.currentTime") > 0
    assert lab.tv.locator("#welcomeMark").is_visible()
    lab.tv.screenshot(path=out / "tour.png")
    lab.tv.wait_for_selector('img[src^="/media/4?"]', timeout=15000)
    assert not errors, errors
    print("Leadership reception, still to video to still PASS")
finally:
    lab.close()
