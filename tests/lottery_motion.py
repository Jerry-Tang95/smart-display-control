"""Paired touch screen, short and tall viewports, no WebGL and software projection."""
from playwright.sync_api import expect

from lottery_api import Lab, grant, manage, publish, single
from support import EDGE


def layout(page, selectors):
    invalid = page.evaluate("""selectors => selectors.flatMap(selector=>{
      const el = document.querySelector(selector);
      if (!el) return [selector + ' missing'];
      const r = el.getBoundingClientRect();
      const visible = r.width > 0 && r.height > 0 && r.left >= -1 && r.top >= -1 &&
        r.right <= innerWidth+1 && r.bottom <= innerHeight+1;
      const front = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
      return !visible || !(front && el.contains(front)) ? [selector, r.toJSON()] : [];
    })""", selectors)
    assert not invalid, (page.viewport_size, invalid)


def run(lab):
    sizes = [(320, 640), (390, 844), (768, 1024), (1024, 1024), (854, 390),
             (1366, 768), (1080, 1920), (3840, 2160)]
    n = len(sizes)+1
    cfg = single(capacity=n, seconds=20, show_rules=1, rules="演练说明。"*160, location="临时接待席"*15,
                 prizes=[dict(art="bookmark", stock=n, price=0, rate=10000,
                              name="纪念木棉书签"*6, message="祝你今天心情愉快。"*8)])
    eid = publish(lab, cfg)
    manage(lab, "toggle", enabled=1)
    memory = lab.tv.context.storage_state()
    lab.tv.close()
    errors = []

    def player(browser):
        p = browser.new_page(storage_state=memory, base_url=lab.url, has_touch=True, reduced_motion="reduce")
        p.set_default_timeout(8200)
        p.on("pageerror", lambda error: errors.append(str(error)))
        p.goto("/display")
        return p

    p = player(lab.browser)
    for i, (w,h) in enumerate(sizes):
        p.set_viewport_size(dict(width=w, height=h))
        grant(lab, eid, i)
        p.wait_for_selector(".gd-float")
        layout(p, [".gd-float"])
        p.tap(".gd-float")
        layout(p, [".gd-verse h1", ".gd-terms", ".gd-back"] +
               [f".gd-pick[data-k={style}]" for style in ("kapok", "window", "silk", "moon")])
        p.tap(".gd-terms")
        layout(p, [".gd-conditions", ".gd-quit"])
        assert p.locator(".gd-conditions").evaluate(
            "e=>{e.scrollTop=e.scrollHeight;return e.scrollTop>0 && e.scrollWidth<=e.clientWidth+1}")
        p.tap(".gd-quit")
        p.locator(".gd-pick").nth(i%4).tap()
        layout(p, [".gd-open", ".gd-back", ".gd-terms", ".gd-cue", ".gd-velvet h2"])
        expect(p.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
        p.tap(".gd-open")
        p.wait_for_selector(".gd-flowers[data-step=result]")
        layout(p, [".gd-done", ".gd-extend", ".gd-award h2", ".gd-prize", ".gd-detail"])
        assert p.locator(".gd-detail").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert not p.locator(".gd-flowers").evaluate("e=>e.getAnimations({subtree:true}).length")
        p.tap(".gd-extend")
        p.tap(".gd-done")
        assert not p.locator(".gd-flowers").count()
    print("Eight emulated touch viewports, long legal text, reduced motion and result controls PASS")
    p.close()

    software = lab.pw.chromium.launch(executable_path=EDGE, headless=True, args=["--disable-webgl"])
    try:
        p = player(software)
        p.emulate_media(reduced_motion="no-preference")
        p.set_viewport_size(dict(width=1280,height=720))
        grant(lab,eid,len(sizes))
        p.tap(".gd-float")
        assert p.evaluate("!Guangda.packetLight()")
        p.wait_for_selector(".gd-flowers canvas:not([hidden])")
        assert p.locator(".gd-flowers canvas").evaluate("c=>!!c.getContext('2d')")
        p.tap(".gd-pick[data-k=window]")
        expect(p.locator(".gd-open")).to_have_attribute("aria-disabled","false")
        p.tap(".gd-open")
        p.wait_for_selector(".gd-flowers[data-step=drawing]")
        p.wait_for_selector(".gd-flowers[data-step=result]")
        p.tap(".gd-done")
        assert lab.get("lottery")["events"][0]["stats"]["total"] == n
        assert not errors, errors
        print("No-WebGL 2D projection, touch to draw and completed receipt PASS")
    finally:
        software.close()


if __name__ == "__main__":
    test = Lab(8897)
    try:
        run(test)
    finally:
        test.close()
