"""Run on Windows against freshly built ZIPs, using a separate Edge profile and port."""

import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from acceptance import wait
from support import EDGE, ROOT

PORT = 8781
BASE = f"http://127.0.0.1:{PORT}"


def unpack(output, dest, name):
    path = output / f"SmartDisplay-{name}-Windows-x64.zip"
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert not any("/data/" in n or n.endswith((".sqlite", ".pid", ".log")) for n in archive.namelist())
        archive.extractall(dest)
    return dest / f"SmartDisplay-{name}"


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


def check_admin(app, address, expected):
    result = subprocess.run([str(app), "--check", address], timeout=10)
    assert result.returncode == expected, result.returncode


def test_player(player, admin):
    data = player / "data"
    app = admin / "Admin.exe"
    assert not data.exists() and not (admin / "runtime").exists()
    check_admin(app, "https://user:pass@localhost/admin", 1)
    check_admin(app, "http://8.8.8.8", 1)
    check_admin(app, BASE, 1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=EDGE, headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        credentials = {"name": "Test", "password": os.urandom(18).hex()}
        try:
            run_cmd(player, "Start.cmd")
            check_admin(app, BASE + "/admin", 0)
            check_admin(app, "127.0.0.1:" + str(PORT), 0)
            page.goto(BASE + "/admin")
            page.fill("[name=code]", (data / "setup.txt").read_text())
            for name, value in credentials.items():
                page.fill(f"[name={name}]", value)
            page.click("form button")
            page.wait_for_selector(".cards")
            assert not (data / "setup.txt").exists()

            def status():
                return page.request.get(BASE + "/api/status").json()

            wait(lambda: status()["screen"]["online"], 20)
            screen = status()["screen"]
            assert screen["report"]["id"] == 1
            print("Embedded runtime, first-run login, real Edge kiosk pairing and Admin.exe check PASS")
            pid = (data / "server.pid").read_text()
            player_pid = (data / "player.pid").read_text()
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
            assert not (data / "player.pid").exists()
            check_admin(app, BASE, 1)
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
    folder = Path(tempfile.mkdtemp(prefix=".test-免安装 验证 ", dir=ROOT))
    player = unpack(output, folder, "Player")
    admin = unpack(output, folder, "Admin")
    print("Testing extracted packages in", folder)
    test_player(player, admin)
