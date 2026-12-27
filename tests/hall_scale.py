"""Exercise capacity, publication races and a full catalogue on touch + staff screens."""

from acceptance import ack, login
from hall import fit, guest, report
from support import Lab, ROOT

SECTIONS = ("cases", "projects", "doctors", "hospital")
DEPARTMENTS = ("jaw", "plastic", "aesthetic", "skin")


def catalogue(lab):
    images = [
        lab.upload(ROOT / f"demo/{i % 4}.jpg", f"virtual-{i + 1}.jpg", "image/jpeg")
        for i in range(12)
    ]
    cards = []
    for i in range(100):
        card = dict(
            ref=i + 1,
            kind=SECTIONS[i % 4],
            department=DEPARTMENTS[i // 4 % 4],
            title=f"虚构导览 {i + 1:03}" + "形" * 14 + "ABCDEFGH",
            subtitle="A" * 60,
            body="本段仅用于文字展示和滚动测试。" * 20 + "Z" * 50,
            question="问题" * 38 + str(i),
            media=[dict(id=mid, caption=f"{j + 1:02}" + "角度" * 11) for j, mid in enumerate(images)],
        )
        if card["kind"] == "projects":
            card.update(regions=["skin", "cheek"], related=[i, i + 2])
        cards.append(card)
    return dict(lab.get("hall")["live"], samples=[], cards=cards)


def publish(lab, config):
    command = dict(action="publish", approved=True, edit=lab.get("hall")["edit"], config=config)
    lab.post("hall", command)
    ack(lab, lab.get("status")["state"]["version"])


def capacity(lab):
    config = catalogue(lab)
    cards = config["cards"]
    request = dict(action="draft", edit=0)
    for invalid in (cards + [dict(cards[0], ref=101)], [dict(cards[0], media=cards[0]["media"] * 2)]):
        request.update(config=dict(config, cards=invalid))
        assert lab.admin.post("/api/hall", data=request).status == 400
    publish(lab, config)
    assert len(lab.get("guide")["cards"]) == 100
    assert len(lab.tv.request.get("/api/exhibit").json()["cards"][99]["media"]) == 12
    lab.stop()
    lab.start()
    assert len(lab.get("hall")["live"]["cards"]) == 100
    lab.tv.reload()
    lab.tv.wait_for_selector("#touchEntry")
    lab.tv.locator("#touchEntry").click()
    for w, h in ((320, 568), (768, 1024), (1080, 1920), (1366, 768), (1920, 1080)):
        tv = lab.tv
        tv.set_viewport_size(dict(width=w, height=h))
        guest(tv, "doctors", "group:-1")
        # The last card must remain reachable after the tiles reflow.
        tv.locator('[data-g="detail:24"]').click()
        assert "099" in tv.locator(".g-detail h1").inner_text()
        guest(tv, "media:11")
        assert "12" in tv.locator(".g-frame .g-caption").inner_text()
        guest(tv, "linked:projects")
        assert "098" in tv.locator(".g-detail h1").inner_text()
        guest(tv, "linked:cases")
        assert "097" in tv.locator(".g-detail h1").inner_text()
        guest(tv, "projects", "faceMap", "spot:skin")
        assert tv.locator(".g-map-results .g-project").count() == 25
        tv.locator(".g-map-results .g-project").last.click()
        guest(tv, "hospital", "tab:24")
        assert "100" in tv.locator(".g-story h1").inner_text()
        guest(tv, "detail:24")
        assert "100" in tv.locator(".g-detail h1").inner_text()
        guest(tv, "bookmark", "add", "list")
        assert "已选 2 项" in tv.locator(".g-list").inner_text()
        guest(tv, "clear")
        fit(tv)
    guest(lab.tv, "finish")
    report(lab, "")
    print("100 cards x 12 media, restart, long text, scrolling and linked content at five sizes PASS")
    return config


def check_guide_rows(page):
    # The scroll container can fit the viewport while individual buttons
    # collapse to their minimum height and overlap the following result.
    choices = page.locator(".he-choices")
    for width, height in ((1908, 944), (320, 568), (390, 844)):
        page.set_viewport_size(dict(width=width, height=height))
        fit(page)
        assert choices.evaluate("""list => {
            if (list.scrollWidth > list.clientWidth || list.scrollHeight <= list.clientHeight) return false;
            return [...list.children].every(button => {
                const box = button.getBoundingClientRect();
                return [...button.querySelectorAll("small, b, i")].every(child => {
                    const rect = child.getBoundingClientRect();
                    return rect.top >= box.top && rect.bottom <= box.bottom &&
                           rect.left >= box.left && rect.right <= box.right;
                });
            });
        }"""), (width, height)
    choices.locator("[data-guide]").last.scroll_into_view_if_needed()
    assert choices.evaluate("list => list.scrollTop > 0")


def conflict(lab, config):
    phone = login(lab, mobile=True)
    phone.set_default_timeout(8000)
    with phone.expect_response(lambda r: r.url.endswith("/api/guide")) as loaded:
        phone.locator('[data-action="guide"]').click()
    assert loaded.value.ok and len(loaded.value.json()["cards"]) == 100
    phone.locator(".he-guide").wait_for()
    assert phone.locator("[data-guide]").count() == 100
    check_guide_rows(phone)
    phone.locator(".he-guide input").fill("099")
    assert phone.locator("[data-guide]").count() == 1
    assert phone.locator(".he-choices").evaluate("list => list.scrollTop === 0")
    fit(phone)
    publish(lab, dict(config, cards=list(reversed(config["cards"]))))
    phone.locator("[data-guide]").click()
    phone.locator('.he-guide [role="alert"]').filter(has_text="已更新").wait_for()
    assert lab.tv.locator("#touchEntry").is_visible()
    phone.locator('dialog [data-action="close"]').click()
    phone.locator('[data-action="guide"]').click()
    phone.locator(".he-guide input").fill("099")
    phone.locator("[data-guide]").click()
    report(lab, "doctors")
    assert "099" in lab.tv.locator(".g-detail h1").inner_text()
    print("Concurrent publish refused a stale phone selection and fresh lookup opened the correct doctor PASS")


def admin_filter(lab):
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), viewport=dict(width=1280, height=900))
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.route("**/wordmark.png", lambda route: route.abort())
    page.goto(lab.url + "/admin")
    page.click('nav [data-id="8"]')
    query = page.locator("#he-card-query")
    query.fill("０９９ 医生")
    page.select_option("#he-card-kind", "doctors")
    visible = page.locator(".he-list .he-entry:visible")
    assert visible.count() == 1 and "099" in visible.inner_text()
    assert visible.locator('[data-he^="down:"]').is_disabled()
    assert not page.locator(".he-dirty").inner_text() and page.is_visible(".he-preview")
    for width in [320, 390, 820, 1440]:
        page.set_viewport_size(dict(width=width, height=850))
        fit(page)
    before = lab.get("hall")["live"]
    visible.locator('[data-he^="open:"]').click()
    assert "099" in page.input_value('#he-card [name="title"]')
    page.fill('#he-card [name="subtitle"]', "检索后修改的虚构副标题")
    page.click('#he-card [type=submit]')
    page.wait_for_selector("dialog", state="hidden")
    assert query.input_value() == "０９９ 医生" and visible.count() == 1
    after = lab.get("hall")
    assert after["live"] == before
    assert [c["ref"] for c in after["draft"]["cards"] if "检索后" in c["subtitle"]] == [99]
    page.click("#he-clear")
    assert visible.count() == 100
    page.select_option("#he-card-dept", "jaw")
    assert 0 < visible.count() < 100
    page.select_option("#he-card-kind", "hospital")
    assert visible.count() == 25 and page.is_disabled("#he-card-dept")
    page.fill("#he-settings [name=idle]", "136")
    assert not page.is_visible(".he-preview")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.click('nav [data-id="1"]')
    assert page.input_value("#he-settings [name=idle]") == "136"
    assert not errors, errors
    page.close()
    print("100-card admin search, stable original ref, draft isolation, hidden moves and unsaved navigation guard PASS")


if __name__ == "__main__":
    test = Lab(8787)
    errors = []
    try:
        test.tv.set_default_timeout(7000)
        test.tv.on("pageerror", lambda error: errors.append(str(error)))
        conflict(test, capacity(test))
        admin_filter(test)
        assert not errors, errors
    finally:
        test.close()
