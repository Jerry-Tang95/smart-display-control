"""Isolated browser tests for 寄语管理, including a second administrator and a paired visitor."""

from secrets import token_hex

from playwright.sync_api import expect

from acceptance import login
from support import Lab


def submit(lab, text, consent=True):
    result = lab.tv.request.post(
        "/api/letters/submit",
        headers={"X-Display": "1"},
        data=dict(text=text, consent=consent, requestId=token_hex(16)),
    )
    assert result.ok


def player(lab):
    return lab.tv.request.get("/api/letters/display").json()


def check_settings(lab, page):
    panel = page.locator(".letters-admin")
    enable = panel.get_by_label("启用寄语")
    falling = panel.get_by_label("轮播时飘落信封")
    tap = panel.get_by_label("点击显示")
    apply = panel.get_by_role("button", name="应用到轮播")
    expect(enable).to_be_checked()
    expect(falling).to_be_checked()
    expect(tap).not_to_be_checked()
    expect(apply).to_be_disabled()
    with page.expect_response("**/api/letters"):
        enable.uncheck()
    expect(falling).to_be_disabled()
    assert not player(lab)["enabled"]
    enable.check()
    expect(falling).to_be_enabled()
    # Staging an envelope must not apply it when a switch is saved.
    panel.get_by_label("青瓷丝带").check()
    with page.expect_response("**/api/letters"):
        tap.check()
    assert player(lab)["skin"] == 1 and player(lab)["tapMode"]
    with page.expect_response("**/api/letters"):
        falling.uncheck()
    assert not player(lab)["falling"]
    expect(panel.get_by_label("青瓷丝带")).to_be_checked()
    for index, title in enumerate(("橄榄金印", "桃粉心笺", "青瓷丝带", "航空来信")):
        panel.get_by_label(title).check()
        apply.click()
        expect(apply).to_be_disabled()
        expect(panel.locator(".line .muted")).to_contain_text(title)
        assert player(lab)["skin"] == index
    page.reload()
    page.locator('#nav [data-id="9"]').click()
    expect(panel.get_by_label("航空来信")).to_be_checked()
    expect(tap).to_be_checked()
    expect(falling).not_to_be_checked()
    expect(enable).to_be_checked()

    def change_elsewhere(route):
        version = lab.get("letters")["version"]
        lab.post("letters", dict(action="settings", version=version, skin=2, enabled=True, falling=True, tapMode=False))
        route.continue_()

    # Do not overwrite another administrator's settings with an obsolete snapshot.
    page.route("**/api/letters", change_elsewhere, times=1)
    panel.get_by_label("橄榄金印").check()
    apply.click()
    expect(page.locator("#toast")).to_contain_text("寄语设置已更新")
    expect(panel.get_by_label("青瓷丝带")).to_be_checked()
    expect(falling).to_be_checked()
    expect(tap).not_to_be_checked()
    assert player(lab)["skin"] == 2


def check_editor(lab, page):
    panel = page.locator(".letters-admin")
    editor = page.locator(".letter-editor")
    panel.get_by_text("新增寄语").click()
    editor.get_by_label("类型").select_option("员工祝福")
    expect(editor.get_by_label("落款")).to_have_value("接待台员工")
    editor.get_by_label("标题").fill("员工测试")
    editor.get_by_label("正文").fill("   ")
    editor.get_by_text("保存草稿").click()
    expect(editor.locator("[role=alert]")).to_be_visible()
    editor.get_by_label("正文").fill("第一行\n第二行 <img>")
    editor.locator("summary").click()
    expect(editor.locator(".letter-paper p")).to_have_text("第一行\n第二行 <img>")
    expect(editor.locator(".letter-paper div")).to_have_text("接待台员工")
    assert not editor.locator(".letter-paper img").count()
    page.evaluate("document.fonts.ready")
    assert editor.evaluate("el => document.fonts.check('25px Letter')")
    editor.get_by_text("保存草稿").click()
    expect(editor).to_be_hidden()
    row = panel.locator("tbody tr").filter(has_text="员工测试")
    expect(row.locator(".tag")).to_have_text("草稿")
    assert "员工测试" not in str(player(lab)["items"])
    row.get_by_text("编辑").click()
    editor.get_by_label("正文").fill("祝福测试")
    editor.get_by_text("发布到轮播").click()
    expect(row.locator(".tag")).to_have_text("已发布")
    assert "祝福测试" in str(player(lab)["items"])
    row.get_by_text("编辑").click()
    assert not editor.get_by_text("保存草稿").count()
    editor.get_by_label("正文").fill("更新测试")
    editor.get_by_text("保存并更新").click()
    expect(row).to_contain_text("更新测试")
    assert "更新测试" in str(player(lab)["items"])
    row.get_by_text("撤下").click()
    editor.get_by_text("确认撤下").click()
    expect(row.locator(".tag")).to_have_text("已撤下")
    assert "更新测试" not in str(player(lab)["items"])
    row.get_by_text("发布", exact=True).click()
    editor.get_by_text("确认发布").click()
    expect(row.locator(".tag")).to_have_text("已发布")
    panel.get_by_label("寄语类型").select_option("医院寄语")
    assert not row.count()
    panel.get_by_text("新增寄语").click()
    editor.get_by_label("标题").fill("院方测试")
    editor.get_by_label("正文").fill("欢迎测试")
    editor.get_by_text("发布到轮播").click()
    expect(editor).to_be_hidden()
    assert "欢迎测试" in str(player(lab)["items"])


def check_create_retry(lab, page):
    panel = page.locator(".letters-admin")
    editor = page.locator(".letter-editor")
    panel.get_by_text("新增寄语").click()
    data = ["医院寄语", "测" * 19 + "🌷", "🌷" * 120, "落" * 15 + "🌷"]
    for name, value in zip(("标题", "正文", "落款"), data[1:]):
        field = editor.get_by_label(name)
        field.fill(value + "🌷")
        expect(field).to_have_value(value)
    body = editor.get_by_label("正文")
    body.press("Control+Home")
    page.keyboard.insert_text("超出")
    expect(body).to_have_value(data[2])

    def lose_receipt(route):
        assert route.fetch().ok
        route.abort()

    page.route("**/api/letters", lose_receipt, times=1)
    editor.get_by_text("发布到轮播").click()
    error = editor.locator("[role=alert]")
    expect(error).to_contain_text("尚未确认")
    saved = lab.get("letters")
    assert [row["data"] for row in saved["records"]].count(data) == 1
    body.fill("改动原提交")
    editor.get_by_text("发布到轮播").click()
    expect(error).to_contain_text("已保存")
    assert lab.get("letters") == saved
    body.fill(data[2])
    editor.get_by_text("发布到轮播").click()
    expect(editor).to_be_hidden()
    assert lab.get("letters") == saved
    assert [row["data"] for row in player(lab)["items"]].count(data) == 1


def check_reviews(lab, page):
    panel = page.locator(".letters-admin")
    editor = page.locator(".letter-editor")
    panel.get_by_label("寄语类型").select_option("顾客留言")
    panel.locator('[data-filter="全部"]').click()
    submit(lab, "仅院内反馈测试", consent=False)
    submit(lab, "公开反馈测试 <b>原文</b>")
    row = panel.locator("tbody tr").filter(has_text="公开反馈测试")
    expect(row).to_be_visible(timeout=12000)
    assert not panel.get_by_text("编辑").count()
    assert "仅院内反馈测试" not in panel.inner_text()
    panel.locator('[data-state="仅院内查看"] + td button').click()
    expect(editor.locator(".letter-paper")).to_contain_text("仅院内反馈测试")
    assert not editor.locator("button[value]").count()
    editor.get_by_text("关闭").click()
    expect(editor).to_have_count(0)
    row.get_by_text("审核", exact=True).click()
    expect(editor.locator(".letter-paper p")).to_have_text("公开反馈测试 <b>原文</b>")
    assert not editor.locator("input, textarea, .letter-paper b").count()
    assert "反馈测试" not in str(player(lab)["items"])
    # A different incoming message cannot redirect the decision or discard the open review.
    submit(lab, "另一条反馈")
    editor.get_by_text("通过并发布").click()
    expect(editor).to_be_hidden()
    expect(panel.get_by_label("寄语类型")).to_have_value("顾客留言")
    expect(panel.locator('[data-filter="全部"]')).to_have_attribute("aria-pressed", "true")
    expect(row.locator(".tag")).to_have_text("已发布")
    published = str(player(lab)["items"])
    assert "公开反馈测试" in published and "仅院内反馈测试" not in published and "另一条反馈" not in published
    row.get_by_text("撤下").click()
    editor.get_by_text("确认撤下").click()
    expect(row.locator(".tag")).to_have_text("已撤下")
    assert "公开反馈测试" not in str(player(lab)["items"])
    submit(lab, "连续审核测试")
    panel.get_by_label("寄语类型").select_option("顾客留言")
    pending = panel.locator('[data-filter="待审核"]')
    pending.click()
    expect(pending).to_have_text("待审核 2", timeout=12000)
    panel.locator("tbody tr").filter(has_text="连续审核测试").get_by_text("审核", exact=True).click()
    editor.get_by_text("通过并发布").click()
    expect(editor).to_be_hidden()
    expect(pending).to_have_attribute("aria-pressed", "true")
    expect(pending).to_have_text("待审核 1")
    expect(panel.get_by_label("寄语类型")).to_have_value("顾客留言")
    expect(panel.locator("tbody")).to_contain_text("另一条反馈")
    panel.get_by_text("审核", exact=True).click()
    editor.get_by_text("不通过").click()
    expect(editor).to_be_hidden()
    expect(pending).to_have_attribute("aria-pressed", "true")
    expect(pending).to_have_text("待审核 0")
    expect(panel.get_by_label("寄语类型")).to_have_value("顾客留言")
    panel.locator('[data-filter="未通过"]').click()
    expect(panel.locator("tbody .tag")).to_have_text("未通过")
    assert not panel.locator("tbody").get_by_text("发布").count()

    submit(lab, "并发审核测试")
    pending.click()
    panel.get_by_text("审核", exact=True).click(timeout=12000)
    latest = lab.get("letters")
    lab.post("letters", dict(action="status", id=latest["records"][0]["id"], version=latest["version"], status="未通过"))
    editor.get_by_text("通过并发布").click()
    expect(editor.locator("[role=alert]")).to_contain_text("已被其他管理员更新")
    editor.get_by_text("取消").click()
    assert "并发审核测试" not in str(player(lab)["items"])


def check_mobile_and_access(lab, page):
    panel = page.locator(".letters-admin")
    panel.locator('[data-filter="全部"]').click()
    for width in (320, 640, 661, 980, 981, 1180, 1280, 375):
        page.set_viewport_size(dict(width=width, height=812))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    panel.get_by_text("新增寄语").click()
    page.locator(".letter-editor textarea").fill("测" * 120)
    page.locator(".letter-editor summary").click()
    assert page.locator("#modal").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.locator(".letter-editor").get_by_text("取消").click()
    page.click("#menu")
    page.click('#nav [data-id="0"]')
    expect(page.locator(".cards")).to_be_visible()
    expect(panel).to_have_count(0)
    page.click("#menu")
    page.click('#nav [data-id="9"]')
    expect(panel).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    page.click("#profile")
    expect(page.locator("#login")).to_be_visible()
    expect(panel).to_have_count(0)
    assert not page.locator(".letter-editor").count()
    account = dict(name=token_hex(4), password=token_hex(16), role="operator", enabled=1)
    lab.post("users", account)
    page.fill("[name=name]", account["name"])
    page.fill("[name=password]", account["password"])
    page.click("form button")
    expect(page.locator(".cards")).to_be_visible()
    assert not page.locator('#nav [data-id="9"]').count()
    assert page.request.get(lab.url + "/api/letters").status == 403


if __name__ == "__main__":
    lab = Lab(8895)
    try:
        page = login(lab)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(6000)
        assert page.locator('#nav [data-id="8"] + [data-id="9"]').count() == 1
        page.locator('#nav [data-id="9"]').click()
        check_settings(lab, page)
        check_editor(lab, page)
        check_create_retry(lab, page)
        check_reviews(lab, page)
        check_mobile_and_access(lab, page)
        assert not errors, errors
        print("PASS: 寄语设置、四款信封、草稿发布、更新撤下、表情计数、丢回包重试、连续审核、私密留言、并发保护、移动端与权限")
    finally:
        lab.close()
