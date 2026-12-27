"""Guest directory, private search and repeated entry at phone, portrait and 4K sizes."""
from acceptance import ack, command
from hall import guest, report
from support import Lab, ROOT


def directory(lab):
    tv = lab.tv
    errors = []
    posts = []
    tv.on("pageerror", lambda error: errors.append(str(error)))
    tv.on("request", lambda req: posts.append(req.post_data) if req.method == "POST" else None)
    tv.route("**/wordmark.png", lambda route: route.abort())
    tv.reload()
    tv.wait_for_selector("#touchEntry")
    tv.click("#touchEntry")
    guest(tv, "find")
    report(lab, "find")
    tv.wait_for_selector(".gf-result")
    assert tv.locator(".gf-result").count() == 27
    assert tv.locator(".gf-result").filter(has_text="AI 虚拟人物").count() == 4
    assert tv.locator(".gf-result").filter(has_text="AI 示意").count() == 20
    assert tv.locator(".gf-result").filter(has_text="院方资料").count() == 0
    folder = lab.data / "screenshots"
    folder.mkdir(exist_ok=True)
    for width, height in ((1440, 900), (390, 844), (1080, 1920)):
        tv.set_viewport_size({"width": width, "height": height})
        tv.wait_for_timeout(450)
        tv.screenshot(path=folder / f"directory-{width}.png")
    tv.set_viewport_size({"width": 1920, "height": 1080})
    search = tv.locator(".gf-search input")
    search.fill("形态 颏成型")
    assert tv.locator(".gf-result").count() == 1
    search.press("Enter")
    assert tv.locator(".g-detail h1").inner_text() == "颏成型与颏部形态"
    guest(tv, "bookmark", "back")
    assert search.input_value() == "形态 颏成型"
    search.press("Escape")
    assert not search.input_value() and tv.locator(".gf-result").count() == 27
    tv.locator("[data-find=recent]").click()
    assert tv.locator(".gf-result").count() == 1
    tv.locator("[data-find=clear]").click()
    assert tv.locator("[data-find=recent]").is_hidden()
    assert tv.locator(".g-ask em").inner_text() == "1"
    for kind, expected in (("cases", 8), ("doctors", 4), ("hospital", 3), ("projects", 12)):
        tv.locator(f'[data-field=kind][data-choice="{kind}"]').click()
        assert tv.locator(".gf-result").count() == expected
        tv.locator(".gf-result").first.click()
        report(lab, kind)
        guest(tv, "back")
        assert tv.locator(".gf-result").count() == expected
    tv.locator('[data-field=dept][data-choice=jaw]').click()
    tv.locator('[data-choice=genioplasty]').click()
    assert tv.locator(".gf-result").count() == 1
    tv.locator(".gf-result").click()
    guest(tv, "back")
    assert tv.locator('[data-choice=genioplasty]').get_attribute("aria-pressed") == "true"
    print("All four sections, search, back, history, bookmarks and jaw subgroup PASS")
    for width, height in ((320, 568), (360, 640), (390, 844), (568, 320), (768, 1024),
                          (1024, 768), (1366, 768), (1080, 1920), (1920, 1080), (3840, 2160)):
        tv.set_viewport_size({"width": width, "height": height})
        tv.wait_for_timeout(80)
        issues = tv.evaluate("""() => {
            const issues = [];
            for (const selector of ['.g-top','.g-main','.gf-directory','.gf-results','.gf-options','.gf-result']) {
                for (const el of document.querySelectorAll(selector))
                    if (el.scrollWidth > el.clientWidth + 1) issues.push(selector + ':' + el.scrollWidth + '/' + el.clientWidth);
            }
            for (const el of document.querySelectorAll('.g-top button,.gf-directory button,.gf-search input')) {
                const rect = el.getBoundingClientRect();
                if (rect.width && (rect.width < 43.9 || rect.height < 43.9 || rect.right > innerWidth + 1))
                    issues.push([el.className, rect.width, rect.height]);
            }
            return issues;
        }""")
        assert not issues, (width, height, issues)
    tv.set_viewport_size({"width": 1440, "height": 900})
    tv.locator("[data-find=reset]").first.click()
    tv.locator(".gf-result").last.scroll_into_view_if_needed()
    top = tv.locator(".gf-results").evaluate("el => el.scrollTop")
    assert top > 0
    tv.locator(".gf-result").last.click()
    guest(tv, "back")
    assert abs(tv.locator(".gf-results").evaluate("el => el.scrollTop") - top) < 2
    print("Touch targets, 10 layouts, deep result and restored scroll position PASS")
    term = "local-only-123789"
    search.fill(term)
    assert not tv.locator(".gf-result").count()
    tv.locator(".gf-empty button").click()
    assert tv.locator(".gf-result").count() == 27
    assert tv.evaluate("() => !document.querySelector('#hall video') && !document.querySelector('#hall canvas')")
    assert all(term not in (post or "") for post in posts)
    assert not tv.evaluate("term => JSON.stringify([localStorage,sessionStorage]).includes(term)", term)
    guest(tv, "finish")
    report(lab, "")
    tv.click("#touchEntry")
    guest(tv, "find")
    assert not search.input_value() and tv.locator("[data-find=recent]").is_hidden()
    tv.locator(".gf-result").first.click()
    guest(tv, "find")
    assert tv.locator("[data-find=recent]").is_visible()
    command(lab, "switch", id=2, minutes=5)
    assert tv.locator("#hall").is_hidden()
    command(lab, "auto")
    tv.click("#touchEntry")
    guest(tv, "find")
    assert tv.locator("[data-find=recent]").is_hidden()
    tv.locator(".gf-result").first.click()
    guest(tv, "find")
    tv.evaluate("() => { const now=performance.now.bind(performance); performance.now=()=>now()+95000; }")
    tv.wait_for_selector("#hall", state="hidden", timeout=3000)
    tv.click("#touchEntry")
    guest(tv, "find")
    assert tv.locator("[data-find=recent]").is_hidden()
    guest(tv, "finish")
    assert not errors, errors
    print("No query sent or stored, fresh visit, takeover and idle expiry clear history PASS")


def compatibility(lab):
    # The in-memory context copies only our disposable paired device cookie.
    context = lab.browser.new_context(storage_state=lab.tv.context.storage_state(), has_touch=True)
    lab.tv.goto("about:blank")
    page = context.new_page()
    page.add_init_script("""
        delete AbortSignal.any;
        delete AbortSignal.timeout;
        delete window.EventSource;
        delete Element.prototype.requestFullscreen;
    """)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(7000)
    page.goto(lab.url + "/display")
    page.tap("#touchEntry")
    page.tap('[data-g="find"]')
    page.tap('[data-choice="doctors"]')
    page.tap(".gf-result")
    page.wait_for_selector(".g-detail")
    page.tap('[data-g="scenes"]')
    page.wait_for_selector(".scene-options")
    page.tap(".scene-options .scene-close")
    page.tap('[data-g="finish"]')
    result = lab.post("control", dict(action="switch", id=3, minutes=5))
    assert ack(lab, result["version"], 4)["id"] == 4
    page.goto((ROOT / "web/hall/index.html").as_uri())
    page.tap('[data-g="find"]')
    assert page.locator(".gf-result").count() == 27
    context.close()
    assert not errors, errors
    print("File preview, touch, missing fullscreen, AbortSignal helpers and EventSource PASS")


if __name__ == "__main__":
    test = Lab(8824)
    try:
        test.tv.set_default_timeout(7500)
        directory(test)
        compatibility(test)
    finally:
        test.close()
