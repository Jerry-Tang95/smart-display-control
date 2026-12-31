"""Real management, paired screen and responsive prize picker with fictional prizes."""
from time import time

from playwright.sync_api import expect

from acceptance import login
from lottery_api import Lab, display, grant, manage, publish, single


def check(lab):
    eid = publish(lab, single(starts=int(time()) + 86400, fast=1, capacity=8, seconds=40,
                             prizes=[dict(name="示意礼品", art="gift", price=0, stock=8, rate=10000)]))
    manage(lab, "toggle", enabled=1)
    p, tv = login(lab), lab.tv
    errors = []
    for page in (tv, p):
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(9000)
    p.click('#nav [data-id="10"]')
    task = lambda key: p.locator(f'[data-lt="{key}"]').first
    field = lambda key: p.locator(f'[data-field="{key}"]')
    tab = lambda key: p.locator(f'.lt-tabs [data-tab="{key}"]').click()
    modal = p.locator(".lt-modal")
    ok = lambda: modal.locator('button[type="submit"]').click()

    def confirm():
        task("publish").click()
        modal.locator('[type="checkbox"]').check()
        ok()
        expect(task("edit")).to_be_visible()

    def fits():
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        if modal.count():
            assert modal.evaluate("e=>e.scrollWidth<=e.clientWidth+1")

    expect(task("rules")).to_have_attribute("aria-checked", "false")
    expect(p.locator("#lt-start")).to_contain_text("北京时间")
    assert not display(lab)["enabled"]
    task("edit").click()
    task("clearStart").click()
    expect(field("starts")).to_have_value("")
    field("name").fill("春日礼遇")
    tab("pool")
    task("details").click()
    expect(p.locator(".lt-collections button")).to_have_count(6)
    for w, h in [(320, 680), (390, 844), (768, 1024), (1366, 840)]:
        p.set_viewport_size(dict(width=w, height=h))
        fits()
    images = set()
    for i in range(5):
        p.locator(f'[data-group="{i}"]').click()
        tiles = p.locator(".lt-thumbs img")
        expect(tiles).to_have_count(4)
        images.update(tiles.evaluate_all("""async imgs => {
          await Promise.all(imgs.map(img => img.decode()));
          return imgs.filter(img => img.naturalWidth >= 1000 && img.naturalHeight >= 1000).map(img=>img.src);
        }"""))
    assert len(images) == 20
    p.locator('[data-group="3"]').click()
    p.locator('[data-pic="lion"]').click()
    expect(modal.locator("[name=art]")).to_have_value("lion")
    expect(modal.locator(".lt-thumbs [aria-pressed=true]")).to_have_text("醒狮玩偶")
    modal.locator("[name=useName]").check()
    modal.locator("[name=price]").fill("88")
    modal.locator("[name=message]").fill("愿这份好彩头，陪你度过每一个好日子。")
    modal.screenshot(path=lab.data / "picker.png")
    ok()
    expect(field("prizes.0.name")).to_have_value("醒狮玩偶")
    assert not display(lab)["enabled"]
    confirm()
    expect(task("rules")).to_have_attribute("aria-checked", "false")
    expect(tv.locator(".gd-float")).to_be_visible()
    assert not tv.locator(".gd-float").inner_text().strip()
    assert display(lab)["config"]["show_rules"] == 0
    assert lab.get("lottery")["events"][0]["id"] == eid
    p.locator(".lt").screenshot(path=lab.data / "overview.png")
    print("Clear scheduled start, editable live prize, responsive gallery and 20 local decodes PASS")

    tv.set_viewport_size(dict(width=1366, height=768))
    tv.click(".gd-float")
    expect(tv.locator(".gd-verse h1")).to_have_text("今日花开")
    expect(tv.locator(".gd-terms,.gd-veil,.gd-conditions")).to_have_count(0)
    tv.locator(".gd-flowers").screenshot(path=lab.data / "choice.png")
    grant(lab, eid)
    tv.click(".gd-pick[data-k=moon]")
    expect(tv.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
    first = display(lab)
    task("rules").click()
    expect(task("rules")).to_have_attribute("aria-checked", "true")
    tv.click(".gd-terms")
    expect(tv.locator(".gd-conditions")).to_contain_text("醒狮玩偶")
    expect(tv.locator(".gd-conditions")).to_contain_text("100%")
    task("rules").click()
    expect(tv.locator(".gd-terms,.gd-veil")).to_have_count(0)
    assert first == display(lab)
    expect(tv.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
    tv.click(".gd-open")
    expect(tv.locator(".gd-award h2")).to_have_text("醒狮玩偶")
    expect(tv.locator(".gd-value")).to_contain_text("88.00")
    tv.locator(".gd-prize img").evaluate("i=>i.decode()")
    tv.locator(".gd-flowers").screenshot(path=lab.data / "winner.png")
    tv.set_viewport_size(dict(width=390, height=844))
    tv.locator(".gd-flowers").screenshot(path=lab.data / "portrait.png")
    tv.click(".gd-done")
    expect(p.locator(".lt-metrics b").first).to_have_text("1", timeout=9000)
    print("Live rules switched while reading, no lost grant, correct price and image on paired screen PASS")

    grant(lab, eid, 1)
    tv.click(".gd-float")
    tv.click(".gd-pick[data-k=silk]")
    expect(tv.locator(".gd-open")).to_have_attribute("aria-disabled", "false")
    task("edit").click()
    tab("pool")
    task("add").click()
    expect(task("remove")).to_be_disabled()
    field("prizes.1.name").fill("花窗杯垫")
    field("prizes.1.rate").fill("25")
    field("prizes.1.stock").fill("2")
    field("prizes.0.rate").fill("25")
    task("sum").click()
    field("prizes.0.name").fill("新版玩偶")
    expect(field("rate")).to_have_value("50.00")
    expect(task("publish")).to_be_enabled()
    p.set_viewport_size(dict(width=390, height=844))
    fits()
    confirm()
    expect(tv.locator(".gd-flowers")).to_have_count(0)
    current = lab.get("lottery")["events"][0]
    assert current["config"]["rate"] == 5000 and current["stats"]["left"] == [1, 2]
    assert not display(lab)["ticket"] and current["stats"]["total"] == 1
    task("delete").click()
    expect(modal).to_contain_text("待核销 1 份")
    modal.locator("[data-cancel]").click()
    assert display(lab)["enabled"]
    task("delete").click()
    ok()
    expect(task("trash")).to_be_visible()
    expect(tv.locator(".gd-float")).to_be_hidden()
    expect(task("rules")).to_have_attribute("aria-checked", "false")
    task("trash").click()
    fits()
    expect(task("restore_event")).to_be_visible()
    expect(task("rules")).to_be_disabled()
    tab("desk")
    expect(p.locator("#lt-grant")).to_have_count(0)
    task("claim").click()
    expect(modal).to_contain_text("醒狮玩偶")
    ok()
    expect(task("correct")).to_be_visible()
    tab("overview")
    task("restore_event").click()
    ok()
    expect(task("restore_event")).to_have_count(0)
    expect(task("clone")).to_be_visible()
    assert not display(lab)["enabled"]
    task("clone").click()
    expect(task("rules")).to_have_attribute("aria-checked", "false")
    assert not errors, errors
    print("Change rates, invalidate old pending choice, cancel/delete, cash out and restore without reopening PASS")


if __name__ == "__main__":
    lab = Lab(8900)
    try:
        check(lab)
    finally:
        lab.close()
