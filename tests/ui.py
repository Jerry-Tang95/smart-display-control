from support import ROOT, Lab

lab = Lab(8767)
try:
    out = ROOT / "screenshots"
    out.mkdir(exist_ok=True)
    page = lab.browser.new_page(viewport={"width": 1440, "height": 960})
    page.on("pageerror", lambda e: print("JS", e))
    page.goto(lab.url + "/admin")
    page.fill("[name=name]", lab.credentials["name"])
    page.fill("[name=password]", lab.credentials["password"])
    page.click("form button")
    page.wait_for_selector(".cards")
    page.wait_for_timeout(2300)
    page.screenshot(path=out / "dashboard.png", full_page=True)
    for i in (1, 2, 3, 4, 5, 6):
        page.click(f'nav button[data-id="{i}"]')
        page.wait_for_timeout(350)
        page.screenshot(path=out / f"page-{i}.png", full_page=True)
    page.click('nav button[data-id="0"]')
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    page.screenshot(path=out / "mobile.png", full_page=True)
    print("width", page.evaluate("document.documentElement.scrollWidth"))
    lab.tv.screenshot(path=out / "display.png")
    for width, height in [(3840, 2160), (1080, 1920)]:
        lab.tv.set_viewport_size(dict(width=width, height=height))
        rect = lab.tv.locator("img").last.bounding_box()
        assert rect["width"] == width and rect["height"] == height
        assert lab.tv.evaluate("active.style.objectFit") == "contain"
        print("Display", width, height, "PASS")
    lab.tv.set_viewport_size(dict(width=1920, height=1080))
    page.locator('.cards [data-id="2"]').click()
    page.wait_for_selector('.cards .active[data-id="2"]')
    page.wait_for_timeout(500)
    page.screenshot(path=out / "mobile-reception.png", full_page=True)
    lab.tv.screenshot(path=out / "reception.png")
    lab.tv.wait_for_selector("video", timeout=20000)
    lab.tv.wait_for_timeout(1300)
    assert lab.tv.evaluate("active.currentTime") > 0
    lab.tv.screenshot(path=out / "tour.png")
    lab.tv.wait_for_selector('img[src^="/media/4?"]', timeout=15000)
    print("Leadership reception, still to video to still PASS")
finally:
    lab.close()
