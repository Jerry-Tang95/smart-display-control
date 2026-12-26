"""Air album controls in headless Edge, with touch and synthetic hand coordinates."""

from hall_camera import VIRTUAL_CAMERA, click, stopped
from hall_layout import drag
from support import Lab

# hall_camera.py covers the actual local inference worker. Here we use known
# coordinates to exercise every dwell target, including stale and missing hands.
TRACKER = r"""
window.Worker = class {
    constructor() { labCamera.workers++; }
    postMessage({kind,frame}) {
        frame?.close();
        const hand = labCamera.hand;
        if (kind || hand) this.onmessage({data:kind ? {ready:true} : hand});
    }
    terminate() { labCamera.workers--; }
};
labCamera.hand={count:0};
"""


def point(page, key):
    selector = key if key.startswith(".") else f'[data-g="{key}"]'
    page.locator(selector).first.evaluate(
        """el=>{
            const r=el.getBoundingClientRect(), area=document.querySelector('.air').getBoundingClientRect();
            const u=(r.left+r.width/2-area.left)/area.width;
            const v=(r.top+r.height/2-area.top)/area.height;
            labCamera.hand={count:1,palm:(u-.5)/1.68+.5,palmY:(v-.5)/1.9+.52};
        }"""
    )


def dwell(page, key):
    point(page, key)
    page.locator(f'.air-focus[data-g="{key}"]').wait_for()
    page.wait_for_selector(".air-focus", state="hidden")


def touch_album(page):
    click(page, "studio", "browse", "album:cases")
    drag(page, ".g-spread", [[(0.72, 0.49)], [(0.59, 0.49)], [(0.43, 0.5)]])
    assert page.locator(".g-count").inner_text() == "2 / 8"
    frame = page.locator(".air-sheet .g-frame").first.bounding_box()
    page.mouse.move(frame["x"] + frame["width"] / 2, frame["y"] + frame["height"] / 2)
    page.mouse.down()
    page.wait_for_selector(".air-lens")
    assert page.locator(".air-lens").count() == 2
    before = page.locator(".air-lens").first.get_attribute("style")
    page.mouse.move(frame["x"] + frame["width"] / 3, frame["y"] + frame["height"] / 3)
    page.wait_for_timeout(150)
    after = page.locator(".air-lens").first.get_attribute("style")
    assert before != after and after == page.locator(".air-lens").last.get_attribute(
        "style"
    )
    page.mouse.up()
    assert not page.locator(".air-lens").count()
    assert page.locator(".g-count").inner_text() == "2 / 8"
    page.locator('[data-g="readMore"]').hover()
    page.mouse.down()
    page.wait_for_selector(".air-copy")
    page.mouse.up()
    assert page.locator(".air-copy").is_visible()
    click(page, "airReturn")
    assert page.evaluate("labCamera.requests.length===0")
    print("Touch swipe, linked magnifiers and hold-to-read PASS")


def wave_landing(page):
    # The sweep crosses the threshold before the hand actually stops. Keep
    # holding over a photo beyond both the turn cooldown and the dwell time.
    def hand(x):
        page.evaluate("x=>labCamera.hand={count:1,palm:x,palmY:0.4}", x)

    hand(0.68)
    page.wait_for_timeout(260)
    hand(0.39)
    page.get_by_text("2 / 4", exact=True).wait_for()
    hand(0.32)
    page.wait_for_timeout(1900)
    assert page.locator(".g-count").inner_text() == "2 / 4"
    assert not page.locator(".air-lens").count(), "Landing after a wave must not magnify the next photo"
    hand(0.48)
    page.wait_for_timeout(205)
    hand(0.68)
    page.get_by_text("1 / 4", exact=True).wait_for()
    print("End of a wave is not a second dwell, deliberate return sweep PASS")


def air_album(page):
    click(page, "consent", "cancel")
    assert page.evaluate("labCamera.requests.length===0")
    click(page, "consent", "allow")
    point(page, "album:projects")
    page.wait_for_selector(".air-focus")
    page.wait_for_timeout(230)
    assert page.locator(".air-pointer circle").evaluate(
        "e=>+e.style.strokeDashoffset < 100"
    )
    page.evaluate("labCamera.hand={count:2}")
    page.wait_for_selector(".air-trace", state="hidden")
    page.wait_for_timeout(990)
    assert (
        page.locator('[data-g="album:cases"]').get_attribute("aria-pressed") == "true"
    )
    for section in ("projects", "hospital", "cases", "doctors"):
        dwell(page, "album:" + section)
        assert (
            page.locator(f'[data-g="album:{section}"]').get_attribute("aria-pressed")
            == "true"
        )
    wave_landing(page)
    dwell(page, "airCard:2")
    assert page.locator(".g-count").inner_text() == "3 / 4"
    dwell(page, "airSave")
    page.wait_for_timeout(1500)
    assert page.locator('[data-g="airSave"]').get_attribute("aria-pressed") == "true"
    assert page.locator(".g-ask em").inner_text() == "1"
    dwell(page, "readMore")
    assert page.locator(".air-copy").is_visible()
    point(page, ".g-frame")
    page.wait_for_selector(".air-lens")
    dwell(page, "airReturn")
    assert not page.locator(".air-copy").is_visible()
    assert page.evaluate("labCamera.workers===1")
    point(page, "airSave")
    page.wait_for_selector(".air-focus")
    page.evaluate("labCamera.hand=null")
    page.wait_for_selector(".air-trace", state="hidden")
    page.wait_for_timeout(950)
    assert page.locator('[data-g="airSave"]').get_attribute("aria-pressed") == "true"
    page.evaluate("labCamera.now+=13000")
    stopped(page)
    assert page.evaluate(
        "labCamera.requests.length===1 && labCamera.requests[0].audio===false"
    )
    print(
        "Dwell, four albums, save, inline detail, return, no repeat, multi-hand pause and timeout PASS"
    )


def check(lab):
    page = lab.browser.new_page(viewport=dict(width=1366, height=768), has_touch=True)
    page.add_init_script(VIRTUAL_CAMERA + TRACKER)
    errors, forbidden = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "request",
        lambda r: forbidden.append(r.method)
        if r.method != "GET" or not r.url.startswith(lab.url + "/")
        else None,
    )
    page.set_default_timeout(5000)
    page.goto(lab.url + "/assets/hall/index.html")
    touch_album(page)
    air_album(page)
    for w, h in (
        (320, 568),
        (390, 844),
        (768, 1024),
        (1080, 1920),
        (1024, 768),
        (1920, 1080),
    ):
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate("""()=>{
          const room=document.querySelector('.air');
          return room.scrollWidth <= room.clientWidth + 2 && [...room.querySelectorAll('button')].every(el=>
            el.hidden || (el.offsetWidth>=44 && el.offsetHeight>=44));
        }"""), (w, h)
    assert not forbidden and not errors, (forbidden, errors)
    print("Portrait and landscape touch targets and no external requests PASS")
    page.close()


if __name__ == "__main__":
    lab = Lab(8804)
    try:
        check(lab)
    finally:
        lab.close()
