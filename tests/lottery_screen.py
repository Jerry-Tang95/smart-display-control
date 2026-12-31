"""Real paired Edge: layered UI, resilient receipt, playback priority and privacy."""
from urllib.parse import urlsplit

from playwright.sync_api import expect
from lottery_api import Lab, ROOT, display, grant, manage, publish, sample, single


def verify(lab):
    p = lab.tv
    p.set_default_timeout(8000)
    p.set_viewport_size(dict(width=1366, height=768))
    errors = []
    outside = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("request", lambda r: outside.append(urlsplit(r.url).path) if not r.url.startswith(lab.url + "/") else None)
    entry = p.locator(".gd-float")
    sheet = p.locator(".gd-flowers")
    expect(entry).to_be_hidden()
    expect(p.locator("#letterRead")).to_be_visible()
    original = lab.get("letters")
    photo = lab.upload(ROOT / "demo/1.jpg", "虚构奖品.jpg", "image/jpeg")
    cfg = single(capacity=8, seconds=6, name="木棉之约", show_rules=1, prizes=[
        dict(art=photo, stock=8, price=3600, rate=10000, name="木棉礼卡", message="春日开花。")])
    event = publish(lab, cfg)
    manage(lab, "toggle", enabled=1)
    expect(entry).to_be_visible()
    assert entry.inner_text() == ""
    p.click("#letterRead")
    expect(entry).to_be_hidden()
    p.click("#letterClose")
    expect(entry).to_be_visible()
    grant(lab, event)
    entry.click()
    p.click(".gd-pick[data-k=window]")
    expect(p.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
    p.click(".gd-back")
    assert display(lab)["ticket"]
    with p.expect_response("**/api/lottery/release") as returning:
        p.click(".gd-back")
    # Keepalive responses can be detached by Chromium. Confirm the status
    # and read the committed grant from the server rather than waiting on a body.
    assert returning.value.ok
    assert not display(lab)["ticket"] and display(lab)["total"] == 0
    print("Changing covers keeps the grant, returning to playback before drawing returns it PASS")
    entry.click()
    expect(p.locator(".gd-verse h1")).to_have_text("今日花开")
    expect(p.locator(".gd-pick")).to_have_count(4)
    expect(p.locator("#letterSky")).to_be_hidden()
    assert p.evaluate("background.muted && active !== null")
    p.click(".gd-terms")
    expect(p.locator(".gd-conditions")).to_contain_text("中奖占比 100%")
    p.keyboard.press("Escape")
    p.click(".gd-pick[data-k=moon]")
    expect(p.locator(".gd-cue")).to_contain_text("放行")
    p.click(".gd-back")
    expect(p.locator(".gd-flowers[data-step=choice]")).to_be_visible()
    p.click(".gd-pick[data-k=kapok]")
    grant(lab, event)
    expect(p.locator(".gd-cue")).to_contain_text("金印")
    before = display(lab)
    # Publishing a draft or changing who staffs the desk must not cancel a guest.
    manage(lab, "save", config=sample(name="另一场草稿"))
    assert display(lab) == before
    assert lab.get("lottery")["events"][-1]["stats"]["total"] == 0
    lost = []

    def intercept(route):
        lost.append(route.request.post_data_json["request"])
        if len(lost) == 1:
            res = route.fetch()
            assert res.ok
            route.abort()
        else:
            route.continue_()

    p.route("**/api/lottery/draw", intercept)
    p.locator(".gd-open").dblclick()
    p.wait_for_selector('.gd-flowers[data-step="result"]')
    p.unroute("**/api/lottery/draw", intercept)
    assert len(lost) == 2 and lost[0] == lost[1]
    expect(p.locator(".gd-award h2")).to_have_text("木棉礼卡")
    expect(p.locator(".gd-number")).to_be_visible()
    assert p.locator(".gd-prize img").evaluate("img => img.complete && img.naturalWidth > 0")
    assert lab.get("lottery")["events"][-1]["stats"]["total"] == 1
    p.click(".gd-extend")
    expect(p.locator(".gd-extend")).to_contain_text("6s")
    p.click(".gd-done")
    expect(sheet).to_have_count(0)
    assert not p.evaluate("background.muted")
    print("One floating entry, rules, change cover, grant, retry lost receipt, custom image, no double draw PASS")

    for i, style in enumerate(["silk", "window", "moon"], 1):
        grant(lab, event, i)
        entry.click()
        p.click(f'.gd-pick[data-k="{style}"]')
        expect(p.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
        if i == 1:
            rect = p.locator(".gd-open").bounding_box()
            x, y = rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] * .4
            p.mouse.move(x, y)
            p.mouse.down()
            p.mouse.move(x + 86, y - 36, steps=5)
            p.mouse.up()
        elif i == 2:
            p.locator(".gd-open").press("Enter")
        else:
            p.click(".gd-open")
        p.wait_for_selector(".gd-flowers[data-step=drawing]")
        if i == 2:
            p.emulate_media(reduced_motion="reduce")
        else:
            p.locator(".gd-skip").evaluate("b=>b.click()")
        expect(p.locator(".gd-flowers[data-step=result]")).to_be_visible()
        p.click(".gd-done")
        p.emulate_media(reduced_motion="no-preference")
        assert lab.get("lottery")["events"][-1]["stats"]["total"] == i+1
    assert {r["style"] for r in lab.get(f"lottery/records?event={event}")["records"]} == {"kapok","silk","window","moon"}
    print("All four covers, pointer drag, keyboard, fast-forward and mid-flight reduced motion PASS")

    p.emulate_media(reduced_motion="reduce")
    for action in ("switch", "insert"):
        grant(lab, event, 4)
        entry.click()
        p.click(".gd-pick[data-k=kapok]")
        expect(p.locator(".gd-cue")).to_contain_text("金印")
        lab.post("control", dict(action=action, id=1, minutes=5))
        expect(sheet).to_have_count(0)
        expect(entry).to_be_hidden()
        assert not display(lab)["enabled"]
        lab.post("control", dict(action="auto"))
        expect(entry).to_be_visible()
        assert not display(lab)["ticket"]
    entry.click()
    lab.post("control", dict(action="exhibit", target="home"))
    expect(p.locator("#hall")).to_be_visible()
    expect(sheet).to_have_count(0)
    assert not display(lab)["enabled"]
    lab.post("control", dict(action="exhibit", target="close"))
    expect(entry).to_be_visible()
    grant(lab, event, 4)
    entry.click()
    manage(lab, "pause", id=event)
    expect(sheet).to_have_count(0)
    assert not display(lab)["enabled"]
    manage(lab, "resume", id=event)
    expect(entry).to_be_visible()
    assert not display(lab)["ticket"]
    print("Takeover, insertion, employee guide, pause and return clear stale access PASS")

    manage(lab, "appearance", id=event, config=dict(cfg,style="moon",visibility="grant",fast=1))
    expect(entry).to_be_hidden()
    grant(lab,event,4)
    expect(entry).to_be_visible()
    entry.click()
    expect(p.locator(".gd-pick")).to_have_count(1)
    p.click(".gd-pick[data-k=moon]")
    p.click(".gd-open")
    expect(p.locator(".gd-flowers[data-step=result]")).to_be_visible()
    p.wait_for_selector(".gd-flowers",state="detached",timeout=8500)
    expect(entry).to_be_hidden()
    assert lab.get("letters") == original
    manage(lab, "end", id=event, confirm=True)
    publish(lab, single(access="self",fast=1))
    entry.click()
    p.click(".gd-pick[data-k=kapok]")
    p.click(".gd-open")
    expect(p.locator(".gd-flowers[data-step=result]")).to_be_visible()
    p.wait_for_timeout(1700)
    expect(p.locator(".gd-flowers[data-step=result]")).to_be_visible()
    p.click(".gd-done")
    expect(entry).to_be_hidden()
    assert not errors and not outside, (errors, outside)
    print("Visibility, expiry, letters unaffected, last winner and no external requests PASS")


if __name__ == "__main__":
    test = Lab(8890)
    try:
        verify(test)
    finally:
        test.close()
