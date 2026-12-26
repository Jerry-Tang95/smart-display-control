import shutil

from acceptance import login, wait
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


if __name__ == "__main__":
    lab = Lab(8775)
    try:
        test_folders(lab)
    finally:
        lab.close()
