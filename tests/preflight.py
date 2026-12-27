"""Verify point-in-time preflight and publication guards using disposable fixture files."""

import sqlite3
from contextlib import closing

from acceptance import ack, command
from music import audio_file
from remote import operator
from support import Lab, ROOT


def run(lab):
    assert lab.data.name.startswith(".test-8828-")
    assert lab.tv.request.get("/api/diagnostics").status == 401
    staff = operator(lab)
    for path in ("/api/diagnostics", "/api/usage/media/1", "/api/usage/music/1"):
        assert staff.get(path).status == 403
    command(lab, "auto")
    assert not lab.get("diagnostics")["issues"]
    mid = lab.upload(ROOT / "demo/1.jpg", "演示海报.jpg", "image/jpeg")
    other = lab.upload(ROOT / "demo/0.jpg", "展厅示意.jpg", "image/jpeg")
    audio = lab.data / "演示配乐.wav"
    audio_file(audio, 370)
    track = lab.admin.post("/api/music", multipart={
        "file": dict(name=audio.name, mimeType="audio/wav", buffer=audio.read_bytes())
    }).json()["id"]
    data = lab.get("catalog")
    scene = data["scenes"][0]
    lab.post("scenes", dict(scene, items=[dict(id=mid, seconds=120)] * 2, music_id=track))
    command(lab, "auto")
    lab.post("scenes", dict(scene, revision=scene["revision"] + 1, items=[dict(id=other, seconds=120)]))
    hall = lab.get("hall")
    card = dict(kind="hospital", title="院内展示示意", subtitle="虚构内容", body="仅用于演示",
                media=[dict(id=mid), dict(id=other)])
    config = dict(hall["live"], cards=[card])
    doc = dict(action="publish", edit=hall["edit"], approved=True, config=config)
    doc.update(lab.post("hall", doc))
    ack(lab, lab.get("status")["version"])
    assert lab.tv.request.get(f"/media/{other}").ok
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db:
        music = db.execute("SELECT filename FROM music WHERE id=?", (track,)).fetchone()[0]
    base = lab.data / "media"
    files = {m["id"]: base / m["filename"] for m in data["media"]}
    preview = base / (files[other].name + ".thumb.jpg")
    original = {path: path.read_bytes() for path in (files[mid], preview, base / music)}
    archive = lab.post("backup", {})["name"]
    try:
        files[mid].write_bytes(b"cut")
        preview.write_bytes(b"")
        (base / music).unlink()
        doc.update(lab.post("hall", dict(doc, action="draft")))
        before = lab.get("status")
        stored = lab.get("hall")
        refs = lab.get(f"usage/media/{mid}")["refs"]
        assert len(refs) == 3 and any("草稿" in s for s in refs) and any("当前播放清单" in s for s in refs)
        assert len(lab.get(f"usage/music/{track}")["refs"]) == 1
        report = lab.get("diagnostics")
        assert report["broken"] == 3 and report["total"] == 8
        assert "大小" in str(report["issues"]) and "缩略图" in str(report["issues"]) and "缺失" in str(report["issues"])
        assert not any(name in str(report) for name in (str(lab.data), files[mid].name, music))
        assert lab.admin.post("/api/hall", data=doc).status == 409
        assert lab.admin.post("/api/hall", data=dict(doc, config=dict(config, logo=other, cards=[]))).status == 409
        assert lab.get("hall") == stored and lab.get("status")["version"] == before["version"]
        print("Access rules, no paths, damaged media, empty preview, missing music, references, publication rollback PASS")

        errors = []
        page = lab.browser.new_page(storage_state=lab.admin.storage_state(), viewport=dict(width=1440, height=1030))
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/wordmark.png", lambda route: route.abort())
        page.goto(lab.url + "/admin")
        page.click('nav [data-id="4"]')
        page.add_style_tag(content="#profile {visibility:hidden!important}")
        page.click("#checkPlayer")
        page.wait_for_selector(".check-issue")
        assert page.locator(".check-issue").count() == 3
        page.locator(".check-issue summary").first.click()
        report = page.locator(".check-issue details").first
        page.wait_for_timeout(2150)
        assert report.get_attribute("open") is not None
        (lab.data / "screenshots").mkdir(exist_ok=True)
        page.screenshot(path=lab.data / "screenshots/check.png", full_page=True)
        for width in (320, 390, 820, 1440):
            page.set_viewport_size(dict(width=width, height=844))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        command(lab, "pause")
        page.wait_for_selector(".check-stale:not([hidden])")
        page.click(f'#checkResult [data-area=media][data-item="{mid}"]')
        page.click(f'[data-action=metadata][data-id="{mid}"]')
        page.click("dialog .usage summary")
        page.wait_for_selector("dialog .usage li")
        assert page.locator("dialog .usage li").count() == len(refs)
        page.keyboard.press("Escape")
        page.click('nav [data-id="7"]')
        page.click('[data-action="renameMusic"]')
        page.click("dialog .usage summary")
        page.wait_for_selector("dialog .usage li")
        assert not errors, errors
        print("Manual check retained across heartbeats, stale report hint, layout and media/music references PASS")
        doc.update(lab.post("hall", dict(doc, config=dict(config, enabled=0))))
        assert not lab.get("hall")["live"]["enabled"]
        check = lab.post("backup/verify", dict(name=archive))
        assert len(check["missing"]) == 1 and "音乐" in check["missing"][0]
        fixed = lab.post("backup/refill", dict(name=archive, selection=check["selection"], confirm=True))
        assert fixed["count"] == 1 and (base / music).read_bytes() == original[base / music]
        assert files[mid].read_bytes() == b"cut" and preview.read_bytes() == b""
        assert lab.get("diagnostics")["broken"] == 2
        print("Missing music restored, existing truncated media and empty thumbnails untouched PASS")
    finally:
        for path, blob in original.items():
            path.write_bytes(blob)
    doc.update(lab.post("hall", doc))
    command(lab, "auto")
    assert not lab.get("diagnostics")["issues"]
    print("Disable while damaged, re-enable after repair, clean rescan PASS")


if __name__ == "__main__":
    test = Lab(8828)
    try:
        run(test)
    finally:
        test.close()
