"""Test the optional local wordmark and a published replacement using fictional art."""

from secrets import token_hex

from acceptance import ack, wait
from hall import guest, report
from support import Lab, ROOT


def send(lab, original, mid, action="publish", **changes):
    db = lab.get("hall")
    cfg = dict(db["live"], original=original, logo=mid, **changes)
    lab.post("hall", dict(edit=db["edit"], config=cfg, approved=True, action=action))
    if action == "publish":
        ack(lab, lab.get("status")["state"]["version"])


def assigned(page, selector, mid, style):
    slot = page.locator(selector + " .gd-" + style + " > span")
    wait(lambda: slot.count() == 1 and f"/media/{mid}" in slot.evaluate("el=>el.style.backgroundImage"))


def check(lab):
    tv = lab.tv
    tv.set_default_timeout(6500)
    staff = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    credentials = dict(name=token_hex(8), password=token_hex(16))
    lab.post("users", dict(**credentials, role="operator"))
    assert staff.post("/api/login", data=credentials).ok
    first, second = [
        lab.upload(ROOT / f"demo/{i}.jpg", f"demo-brand-{i}.jpg", "image/jpeg") for i in (1, 2)
    ]
    tv.locator("#touchEntry").click()
    report(lab, "home")
    send(lab, 1, first, action="draft")
    for actor in (tv.request, staff):
        assert actor.get(f"/media/{first}").status == 403
    assert not tv.locator(".g-brand .gd-plate").count()
    assert lab.admin.delete(f"/api/media/{first}").status == 409
    send(lab, 1, first)
    report(lab, "")
    assigned(tv, "#welcomeMark", first, "plate")
    for actor in (tv.request, staff):
        assert actor.get(f"/media/{first}").ok
        assert actor.get(f"/media/{second}").status == 403
    assert lab.admin.delete(f"/api/media/{first}").status == 409
    tv.locator("#touchEntry").click()
    for section in ("cases", "projects", "doctors", "hospital", "studio"):
        guest(tv, section)
        assigned(tv, ".g-brand", first, "plate")
    send(lab, 0, second)
    report(lab, "")
    assigned(tv, "#welcomeMark", second, "ivory")
    for actor in (tv.request, staff):
        assert actor.get(f"/media/{first}").status == 403
        assert actor.get(f"/media/{second}").ok
    assert lab.admin.delete(f"/api/media/{first}").ok
    send(lab, 0, 0)
    for actor in (tv.request, staff):
        assert actor.get(f"/media/{second}").status == 403
    assert lab.admin.delete(f"/api/media/{second}").ok
    tv.locator("#touchEntry").click()
    report(lab, "home")
    if (ROOT / "web/hall/wordmark.png").is_file():
        slot = tv.locator(".g-brand .gd-ivory > span")
        slot.wait_for()
        assert "wordmark.png" in slot.evaluate("el=>el.style.backgroundImage")
    staff.dispose()
    print("Draft logo private, five routes, two tones, live replacement, revocation and local fallback PASS")


def missing(lab):
    page = lab.browser.new_page()
    page.route("**/wordmark.png", lambda route: route.abort())
    page.goto(lab.url + "/assets/hall/index.html", wait_until="networkidle")
    guest(page, "doctors")
    assert page.locator(".g-brand").inner_text() == "广大医院"
    assert page.locator(".g-card").count() == 4
    page.close()
    print("Unbranded checkout or missing PNG still shows a working text mark PASS")


if __name__ == "__main__":
    test = Lab(8788)
    try:
        check(test)
        missing(test)
    finally:
        test.close()
