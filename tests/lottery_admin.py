"""Check the new independent admin page without exposing operator identities in screenshots."""
from secrets import token_hex

from playwright.sync_api import expect

from acceptance import login
from lottery_api import Lab, display, manage


def check(lab, p):
    p.set_default_timeout(9000)
    errors = []
    p.on("pageerror", lambda err: errors.append(str(err)))
    p.emulate_media(reduced_motion="reduce")
    p.set_viewport_size(dict(width=1366,height=768))
    task = lambda key: p.locator(f'[data-lt="{key}"]').first
    field = lambda key: p.locator(f'[data-field="{key}"]')
    tab = lambda key: p.locator(f'.lt-tabs [data-tab="{key}"]').click()
    ok = lambda: p.locator('.lt-modal button[type="submit"]').click()
    p.click('#nav [data-id="9"] + [data-id="10"]')
    expect(p.locator("h1")).to_have_text("红包抽奖")
    expect(task("toggle")).to_have_attribute("aria-checked","false")
    assert not lab.get("lottery")["events"]
    for w,h in [(320,680),(390,844),(768,1024),(1366,768)]:
        p.set_viewport_size(dict(width=w,height=h))
        for name in ["overview","look","pool","desk","list"]:
            tab(name)
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (w,name)
    tab("pool")
    expect(p.locator("#lt-amount")).to_contain_text("40 份")
    field("rate").fill("20.01")
    expect(task("publish")).to_be_disabled()
    field("rate").fill("19.99")
    task("balance").click()
    expect(p.locator("#lt-validation")).to_contain_text("整份")
    p.click('[data-to="fixed"]')
    expect(task("publish")).to_be_enabled()
    p.click('[data-to="pool"]')
    field("rate").fill("100")
    task("balance").click()
    expect(p.locator("#lt-validation")).to_contain_text("库存不足")
    field("prizes.2.stock").fill("190")
    expect(task("publish")).to_be_enabled()
    tab("look")
    field("visibility").select_option("grant")
    tab("overview")
    field("access").select_option("self")
    tab("look")
    expect(field("visibility")).to_have_value("always")
    expect(field("visibility").locator('[value="grant"]')).to_have_count(0)
    tab("overview")
    field("access").select_option("staff")
    field("organizer").fill("虚构展厅")
    field("contact").fill("接待处")
    field("name").fill("花开见礼 · 演练")
    tab("look")
    mock = p.locator(".lt-screen-sample")
    mock.click(position=dict(x=40,y=45))
    assert int(field("x").input_value()) < 30
    p.click('[data-to="random"]')
    p.click('[data-to="choice"]')
    field("fast").check()
    tab("pool")
    task("details").click()
    p.locator('.lt-modal [name=message]').fill("礼数在心，花开有时。")
    p.locator('.lt-modal [name=price]').fill("19.88")
    ok()
    for index in [0,1,2,-1]:
        task("preview").click()
        p.locator('.lt-modal [name=index]').select_option(str(index))
        ok()
        p.click('.gd-pick[data-k="moon"]')
        p.click(".gd-open")
        expect(p.locator(".gd-rehearsal")).to_be_visible()
        expect(p.locator(".gd-award h2")).to_have_text(["限定礼盒","花窗杯垫","木棉书签","本次未中奖"][index])
        if index < 0:
            assert not p.locator(".gd-number").count()
            assert "领取" not in p.locator(".gd-slip").inner_text()
        p.click(".gd-done")
    assert not lab.get("lottery")["events"]
    print("Independent nav, four layouts, exact validation, drag, all preview outcomes, no mutation PASS")
    task("save").click()
    expect(task("discard")).to_be_visible()
    record = lab.get("lottery")["events"][0]
    assert record["config"]["prizes"][0]["price"] == 1988
    assert record["config"]["prizes"][0]["message"] == "礼数在心，花开有时。"
    assert not display(lab)["enabled"]
    task("publish").click()
    p.check(".lt-modal [type=checkbox]")
    ok()
    expect(task("pause")).to_be_visible()
    assert not display(lab)["enabled"]
    task("toggle").click()
    ok()
    expect(task("toggle")).to_have_attribute("aria-checked","true")
    tab("pool")
    expect(field("rate")).to_be_disabled()
    tab("look")
    tv = lab.tv
    tv.click(".gd-float")
    expect(tv.locator(".gd-pick")).to_have_count(4)
    p.click('[data-to="window"]')
    task("appearance").click()
    expect(p.locator("#lt-validation")).to_have_text("修改活动可调整时间、奖品和中奖率")
    # Saving in the admin precedes the device poll. A changed set of covers
    # dismisses the old choices without consuming a draw.
    current = display(lab)
    assert current["config"]["style"] == "window"
    expect(tv.locator(".gd-flowers")).to_have_count(0)
    tv.wait_for_function("rev => lottery.report()?.revision === rev && lottery.report().stage === 'entry'",
                         arg=current["revision"], timeout=8000)
    assert display(lab)["total"] == 0
    p.set_viewport_size(dict(width=390,height=844))
    tab("desk")
    p.click("#lt-grant button")
    expect(task("revoke")).to_be_visible()
    tv.click(".gd-float")
    expect(tv.locator(".gd-pick")).to_have_count(1)
    tv.click('.gd-pick[data-k="window"]')
    expect(tv.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
    tv.click(".gd-open")
    tv.wait_for_selector(".gd-done")
    tv.click(".gd-done")
    task("claim").click()
    ok()
    expect(task("correct")).to_be_visible()
    task("correct").click()
    p.fill('.lt-modal input[name="note"]',"模拟误操作")
    ok()
    expect(task("claim")).to_be_visible()
    task("claim").click()
    ok()
    expect(task("correct")).to_be_visible()
    tab("list")
    with p.expect_download() as download:
        task("export").click()
    rows = download.value.path().read_text(encoding="utf-8-sig").splitlines()
    assert len(rows)==2 and "西关花窗" in rows[1]
    download.value.delete()
    tab("overview")
    task("end").click()
    ok()
    expect(task("end")).to_have_count(0)
    expect(task("clone")).to_be_visible()
    task("clone").click()
    expect(field("name")).to_be_enabled()
    expect(field("name")).to_have_value("花开见礼 · 演练 · 副本")
    assert lab.get("lottery")["events"][0]["stats"]["claimed"]==1
    print("Save, publication, switch, appearance, phone grant/claim/correct, CSV and clone PASS")
    assert not errors, errors


def staff(lab):
    identity = dict(name=token_hex(6), password=token_hex(16))
    lab.post("users",dict(identity,role="operator"))
    uid = lab.get("lottery")["staff"][0]["id"]
    page = lab.browser.new_page(base_url=lab.url,viewport={"width": 1200,"height": 768})
    assert page.request.post("/api/login",headers={"X-Display":"1"},data=identity).ok
    page.goto("/admin")
    page.wait_for_selector("#nav [data-id='0']")
    menu = page.locator("#nav [data-id='10']")
    expect(menu).to_have_count(0)
    manage(lab,"access",staff=[uid])
    menu.click()
    expect(page.locator("#lt-filter")).to_be_visible()
    assert not page.locator(".lt-toggle,[data-lt=access],[data-lt=correct],[data-lt=export]").count()
    manage(lab,"access",staff=[])
    expect(menu).to_have_count(0)
    expect(page.locator(".lt")).to_have_count(0)
    expect(page.locator(".cards")).to_be_visible()
    print("Live staff grant and permission removal, no access to drafts or configuration PASS")


if __name__ == "__main__":
    test = Lab(8892)
    try:
        check(test,login(test))
        staff(test)
    finally:
        test.close()
