"""Doctor archives stay in drafts. Exercise the same projection on staff and device routes."""
import json
import os
import subprocess
import zipfile
from copy import deepcopy

from acceptance import ack, login
from hall import admin_page, fit
from hall_api import item
from support import Lab, ROOT


def load_pack(lab, names, serial):
    """A real subprocess with fictional source files and an isolated, stopped database."""
    lab.stop()
    pack = lab.data / f"example-{serial}.zip"
    journal = lab.data / f"added-{serial}.json"
    cards = []
    with zipfile.ZipFile(pack, "w") as out:
        for i, name in enumerate(names):
            photo = f"{i}.jpg"
            out.write(ROOT / f"demo/{i}.jpg", photo)
            cards.append(dict(title=name, photo=photo, department="jaw", subtitle="示例方向", body="虚构资料",
                              profile=dict(role="示意职称", credits=[dict(org="虚构机构", role="示例")],
                                           topics=[dict(title="示例专题", region="chin", body="项目介绍",
                                                        question="有哪些问题值得在面诊时提出？")])))
        out.writestr("profiles.json", json.dumps(dict(doctors=cards, version=1)))
    subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "-B", "-X", "utf8", "-c",
                    "import sys,server; server.import_doctor_pack(*sys.argv[1:])", str(pack), str(journal)],
                   cwd=ROOT, env=dict(os.environ, DISPLAY_DATA=str(lab.data)), check=True)
    lab.start()
    lab.tv.reload()
    lab.tv.wait_for_selector("#touchEntry")
    return json.loads(journal.read_text(encoding="utf8"))


def exercise(lab):
    mid = lab.upload(ROOT / "demo/3.jpg", "demo.jpg", "image/jpeg")
    initial = lab.get("hall")
    current = dict(initial["live"], cards=[
        dict(item(mid), ref=40, title="虚构医生甲"),
        dict(item(mid), ref=1, kind="projects", title="同科室项目"),
        dict(item(mid), ref=2, kind="projects", department="skin", title="另一科室项目"),
    ])
    lab.post("hall", dict(action="publish", config=current, edit=initial["edit"], approved=True))
    before = lab.get("hall")
    names = ["虚构医生甲", "虚构医生乙", "虚构医生丙"]
    journal = load_pack(lab, names, 1)
    assert len(journal) == 6 and all((lab.data / entry).is_file() for entry in journal)
    state = lab.get("hall")
    assert state["live"] == before["live"] and state["draft"]["cards"][:3] == before["live"]["cards"]
    assert state["edit"] == before["edit"] + 1
    assert lab.admin.post("/api/hall", data=dict(action="discard", edit=before["edit"])).status == 409
    assert len(lab.get("hall?preview=1")["preview"]["cards"]) == 7
    assert lab.tv.request.get("/api/hall?preview=1").status == 401
    config = state["draft"]
    second, third = config["cards"][-2:]
    assert [second["title"], third["title"]] == names[1:]
    portraits = [c["media"][0]["id"] for c in (second, third)]
    assert all(lab.tv.request.get(f"/media/{i}").status == 403 for i in portraits)
    print("Same-name skip, draft-only import, optimistic locking and private photos PASS")

    def submit(config, status=200):
        edit = lab.get("hall")["edit"]
        result = lab.admin.post("/api/hall", data=dict(action="publish", approved=True, edit=edit, config=config))
        assert result.status == status, result.status
        if status == 200:
            ack(lab, lab.get("status")["state"]["version"])

    for patch in (dict(x=-1), dict(y=True), dict(scale=151), dict(role="名" * 33),
                  dict(credits=[dict(org="单位")] * 9), dict(topics=[{}] * 7),
                  dict(topics=[dict(title="测试", body="测试", region="face", link=2)]),
                  dict(topics=[dict(title="测试", body="测试", region="missing")])):
        bad = deepcopy(config)
        bad["cards"][-1]["profile"].update(patch)
        submit(bad, 400)
    second["hidden"] = 1
    third["profile"]["topics"][0]["link"] = 1
    config["cards"][1]["related"] = [second["ref"]]
    submit(config)
    live = lab.tv.request.get("/api/exhibit").json()
    assert len(live["cards"]) == 5 and not live["cards"][1]["related"]
    assert len(lab.get("hall")["live"]["cards"]) == 5
    assert lab.tv.request.get(f"/media/{portraits[0]}").status == 403
    assert lab.admin.delete(f"/api/media/{portraits[0]}").status == 409
    assert lab.tv.request.get(f"/media/{portraits[1]}").ok
    guide = lab.get("guide")
    assert len(guide["cards"]) == 5
    assert all(set(c) <= {"kind", "department", "title", "subtitle", "jaw_groups"} for c in guide["cards"])
    assert names[2] in guide["cards"][-1]["subtitle"]
    cue = dict(action="exhibit", target="projects", detail=2, revision=guide["revision"])
    lab.post("control", cue)
    page = lab.tv
    page.wait_for_selector(".p-project")
    page.locator('[data-g="add"]').click()
    page.locator('.p-project [data-g^="related:doctors:"]').click()
    assert page.locator(".p-heading h1").inner_text() == names[2]
    page.locator(".p-topic").click()
    page.locator('.p-project [data-g^="related:projects:"]').first.click()
    assert page.locator(".g-detail h1").inner_text() == "同科室项目"
    print("Schema validation, hidden profile isolation, staff cue and linked project round trips PASS")
    config["cards"].remove(third)
    second["title"] = "虚构医生修改后"
    second["hidden"] = 0
    submit(config)
    assert lab.admin.post("/api/control", data=cue).status == 409
    saved = lab.get("hall")
    assert load_pack(lab, names, 2) == [] and lab.get("hall") == saved
    assert lab.admin.get(f"/media/{portraits[1]}").ok
    print("Stale guide rejected, edited and deleted records stay changed, original media retained PASS")


def editor(lab):
    """Use the actual admin dialog and keep all edits in an unpublished draft."""
    before = lab.get("hall")["live"]
    index = len(before["cards"])
    page = login(lab)
    admin_page(page, 8)

    def action(key):
        page.locator(f'[data-he="{key}"]').click()

    def field(name):
        return page.locator(f'#he-card [name="{name}"]')

    def save():
        page.locator("#he-card [type=submit]").click()
        page.locator("dialog").wait_for(state="hidden")

    def mutate(key):
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/hall")) as result:
            action(f"{key}:{index}")
        assert result.value.ok
        page.wait_for_function('()=>!document.querySelector(".he-board").inert')

    action("new:doctors")
    field("title").fill("虚构医生<演示>")
    field("subtitle").fill("示例方向")
    field("body").fill("虚构资料")
    field("doctor_role").fill("示例职称")
    # A corrupt derivative in the editor must fall back to the same authorized source, once.
    previews = []

    def corrupt(route):
        previews.append(route.request.url)
        route.fulfill(content_type="image/webp", body=b"bad")

    preview = lab.url + "/media/*?doctor=card"
    page.route(preview, corrupt)
    field("portrait_upload").set_input_files(ROOT / "demo/1.jpg")
    page.wait_for_function("""()=>!document.querySelector('#he-card').inert &&
        +document.querySelector('[name="doctor_photo"]').value > 0""")
    photo = int(field("doctor_photo").input_value())
    page.wait_for_function("url=>document.querySelector('.he-photo img').src===url", arg=f"{lab.url}/media/{photo}")
    page.locator(".he-photo img").evaluate("img=>img.decode()")
    assert previews == [f"{lab.url}/media/{photo}?doctor=card"]
    page.unroute(preview)
    field("photo-scale").fill("87")
    for i in (1, 2):
        action("topic-add")
        field("topic-title").last.fill(f"示例项目{i}")
        field("topic-body").last.fill("项目介绍")
        field("topic-link").last.select_option("1")
        action("credit-add")
        field("credit-org").last.fill(f"示例机构{i}")
    action("topic-up:1")
    action("credit-remove:0")
    for width in (320, 390, 820, 1440):
        page.set_viewport_size(dict(width=width, height=844))
        fit(page)
    save()
    doctor = lab.get("hall")["draft"]["cards"][index]
    assert doctor["media"][0]["id"] == photo and doctor["profile"]["scale"] == 87
    assert doctor["profile"]["topics"][0]["title"] == "示例项目2"
    assert doctor["profile"]["credits"] == [dict(org="示例机构2", role="")]
    with page.expect_popup() as preview:
        page.locator(f'[data-card="{index}"] .he-doctor-preview').click()
    assert preview.value.locator(".p-id h1").inner_text() == doctor["title"]
    preview.value.close()
    mutate("toggle")
    assert lab.get("hall")["draft"]["cards"][index]["hidden"] == 1
    mutate("toggle")
    action(f"open:{index}")
    assert field("topic-link").first.input_value() == "1"
    field("department").select_option("skin")
    assert field("topic-link").first.input_value() == "0"
    save()
    page.once("dialog", lambda dialog: dialog.accept())
    mutate("remove")
    after = lab.get("hall")
    assert after["live"] == before and after["draft"]["cards"] == before["cards"]
    assert lab.admin.get(f"/media/{photo}").ok
    page.close()
    print("Admin upload, layout, reorder, preview, hide, edit and remove without changing live content PASS")


if __name__ == "__main__":
    test = Lab(8898)
    try:
        exercise(test)
        editor(test)
    finally:
        test.close()
