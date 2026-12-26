"""Edge touch gestures, physical layout and WebGL-independent 3D checks."""

import io

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright

from support import EDGE, ROOT


def tap(page, *commands):
    for cmd in commands:
        page.locator(f'[data-g="{cmd}"]').first.tap()


def drag(page, surface, points):
    rect = page.locator(surface).bounding_box()
    cdp = page.context.new_cdp_session(page)
    for index, pos in enumerate(points):
        event = "touchStart" if not index else "touchMove"
        cdp.send(
            "Input.dispatchTouchEvent",
            dict(
                type=event,
                touchPoints=[
                    dict(x=rect["x"] + rect["width"] * x, y=rect["y"] + rect["height"] * y, id=i)
                    for i, (x, y) in enumerate(pos)
                ],
            ),
        )
        page.wait_for_timeout(45)
    cdp.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    cdp.detach()
    page.wait_for_timeout(180)


def variant(browser, size=(1440, 900)):
    page = browser.new_page(
        viewport=dict(zip(("width", "height"), size)), has_touch=True, reduced_motion="reduce"
    )
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto((ROOT / "web/hall/index.html").as_uri())
    return page, errors


def models(browser, engine):
    page, errors = variant(browser)
    tap(page, "model")
    canvas = page.locator(f'.g-model canvas[data-renderer="{engine}"]')
    canvas.wait_for()

    def frame():
        page.wait_for_timeout(130)
        # Analysis only. Screenshots contain the public 3D model, no camera image.
        image = Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")
        assert sum(ImageStat.Stat(image).mean) > 110
        return image

    def changed(previous):
        difference = ImageChops.difference(previous, frame())
        assert sum(ImageStat.Stat(difference).mean) > 1.0

    before = frame()
    drag(page, ".g-model canvas", [[(0.4, 0.48)], [(0.5, 0.5)], [(0.68, 0.52)]])
    changed(before)
    tap(page, "front")
    before = frame()
    drag(
        page,
        ".g-model canvas",
        [[(0.42, 0.5), (0.58, 0.5)], [(0.39, 0.5), (0.61, 0.5)], [(0.34, 0.5), (0.66, 0.5)]],
    )
    changed(before)
    assert page.evaluate("visualViewport.scale") == 1
    tap(page, "reset", "jade")
    changed(before)
    for key in ("cheek", "upper", "lower"):
        tap(page, "part:" + key)
        assert page.locator(".g-opacity").is_visible()
        changed(before)
    before = frame()
    page.locator(".g-opacity input").press("Home")
    changed(before)
    if engine == "webgl":
        canvas.evaluate("c=>c.getContext('webgl').getExtension('WEBGL_lose_context').loseContext()")
        page.wait_for_selector('.g-model canvas[data-renderer="cpu"]')
    tap(page, "departmentCases")
    assert page.locator(".g-filter [aria-pressed=true]").inner_text() == "颌面外科"
    assert not errors, errors
    page.close()
    print(engine, "render, rotation, pinch, material, anatomy and opacity PASS")


def touch(browser):
    page, errors = variant(browser)
    drag(page, ".g-hero", [[(0.72, 0.5)], [(0.64, 0.5)], [(0.48, 0.52)], [(0.33, 0.52)]])
    assert "立体观察" in page.locator(".g-hero h1").inner_text()
    tap(page, "cases")
    drag(page, ".g-tiles", [[(0.63, 0.52)], [(0.54, 0.53)], [(0.46, 0.55)]])
    assert page.locator(".g-card").first.get_attribute("data-g") == "detail:4"
    tap(page, "detail:4")
    drag(page, ".g-split input", [[(0.5, 0.4)], [(0.58, 0.4)], [(0.77, 0.4)]])
    assert int(page.locator(".g-split input").input_value()) > 69
    tap(page, "media:1")
    drag(
        page,
        ".g-one .g-frame",
        [[(0.42, 0.5), (0.58, 0.5)], [(0.35, 0.5), (0.65, 0.5)], [(0.24, 0.5), (0.76, 0.5)]],
    )
    assert page.locator(".g-one .g-frame.zoom").count() == 1
    image = page.locator(".g-frame.zoom .g-photo")
    original = image.evaluate("e=>e.style.transform")
    drag(page, ".g-frame.zoom", [[(0.25, 0.5)], [(0.32, 0.5)], [(0.46, 0.51)]])
    assert original != image.evaluate("e=>e.style.transform")
    tap(page, "zoom")
    assert not page.locator(".g-frame.zoom").count()
    assert not errors, errors
    page.close()
    print("Swiping, touch comparison, photo pinch and panning PASS")


def layout(browser):
    page, errors = variant(browser)
    for w, h in (
        (320, 568),
        (390, 844),
        (768, 1024),
        (1080, 1920),
        (1024, 768),
        (1366, 768),
        (1920, 1080),
        (3840, 2160),
    ):
        page.set_viewport_size(dict(width=w, height=h))
        for key in (
            "home",
            "cases",
            "detail:0",
            "mode:split",
            "projects",
            "faceMap",
            "doctors",
            "detail:1",
            "hospital",
            "studio",
            "browse",
            "album:doctors",
            "studio",
            "mirror",
            "studio",
            "light",
            "list",
        ):
            tap(page, key)
            issues = page.evaluate("""()=>{
              const selectors=['#hall','.g-shell','.g-top','.g-main','.g-nav','.g-gallery','.g-detail',
                '.g-map','.g-workshop','.g-list','.g-projects','.g-studio','.g-heading','.g-book'];
              return selectors.filter(s=>{
                const el=document.querySelector(s);
                return el&&el.scrollWidth>el.clientWidth+2
              });
            }""")
            assert not issues, (w, h, key, issues)
            assert page.locator(".g-dock").count() == 5
        print(w, h, "layout PASS")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        for mode in ("cpu", "webgl"):
            args = ["--disable-webgl"] if mode == "cpu" else ["--enable-unsafe-swiftshader"]
            app = pw.chromium.launch(executable_path=EDGE, args=args, headless=True)
            models(app, mode)
            if mode == "cpu":
                touch(app)
                layout(app)
            app.close()
