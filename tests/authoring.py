"""Batch composition and a full 500-entry list with synthetic media only."""

from time import perf_counter

from support import Lab, ROOT


def compose(lab):
    chosen = []
    for name in ("展项10.jpg", "展项2.jpg", "展项8.jpg", "展项3.mp4"):
        movie = name.endswith("mp4")
        mid = lab.upload(ROOT / ("test.mp4" if movie else "demo/0.jpg"), name,
                         "video/mp4" if movie else "image/jpeg")
        lab.post("metadata", dict(id=mid, name=name, enabled=int("8" not in name),
                                  category="接待区", tags="入口 A1"))
        chosen.append(mid)
    state = lab.get("status")["state"]
    errors = []
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), has_touch=True,
                                viewport=dict(width=390, height=844))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/wordmark.png", lambda route: route.abort())
    page.set_default_timeout(7000)
    page.goto(lab.url + "/admin")
    page.wait_for_selector(".cards")
    page.tap("#menu")
    page.tap('nav [data-id="1"]')
    page.add_style_tag(content="#profile{visibility:hidden!important}")
    page.fill("#search", "Ａ１ 入口")
    page.select_option("#category", "folder:接待区")
    assert page.locator(".tiles .tile").count() == 4
    page.check("#selectAll")
    assert "加入 3 份" in page.inner_text("#mediaCount")
    page.tap("[data-action=buildScene]")
    assert page.is_hidden("#listLocator")
    assert page.input_value("dialog [name=name]") == "接待区"
    assert page.locator("#items .gap").all_text_contents() == ["展项2.jpg", "展项3.mp4", "展项10.jpg"]
    assert page.locator("#items input").count() == 2
    for width in (320, 390, 768, 1280):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && modal.scrollWidth <= modal.clientWidth"), width
    page.fill("#bulkSeconds", "0")
    page.tap("[data-action=applySeconds]")
    assert page.locator("#items input").first.input_value() == "10"
    page.fill("#bulkSeconds", "13")
    page.press("#bulkSeconds", "Enter")
    assert page.locator("#items input").last.input_value() == "13"
    page.tap("[data-action=undoList]")
    assert page.locator("#items input").last.input_value() == "10"
    page.tap("[data-action=applySeconds]")
    page.tap('#items [data-action=down][data-id="0"]')
    assert page.locator("#items .gap").first.inner_text() == "展项3.mp4"
    page.tap("[data-action=undoList]")
    page.tap('#items [data-action=remove][data-id="1"]')
    assert "00:26" in page.inner_text("#sceneTotal")
    page.tap("[data-action=undoList]")
    page.locator("#items input").first.fill("22")
    page.tap("[data-action=undoList]")
    assert page.locator("#items input").first.input_value() == "13"
    (lab.data / "screenshots").mkdir(exist_ok=True)
    page.evaluate("() => { getSelection().removeAllRanges(); modal.scrollTop = 0; }")
    page.wait_for_timeout(250)
    page.screenshot(path=lab.data / "screenshots/compose.png")
    page.tap("dialog form > button.primary")
    page.wait_for_selector("dialog", state="hidden")
    assert page.input_value("#search") == "Ａ１ 入口" and page.input_value("#category") == "folder:接待区"
    created = lab.get("catalog")["scenes"][-1]
    assert [item["id"] for item in created["items"]] == [chosen[1], chosen[3], chosen[0]]
    assert [item["seconds"] for item in created["items"]] == [13, 10, 13]
    assert state["cursor"] == lab.get("status")["state"]["cursor"]
    print("Natural order, disabled exclusion, durations, undo, touched controls, preserved filters and playback PASS")

    maximum = [dict(id=chosen[1], seconds=i + 1) for i in range(500)]
    lab.post("scenes", dict(created, items=maximum))
    detail = f'scenes/{created["id"]}'
    assert lab.admin.get(f'/api/{detail}?revision={created["revision"]}').status == 409
    entry = lab.get("catalog?view=scenes")["scenes"][-1]
    assert entry["item_count"] == 500 and entry["seconds"] == sum(range(1, 501)) and "items" not in entry
    preview = lab.get(f'{detail}?revision={entry["revision"]}&preview=true')
    assert "media" not in preview and "music" not in preview and len(preview["scene"]["items"]) == 500
    page.tap('nav [data-id="2"]')
    page.fill("#sceneFilter", "接待区")
    page.select_option("#sceneStatus", "1")
    assert page.locator(".tiles .tile:visible").count() == 1
    start = perf_counter()
    page.tap(f'[data-action=editScene][data-id="{created["id"]}"]')
    page.wait_for_selector("#items .listrow:nth-child(500)", state="attached")
    elapsed = perf_counter() - start
    assert page.is_disabled('[data-action=append]')
    page.select_option("#folderChoice", label="接待区 · 3 份")
    assert page.is_disabled('[data-action=appendFolder]')
    page.set_viewport_size(dict(width=390, height=900))
    page.fill("#listFind", "４９９")
    located = page.locator("#items .located")
    assert located.locator(".position").is_visible() and located.locator(".position").inner_text() == "499"
    assert located.evaluate("el => el.getBoundingClientRect().top >= el.parentElement.getBoundingClientRect().top")
    page.fill("#listFind", "展项２")
    page.press("#listFind", "Shift+Enter")
    assert located.get_attribute("data-index") == "499"
    page.tap('#listLocator [aria-label="下一个匹配项"]')
    assert located.get_attribute("data-index") == "0"
    page.fill("#listFind", "没有此文件")
    assert not located.count() and page.is_disabled('#listLocator button')
    page.fill("#listFind", "")
    page.set_viewport_size(dict(width=1280, height=900))
    page.click("#reorderList summary")
    page.fill("#moveTo", "500")
    page.click('[data-action=applyMove]')
    assert page.locator("#items input").last.input_value() == "1"
    page.click('[data-action=undoList]')
    assert page.locator("#items input").last.input_value() == "500"
    page.fill("#bulkSeconds", "9")
    page.tap("[data-action=applySeconds]")
    assert page.locator("#items input").last.input_value() == "9"
    page.once("dialog", lambda d: d.dismiss())
    page.keyboard.press("Escape")
    assert page.is_visible("dialog") and page.locator("#items input").first.input_value() == "9"
    page.once("dialog", lambda d: d.dismiss())
    page.tap('dialog [data-action="close"]')
    assert page.is_visible("dialog")
    page.tap("[data-action=undoList]")
    assert page.locator("#items input").last.input_value() == "500"
    page.tap("dialog form > button.primary")
    page.wait_for_selector("dialog", state="hidden")
    assert page.input_value("#sceneFilter") == "接待区" and page.input_value("#sceneStatus") == "1"
    page.tap(f'[data-action=editScene][data-id="{created["id"]}"]')
    page.fill("#listFind", "499")
    page.keyboard.press("Escape")
    assert page.is_visible("dialog") and not page.input_value("#listFind")
    page.keyboard.press("Escape")
    page.wait_for_selector("dialog", state="hidden")
    page.tap(f'[data-action=editScene][data-id="{created["id"]}"]')
    page.fill('dialog [name="name"]', "将放弃的修改")
    page.once("dialog", lambda d: d.accept())
    page.tap('dialog [data-action="close"]')
    page.wait_for_selector("dialog", state="hidden")
    saved = lab.get("catalog")["scenes"][-1]
    assert saved["name"] == created["name"]
    print("Position search, duplicate wrap, discard guards, clean close and retained filters PASS")
    assert [item["seconds"] for item in saved["items"]] == list(range(1, 501))
    assert lab.admin.post("/api/scenes", data=dict(saved, items=maximum + maximum[:1])).status == 400
    assert not errors, errors
    print(f"500 rows open in {elapsed:.2f} s, both append limits, full-list undo and 501 rejection PASS")


if __name__ == "__main__":
    test = Lab(8827)
    try:
        compose(test)
    finally:
        test.close()
