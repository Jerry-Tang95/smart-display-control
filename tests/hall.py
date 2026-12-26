"""Full phone-to-player workflow in a disposable database using synthetic examples."""

from acceptance import ack, login, wait
from support import Lab, ROOT


def guest(page, *keys):
    for key in keys:
        page.locator(f'[data-g="{key}"]').first.click()


def admin_page(page, index):
    if page.viewport_size["width"] <= 980:
        page.click("#menu")
    page.locator(f'#nav [data-id="{index}"]').click()


def publish(page):
    with page.expect_response(lambda r: r.url.endswith("/api/hall") and r.request.method == "POST") as result:
        page.locator('[data-he="publish"]').click()
    assert result.value.ok, result.value.status


def report(lab, route):
    wait(lambda: lab.get("status")["screen"]["report"].get("hall") == route)


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if page.locator("dialog[open]").count():
        assert page.evaluate(
            "document.querySelector('dialog').scrollWidth<=document.querySelector('dialog').clientWidth"
        )


def guide(lab):
    page = lab.tv
    page.set_default_timeout(6000)
    sizes = page.evaluate("""() => Object.fromEntries(Object.entries(Guangda.build(Guangda.defaults))
        .map(([k, v]) => [k, v.length]))""")
    for key, count in sizes.items():
        query = dict(action="exhibit", target=key, detail=count, revision=0)
        assert lab.admin.post("/api/control", data=query).status == 400
        lab.post("control", dict(query, detail=count - 1))
        report(lab, key)
        if key == "hospital":
            assert page.locator(".g-story h1").inner_text() == "四个科室"
    guest(page, "finish")
    report(lab, "")
    page.locator("#moreEntry").click()
    page.wait_for_selector(".g-gallery")
    report(lab, "cases")
    guest(page, "finish")
    page.locator("#touchEntry").click()
    page.wait_for_selector(".g-hero")
    report(lab, "home")
    for kind in ("doctors", "projects", "cases"):
        guest(page, kind)
        assert page.locator(".g-filter button").all_text_contents() == [
            "全部",
            "颌面外科",
            "整形外科",
            "无创科",
            "皮肤科",
        ]
        for dept in ("jaw", "plastic", "aesthetic", "skin"):
            guest(page, "filter:" + dept)
            assert page.locator(".g-card,.g-project").count()
            assert "口腔" not in page.locator("#hall").inner_text()
        guest(page, "filter:")
    guest(page, "detail:0", "mode:split")
    slider = page.locator(".g-split input")
    slider.focus()
    slider.press("End")
    assert slider.input_value() == "100"
    assert page.locator(".g-split").evaluate("e=>e.style.getPropertyValue('--cut')") == "100%"
    guest(page, "media:0", "zoom", "expand")
    page.wait_for_selector(".g-media.is-full")
    page.keyboard.press("Escape")
    assert not page.locator(".g-media.is-full").count()
    guest(page, "add", "bookmark", "list")
    assert "已选 2 项" in page.locator(".g-list").inner_text()
    guest(page, "revisit:0")
    assert "侧面的起伏" in page.locator(".g-detail h1").inner_text()
    guest(page, "back", "forget:0")
    assert "已选 1 项" in page.locator(".g-list").inner_text()
    guest(page, "clear", "cases", "filter:jaw", "detail:0", "department:doctors")
    assert page.locator(".g-card").count() == 1
    guest(page, "detail:0")
    assert "虚拟人物" in page.locator("article").inner_text()
    guest(page, "hospital", "tab:1")
    assert "1973" in page.locator(".g-story").inner_text()
    guest(page, "tab:2", "specialty:plastic")
    assert page.locator(".g-filter [aria-pressed=true]").inner_text() == "整形外科"
    guest(page, "projects", "faceMap", "angle:1")
    assert page.locator(".g-site").count() == 7
    for area in ("eyes", "brow", "cheek", "jaw", "skin", "chin", "nose"):
        guest(page, "spot:" + area)
        assert page.locator(".g-map-results .g-project").count() > 0
    page.locator(".g-map-results .g-project").first.click()
    guest(page, "back")
    assert page.locator(".g-mark.chosen .g-site").inner_text() == "鼻部"
    assert page.locator('[data-g="angle:1"]').get_attribute("aria-pressed") == "true"
    guest(page, "studio", "mirror", "smile")
    assert not page.locator('[data-g="consent"]').count()  # Paired camera defaults to off.
    guest(page, "showExpression")
    assert page.locator(".g-filter [aria-pressed=true]").text_content() == "无创科"
    guest(page, "studio", "light", "petal:0", "petal:1", "petal:2", "petal:3")
    assert page.locator(".g-petal[aria-pressed=true]").count() == 4
    guest(page, "visit")
    assert page.locator(".g-filter [aria-pressed=true]").text_content() == "皮肤科"
    guest(page, "finish")
    report(lab, "")
    print("Four sections, specialty filters, comparison, zoom, questions and touch-only activities PASS")


def editor(lab, page):
    tv = lab.tv
    image = lab.upload(ROOT / "demo/1.jpg", "story2.jpg", "image/jpeg")
    video = lab.upload(ROOT / "test.mp4", "story10.mp4", "video/mp4")
    lab.post("folders", dict(ids=[image, video], category="演示卡片"))
    page.set_default_timeout(6500)
    page.on("dialog", lambda dialog: dialog.accept())
    for w in (1440, 1024, 768, 390, 320):
        page.set_viewport_size(dict(width=w, height=850))
        admin_page(page, 0)
        page.wait_for_selector(".hall-controls")
        fit(page)
        admin_page(page, 8)
        page.wait_for_selector("#he-settings")
        fit(page)
    page.check('[name="camera"]')
    page.select_option('[name="logo"]', str(image))
    page.check('[name="original"]')
    page.wait_for_selector(".he-brand-preview .gd-plate[role=img]")
    page.uncheck('[name="sample-doctors"]')
    page.fill('[name="idle"]', "40")
    page.click('[data-he="new:doctors"]')
    form = page.locator("#he-card")
    fit(page)
    form.locator('[name="department"]').select_option("jaw")
    groups = form.locator('[name="jaw_groups"]')
    assert groups.count() == 3 and groups.first.is_visible()
    groups.first.check()
    groups.last.check()
    form.locator('[name="department"]').select_option("skin")
    assert groups.first.is_hidden() and not groups.first.is_checked()
    form.locator('[name="title"]').fill("演示角色 <A>")
    form.locator('[name="subtitle"]').fill("皮肤科 · 虚拟示意")
    form.locator('[name="body"]').fill("这张卡片只用于验证展示流程。")
    form.locator('[name="question"]').fill("怎样准备面诊？")
    form.locator('[type="submit"]').click()
    assert "素材" in page.locator("#he-alert").inner_text()
    form.locator('[name="folder"]').select_option(label="演示卡片")
    form.locator('[data-he="folder"]').click()
    assert page.locator("#he-attached .he-entry").count() == 2
    assert "story2" in page.locator("#he-attached label").first.inner_text()
    form.locator('[data-caption="1"]').fill("介绍视频")
    form.locator('[data-he="up:1"]').click()
    assert "story10" in page.locator("#he-attached label").first.inner_text()
    form.locator('[data-he="down:0"]').click()
    fit(page)
    form.locator('[type="submit"]').click()
    page.wait_for_selector("dialog", state="hidden")
    page.wait_for_selector(".he-list .he-entry")
    draft = lab.get("hall")["draft"]
    assert draft["logo"] == image and draft["original"] == 1
    assert "jaw_groups" not in draft["cards"][0]
    assert tv.request.get(f"/media/{image}").status == 403
    assert [m["id"] for m in draft["cards"][0]["media"]] == [image, video]
    assert draft["cards"][0]["media"][1]["caption"] == "介绍视频"
    assert not tv.request.get("/api/exhibit").json()["cards"]
    with page.expect_popup() as popup:
        page.click(".he-preview")
    preview = popup.value
    guest(preview, "doctors")
    preview.wait_for_selector(".g-brand .gd-plate[role=img]")
    assert preview.locator(".g-card h2").inner_text() == "演示角色 <A>"
    preview.close()
    # Same-specialty references are independent of presentation order.
    page.click('[data-he="new:projects"]')
    form.locator('[name="department"]').select_option("skin")
    form.locator('[name="title"]').fill("肤质示意")
    form.locator('[name="subtitle"]').fill("资料关联测试")
    form.locator('[name="body"]').fill("这张卡片只用于验证项目导航。")
    form.locator('[name="region-skin"]').check()
    form.locator(".he-links summary").click()
    form.locator(".he-links input").check()
    form.locator('[data-he="pick:1"]').click()
    form.locator('[type="submit"]').click()
    page.wait_for_selector("dialog", state="hidden")
    with page.expect_response(lambda r: r.url.endswith("/api/hall") and r.request.method == "POST"):
        page.locator('.he-list [data-he="up:1"]').click()
    assert lab.get("hall")["draft"]["cards"][0]["kind"] == "projects"
    publish(page)
    state = lab.get("status")["state"]
    ack(lab, state["version"])
    assert state["hall"]["camera"] and state["hall"]["idle"] == 40
    assert lab.get("hall")["draft"] is None
    admin_page(page, 0)
    page.locator('[data-action="exhibit"][data-id="3"]').click()
    tv.wait_for_selector(".g-card")
    report(lab, "doctors")
    assert tv.locator(".g-card h2").inner_text() == "演示角色 <A>"
    assert tv.locator(".g-brand .gd-plate span").evaluate(
        "e=>e.style.backgroundImage"
    ).endswith(f'/media/{image}")')
    guest(tv, "detail:0", "linked:projects")
    assert tv.locator(".g-detail h1").inner_text() == "肤质示意"
    guest(tv, "linked:doctors", "media:1")
    movie = tv.locator("#hall video")
    movie.evaluate("e=>e.play()")
    wait(lambda: movie.evaluate("v=>v.currentTime>.3"))
    movie.evaluate("v=>v.dataset.retained='yes'")
    guest(tv, "expand", "expand")
    assert movie.evaluate("v=>v.dataset.retained==='yes' && !v.paused")
    page.locator('[data-action="exhibit"][data-id="7"]').click()
    report(lab, "")
    assert not tv.locator("#hall video").count()
    scene = lab.get("catalog")["scenes"][0]
    scene["items"] = [dict(id=image, seconds=50), dict(id=video, seconds=8)]
    lab.post("scenes", scene)
    lab.post("control", dict(action="auto"))
    tv.get_by_role("button", name="医生详情").click()
    assert tv.locator(".g-detail h1").inner_text() == "演示角色 <A>"
    guest(tv, "back")
    assert tv.locator(".g-card").count() == 1
    guest(tv, "finish")
    print("Responsive editor, natural media order, private drafts, publication, phone cues and video PASS")


def assisted(lab, page):
    tv = lab.tv
    assert page.locator(".hall-controls").bounding_box()["y"] < page.locator(".quick").bounding_box()["y"]
    assert page.locator(".he-warning").is_visible()
    for term, kind, dept, result in (
        ("角 色", "doctors", "skin", "演示角色 <A>"),
        ("肤质示意", "projects", "skin", "肤质示意"),
        ("", "projects", "jaw", "颏成型与颏部形态"),
        ("面部提升", "projects", "plastic", "面部提升"),
        ("医院沿革", "hospital", "", "医院沿革"),
    ):
        page.locator('[data-action="guide"]').click()
        form = page.locator(".he-guide")
        form.locator("input").fill("不会存在的内容")
        assert form.locator("[data-guide]").count() == 0
        form.locator("[name=kind]").select_option(kind)
        form.locator("[name=dept]").select_option(dept)
        form.locator("input").fill(term)
        group = form.locator("[name=jaw_group]")
        if dept == "jaw":
            assert group.is_visible()
            group.select_option("maxillofacial")
            assert form.locator("[data-guide]").count() == 2
            group.select_option("genioplasty")
        else:
            assert group.is_hidden()
        fit(page)
        assert form.locator("[data-guide]").count() == 1
        form.locator("[data-guide]").click()
        page.wait_for_selector("dialog", state="hidden")
        report(lab, kind)
        tv.locator(".g-detail h1,.g-story h1").filter(has_text=result).wait_for()
        if kind == "doctors":
            guest(tv, "bookmark", "add")
        assert tv.locator(".g-ask em").inner_text() == "2"
    guest(tv, "finish")
    report(lab, "")
    print("Phone search, published-only navigation, specialty filters and continuous selections PASS")


def priority(lab):
    tv = lab.tv
    tv.locator("#touchEntry").click()
    guest(tv, "projects", "detail:1", "add", "bookmark")
    wait(lambda: tv.locator(".g-ask em").inner_text() == "2")
    lab.post("control", dict(action="exhibit", target="doctors"))
    report(lab, "doctors")
    assert tv.locator(".g-ask em").inner_text() == "2"
    lab.post("control", dict(action="switch", id=4, minutes=5))
    tv.wait_for_selector("#hall", state="hidden")
    assert not tv.locator("#touchEntry").is_visible()
    lab.post("control", dict(action="auto"))
    tv.locator("#touchEntry").click()
    guest(tv, "list")
    assert not tv.locator(".g-ask em").count()
    # A one-off virtual clock jump exercises both countdown choices without changing the OS clock.
    tv.evaluate("""()=>{
        const now=performance.now.bind(performance);
        window.offset=27000;
        performance.now=()=>now()+offset
    }""")
    tv.wait_for_selector(".g-expire:not([hidden])")
    guest(tv, "stay")
    assert not tv.locator(".g-expire").is_visible()
    tv.evaluate("window.offset+=42000")
    tv.wait_for_selector("#hall", state="hidden")
    report(lab, "")
    assert tv.locator("#touchEntry").is_visible()
    print("Manual takeover, session reset, countdown, continue and automatic exit PASS")


if __name__ == "__main__":
    test = Lab(8783)
    errors = []
    try:
        test.tv.on("pageerror", lambda error: errors.append(str(error)))
        guide(test)
        admin = login(test, mobile=True)
        admin.on("pageerror", lambda error: errors.append(str(error)))
        editor(test, admin)
        assisted(test, admin)
        priority(test)
        assert not errors, errors
    finally:
        test.close()
