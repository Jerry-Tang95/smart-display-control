"""Exercise in-place upgrades and old-format restores on disposable earlier databases."""

import hashlib
import json
import sqlite3
from contextlib import closing

from acceptance import ack, command
from support import Lab, ROOT


def earlier_version(path, version):
    with closing(sqlite3.connect(path)) as db, db:
        if version == 5:
            db.execute("DROP INDEX lottery_expiry")
            db.execute("ALTER TABLE lottery_entries DROP COLUMN award")
            db.execute("ALTER TABLE lottery_events DROP COLUMN deleted_at")
        else:
            for name in ("lottery_audit", "lottery_entries", "lottery_events", "lottery_staff", "lottery_settings"):
                db.execute(f"DROP TABLE {name}")
        if version < 4:
            db.execute("DROP TABLE letters")
            db.execute("DELETE FROM system_settings WHERE key='letters'")
        if version < 3:
            db.execute("DROP TABLE upload_receipts")
        if version == 1:
            db.execute("ALTER TABLE scene_items DROP COLUMN music_id")
            for name in ("music_id", "music_enabled", "music_volume", "music_loop"):
                db.execute(f"ALTER TABLE scenes DROP COLUMN {name}")
            db.execute("DROP TABLE music")
        db.execute(f"PRAGMA user_version={version}")


def check(lab, version):
    assert lab.data.name.startswith(".test-8830-")
    mid = lab.upload(ROOT / "demo/1.jpg", "虚构测试图.jpg", "image/jpeg")
    initial = lab.get("catalog")["scenes"][0]
    lab.post("scenes", dict(initial, items=[dict(id=mid, seconds=123), dict(id=2, seconds=45)]))
    lab.post("schedules", dict(id=0, enabled=1, name="远期测试", scene=2, days="0123456",
                                start="11:00", end="11:59", priority=20, special=0,
                                first="2038-01-01", last="2038-01-01"))
    hall = lab.get("hall")
    lab.post("hall", dict(action="draft", edit=hall["edit"], config=dict(hall["live"], idle=137)))
    command(lab, "switch", id=1, minutes=15)
    before = lab.get("catalog")
    state = lab.get("status")["state"]
    original_hall = lab.get("hall")
    backup = lab.post("backup", {})["name"]
    lab.tv.goto("about:blank")
    lab.stop()
    path = lab.data / "display.sqlite"
    earlier_version(path, version)
    folder = lab.data / "backups" / backup
    archive = folder / "snapshot.db"
    earlier_version(archive, version)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    manifest["snapshot.db"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
    lab.start()
    lab.tv.goto(lab.url + "/display")
    ack(lab, state["version"])
    assert lab.get("status")["state"] == state
    after = lab.get("catalog")
    for key in ("media", "scenes", "plans", "users", "default", "standby"):
        assert before[key] == after[key]
    assert lab.get("hall") == original_hall
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 6
        assert db.execute("SELECT enabled FROM lottery_settings").fetchone()[0] == 0
        assert not db.execute("PRAGMA foreign_key_check").fetchone()
        assert db.execute("SELECT COUNT(*) FROM upload_receipts").fetchone()[0] == 0
    assert lab.post("backup/verify", dict(name=backup))["version"] == version
    initial_letters = lab.get("letters")
    assert initial_letters["enabled"] and initial_letters["falling"] and initial_letters["records"]
    lab.post("letters", dict(action="save", version=initial_letters["version"], status="草稿",
                             data=["员工祝福", "虚构标题", "虚构正文", "虚构员工"]))
    lab.post("metadata", dict(after["media"][0], name="稍后修改"))
    lab.post("restore", dict(name=backup, confirm=True))
    assert lab.admin.get("/api/status").status == 401
    lab.post("login", lab.credentials)
    restored = lab.get("catalog")
    assert restored["media"][0]["name"] == before["media"][0]["name"]
    assert restored["scenes"] == before["scenes"] and restored["plans"] == before["plans"]
    assert lab.get("hall") == original_hall
    assert [r["data"] for r in lab.get("letters")["records"]] == [r["data"] for r in initial_letters["records"]]
    assert lab.get("status")["state"]["manual"] == state["manual"]
    assert lab.get("diagnostics")["broken"] == 0
    print(f"Schema v{version} to v6, snapshot, draft, active takeover, plans, media, users and legacy restore PASS")


if __name__ == "__main__":
    for version in (1, 2, 3, 4, 5):
        test = Lab(8830)
        try:
            check(test, version)
        finally:
            test.close()
