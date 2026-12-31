"""Exercise the single-file updater in a disposable Windows player, without sending data to GitHub."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from portable import ROOT, unpack
from build import update_script
from update import ARCHIVE, REPO, digest, installed_version, stop

PORT = 8846


def delayed_exit():
    with tempfile.TemporaryDirectory(prefix=".test-kiosk-stop-", dir=ROOT) as base:
        data = Path(base)
        marker = data / "player.pid"
        marker.write_text("1", encoding="ascii")
        launcher = SimpleNamespace(DATA=data, PLAYER=marker, edge_path=lambda: Path("msedge.exe"),
                                   stop=Mock(side_effect=[ValueError(), None, None]),
                                   running=Mock(side_effect=[1, None]))
        with patch("update.time.sleep"):
            stop(launcher)
            assert launcher.running.call_count == 2 and marker.is_file()
            launcher.running = Mock(return_value=1)
            with patch("update.time.monotonic", side_effect=[0, 1, 31]):
                try:
                    stop(launcher)
                except RuntimeError as error:
                    assert "仍在运行" in str(error)
                else:
                    raise AssertionError("Upgrade allowed with a live kiosk")
        assert launcher.running.call_count == 1 and marker.is_file()
    print("Delayed Edge shutdown tolerated, live kiosk still blocks replacement PASS")


def run(root, command, expected=0):
    env = dict(os.environ, DISPLAY_UPDATE_TEST="1")
    proc = subprocess.run(["cmd.exe", "/d", "/c", command], cwd=root, env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=100)
    assert proc.returncode == expected, proc.stdout.decode("utf8", errors="replace")[-300:]
    return proc.stdout.decode("utf8", errors="replace")


def release(archive, tag):
    asset = dict(name=ARCHIVE, state="uploaded", size=archive.stat().st_size,
                 digest="sha256:" + digest(archive),
                 browser_download_url=f"https://github.com/{REPO}/releases/download/{tag}/{ARCHIVE}")
    return dict(tag_name=tag, draft=False, prerelease=False, assets=[asset])


def fixture(root, package, tag, bad_digest=False):
    # Only the network boundary is substituted, in the disposable player.
    script = update_script()
    data = release(package, tag)
    if bad_digest:
        data["assets"][0]["digest"] = "sha256:" + "0" * 64
    mock = f"""
def latest():
    return {data!r}

def download(asset, target):
    shutil.copyfile({str(package)!r}, target)

"""
    script = script.replace(b'if __name__ == "__main__":', mock.encode() + b'if __name__ == "__main__":')
    (root / "Update.cmd").write_bytes(script)


def check(package_dir):
    base = Path(tempfile.mkdtemp(prefix=".test-update-player-", dir=ROOT))
    root = unpack(package_dir, base)
    assert root.parent == base and not (root / "data").exists()
    package = package_dir / ARCHIVE
    # Simulate an earlier installation with a different program file and release heading.
    readme = root / "README.md"
    tag = installed_version(root)
    readme.write_text(readme.read_text(encoding="utf8").replace(tag, "v0.0.1"), encoding="utf8")
    admin = root / "web/admin.js"
    admin.write_bytes(admin.read_bytes() + b"\n// old player\n")
    custom = root / "AutoStart.cmd"
    custom.write_bytes(b"@echo off\r\n")
    logo = root / "web/hall/wordmark.png"
    logo.write_bytes((ROOT / "demo/0.jpg").read_bytes())
    run(root, f"Start.cmd --port {PORT}")
    try:
        data = root / "data"
        pid = (data / "server.pid").read_text()
        before = {p: digest(p) for p in (logo, custom, data / "pair.txt", data / "media/demo0.jpg")}
        fixture(root, package, tag, bad_digest=True)
        assert "SHA-256" in run(root, "Update.cmd", 1)
        assert (data / "server.pid").read_text() == pid and not (base / "SmartDisplay-Player-backups").exists()
        print("Wrong digest refused before stopping the player PASS")
        fixture(root, package, tag)
        assert "已更新至" in run(root, "Update.cmd")
        assert (data / "server.pid").read_text() != pid
        assert (data / "server.port").read_text().endswith(f":{PORT}")
        assert (data / "player.pid").is_file()
        assert all(digest(p) == value for p, value in before.items())
        backup, = (base / "SmartDisplay-Player-backups").iterdir()
        assert (backup / "data/display.sqlite").is_file()
        assert (backup / "web/admin.js").read_bytes().endswith(b"// old player\n")
        assert admin.read_bytes() == (ROOT / "web/admin.js").read_bytes()
        assert (root / "Update.cmd").read_bytes() == update_script()
        print("One-click backup, unchanged media, branding, custom startup, restored kiosk and port PASS")
        fixture(root, package, tag)
        pid = (data / "server.pid").read_text()
        assert "无需更新" in run(root, "Update.cmd")
        assert pid == (data / "server.pid").read_text()
        assert len(list((base / "SmartDisplay-Player-backups").iterdir())) == 1
        assert not list(base.glob(".update-*"))
        print("Already current, no new backup or restart PASS")
    finally:
        run(root, "Stop.cmd")


if __name__ == "__main__":
    delayed_exit()
    check(Path(sys.argv[1]).resolve())
