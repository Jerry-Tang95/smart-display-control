"""Run on Windows against freshly built ZIPs, using a separate Edge profile and port."""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from acceptance import wait
from lottery_api import single
from music import audio_file
from support import EDGE, ROOT

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))
from sqlite_runtime import verify_dll
from build import update_script

PORT = 8781
BASE = f"http://127.0.0.1:{PORT}"


def unpack(output, dest):
    path = output / "SmartDisplay-Player-Windows-x64.zip"
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert not any("/data/" in n or n.endswith((".sqlite", ".pid", ".log")) for n in archive.namelist())
        assert not any(n.lower().startswith(("smartdisplay-player/runtime/packages/bin/",
                                             "smartdisplay-player/runtime/packages/scripts/"))
                       for n in archive.namelist()), "Unexpected build-machine CLI launchers"
        for name in archive.namelist():
            if name.endswith(".dist-info/RECORD"):
                assert not any(row.startswith((b"../../bin/", b"../../Scripts/"))
                               for row in archive.read(name).splitlines()), name
        if epoch := os.environ.get("SOURCE_DATE_EPOCH"):
            # ZIP timestamps have two-second precision.
            stamp = time.gmtime(max(315532800, int(epoch)) // 2 * 2)[:6]
            assert all(info.date_time == stamp for info in archive.infolist())
        for name in ("COPYING.GPLv2", "COPYING.GPLv3", "COPYING.LGPLv2.1", "COPYING.LGPLv3"):
            assert archive.read("SmartDisplay-Player/licenses/" + name) == (ROOT / "portable/licenses" / name).read_bytes()
        assert archive.read("SmartDisplay-Player/README.md") == (ROOT / "portable/Player.md").read_bytes()
        assert archive.read("SmartDisplay-Player/Update.cmd") == update_script()
        for name in ("server.py", "lottery.py", "run.py", "scheduler.py", "storage.py", "seed.py", "diagnostics.py",
                     "archives.py", "covers.py", "sqlite_runtime.py", "requirements.txt"):
            assert archive.read("SmartDisplay-Player/" + name) == (ROOT / name).read_bytes(), name
        for directory in ("web", "demo", "migrations"):
            for source in (ROOT / directory).rglob("*"):
                if source.is_file() and source.name != "wordmark.png" and source.suffix != ".pyc":
                    name = source.relative_to(ROOT).as_posix()
                    assert archive.read("SmartDisplay-Player/" + name) == source.read_bytes(), name
        verify_dll(archive.read("SmartDisplay-Player/runtime/sqlite3.dll"))
        assert b"Copyright" in archive.read("SmartDisplay-Player/runtime/packages/qrcodegen.py")
        print("Packaged service, SQLite, QR code library, migrations, offline assets and scripts match PASS")
        archive.extractall(dest)
    return dest / "SmartDisplay-Player"


def run_cmd(root, command):
    env = dict(
        os.environ,
        PATH=os.environ["SystemRoot"] + r"\System32",
        PYTHONPATH="invalid",
        PYTHONHOME="invalid",
        DISPLAY_DATA="invalid",
    )
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", command, "--port", str(PORT)],
        cwd=root,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=40,
    )
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors="replace") + result.stderr.decode(errors="replace"))


def test_player(player):
    data = player / "data"
    assert not data.exists()
    # Check the atomic handoff and refusal to take over another instance's PID.
    probe = """
import os, run
from pathlib import Path
pid = Path('probe.pid')
run.publish_pid(pid)
assert pid.read_text() == str(os.getpid())
pid.write_text('occupied')
try:
    run.publish_pid(pid)
except FileExistsError:
    assert pid.read_text() == 'occupied'
else:
    raise AssertionError('Overwrote an existing PID')
assert not list(pid.parent.glob('.server-*'))
pid.unlink()
"""
    subprocess.run([str(player / "runtime/python.exe"), "-B", "-c", probe], cwd=player, check=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=EDGE, headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        credentials = {"name": "Test", "password": os.urandom(18).hex()}
        try:
            run_cmd(player, "Start.cmd")
            assert page.goto(BASE + "/admin").ok
            guide = (player / "README.md").read_text(encoding="utf-8-sig").splitlines()[0]
            edition = "光影展厅 " + re.search(r"\bv\d+\.\d+\.\d+\b", guide)[0]
            assert page.title() == f"广大医院 · {edition} · 播控中心"
            assert page.locator("#login .edition").inner_text() == edition
            mark = player / "web/hall/wordmark.png"
            if mark.is_file():
                assert mark.read_bytes() == (ROOT / "web/hall/wordmark.png").read_bytes()
                page.wait_for_selector("#login .gd-original[role=img]", timeout=10000)
                assert page.request.get(BASE + "/assets/hall/wordmark.png").body() == mark.read_bytes()
                print("Private package wordmark, source bytes and loaded login logo PASS")
            else:
                assert page.request.get(BASE + "/assets/hall/wordmark.png").status == 404
                label = page.locator("#login .gd-wordmark")
                label.wait_for(state="visible", timeout=10000)
                assert label.inner_text() == "广大医院" and not label.get_attribute("role")
                print("Public package omits the private wordmark and displays the text name PASS")
            page.fill("[name=code]", (data / "setup.txt").read_text())
            for name, value in credentials.items():
                page.fill(f"[name={name}]", value)
            page.click("form button")
            page.wait_for_selector(".cards")
            assert page.locator("#sidebar .brand small").inner_text() == edition
            print("Packaged login, sidebar and title follow the installed release PASS")
            assert not (data / "setup.txt").exists()

            def status():
                return page.request.get(BASE + "/api/status").json()

            wait(lambda: status()["screen"]["online"], 20)
            screen = status()["screen"]
            assert screen["report"]["id"] == 1
            assert status()["state"]["hall"]["enabled"] == 1
            assert status()["state"]["hall"]["camera"] == 0
            version = status()["version"]
            assert page.request.get(f"{BASE}/api/status?since={version}").json()["state"] is None
            page.locator(".queue .item").first.click()
            page.wait_for_selector(".queue-footer")
            assert status()["version"] == version
            page.keyboard.press("Escape")
            page.click('nav [data-id="3"]')
            page.wait_for_selector(".agenda-spot input[type=time]")
            assert page.locator(".agenda-spans button").count() == 1
            page.click('nav [data-id="4"]')
            page.click("#checkPlayer")
            page.wait_for_selector(".check-metrics")
            assert page.request.get(BASE + "/api/diagnostics").json()["broken"] == 0
            assert page.request.get(BASE + "/api/admin-code").status == 409
            page.click('nav [data-id="0"]')
            assert status()["version"] == version
            print("Packaged queue preview, full-day plan, clean media check and local-only access PASS")
            api = BASE + "/api/lottery"
            def lottery_action(action, **extra):
                revision = page.request.get(api).json()["revision"]
                res = page.request.post(api, data=dict(action=action, revision=revision, **extra),
                                        headers={"X-Display": "1"})
                assert res.ok
            assert not page.request.get(api).json()["enabled"]
            lottery_action("publish", config=single(access="self"), confirm=True)
            lottery_action("toggle", enabled=1)
            wait(lambda: status()["screen"]["report"].get("lottery", {}).get("stage") == "entry", 12)
            lottery_action("toggle", enabled=0)
            wait(lambda: not status()["screen"]["report"].get("lottery"), 12)
            assert status()["version"] == version
            print("Packaged lottery off by default, published entry and removal without a playlist reset PASS")
            page.locator('[data-action="guide"]').click()
            page.locator(".he-guide input").fill("整形外科医生")
            page.locator("[data-guide]").click()
            wait(lambda: status()["screen"]["report"].get("hall") == "doctors", 12)
            page.locator('[data-action="exhibit"][data-id="7"]').click()
            wait(lambda: not status()["screen"]["report"].get("hall"), 12)
            print("Published doctor selected from phone guide in packaged player PASS")
            for target, index in (("doctors", 3), ("model", 6), ("", 7)):
                page.click(f'[data-action="exhibit"][data-id="{index}"]')
                wait(lambda: status()["screen"]["report"].get("hall") == target, 12)
            print("Actual Edge kiosk doctor, 3D and return-to-playback cues PASS")
            print("Embedded runtime, browser login and real Edge kiosk pairing PASS")
            tone = player.parent / "test.wav"
            audio_file(tone, 440)
            page.click('nav button[data-id="7"]')
            page.click('[data-action="uploadMusic"]')
            page.set_input_files("#files", tone)
            page.get_by_text("上传完成", exact=False).first.wait_for()
            page.click('dialog [data-action="close"]')
            page.click('[data-action="playMusic"]')
            wait(lambda: status()["screen"]["report"].get("music", {}).get("playing"), 15)
            print("Music upload and actual Edge kiosk audio playback PASS")
            page.click('nav button[data-id="0"]')
            pid = (data / "server.pid").read_text()
            player_pid = (data / "player.pid").read_text()
            assert (data / "server.port").read_text() == f"{pid}:{PORT}"
            subprocess.run([str(player / "runtime/python.exe"), "-B", "launcher.py", "start"],
                           cwd=player, stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=True)
            wrong = subprocess.run([str(player / "runtime/python.exe"), "-B", "launcher.py", "admin",
                                    "--port", str(PORT + 1)], cwd=player, stdin=subprocess.DEVNULL,
                                   capture_output=True, timeout=15)
            assert wrong.returncode != 0 and b"using port" in wrong.stderr
            print("Port-free repeat launch reuses this copy and a conflicting admin port is refused PASS")
            run_cmd(player, "Start.cmd")
            assert (data / "server.pid").read_text() == pid
            assert (data / "player.pid").read_text() == player_pid
            page.click('.cards [data-id="2"]')
            page.wait_for_selector('.cards .active[data-id="2"]')
            wait(lambda: status()["screen"]["report"]["id"] == 5, 24)
            wait(lambda: status()["screen"]["report"]["position"] > 0.2)
            print("Repeat start, scene change and actual video playback PASS")
            state = status()["state"]
            run_cmd(player, "Stop.cmd")
            assert not (data / "server.pid").exists()
            assert not (data / "server.port").exists()
            assert not (data / "player.pid").exists()
            with socket.socket() as probe:
                probe.settimeout(3)
                assert probe.connect_ex(("127.0.0.1", PORT)) != 0
            run_cmd(player, "Start.cmd")
            wait(lambda: status()["screen"]["online"], 20)
            assert status()["state"] == state
            assert status()["screen"]["report"]["id"] == 2
            print("Stop, restart, persistent settings and repeat pairing PASS")
        finally:
            browser.close()
            if (data / "server.pid").exists() or (data / "player.pid").exists():
                run_cmd(player, "Stop.cmd")


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / ".test-portable"
    with socket.socket() as probe:
        probe.settimeout(0.3)
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            raise RuntimeError("The portable test port is occupied")
    folder = Path(tempfile.mkdtemp(prefix=".test-免安装 验证 ", dir=ROOT))
    player = unpack(output, folder)
    print("Testing extracted player in", folder)
    test_player(player)
