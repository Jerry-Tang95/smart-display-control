"""Exercise the actual offline ZIP in disposable, initialized Windows players."""

import hashlib
import io
import json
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
from lottery_api import single
from player_update import run
from scene_media import card
from support import EDGE, ROOT
from update import ARCHIVE, check_database, digest
from offline.build import TARGET, PREVIOUS as SUPPORTED

PORT = 8853
URL = f"http://127.0.0.1:{PORT}"
ZIP = f"SmartDisplay-Offline-{TARGET}.zip"
PRIVATE = f"SmartDisplay-Offline-{TARGET}-Clinic.zip"
BASE = ROOT / (".test-offline-" + TARGET[1:].replace(".", ""))
RELEASES = ROOT / ".test-portable"
PREVIOUS = tuple(reversed(SUPPORTED))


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


def fixture_package(base):
    doctor = dict(photo="01.jpg", department="jaw", title="虚构医生甲", subtitle="虚构方向",
                  body="演示资料", question="面诊需准备什么？",
                  profile=dict(role="示例职称", position="示例职位", x=50, y=0, scale=100,
                               credits=[dict(org="示例学会", role="示例委员")],
                               topics=[dict(title="示例项目", subtitle="示例方向", region="jaw",
                                            body="项目内容", question="面诊问题？", link=0)]))
    pack = base / "fixture.zip"
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("profiles.json", json.dumps(dict(version=1, doctors=[doctor])))
        z.write(ROOT / "demo/2.jpg", "01.jpg")
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "portable/offline/build.py"),
                    "--out", str(base), "--doctors", str(pack)], check=True)
    return base / PRIVATE


def rollback_import(kit, root):
    # Force an error immediately after the real child process commits a successful import.
    def inventory(folder):
        return {p.relative_to(folder): digest(p) for p in folder.rglob("*") if p.is_file()}

    original = inventory(root)
    backups = root.parent / (root.name + "-backups")
    existing = set(backups.glob("*"))
    code = """
import sys
sys.path.insert(0, sys.argv.pop(1))
import install
original = install.import_doctors
def fail(*args):
    original(*args)
    raise RuntimeError('post-import-test')
install.import_doctors = fail
try:
    install.main()
except RuntimeError as exc:
    if str(exc) != 'post-import-test':
        raise
else:
    raise AssertionError('fault was not exercised')
"""
    result = subprocess.run([str(root / "runtime/python.exe"), "-B", "-X", "utf8", "-c", code,
                             str(kit / "files"), str(root / "Start.cmd")],
                            input=b"Y\r\n", cwd=kit, capture_output=True, timeout=240)
    assert not result.returncode, result.stderr.decode("utf8", errors="replace")[-200:]
    assert "已还原" in result.stdout.decode("utf8", errors="replace")
    backup, = set(backups.glob("*")) - existing
    assert inventory(backup) == original == inventory(root)


def expected_photos(kit):
    with zipfile.ZipFile(kit / "files/patch.zip") as patch:
        if "doctors.zip" not in patch.namelist():
            return {}
        packed = patch.read("doctors.zip")
        assert hashlib.sha256(packed).hexdigest() == json.loads(patch.read("manifest.json"))["doctors"]["sha256"]
    with zipfile.ZipFile(io.BytesIO(packed)) as images:
        return {row["title"]: hashlib.sha256(images.read(row["photo"])).hexdigest()
                for row in json.loads(images.read("profiles.json"))["doctors"]}


def verify_draft(original, updated, before, after, data, photos):
    assert original["live"] == updated["live"]
    old, new = original["draft"], updated["draft"]
    assert updated["edit"] == original["edit"] + 1
    assert "doctors" not in new["samples"]
    assert [card for card in new["cards"] if card["kind"] != "doctors"] == old["cards"]
    doctors = [card for card in new["cards"] if card["kind"] == "doctors"]
    assert len(doctors) == len(photos)
    media = {row["id"]: row for row in after["media"]}
    for doctor in doctors:
        assert doctor["profile"]["topics"] and doctor["profile"]["credits"]
        photo = media[doctor["media"][0]["id"]]
        assert photo["category"].startswith("展厅医生")
        assert digest(data / "media" / photo["filename"]) == photos[doctor["title"]]
    assert len(after["media"]) == len(before["media"]) + len(photos)
    assert all(media[m["id"]] == m for m in before["media"])
    print("Draft-only profiles, original photos, old cards and published snapshot PASS", len(doctors))


def check(base, tag, kit_zip, *, simulate_failure=False):
    with zipfile.ZipFile(kit_zip) as kit:
        assert not kit.testzip()
        assert TARGET in kit.read(kit_zip.stem + "/离线更新.cmd").decode("utf8")
        guide = kit.read(kit_zip.stem + "/使用说明.txt").decode("utf-8-sig")
        assert TARGET in guide and tag in guide
        kit.extractall(base)
    kit = base / kit_zip.stem
    photos = expected_photos(kit)
    assert bool(photos) == (kit_zip.name == PRIVATE)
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
    running = tag != "v2.2.0" and not simulate_failure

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

        try:
            # A legacy launcher may fail after starting its service. Always
            # clean that instance up before the disposable directory is removed.
            run(root, f"Start.cmd --port {PORT}")
            credentials = dict(name=secrets.token_hex(5), password=secrets.token_hex(18))
            post("login", dict(credentials, code=(data / "setup.txt").read_text()))
            image, movie = upload("0.jpg", "image/jpeg"), upload("guangda/tour.mp4", "video/mp4")
            hall = read("hall")
            config = dict(hall["live"], cards=[dict(item(image), kind="projects", title="演示项目"),
                                               dict(item(movie), kind="cases", title="示例短片")])
            post("hall", dict(edit=hall["edit"], config=config, action="publish", approved=True))
            previous_profile = tag == "v2.8.0" and not photos
            if photos or previous_profile:
                prior = read("hall")
                draft = prior["live"]
                draft["cards"][0]["title"] = "原有草稿项目"
                if previous_profile:
                    photo_id = upload("1.jpg", "image/jpeg")
                    draft["cards"].append(dict(item(photo_id), profile=dict(position="示意职务", x=45, y=8)))
                post("hall", dict(edit=prior["edit"], config=draft, action="draft"))
            post("schedules", dict(name="未来排期", scene=2, priority=1, first="2038-01-01", last="2038-01-01",
                                   start="12:00", end="13:00", days="0123456", enabled=1, special=0))
            post("scenes", dict(read("catalog")["scenes"][0], id=0, name="演示清单"))
            before, original = read("catalog"), read("hall")
            wait(lambda: read("status")["screen"]["online"], 30)
            old_letters = None
            if tag in ("v2.6.0", "v2.6.1", "v2.7.0", "v2.8.0"):
                # Existing installations with guest messages must preserve non-default
                # choices and unapproved records even when the module is off.
                post("pair", dict(code=(data / "pair.txt").read_text()))
                for consent in (True, False):
                    post("letters/submit", dict(text="离线升级虚构留言", consent=consent,
                                                requestId=secrets.token_hex(16)))
                post("letters", dict(action="save", version=read("letters")["version"], status="草稿",
                                     data=["员工祝福", "升级测试", "保留未发布祝福", "示例员工"]))
                post("letters", dict(action="settings", version=read("letters")["version"],
                                     enabled=False, falling=False, tapMode=True, skin=3))
                old_letters = read("letters")
                assert {"草稿", "待审核", "仅院内查看"} <= {row["status"] for row in old_letters["records"]}
            if tag in ("v2.7.0", "v2.8.0"):
                def configure(action, **fields):
                    post("lottery", dict(action=action, revision=read("lottery")["revision"], **fields))

                configure("publish", config=single(), confirm=True)
                configure("toggle", enabled=1)
                eid = read("lottery")["events"][0]["id"]
                if tag == "v2.8.0":
                    configure("rules", id=eid, enabled=1)
                configure("grant", id=eid, total=0)
                offer = read("lottery/display")
                post("lottery/draw", dict(id=eid, ticket=offer["ticket"], revision=offer["revision"],
                                           request=secrets.token_hex(16), style="kapok"))
                assert read("lottery")["events"][0]["stats"]["won"] == 1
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
                if simulate_failure:
                    old_media = {p.name: digest(p) for p in (data / "media").iterdir()}
                    rollback_import(kit, root)
                    assert {p.name: digest(p) for p in (data / "media").iterdir()} == old_media
                    print("Post-import failure rolled back the database and only new media PASS")
                else:
                    # Force a real sharing violation after several earlier replacements.
                    with (root / "web/scene-editor.js").open("rb"):
                        note = install(kit, root, expected=1)
                        assert "已还原" in note, note[-380:]
                    assert not (root / "web/scene-media.js").exists()
                    print("Locked file rolled the partial update back to the original release PASS")
                compare(root, tag)
                assert digest(data / "display.sqlite") == db
            previous = set(backups.glob("*"))
            assert "已更新至 " + TARGET in install(kit, root)
            backup, = set(backups.glob("*")) - previous
            compare(backup, tag)
            compare(root, TARGET)
            assert not list(root.rglob("doctors.zip"))
            assert (backup / "data/display.sqlite").is_file()
            assert all(digest(root / rel) == digest(backup / rel) == val for rel, val in preserved.items())
            if running:
                assert (data / "server.pid").read_text() != pid
                assert (data / "server.port").read_text().endswith(f":{PORT}")
            else:
                assert not (data / "server.pid").exists() and not (data / "server.port").exists()
                assert (data / "player.pid").read_text(encoding="ascii") == marker
                assert db == digest(backup / "data/display.sqlite")
                if not photos:
                    assert digest(data / "display.sqlite") == db
                run(root, f"Start.cmd --port {PORT}")
            post("login", credentials)
            assert check_database(root) == 6
            lottery = read("lottery")
            assert not lottery["frozen"] and not lottery["deleted"]
            if tag in ("v2.7.0", "v2.8.0"):
                event = lottery["events"][0]
                assert lottery["enabled"] and event["id"] == eid
                assert event["config"]["show_rules"] == int(tag == "v2.8.0")
                assert event["stats"]["pending"] == 1
                event["config"]["prizes"][0].update(name="醒狮玩偶", art="lion", stock=2)
                configure("revise", id=eid, confirm=True, total=1, printed=0, config=dict(event["config"], capacity=2))
                assert read(f"lottery/records?event={eid}")["records"][0]["name"] == "小花"
                assert read("lottery")["events"][0]["stats"]["left"] == [1]
                configure("toggle", enabled=0)
                print(tag, "published lottery, rule setting, old prize and pending redemption preserved PASS")
            else:
                assert not lottery["enabled"] and not lottery["events"]
            letters = read("letters")
            if old_letters:
                assert letters == old_letters and not read("letters/display")["items"]
                print("Disabled module, envelope, tap setting, private, pending and draft letters preserved PASS")
            else:
                assert letters["enabled"] and letters["falling"] and not letters["tapMode"]
                assert {r["data"][0] for r in letters["records"]} == {"医院寄语", "员工祝福"}
            after = read("catalog")
            for key in ("scenes", "plans", "users", "default", "standby", "music"):
                assert before[key] == after[key], key
            updated = read("hall")
            if previous_profile:
                assert updated == original and all(c["kind"] != "doctors" for c in read("guide")["cards"])
                filename = next(m["filename"] for m in before["media"] if m["id"] == photo_id)
                for size in ("card", "detail"):
                    view = data / "media" / (filename + f".doctor-{size}-v1.webp")
                    wait(lambda: view.is_file(), 30)
                    response = api.get(f"/media/{photo_id}?doctor={size}")
                    assert response.ok and response.headers["content-type"] == "image/webp"
                    assert response.body() == view.read_bytes()
                assert digest(data / "media" / filename) == digest(ROOT / "demo/1.jpg")
                print("Existing draft photo, automatic card and detail previews, original and live hall preserved PASS")
            if photos:
                verify_draft(original, updated, before, after, data, photos)
                assert all(c["kind"] != "doctors" for c in read("guide")["cards"])
            else:
                assert updated == original and before["media"] == after["media"]
            wait(lambda: read("status")["screen"]["online"], 30)
            preview(pw, api, image, movie)
            assert read("catalog")["scenes"] == before["scenes"]
            pid = (data / "server.pid").read_text()
            assert "无需更新" in install(kit, root)
            assert read("hall") == updated and read("catalog")["media"] == after["media"]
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
    assert package.name in (ZIP, PRIVATE) and package.is_file()
    BASE.mkdir(exist_ok=True)
    for release in sys.argv[2:] or PREVIOUS:
        assert release in PREVIOUS
        with tempfile.TemporaryDirectory(dir=BASE, prefix=".test-离线更新 现场 ") as temp:
            assert Path(temp).resolve().parent == BASE
            check(Path(temp), release, package)
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory(dir=BASE, prefix=".test-医生导入回退 ") as temp:
            check(Path(temp), "v2.4.0", fixture_package(Path(temp)), simulate_failure=True)
