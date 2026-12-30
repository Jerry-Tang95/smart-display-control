"""Choose, preview and append to a private scene draft with a real paired test screen."""
from PIL import Image

from acceptance import wait
from music import audio_file
from support import Lab, ROOT


def card(page, mid):
    return page.locator(f'.sm-card:has(input[value="{mid}"])')


def layout(page):
    for width, height in [(320, 568), (390, 844), (650, 340), (768, 1024), (880, 610),
                          (1024, 720), (1366, 768), (1920, 1080)]:
        page.set_viewport_size(dict(width=width, height=height))
        assert page.evaluate("""() => {
            const panel = document.querySelector('.scene-media');
            const boxes = [panel, ...panel.querySelectorAll('.sm-body,.sm-grid,.sm-view,.sm-foot')];
            const action = panel.querySelector('.sm-add').getBoundingClientRect();
            return boxes.every(box => box.scrollWidth <= box.clientWidth + 1)
              && action.bottom <= innerHeight && action.height >= 44
              && [...panel.querySelectorAll('.sm-card')].every(card => {
                const label = card.querySelector('label').getBoundingClientRect();
                return label.height >= 44 && label.bottom <= card.getBoundingClientRect().bottom + 1;
              });
        }"""), width
    page.set_viewport_size(dict(width=1440, height=900))


def exercise(lab):
    # 34 rows, deliberately repeated IDs, two different files with the same name.
    portrait = lab.upload(ROOT / "web/hall/portrait/0.jpg", "海报.jpg", "image/jpeg")
    other = lab.upload(ROOT / "demo/1.jpg", "海报.jpg", "image/jpeg")
    disabled = lab.upload(ROOT / "demo/0.jpg", "停用.jpg", "image/jpeg")
    video = lab.upload(ROOT / "demo/guangda/tour.mp4", "欢迎.mp4", "video/mp4")
    lab.post("metadata", dict(id=disabled, name="停用", category="竖屏", tags="", enabled=0))
    lab.post("metadata", dict(id=portrait, name="海报.jpg", category="竖屏", tags="A1 入口", enabled=1))
    lab.post("metadata", dict(id=video, name='巡览 <片段> & "示例"', category="横屏", tags="入口", enabled=1))
    music = lab.data / "示例.wav"
    audio_file(music, 440)
    assert lab.admin.post("/api/music", multipart={"file": dict(
        name=music.name, mimeType="audio/wav", buffer=music.read_bytes())}).ok
    original = [dict(id=i % 3 + 1, seconds=10) for i in range(34)]
    lab.post("scenes", dict(lab.get("catalog")["scenes"][0], items=original))
    before = lab.get("status")["state"]
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), has_touch=True,
                                viewport=dict(width=1440, height=900))
    page.route("**/wordmark.png", lambda r: r.abort())
    errors, writes, originals = [], [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda dialog: (errors.append(dialog.type), dialog.dismiss()))
    page.on("request", lambda req: writes.append(req.method) if req.method != "GET" else None)
    page.on("request", lambda req: originals.append(req.url) if "/media/" in req.url else None)
    page.set_default_timeout(7000)
    page.goto(lab.url + "/admin")
    page.wait_for_selector(".cards")
    page.click('nav [data-id="2"]')
    page.click('[data-action=editScene][data-id="1"]')
    rows = page.locator("#items .listrow")
    rows.first.wait_for()
    assert rows.count() == 34
    page.fill('#modal [name="name"]', '节日 <演示>')
    rows.first.locator("input").fill("17")
    rows.first.locator(".item-music").select_option("1")
    page.click('[data-action=append]')
    assert not card(page, disabled).count() and page.locator(".sm-used").count() == 3
    assert page.inner_text(".sm-head span") == "节日 <演示>"
    assert page.locator(".sm-grid video").count() == 0
    assert page.is_disabled(".sm-add")
    layout(page)
    assert not originals
    page.check("#sm-unused")
    assert not page.locator(".sm-used").count()
    page.click('[data-kind=image]')
    page.fill("#choiceFilter", "Ａ１ 入口")
    assert page.locator(".sm-card").count() == 1
    card(page, portrait).locator(".scene-thumb").click()
    page.click(".sm-zoom")
    wait(lambda: page.evaluate("document.querySelector('.sm-stage img')?.naturalHeight === 1920"))
    assert page.get_attribute(".sm-stage img", "src") == f"/media/{portrait}"
    page.click(".sm-select")
    page.keyboard.press("Escape")
    assert card(page, portrait).locator("input").is_checked()
    page.press("#choiceFilter", "Escape")
    assert page.input_value("#choiceFilter") == ""
    page.select_option("#sm-folder", label="横屏")
    assert page.is_visible(".sm-empty") and page.is_enabled(".sm-add")
    page.click(".sm-empty button")
    page.click('[data-kind=video]')
    card(page, video).locator(".scene-thumb").click()
    movie = page.locator(".sm-stage video")
    wait(lambda: movie.evaluate("v => v.currentTime > 0.1 && v.controls && v.muted"))
    assert movie.get_attribute("poster") == f"/thumb/{video}?cover=1"
    assert page.inner_text(".sm-info h3") == '巡览 <片段> & "示例"'
    movie.evaluate("v => { window.oldMovie = v; v.currentTime = 3; }")
    page.click(".sm-zoom")
    assert movie.evaluate("v => v === oldMovie && v.currentTime >= 3")
    page.click(".sm-select")
    page.click(".sm-back")
    assert movie.evaluate("v => v.paused")
    page.click('[data-kind=image]')
    assert page.evaluate("oldMovie.paused && !oldMovie.isConnected && !oldMovie.hasAttribute('src')")
    card(page, other).locator("input").check()
    page.click(f'.sm-strip [data-remove="{other}"]')
    assert not card(page, other).locator("input").is_checked()
    page.click(".sm-add")
    assert rows.count() == 36 and not writes
    assert rows.nth(34).locator("input").input_value() == "10"
    assert rows.nth(35).locator(".scene-time").inner_text() == "00:10"
    assert page.eval_on_selector("#items", """el => {
        const {top, bottom} = el.getBoundingClientRect();
        return el.children[34].getBoundingClientRect().top >= top - 1
          && el.children[35].getBoundingClientRect().bottom <= bottom + 1;
    }""")
    page.click("[data-action=undoList]")
    assert rows.count() == 34 and rows.first.locator("input").input_value() == "17"
    assert rows.first.locator(".item-music").input_value() == "1"
    print("Eight layouts, filters, private form, full image, seek, cross-folder picks and undo PASS")

    page.select_option("#folderChoice", label="竖屏 · 1 份")
    page.click("[data-action=append]")
    assert page.inner_text("#sm-folder option:checked") == "竖屏"
    card(page, portrait).locator("input").check()
    page.click(".sm-clear")
    assert page.is_disabled(".sm-add")
    page.click(".sm-cancel")
    assert rows.count() == 34 and not page.is_visible(".scene-media")
    page.select_option("#folderChoice", "")
    page.set_viewport_size(dict(width=390, height=844))
    page.tap("[data-action=append]")
    card(page, video).locator(".scene-thumb").tap()
    wait(lambda: movie.evaluate("v => v.currentTime > 0.1"))
    movie.evaluate("v => { window.oldMovie = v; }")
    page.tap(".sm-select")
    page.tap(".sm-back")
    assert page.evaluate("oldMovie.paused && !oldMovie.hasAttribute('src')")
    card(page, portrait).locator("input").check()
    card(page, 1).locator(".scene-thumb").tap()
    assert "第 1 条" in page.inner_text(".sm-info small")
    page.tap(".sm-select")
    page.tap(".sm-back")
    page.tap(".sm-add")
    assert rows.count() == 37
    rows.nth(34).locator(".scene-thumb").tap()
    wait(lambda: movie.evaluate("v => v.currentTime > 0.1"))
    assert not page.is_visible(".sm-select")
    page.tap(".sm-next")
    assert page.get_attribute(".sm-stage img", "src") == f"/media/{portrait}"
    page.keyboard.press("ArrowRight")
    assert page.inner_text(".sm-index") == "37 / 37" and page.is_disabled(".sm-next")
    page.keyboard.press("Escape")
    assert not writes and page.is_visible("#modal")
    assert lab.get("catalog")["scenes"][0]["name"] == "日常营业"
    assert lab.get("status")["state"]["version"] == before["version"]
    page.tap("#modal form > button.primary")
    page.wait_for_selector("#modal", state="hidden")
    saved = lab.get("catalog")["scenes"][0]
    assert saved["name"] == "节日 <演示>" and writes == ["POST"]
    assert [i["id"] for i in saved["items"]] == [i["id"] for i in original] + [video, portrait, 1]
    assert saved["items"][0]["music_id"] == 1 and saved["items"][0]["seconds"] == 17
    assert lab.get("status")["state"]["cursor"] == before["cursor"]
    assert not errors, errors
    print("Cancel, mobile preview, intentional repeat, list navigation, saved order and TV isolation PASS")
    page.close()


def many_selections(page, ids):
    page.set_viewport_size(dict(width=1908, height=944))
    for index, mid in enumerate(ids, 1):
        card(page, mid).locator("input").check()
        if index == 19:
            page.fill("#choiceFilter", "海报18.jpg")
            assert page.locator(".sm-card").count() == 1
            check_picker_bounds(page, index)
            page.fill("#choiceFilter", "")
    check_picker_bounds(page, len(ids))
    for width, height in [(901, 610), (1024, 720), (1366, 768), (1908, 944), (768, 1024), (390, 844)]:
        page.set_viewport_size(dict(width=width, height=height))
        check_picker_bounds(page, len(ids))
    page.set_viewport_size(dict(width=1280, height=768))
    page.locator(".sm-strip button").last.click()
    assert not card(page, ids[-1]).locator("input").is_checked()
    page.click(".sm-clear")
    assert page.is_disabled(".sm-add")
    print("19 filtered and 44 selected, preview, footer, horizontal scrolling and removal PASS")


def check_picker_bounds(page, count):
    assert page.locator(".sm-strip button").count() == count
    assert page.evaluate("""() => {
        const panel = document.querySelector('.scene-media');
        const bounds = panel.getBoundingClientRect();
        const controls = panel.querySelectorAll('.sm-close,.sm-view,.sm-stage,.sm-zoom,.sm-select,.sm-foot,.sm-foot > button');
        return panel.scrollWidth <= panel.clientWidth + 1 && [...controls].every(el => {
            if (!el.getClientRects().length) return true;
            const rect = el.getBoundingClientRect();
            return rect.left >= bounds.left - 1 && rect.right <= bounds.right + 1;
        });
    }"""), (count, page.viewport_size, page.locator(".scene-media").evaluate("el => [el.clientWidth,el.scrollWidth]"))


def limits_and_recovery(lab):
    picture = lab.data / "poster.jpg"
    Image.new("RGB", (192, 108), "#006861").save(picture)
    ids = [lab.upload(picture, f"海报{i}.jpg", "image/jpeg") for i in range(44)]
    lab.post("folders", dict(ids=ids, category="一楼海报"))
    scene = lab.get("catalog")["scenes"][1]
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), viewport=dict(width=1280, height=768))
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(7000)
    page.route("**/wordmark.png", lambda r: r.abort())
    page.route(f"**/thumb/{ids[0]}", lambda r: r.abort())
    page.route(f"**/media/{ids[0]}", lambda r: r.abort(), times=1)
    page.goto(lab.url + "/admin")
    page.click('nav [data-id="2"]')
    page.click('[data-action=editScene][data-id="2"]')
    page.select_option("#folderChoice", label="一楼海报 · 44 份")
    page.click("[data-action=append]")
    many_selections(page, ids)
    page.click(".sm-cancel")
    page.click("#modal [data-action=close]")
    lab.post("scenes", dict(scene, items=[dict(id=1, seconds=10)] * 499))
    page.reload()
    page.click('nav [data-id="2"]')
    page.click('[data-action=editScene][data-id="2"]')
    page.select_option("#folderChoice", label="一楼海报 · 44 份")
    assert page.is_disabled("[data-action=appendFolder]")
    page.click("[data-action=append]")
    assert page.locator(".sm-card").count() == 40
    card(page, ids[0]).locator(".sm-missing").wait_for()
    page.click(".sm-zoom")
    page.click(".sm-error button")
    wait(lambda: page.evaluate("document.querySelector('.sm-stage img')?.naturalWidth === 192"))
    page.click(".sm-back")
    page.eval_on_selector(".sm-grid", "el => el.scrollTop = el.scrollHeight")
    card(page, ids[-1]).wait_for()
    card(page, ids[39]).locator(".scene-thumb").click()
    page.click(".sm-zoom")
    page.click(".sm-next")
    assert page.inner_text(".sm-index") == "41 / 44"
    assert page.get_attribute(".sm-stage img", "src") == f"/media/{ids[40]}"
    page.click(".sm-select")
    page.click(".sm-back")
    assert card(page, ids[41]).locator("input").is_disabled()
    page.fill("#choiceFilter", "海报1.jpg")
    assert card(page, ids[1]).locator("input").is_disabled()
    page.click(".sm-add")
    assert page.locator("#items .listrow").count() == 500
    assert page.locator("#items .gap").last.inner_text() == "海报40.jpg"
    assert page.is_disabled("[data-action=append]")
    page.click("[data-action=undoList]")
    assert page.is_enabled("[data-action=append]")
    page.click("#modal [data-action=close]")
    assert not page.is_visible("#modal")
    assert not errors, errors
    print("Incremental gallery, thumbnail failure, retry, capacity across filters and clean undo PASS")


if __name__ == "__main__":
    test = Lab(8852)
    try:
        exercise(test)
        limits_and_recovery(test)
    finally:
        test.close()
