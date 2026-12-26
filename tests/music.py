"""Exercise audio controls with short generated test signals and an isolated database."""

import math
import struct
import wave

from acceptance import command, login, wait
from support import Lab


def audio_file(path, frequency):
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        samples = [int(2800 * math.sin(math.tau * frequency * n / 16000)) for n in range(160000)]
        stream.writeframes(struct.pack("<160000h", *samples))


def test_music(lab):
    page = login(lab)
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    tv = lab.tv
    tracks = [lab.data / "test-a.wav", lab.data / "test-b.wav"]
    for file, freq in zip(tracks, [440, 660]):
        audio_file(file, freq)
    page.click('nav button[data-id="7"]')
    page.click('[data-action="uploadMusic"]')
    page.set_input_files("#files", tracks)
    wait(lambda: page.locator("#uploads").inner_text().count("上传完成") == 2)
    page.click('dialog [data-action="close"]')
    page.wait_for_selector(".music-row audio")
    data = lab.get("catalog")
    assert len(data["music"]) == 2 and len(data["media"]) == 5
    first, second = [t["id"] for t in data["music"]]
    page.locator(".music-row audio").first.evaluate("el => el.play()")
    wait(lambda: page.locator(".music-row audio").first.evaluate("el => el.currentTime") > 0.1)
    assert tv.evaluate("background.paused")
    assert lab.tv.request.get(f"/music/{first}").status == 403
    assert lab.admin.get(f"/music/{first}", headers={"Range": "bytes=0-127"}).status == 206
    assert (
        lab.admin.post(
            "/api/music", multipart={"file": dict(name="broken.mp3", mimeType="audio/mpeg", buffer=b"bad")}
        ).status
        == 400
    )
    print("Independent audio library, local preview, Range, invalid audio and device isolation PASS")

    page.click('nav button[data-id="2"]')
    page.click('[data-action="editScene"][data-id="2"]')
    page.select_option('dialog [name="music_id"]', str(first))
    page.fill('dialog [name="music_volume"]', "45")
    page.locator(".item-music").last.select_option(str(second))
    assert page.is_checked('dialog [name="music_enabled"]')
    page.click("dialog form > button.primary")
    page.wait_for_selector("dialog", state="hidden")
    assert lab.admin.delete(f"/api/music/{second}").status == 409
    page.click('[data-action=previewScene][data-id="2"]')
    page.check("#previewMusic")
    page.click('dialog [data-action="following"]')
    page.click('dialog [data-action="close"]')
    assert tv.evaluate("background.paused")
    page.click('nav button[data-id="0"]')
    page.click('.cards [data-id="2"]')
    wait(lambda: tv.evaluate("trackId") == first and tv.evaluate("background.currentTime") > 0.4)
    assert tv.evaluate("background.volume") == 0.45
    assert tv.evaluate("background.loop")
    assert lab.get("status")["screen"]["report"]["music"]["playing"]
    wait(lambda: page.is_checked("#musicEnabled"))
    position = tv.evaluate("background.currentTime")
    command(lab, "next")
    assert tv.evaluate("active.item.kind") == "video"
    assert tv.evaluate("background.currentTime") >= position
    assert tv.evaluate("active.muted")
    command(lab, "mute")
    assert not tv.evaluate("active.muted") and not tv.evaluate("background.paused")
    command(lab, "pause")
    assert tv.evaluate("background.paused && active.paused")
    command(lab, "resume")
    wait(lambda: tv.evaluate("!background.paused && !active.paused"))
    command(lab, "next")
    wait(lambda: tv.evaluate("trackId") == second and not tv.evaluate("background.paused"))
    print("Scene track, seamless rotation, per-item override, mute, pause and resume PASS")

    mobile = login(lab, True)
    mobile.set_default_timeout(5000)
    mobile.uncheck("#musicEnabled")
    wait(lambda: tv.evaluate("background.paused && trackId===null"))
    mobile.check("#musicEnabled")
    wait(lambda: tv.evaluate("!background.paused"))
    mobile.select_option("#musicSelect", str(first))
    wait(lambda: tv.evaluate("trackId") == first)
    mobile.locator("#musicVolume").evaluate("el=>{el.value=20;el.dispatchEvent(new Event('change'))}")
    wait(lambda: tv.evaluate("background.volume") == 0.2)
    mobile.uncheck("#musicLoop")
    wait(lambda: not tv.evaluate("background.loop"))
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    assert lab.get("status")["state"]["scene"]["id"] == 2
    command(lab, "auto")
    assert tv.evaluate("background.paused") and not lab.get("status")["state"]["music"]["enabled"]
    print("Mobile track selection, music toggle, volume, loop, return to automatic PASS")

    page.click('nav button[data-id="1"]')
    page.click('[data-action=insert][data-id="5"]')
    page.select_option("dialog [name=music_id]", str(first))
    page.click("dialog form > button.primary")
    wait(lambda: tv.evaluate("active.item.id===5 && !background.paused"))
    assert lab.get("status")["state"]["manual"]["insert"]
    print("Single video with selected music PASS")

    backup = lab.post("backup", {})["name"]
    lab.post("restore", dict(name=backup, confirm=True))
    lab.post("login", lab.credentials)
    assert len(lab.get("catalog")["music"]) == 2
    assert lab.admin.get(f"/music/{first}").ok
    assert lab.get("status")["state"]["music"]["enabled"]
    assert not errors, errors
    print("Backup and restore with music PASS")


if __name__ == "__main__":
    lab = Lab(8776)
    try:
        test_music(lab)
    finally:
        lab.close()
