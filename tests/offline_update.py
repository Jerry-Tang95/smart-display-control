"""Exercise the actual offline ZIP in disposable, initialized Windows players."""

import hashlib
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from acceptance import wait
from hall_api import item
from player_update import run
from scene_media import card
from support import EDGE, ROOT
from update import ARCHIVE, digest

PORT = 8853
URL = f"http://127.0.0.1:{PORT}"
ZIP = "SmartDisplay-Offline-v2.4.0.zip"
BASE = ROOT / ".test-offline-240"
RELEASES = ROOT / ".test-portable"


def install(kit, player, answer="Y", expected=0):
    # Leave the real service on loopback, make ordinary external HTTP(S) unusable.
    offline = "http://127.0.0.1:1"
    env = dict(os.environ, DISPLAY_UPDATE_TEST="1", HTTP_PROXY=offline, HTTPS_PROXY=offline,
               NO_PROXY="127.0.0.1", PYTHONHOME="invalid", PYTHONPATH="invalid")
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "离线更新.cmd", str(player / "Start.cmd")],
        cwd=kit, input=(answer + "\r\n").encode(), env=env, capture_output=True, timeout=360,
    )
    text = result.stdout.decode("utf8", errors="replace")
    assert result.returncode == expected, (result.returncode, text[-190:])
    return text


def compare(root, tag):
    with zipfile.ZipFile(RELEASES / tag / ARCHIVE) as archive:
        for name in archive.namelist():
            rel = name.split("/", 1)[1]
            assert digest(root / rel) == hashlib.sha256(archive.read(name)).hexdigest(), rel


def preview(pw, api, image, movie):
    browser = pw.chromium.launch(executable_path=EDGE, headless=True)
    try:
        page = browser.new_page(storage_state=api.storage_state(), viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
        page.goto(URL + "/admin")
        page.click('nav [data-id="2"]')
        page.click('[data-action=editScene][data-id="1"]')
        rows = page.locator("#items .listrow")
        rows.first.wait_for()
        count = rows.count()
        page.click("[data-action=append]")
        card(page, image).locator(".scene-thumb").click()
        page.click(".sm-zoom")
        wait(lambda: page.locator(".sm-stage img").evaluate("el=>el.naturalWidth > 0"))
        page.click(".sm-select")
        page.keyboard.press("Escape")
        page.click("[data-kind=video]")
        card(page, movie).locator(".scene-thumb").click()
        player = page.locator(".sm-stage video")
        wait(lambda: player.evaluate("v=>v.currentTime>0.1 && v.controls && v.muted"))
        player.evaluate("v=>v.currentTime=3")
        wait(lambda: player.evaluate("v=>v.currentTime>=3"))
        page.click(".sm-select")
        page.click(".sm-add")
        assert rows.count() == count + 2
        page.click("[data-action=undoList]")
        assert rows.count() == count and not errors
    finally:
        browser.close()


def check(base, tag, kit_zip):
    with zipfile.ZipFile(kit_zip) as kit:
        assert not kit.testzip()
        kit.extractall(base)
    kit = base / kit_zip.stem
    with zipfile.ZipFile(RELEASES / tag / ARCHIVE) as old:
        old.extractall(base)
    root = base / "SmartDisplay-Player"
    data = root / "data"
    backups = base / "SmartDisplay-Player-backups"
    custom = root / "AutoStart.cmd"
    custom.write_bytes(b"@echo off\r\n")
    mark = root / "web/hall/wordmark.png"
    mark.write_bytes((ROOT / "demo/1.jpg").read_bytes())
    assert not data.exists()
    assert "已初始化" in install(kit, root, expected=1)
    assert not data.exists() and not backups.exists()
    running = tag != "v2.2.0"

    with sync_playwright() as pw:
        api = pw.request.new_context(base_url=URL, extra_http_headers={"X-Display": "1"})

        def read(name):
            result = api.get("/api/" + name)
            assert result.ok, (name, result.status)
            return result.json()

        def post(name, value):
            result = api.post("/api/" + name, data=value)
            assert result.ok, (name, result.status)

        def upload(name, mime):
            path = ROOT / "demo" / name
            res = api.post("/api/media", multipart={"file": dict(name=path.name, mimeType=mime, buffer=path.read_bytes())})
            assert res.ok
            return res.json()["id"]

        run(root, f"Start.cmd --port {PORT}")
        try:
            credentials = dict(name=secrets.token_hex(5), password=secrets.token_hex(18))
            post("login", dict(credentials, code=(data / "setup.txt").read_text()))
            image, movie = upload("0.jpg", "image/jpeg"), upload("guangda/tour.mp4", "video/mp4")
            hall = read("hall")
            config = dict(hall["live"], cards=[dict(item(image), kind="projects", title="演示项目"),
                                               dict(item(movie), kind="cases", title="示例短片")])
            post("hall", dict(edit=hall["edit"], config=config, action="publish", approved=True))
            post("schedules", dict(name="未来排期", scene=2, priority=1, first="2038-01-01", last="2038-01-01",
                                   start="12:00", end="13:00", days="0123456", enabled=1, special=0))
            post("scenes", dict(read("catalog")["scenes"][0], id=0, name="演示清单"))
            before, original = read("catalog"), read("hall")
            wait(lambda: read("status")["screen"]["online"], 30)
            pid = (data / "server.pid").read_text()
            if tag != "v2.1.0":
                wait(lambda: len(list((data / "media").glob("*.cover-v1.jpg"))) == len(before["media"]), 30)
            keep = [mark, custom, data / "pair.txt", *(data / "media").iterdir()]
            preserved = {p.relative_to(root): digest(p) for p in keep}
            if tag == "v2.3.0":
                payload = kit / "files/patch.zip"
                original_payload = payload.read_bytes()
                payload.write_bytes(original_payload[:-1])
                assert "SHA-256" in install(kit, root, expected=1)
                payload.write_bytes(original_payload)
                assert "已取消" in install(kit, root, answer="N")
                assert not backups.exists() and (data / "server.pid").read_text() == pid
                assert read("status")["screen"]["online"]
                print("Damaged archive and cancellation left the live instance untouched PASS")
            if not running:
                run(root, "Stop.cmd")
                # Model a window which exited just after Stop.cmd stopped waiting for Edge.
                with subprocess.Popen(["cmd.exe", "/d", "/c", "exit 0"]) as ended:
                    assert ended.wait() == 0
                    marker = str(ended.pid)
                (data / "player.pid").write_text(marker, encoding="ascii")
                db = digest(data / "display.sqlite")
                # Force a real sharing violation after several earlier replacements.
                with (root / "web/scene-editor.js").open("rb"):
                    note = install(kit, root, expected=1)
                    assert "已还原" in note, note[-380:]
                compare(root, tag)
                assert not (root / "web/scene-media.js").exists()
                assert digest(data / "display.sqlite") == db
                print("Locked file rolled the partial update back to the original release PASS")
            previous = set(backups.glob("*"))
            assert "已更新至 v2.4.0" in install(kit, root)
            backup, = set(backups.glob("*")) - previous
            compare(backup, tag)
            compare(root, "v2.4.0")
            assert (backup / "data/display.sqlite").is_file()
            assert all(digest(root / rel) == digest(backup / rel) == val for rel, val in preserved.items())
            if running:
                assert (data / "server.pid").read_text() != pid
                assert (data / "server.port").read_text().endswith(f":{PORT}")
            else:
                assert not (data / "server.pid").exists() and not (data / "server.port").exists()
                assert (data / "player.pid").read_text(encoding="ascii") == marker
                assert digest(data / "display.sqlite") == db == digest(backup / "data/display.sqlite")
                run(root, f"Start.cmd --port {PORT}")
            post("login", credentials)
            after = read("catalog")
            for key in ("media", "scenes", "plans", "users", "default", "standby", "music"):
                assert before[key] == after[key], key
            assert read("hall") == original
            wait(lambda: read("status")["screen"]["online"], 30)
            preview(pw, api, image, movie)
            assert read("catalog")["scenes"] == before["scenes"]
            pid = (data / "server.pid").read_text()
            assert "无需更新" in install(kit, root)
            assert (data / "server.pid").read_text() == pid and set(backups.glob("*")) == previous | {backup}
            print(tag, "offline update, verified backup, state, pairing, data, branding, image/video and repeat PASS")
        finally:
            if (data / "server.pid").exists() or (data / "player.pid").exists():
                run(root, "Stop.cmd")
            api.dispose()


if __name__ == "__main__":
    with socket.socket() as probe:
        probe.settimeout(.2)
        assert probe.connect_ex(("127.0.0.1", PORT)) != 0
    package = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else BASE / ZIP
    assert package.name == ZIP and package.is_file()
    BASE.mkdir(exist_ok=True)
    for release in sys.argv[2:] or ("v2.3.0", "v2.2.0", "v2.1.0"):
        assert release in ("v2.1.0", "v2.2.0", "v2.3.0")
        with tempfile.TemporaryDirectory(dir=BASE, prefix=".test-离线更新 现场 ") as temp:
            assert Path(temp).resolve().parent == BASE
            check(Path(temp), release, package)
