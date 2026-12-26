"""Cross-date conflicts, single-run plan handoff and portable launch mode."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from acceptance import ack, command, wait
from support import ROOT, Lab

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "portable"))
import launcher
from scheduler import CST, eligible, overlap


PORT = 8814


def plan(name, first, last, start, end, days, priority=10):
    return dict(
        name=name, scene=3, enabled=1, special=0, priority=priority,
        first=first, last=last, start=start, end=end, days=days,
    )


def dates(lab):
    night = plan("overnight", "2030-01-07", "2030-01-07", "22:00", "02:00", "0")
    morning = plan("early", "2030-01-08", "2030-01-08", "01:00", "03:00", "1")
    at = datetime(2030, 1, 8, 1, 30, tzinfo=CST)
    assert len(eligible([dict(night, id=1), dict(morning, id=2)], at)) == 2
    assert overlap(night, morning) and overlap(morning, night)
    assert not overlap(night, dict(morning, start="02:00"))
    assert not overlap(night, dict(morning, days="2"))
    assert not overlap(night, dict(morning, first="2030-01-09", last="2030-01-09", days="2"))
    assert not overlap(night, dict(morning, priority=11))
    assert not overlap(night, dict(morning, special=1))
    assert not overlap(night, dict(morning, enabled=0))
    # The first Tuesday has no preceding eligible Monday. Only next Tuesday overlaps.
    assert overlap(
        dict(night, first="2030-01-08", last="2030-01-14"),
        dict(morning, last="2030-01-15"),
    )
    for day in ("0001-01-01", "9999-12-31"):
        full = plan("full", day, day, "00:00", "00:00", "0123456")
        assert overlap(full, dict(full, start="22:00", end="02:00"))
    lab.post("schedules", night)
    lab.post("schedules", morning)
    a, b = lab.get("catalog")["plans"]
    assert a["conflicts"] == [b["id"]] and b["conflicts"] == [a["id"]]
    for p in (a, b):
        assert lab.admin.delete(f"/api/schedules/{p['id']}?revision={p['revision']}").ok
    print("Overnight date boundaries, weekly cycle and bidirectional conflict notices PASS")


def handoff(lab):
    scene = lab.get("catalog")["scenes"][2]
    scene.update(loop=0, items=[dict(id=1, seconds=2), dict(id=2, seconds=1)])
    lab.post("scenes", scene)
    today = datetime.now(CST).date()
    first = plan(
        "first", today.isoformat(), (today + timedelta(days=1)).isoformat(), "00:00", "00:00", "0123456", 100
    )
    old = lab.post("schedules", first)
    lab.post("schedules", dict(first, name="second", priority=10))

    def enable_first(enabled):
        entry = next(p for p in lab.get("catalog")["plans"] if p["id"] == old["plan"])
        return lab.post("schedules", dict(id=entry["id"], revision=entry["revision"], enabled=enabled))

    wait(lambda: lab.get("status")["screen"]["report"].get("ended"))
    second = enable_first(0)
    report = ack(lab, second["version"])
    assert old["plan"] != second["plan"] and second["cursor"] > old["cursor"]
    assert report["index"] == 0 and not report["ended"] and not report["paused"]
    print("New plan restarts the same single-run scene after its final frame PASS")

    command(lab, "switch", id=4, minutes=5)
    command(lab, "pause")
    manual = lab.get("status")["state"]
    changed = enable_first(1)
    report = ack(lab, changed["version"])
    assert changed["plan"] == old["plan"] and changed["manual"] == manual["manual"]
    assert report["cursor"] == manual["cursor"] and report["paused"]
    report = command(lab, "auto")
    assert report["cursor"] > manual["cursor"] and not report["paused"]
    assert lab.get("status")["state"]["plan"] == old["plan"]
    print("Plan changes preserve takeover, expiry and pause until return to auto PASS")


def launch_modes():
    # Simulate process ownership and readiness. No LAN socket or kiosk is opened.
    with TemporaryDirectory(dir=ROOT, prefix=".test-launch-") as folder:
        data = Path(folder)
        server = data / "server.pid"
        marker = data / "LAN.txt"
        example = "192.0.2.10"

        def start(args, **kwargs):
            server.write_text("123", encoding="ascii")
            return SimpleNamespace(pid=123, poll=lambda: None)

        def invoke(action):
            with patch.object(sys, "argv", ["launcher.py", action, "--port", str(PORT)]):
                launcher.main()

        with (
            patch.multiple(launcher, DATA=data, SERVER=server),
            patch.object(launcher, "edge_path", return_value=Path("fixture-edge")),
            patch.object(launcher, "running", side_effect=lambda path, exe: path.exists()),
            patch.object(launcher, "ready", return_value=True),
            patch.object(launcher.subprocess, "Popen", side_effect=start) as spawn,
            patch.object(launcher, "start_player") as player,
            patch("builtins.input", return_value=example),
            patch("builtins.print"),
        ):
            invoke("lan")
            assert spawn.call_args.args[0][-2:] == ["--lan", example]
            assert marker.read_text() == f"http://{example}:{PORT}/admin"
            invoke("start")
            assert marker.read_text() == f"http://{example}:{PORT}/admin"
            assert spawn.call_count == 1 and player.call_count == 2
            try:
                invoke("lan")
            except RuntimeError as exc:
                assert "Stop the existing service" in str(exc)
            else:
                raise AssertionError("Must stop before rebinding")
            assert marker.exists() and spawn.call_count == 1
            server.unlink()
            invoke("start")
            assert not marker.exists() and "--lan" not in spawn.call_args.args[0]
            invoke("start")
            assert not marker.exists() and spawn.call_count == 2
    print("New and repeated LAN/local launches preserve the actual network mode PASS")


if __name__ == "__main__":
    launch_modes()
    lab = Lab(PORT)
    try:
        dates(lab)
        handoff(lab)
    finally:
        lab.close()
