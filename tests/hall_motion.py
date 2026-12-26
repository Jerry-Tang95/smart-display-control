"""Edge checks for interactive previews, interruptible motion and content navigation.

Only synthetic built-in media is shown, without opening the machine's camera.
"""

from playwright.sync_api import sync_playwright

from hall_layout import drag, tap
from support import EDGE, ROOT

STUDIO = (ROOT / "web/hall/index.html").as_uri() + "#studio"
DIAL = ".gm-dial"


def sample(browser, *, reduce=False, missing_model=False):
    page = browser.new_page(
        has_touch=True,
        viewport={"width": 1366, "height": 768},
        reduced_motion="reduce" if reduce else "no-preference",
    )
    errors = []
    page.set_default_timeout(10000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda req: errors.append("external request") if not req.url.startswith("file:") else None)
    if missing_model:
        page.route("**/model.js", lambda route: route.abort())
    page.add_init_script("""
        window.cameraCalls = 0;
        if (navigator.mediaDevices) {
          navigator.mediaDevices.getUserMedia = async () => {
            window.cameraCalls++;
            throw new Error("Unexpected capture");
          };
        }
    """)
    page.goto(STUDIO)
    page.wait_for_selector(DIAL)
    return page, errors


def close(page, errors):
    assert not page.evaluate("window.cameraCalls")
    assert not errors, errors
    page.close()


def selected(page, key):
    page.wait_for_selector(f'.gm-stage[data-preview="{key}"]:not([data-moving])')
    assert page.locator(".gm-selected").get_attribute("data-g") == key
    assert page.locator(".gm-plate:visible").count() == 1


def point(page, selector, x=0.5, y=0.5):
    rect = page.locator(selector).first.bounding_box()
    return rect["x"] + x * rect["width"], rect["y"] + y * rect["height"]


def press(page, selector=DIAL, x=0.5, y=0.5):
    page.mouse.move(*point(page, selector, x, y))
    page.mouse.down()


def move(page, x, y, selector=DIAL):
    page.mouse.move(*point(page, selector, x, y), steps=5)


def motion(page):
    return page.locator(".gm-stage").get_attribute("data-preview")


def scrub(browser):
    page, errors = sample(browser)
    selected(page, "model")
    canvas = page.locator(".gm-ready canvas")
    canvas.wait_for()
    assert canvas.get_attribute("data-renderer") == "webgl"
    before = canvas.screenshot(animations="disabled")
    press(page)
    move(page, 0.5, 0.18)
    assert before != canvas.screenshot(animations="disabled")
    page.mouse.up()
    selected(page, "model")

    # At half travel two opaque plates share one edge, never a double exposure.
    press(page, DIAL, 0.76)
    move(page, 0.42, 0.5)
    assert page.locator(".gm-seam").is_visible()
    plates = page.locator(".gm-plate:visible")
    assert plates.count() == 2
    assert plates.evaluate_all("els=>els.every(e=>e.style.clipPath.includes('inset')&&getComputedStyle(e).opacity==='1')")
    move(page, 0.12, 0.5)
    assert motion(page) == "mirror"
    move(page, 0.75, 0.5)
    assert motion(page) == "model"
    page.mouse.up()
    selected(page, "model")
    # Advance a quarter-turn, crossing the +/- pi seam, then roll back.
    press(page, DIAL, 0.50, 0.04)
    for x, y in ((0.18, 0.18), (0.04, 0.5), (0.06, 0.59)):
        move(page, x, y)
    page.wait_for_timeout(170)
    page.mouse.up()
    selected(page, "mirror")
    for key, selector, prop in (
        ("mirror", ".gm-smile .side1", "clipPath"),
        ("light", ".gm-whorl", "transform"),
        ("browse", ".gm-album .g-photo", "transform"),
    ):
        selected(page, key)
        el = page.locator(selector).first
        initial = el.evaluate("(el,p)=>el.style[p]", prop)
        press(page)
        move(page, 0.5, 0.78)
        assert el.evaluate("(el,p)=>el.style[p]", prop) != initial
        page.mouse.up()
        selected(page, key)
        assert el.evaluate("(el,p)=>el.style[p]", prop) == initial
        page.keyboard.press("ArrowRight")
    selected(page, "model")

    # Grab a moving rim without jumping to a stale target. In-flight work must
    # also be cancelled if the OS switches to reduced motion during the gesture.
    page.keyboard.press("ArrowRight")
    page.wait_for_selector(".gm-stage[data-moving]")
    press(page)
    move(page, 0.35, 0.51)
    assert not page.locator(".gm-stage[data-moving]").count()
    frozen = page.locator(".gm-graduations").get_attribute("style")
    page.wait_for_timeout(120)
    assert page.locator(".gm-graduations").get_attribute("style") == frozen
    page.mouse.up()
    page.evaluate("""() => {
      const setting = matchMedia('(prefers-reduced-motion: reduce)');
      setting.addEventListener('change', () => {
        window.stoppedOnChange = !document.querySelector('.gm-stage[data-moving]');
      }, {once:true});
    }""")
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function("typeof window.stoppedOnChange === 'boolean'")
    assert page.evaluate("window.stoppedOnChange")
    assert page.locator(".gm-plate:visible").count() == 1
    canvas.evaluate("c=>c.getContext('webgl').getExtension('WEBGL_lose_context').loseContext()")
    page.wait_for_selector('.gm-bust canvas[data-renderer="cpu"]', state="attached")
    close(page, errors)
    print("Dial rotation, live reversal, four vertical previews, interruption and renderer recovery PASS")


def routes(browser):
    page, errors = sample(browser, reduce=True)
    selected(page, "model")
    page.wait_for_selector('.gm-bust canvas[data-renderer="cpu"]')
    drag(page, DIAL, [[(0.77, 0.5)], [(0.52, 0.48)], [(0.12, 0.49)]])
    selected(page, "mirror")
    tap(page, "startStudio")
    assert page.locator(".g-mirror").count() == 1
    tap(page, "back")
    selected(page, "mirror")
    tap(page, "previewNext")
    selected(page, "light")
    page.touchscreen.tap(*point(page, DIAL))
    assert page.locator(".g-light").count() == 1
    tap(page, "back")
    selected(page, "light")

    # Aborted OS touch, two fingers, and a drag that starts off the artwork.
    cdp = page.context.new_cdp_session(page)
    for event, x in [("touchStart", 0.76), ("touchMove", 0.12), ("touchCancel", None)]:
        points = []
        if x is not None:
            u, v = point(page, DIAL, x, 0.5)
            points = [dict(x=u, y=v, id=1)]
        cdp.send("Input.dispatchTouchEvent", dict(type=event, touchPoints=points))
    cdp.detach()
    selected(page, "light")
    drag(page, DIAL, [[(0.45, 0.5), (0.55, 0.5)], [(0.4, 0.5), (0.6, 0.5)]])
    selected(page, "light")
    assert not page.locator(".gm-stage[data-moving],.gm-dragging").count()
    tap(page, "previewPrev")
    selected(page, "mirror")
    page.keyboard.press("ArrowLeft")
    selected(page, "model")
    page.keyboard.press("ArrowLeft")
    selected(page, "browse")
    assert not page.evaluate("document.querySelector('.g-studio').getAnimations({subtree:true}).length")
    for key, selector in (("model", ".g-model"), ("mirror", ".g-mirror"), ("light", ".g-light"), ("browse", ".g-browse")):
        tap(page, key)
        page.wait_for_selector(selector)
        tap(page, "back")
        selected(page, key)
    tap(page, "finish", "studio")
    selected(page, "model")
    close(page, errors)
    print("Tap, touch, cancel, two fingers, keyboard, four direct entries, restore and reset PASS")


def fallback(browser):
    page, errors = sample(browser, missing_model=True)
    page.wait_for_selector(".gm-bust canvas[hidden]", state="attached")
    assert page.locator(".gm-bust .g-photo").is_visible()
    assert "轻触" in page.locator(".gm-help output").inner_text()
    tap(page, "mirror")
    assert page.locator(".g-mirror .g-poses").is_visible()
    assert page.locator(".g-feed").is_hidden()
    assert not page.locator(".g-feed").evaluate("e=>e.getAnimations().length")
    tap(page, "back")
    selected(page, "mirror")
    page.keyboard.press("ArrowRight")
    tap(page, "finish")
    page.wait_for_selector(".gx-scene")
    assert not page.locator(".g-studio,.g-feed").count()
    tap(page, "studio")
    selected(page, "model")
    page.wait_for_selector(".gm-bust canvas[hidden]", state="attached")
    page.wait_for_function("!document.querySelector('.g-studio').getAnimations({subtree:true}).length")
    assert not page.locator(".gm-stage[data-moving]").count()
    close(page, errors)
    print("Missing 3D assets, static fallback, mirror privacy, exit mid-turn and fresh visit PASS")


def layouts(browser):
    page, errors = sample(browser, reduce=True)
    for w, h in ((320, 568), (568, 320), (390, 844), (844, 390), (768, 1024), (1080, 1920),
                 (1024, 768), (1366, 768), (1920, 1080), (3840, 2160)):
        page.set_viewport_size(dict(width=w, height=h))
        for _ in range(4):
            issues = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              const bad = ['.g-main','.g-studio','.gm-copy','.gm-stage'].filter(s=>{
                const el=q(s);
                return el.scrollWidth>el.clientWidth+2 || el.scrollHeight>el.clientHeight+2;
              });
              for (const el of document.querySelectorAll('.g-studio button')) {
                const r=el.getBoundingClientRect();
                if (r.height<43.99 || r.width<43.99 || r.top<q('.g-top').getBoundingClientRect().bottom-1 ||
                    r.bottom>q('.g-nav').getBoundingClientRect().top+1 || r.left<0 || r.right>innerWidth+1 ||
                    !el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))) bad.push(el.dataset.g);
              }
              return bad;
            }""")
            assert not issues, (w, h, motion(page), issues)
            page.keyboard.press("ArrowRight")
    close(page, errors)
    print("Four previews, ten screen sizes, unobstructed 44 px targets and no scroll PASS")


def navigation(browser):
    page, errors = sample(browser)
    tap(page, "home")
    # A partial swipe previews the destination without committing the chapter.
    press(page, ".gx-scene", 0.94, 0.36)
    move(page, 0.65, 0.36, ".gx-scene")
    assert page.locator(".gx-peek strong").inner_text() == "立体观察"
    assert page.locator(".gx-chapter0").count() == 1
    move(page, 0.928, 0.36, ".gx-scene")
    page.mouse.up()
    page.wait_for_selector(".gx-peek", state="detached")
    assert page.locator(".gx-chapter0").count() == 1
    tap(page, "hospital")
    press(page, ".g-story", 0.55, 0.21)
    move(page, 0.32, 0.21, ".g-story")
    assert page.locator(".gx-peek strong").inner_text() == "医院沿革"
    move(page, 0.83, 0.21, ".g-story")
    label = page.locator(".gx-peek strong").inner_text()
    assert label != "医院沿革"
    page.mouse.up()
    assert page.locator(".g-story h1").inner_text() == label

    tap(page, "cases")
    card = '.g-card[data-g="detail:2"]'
    page.locator(card).wait_for()
    press(page, card)
    move(page, 0.34, 0.5, ".g-tiles")
    assert page.locator(".gx-incoming[inert]").count() == 1
    assert not page.locator(".gx-incoming [data-g],.gx-incoming video").count()
    labels = page.locator(".gx-incoming h2").all_text_contents()
    assert len(labels) == 4
    page.mouse.up()
    assert page.locator(".gx-outgoing[inert]").count() == 1
    assert page.locator(".g-tiles > button h2").all_text_contents() == labels
    page.wait_for_selector(".gx-sliding", state="detached")
    assert not page.locator(".gx-outgoing").count()
    press(page, '.g-card[data-g="detail:4"]')
    page.mouse.move(*point(page, ".g-card", 0.63, 0.5), steps=4)
    page.mouse.up()
    page.wait_for_selector(".gx-incoming", state="detached")
    assert page.locator(".g-tiles h2").all_text_contents() == labels
    tap(page, "group:-1")

    for name in ("cases", "doctors", "projects"):
        tap(page, name)
        tap(page, "detail:0")
        page.wait_for_function("""document.querySelector('.g-viewport')?.getAnimations().some(a=>a.id==='hall-focus')""")
        tap(page, "back")
        page.wait_for_function("""document.querySelector('[data-g="detail:0"]')?.getAnimations().some(a=>a.id==='hall-focus')""")
        assert page.locator('.g-dock[aria-current="page"]').get_attribute("data-g") == name
    tap(page, "faceMap")
    page.locator(".g-map-results .g-project").first.tap()
    tap(page, "back")
    assert page.locator(".g-map").count()
    tap(page, "projects")
    page.set_viewport_size(dict(width=390, height=720))
    project_list = page.locator(".g-projects")
    project_list.evaluate("el=>{el.scrollTop=el.scrollHeight}")
    scroll = project_list.evaluate("el=>el.scrollTop")
    assert scroll > 0
    page.locator(".g-projects .g-project").last.tap()
    tap(page, "back")
    assert abs(project_list.evaluate("el=>el.scrollTop") - scroll) <= 1
    page.set_viewport_size(dict(width=1366, height=768))
    page.emulate_media(reduced_motion="reduce")
    tap(page, "cases", "detail:0")
    assert not page.locator(".g-viewport").evaluate("e=>e.getAnimations().length")
    tap(page, "back", "filter:jaw", "jawGroup:genioplasty")
    assert not page.locator(".g-pager").count()
    drag(page, ".g-card", [[(0.73, 0.4)], [(0.47, 0.4)], [(0.1, 0.39)]])
    assert not page.locator(".gx-incoming,.gx-sliding,.g-detail").count()
    close(page, errors)
    print("Chapter and story peeks, live page preview, partial cancel, card and map round trips PASS")


if __name__ == "__main__":
    with sync_playwright() as pw:
        gpu = pw.chromium.launch(executable_path=EDGE, args=["--enable-unsafe-swiftshader"], headless=True)
        scrub(gpu)
        gpu.close()
        cpu = pw.chromium.launch(executable_path=EDGE, args=["--disable-webgl"], headless=True)
        routes(cpu)
        fallback(cpu)
        layouts(cpu)
        navigation(cpu)
        cpu.close()
