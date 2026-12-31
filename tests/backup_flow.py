"""Delay archival file IO, then force rollback during two phases of a real restore."""

import json
import time

from acceptance import command, wait
from remote import operator
from support import Lab, ROOT

# All hooks exist only in the isolated process. No production fault injection routes.
HOOKS = """
import runpy, shutil, time
from pathlib import Path
import server

base = server.DATA
assert base.name.startswith(".test-8829-")
copy_file, copy_stream, key = shutil.copyfile, shutil.copyfileobj, server.generate_key
create = server.archives.create

def hold_after_rename():
    name = create()
    if (base / "hold-audit").exists():
        (base / "renamed").touch()
        end = time.monotonic() + 20
        while (base / "hold-audit").exists() and time.monotonic() < end:
            time.sleep(.05)
    return name

server.archives.create = hold_after_rename

def delay(source, target, *args, **kwargs):
    if Path(target).parent.name.endswith(".part") and (base / "hold").exists():
        (base / "copy-started").touch()
        end = time.monotonic() + 20
        while (base / "hold").exists() and time.monotonic() < end:
            time.sleep(.05)
    return copy_file(source, target, *args, **kwargs)

def fail_copy(source, target, *args, **kwargs):
    if (base / "fail-refill").exists() and str(target.name).endswith(".refill"):
        started = base / "refilled-first"
        if started.exists():
            target.write(b"partial")
            raise OSError("isolated refill failure")
        started.touch()
    if (base / "fail-copy").exists() and Path(target.name).parent == server.MEDIA:
        target.write(b"partial")
        raise OSError("isolated partial copy")
    return copy_stream(source, target, *args, **kwargs)

def fail_rotation(db, field):
    key(db, field)
    if (base / "fail-rotate").exists():
        raise OSError("isolated post-rotation failure")

shutil.copyfile, shutil.copyfileobj, server.generate_key = delay, fail_copy, fail_rotation
runpy.run_module("run", run_name="__main__")
"""


class ArchiveLab(Lab):
    def service_args(self):
        return ["-B", "-c", HOOKS, "--port", str(self.port)]


def run(lab):
    assert lab.data.name.startswith(".test-8829-")
    command(lab, "auto")
    staff = operator(lab)
    assert staff.post("/api/backup/verify", data={}).status == 403
    assert staff.post("/api/backup/refill", data={}).status == 403
    assert lab.tv.request.get("/api/backups").status == 401
    assert not lab.get("backups")
    before = lab.upload(ROOT / "demo/1.jpg", "初始素材.jpg", "image/jpeg")
    page = lab.browser.new_page(storage_state=lab.admin.storage_state())
    page.goto(lab.url + "/admin")
    page.click('nav [data-id="5"]')
    hold = lab.data / "hold"
    audit = lab.data / "hold-audit"
    hold.touch()
    audit.touch()
    try:
        page.click('[data-action=backup]')
        wait(lambda: (lab.data / "copy-started").exists())
        assert page.is_disabled('[data-action=backup]')
        assert not lab.get("backups")
        assert lab.admin.post("/api/backup", data={}).status == 409
        assert lab.admin.delete(f"/api/media/{before}").status == 409
        start = time.monotonic()
        report = command(lab, "pause")
        delay = time.monotonic() - start
        assert report["paused"] and delay < 5
        later = lab.upload(ROOT / "demo/0.jpg", "此后上传.jpg", "image/jpeg")
        assert not lab.get("backups")
        print(f"Backup held in file copy, live pause acknowledged in {delay:.2f} s, upload allowed, delete guarded PASS")
        hold.unlink()
        wait(lambda: (lab.data / "renamed").exists())
        assert not lab.get("backups")
        assert all(page.is_disabled(f'[data-action={action}]') for action in ("backup", "verifyArchive", "restore"))
        print("Renamed backup stays out of the list until the operation finishes PASS")
    finally:
        hold.unlink(missing_ok=True)
        audit.unlink(missing_ok=True)

    wait(lambda: bool(lab.get("backups")))
    name = lab.get("backups")[0]
    folder = lab.data / "backups" / name
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    files = {row["id"]: row["filename"] for row in lab.get("catalog")["media"]}
    assert files[before] in manifest and files[later] not in manifest
    page.click('[data-action=verifyArchive]')
    page.click("#verifyArchive")
    wait(lambda: "校验通过" in page.inner_text("#archiveResult"))
    page.keyboard.press("Escape")
    body = dict(name=name, confirm=True)
    check = lab.post("backup/verify", body)
    assert check["files"] == len(manifest)
    assert lab.admin.post("/api/restore", data=dict(name=name)).status == 400
    asset = folder / files[before]
    blob = asset.read_bytes()
    asset.write_bytes(bytes([blob[0] ^ 1]) + blob[1:])
    assert lab.admin.post("/api/backup/verify", data=body).status == 409
    assert lab.admin.post("/api/restore", data=body).status == 409
    asset.write_bytes(blob)
    print("Stable snapshot membership, settings verification, required confirmation and same-size damage refusal PASS")

    current = lab.get("catalog")["media"]
    version = lab.get("status")["version"]
    key = (lab.data / "pair.txt").read_bytes()
    original = {f.name: f.stat().st_size for f in (lab.data / "media").iterdir()}
    for case in ("fail-copy", "fail-rotate"):
        trigger = lab.data / case
        trigger.touch()
        try:
            assert lab.admin.post("/api/restore", data=body).status == 400
        finally:
            trigger.unlink()
        assert lab.get("status")["version"] == version
        assert lab.get("catalog")["media"] == current
        assert (lab.data / "pair.txt").read_bytes() == key
        assert lab.tv.request.get("/api/screen").ok
        assert original == {f.name: f.stat().st_size for f in (lab.data / "media").iterdir()}
    assert not list((lab.data / "backups").glob("*.part"))
    print("Partial media copy and post-rotation failures rolled back DB, pairing and every staged file PASS")

    # Existing, truncated files and brand-new uploads must never be overwritten.
    base = lab.data / "media"
    target = base / files[before]
    thumb = base / (files[before] + ".thumb.jpg")
    extra = base / files[later]
    target.unlink()
    thumb.unlink()
    extra.unlink()
    check = lab.post("backup/verify", body)
    assert len(check["missing"]) == 2 and files[before] not in str(check)
    fill = dict(body, selection=check["selection"])
    assert lab.admin.post("/api/backup/refill", data=dict(fill, confirm=False)).status == 400
    thumb.write_bytes(b"unexpected")
    assert lab.admin.post("/api/backup/refill", data=fill).status == 409
    assert thumb.read_bytes() == b"unexpected" and not target.exists()
    thumb.unlink()
    asset.write_bytes(blob[:-1])
    assert lab.admin.post("/api/backup/refill", data=fill).status == 409
    asset.write_bytes(blob)
    trigger = lab.data / "fail-refill"
    trigger.touch()
    try:
        assert lab.admin.post("/api/backup/refill", data=fill).status == 409
    finally:
        trigger.unlink()
    assert (lab.data / "refilled-first").exists()
    assert not target.exists() and not thumb.exists() and not list(base.glob("*.refill"))
    print("Stale recovery list, damaged archive, missing confirmation and failed second copy guarded PASS")

    page.click('nav [data-id="4"]')
    page.click("#checkPlayer")
    page.click("#checkResult [data-action=verifyArchive]")
    page.select_option("dialog select", name)
    page.click("#verifyArchive")
    page.wait_for_selector("#refillMissing")
    assert page.locator("#archiveMissing li").count() == 2
    page.once("dialog", lambda d: d.dismiss())
    page.click("#refillMissing")
    assert not target.exists()
    page.once("dialog", lambda d: d.accept())
    page.click("#refillMissing")
    wait(lambda: "已补回 2" in page.inner_text("#archiveResult"))
    page.keyboard.press("Escape")
    wait(lambda: page.locator(".check-issue").count() == 1)
    assert target.read_bytes() == blob and thumb.read_bytes() == (folder / thumb.name).read_bytes()
    assert not extra.exists()
    assert lab.get("status")["version"] == version and lab.get("catalog")["media"] == current
    assert (lab.data / "pair.txt").read_bytes() == key
    assert lab.admin.post("/api/backup/refill", data=fill).status == 409
    command(lab, "resume")
    print("Device check, cancel and confirm recovery, exact bytes, live pairing and settings retained PASS")


if __name__ == "__main__":
    test = ArchiveLab(8829)
    try:
        run(test)
    finally:
        test.close()
