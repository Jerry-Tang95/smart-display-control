import shutil

from acceptance import command, login, wait
from hall import admin_page
from remote import operator
from support import ROOT, Lab


def test_folders(lab):
    page = login(lab)
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    folder = lab.data / "参观素材"
    (folder / "视频").mkdir(parents=True)
    shutil.copyfile(ROOT / "demo/0.jpg", folder / "10.jpg")
    shutil.copyfile(ROOT / "demo/1.jpg", folder / "2.jpg")
    shutil.copyfile(ROOT / "test.mp4", folder / "视频/3.mp4")
    (folder / "说明.txt").write_text("test")
    page.click('nav [data-id="1"]')
    page.click('[data-action="uploadFolder"]')
    page.set_input_files("#files", folder)
    wait(lambda: page.locator("#uploads").inner_text().count("上传完成") == 3)
    wait(lambda: page.locator("#category").input_value() == "folder:参观素材")
    assert "已跳过 1" in page.locator("#uploads").inner_text()
    page.click("dialog [data-action=close]")
    page.wait_for_selector("#category option[value='folder:参观素材']", state="attached")
    assert page.locator("#category").input_value() == "folder:参观素材"
    assert page.locator(".tiles article").count() == 3
    page.click('nav [data-id="2"]')
    page.click('[data-action=editScene][data-id="0"]')
    assert page.locator("#folderChoice").input_value() == ""
    page.select_option("#folderChoice", label="参观素材 · 3 份")
    page.click('[data-action="appendFolder"]')
    assert page.locator("dialog [name=name]").input_value() == "参观素材"
    assert page.locator("#items .listrow").count() == 3
    assert page.locator('[data-action="appendFolder"]').is_disabled()
    for width in [390, 320, 1440]:
        page.set_viewport_size(dict(width=width, height=820))
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.evaluate("modal.scrollWidth <= modal.clientWidth")
    page.click("dialog form > button.primary")
    page.wait_for_selector("dialog", state="hidden")
    scene = lab.get("catalog")["scenes"][-1]
    assert [item["name"] for item in scene["items"]] == ["2.jpg", "3.mp4", "10.jpg"]
    print("Folder upload, nested, skipped, ordering, dedup, mobile PASS")
    page.click('nav [data-id="1"]')
    page.select_option("#category", "folder:参观素材")
    page.check("#selectAll")
    page.click("[data-action=moveMedia]")
    page.fill("dialog [name=category]", "重新归类")
    page.click("dialog .primary")
    page.wait_for_selector("dialog", state="hidden")
    wait(lambda: page.locator('#category option[value="folder:重新归类"]').count() == 1)
    catalog = lab.get("catalog")
    assert len([m for m in catalog["media"] if m["category"] == "重新归类"]) == 3
    assert catalog["scenes"][-1] == scene
    assert lab.admin.post("/api/folders", data=dict(ids=[1, 999], category="错误")).status == 409
    assert lab.get("catalog")["media"][-1]["category"] == "演示"
    print("Bulk move, saved playlist unchanged, atomic rollback PASS")
    page.click("[data-action=upload]")
    page.fill("dialog [name=category]", "第二组")
    page.set_input_files("#files", [ROOT / "demo/1.jpg", ROOT / "demo/0.jpg"])
    wait(lambda: page.locator("#uploads").inner_text().count("上传完成") == 2)
    page.click("dialog [data-action=close]")
    wait(lambda: page.locator("#category").input_value() == "folder:第二组")
    assert not errors, errors
    print("Batch upload to named folder PASS")


def batch_delete(lab):
    path = "/api/media/batch-delete"

    def upload(name):
        return lab.upload(ROOT / "demo/0.jpg", name, "image/jpeg")

    active = upload("插播.jpg")
    draft = upload("草稿.jpg")
    live = upload("发布.jpg")
    saved = upload("场景.jpg")
    unused = upload("备用.jpg")
    disabled = upload("停用.jpg")
    outside = upload("其他组.jpg")
    catalog = lab.get("catalog")
    media = {m["id"]: m for m in catalog["media"]}
    lab.post("metadata", dict(media[disabled], enabled=0))
    ids = [active, draft, live, saved, unused, disabled]
    lab.post("folders", dict(ids=ids, category="清理测试"))
    scene = catalog["scenes"][0]
    lab.post("scenes", dict(scene, id=0, name="保留清单", items=[dict(id=saved, seconds=10)]))
    lab.post("scenes", dict(lab.get("catalog")["scenes"][-1], enabled=0))
    for action, mid in (("publish", live), ("draft", draft)):
        hall = lab.get("hall")
        lab.post("hall", dict(action=action, edit=hall["edit"], approved=True, config=dict(hall["live"], logo=mid)))
    assert operator(lab).post(path, data=dict(ids=ids)).status == 403
    assert lab.tv.request.post(path, headers={"X-Display": "1"}, data=dict(ids=ids)).status == 401
    for invalid in ([], [unused, True], [unused, -1], [unused, "1"]):
        assert lab.admin.post(path, data=dict(ids=invalid)).status == 400
    page = login(lab, mobile=True)
    page.set_default_timeout(6000)
    admin_page(page, 1)
    page.select_option("#category", "folder:清理测试")
    button = page.locator('[data-action="batchDeleteMedia"]')
    assert button.is_disabled()
    page.fill("#search", "备用")
    page.check("#selectAll")
    assert button.inner_text() == "批量删除 (1)"
    page.fill("#search", "")
    page.locator(".tiles input").first.check()
    page.locator(".tiles input").nth(1).check()
    assert button.inner_text() == "批量删除 (2)"
    assert page.locator("#selectAll").evaluate("box => box.indeterminate")
    page.check("#selectAll")
    assert button.inner_text() == "批量删除 (6)"
    button.click()
    page.click("dialog .actions [data-action=close]")
    assert page.locator(".tiles input:checked").count() == 6
    assert len(lab.get("catalog")["media"]) == len(media)
    button.click()
    # The screen can take over a selected item while the confirmation is open.
    command(lab, "insert", id=active, minutes=0)
    before = lab.get("status")["version"]
    for width in (320, 390, 1440):
        page.set_viewport_size(dict(width=width, height=810))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth && modal.scrollWidth <= modal.clientWidth")
    page.click("#confirmMediaDelete")
    page.get_by_text("已删除 2 份，跳过 4 份", exact=True).wait_for()
    reasons = page.locator("dialog .media-delete-list").inner_text()
    assert all(label in reasons for label in ("当前播放清单", "展厅草稿", "已发布展厅", "已停用场景"))
    page.wait_for_selector('dialog [data-action=close].primary')
    page.click('dialog [data-action=close].primary')
    wait(lambda: page.locator(".tiles article").count() == 4)
    assert page.locator("#category").input_value() == "folder:清理测试"
    assert button.is_disabled()
    assert lab.get("status")["version"] == before
    remaining = {m["id"] for m in lab.get("catalog")["media"]}
    assert remaining == set(media) - {unused, disabled}
    for mid in (unused, disabled):
        assert not list((lab.data / "media").glob(media[mid]["filename"] + "*"))
    for mid in (active, draft, live, saved, outside):
        assert (lab.data / "media" / media[mid]["filename"]).is_file()
    result = lab.post("media/batch-delete", dict(ids=[active, active, unused]))
    assert result["deleted"] == 0 and len(result["skipped"]) == 2
    page.select_option("#category", "folder:第二组")
    page.check("#selectAll")
    button.click()
    page.click("#confirmMediaDelete")
    page.get_by_text("已删除 2 份，跳过 0 份", exact=True).wait_for()
    wait(lambda: page.locator('#category option[value="folder:第二组"]').count() == 0)
    assert page.locator("#category").input_value() == ""
    assert button.is_disabled()
    print("Bulk deletion, permissions, cancel, protected references, duplicate IDs and files PASS")


if __name__ == "__main__":
    lab = Lab(8775)
    try:
        test_folders(lab)
        batch_delete(lab)
    finally:
        lab.close()
