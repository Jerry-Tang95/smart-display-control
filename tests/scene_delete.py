"""Only administrators can delete an unreferenced scene using its current revision."""
import sqlite3
from contextlib import closing

from acceptance import command, login
from hall import admin_page
from music import audio_file
from remote import operator
from support import Lab


def check(lab):
    catalog = lab.get("catalog")
    media = catalog["media"]
    initial = catalog["scenes"][0]
    audio = lab.data / "music.wav"
    audio_file(audio, 440)
    track = lab.admin.post(
        "/api/music", multipart={"file": {"name": "music.wav", "mimeType": "audio/wav",
                                          "buffer": audio.read_bytes()}}
    ).json()["id"]
    lab.post("scenes", dict(initial, id=0, name="独立演示", music_id=track, music_enabled=1))
    scene = lab.get("catalog")["scenes"][-1]
    sid = scene["id"]
    path = f"/api/scenes/{sid}?revision={scene['revision']}"
    staff = operator(lab)
    assert staff.delete(path).status == 403
    staff.dispose()
    assert lab.tv.request.delete(path, headers={"X-Display": "1"}).status == 401
    for name in ("default", "standby"):
        target = next(s for s in catalog["scenes"] if s["id"] == int(catalog[name]))
        assert lab.admin.delete(f"/api/scenes/{target['id']}?revision={target['revision']}").status == 409
    assert lab.admin.delete(f"/api/scenes/{sid}").status == 409
    command(lab, "switch", id=sid, minutes=5)
    assert lab.admin.delete(path).status == 409
    command(lab, "auto")
    lab.post("schedules", dict(name="演示排期", scene=sid, priority=1, first="2030-01-01",
                               last="2030-01-01", start="12:00", end="13:00", days="0123456",
                               enabled=1, special=0))
    plan = lab.get("catalog")["plans"][0]
    assert lab.admin.delete(path).status == 409
    lab.post("schedules", dict(id=plan["id"], revision=plan["revision"], enabled=0))
    assert lab.admin.delete(path).status == 409
    plan = lab.get("catalog")["plans"][0]
    assert lab.admin.delete(f"/api/schedules/{plan['id']}?revision={plan['revision']}").ok
    lab.post("scenes", dict(scene, enabled=0))
    assert lab.admin.delete(path).status == 409
    print("Scene permissions, active playback, default, standby, enabled and disabled plans, stale revision PASS")
    page = login(lab, mobile=True)
    page.set_default_timeout(8000)
    admin_page(page, 2)
    page.wait_for_selector("#sceneFilter")
    page.fill("#sceneFilter", "独立")
    page.select_option("#sceneStatus", "0")
    button = page.locator(f'[data-action="deleteScene"][data-id="{sid}"]')
    page.once("dialog", lambda dialog: dialog.dismiss())
    button.tap()
    assert button.is_visible()
    state = lab.get("status")
    confirm = []

    def approve(dialog):
        confirm.append(dialog.message)
        dialog.accept()

    page.once("dialog", approve)
    with page.expect_response(lambda r: r.request.method == "DELETE") as response:
        button.tap()
    assert response.value.ok, (response.value.status, response.value.json().get("error"))
    assert "独立演示" in confirm[0] and "素材库" in confirm[0], confirm
    page.wait_for_selector("#sceneCount:text('没有匹配的场景')")
    assert page.input_value("#sceneFilter") == "独立" and page.input_value("#sceneStatus") == "0"
    after = lab.get("catalog")
    assert after["media"] == media and any(t["id"] == track for t in after["music"])
    assert not any(s["id"] == sid for s in after["scenes"])
    assert lab.get("status")["version"] == state["version"]
    assert lab.get("status")["scene_epoch"] > state["scene_epoch"]
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db:
        assert not db.execute("SELECT * FROM scene_items WHERE scene=?", (sid,)).fetchone()
        assert not db.execute("PRAGMA foreign_key_check").fetchone()
    assert lab.admin.delete(path).status == 409
    print("Mobile confirmation, cancel, delete, filters, media, music, playback continuity and cleanup PASS")


if __name__ == "__main__":
    lab = Lab(8844)
    try:
        check(lab)
    finally:
        lab.close()
