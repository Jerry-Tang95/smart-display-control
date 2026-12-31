"""SQLite snapshots, local media copies and read-only archive verification."""

import hashlib
import json
import os
import re
import secrets
import shutil
import threading
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from scheduler import CST
from sqlite_runtime import sqlite3

NAME = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}")
MEDIA_NAME = re.compile(r"(?:demo[0-3]|tour|[a-f0-9]{40})\.(?:jpe?g|webp|png|mp4)")
AUDIO_NAME = re.compile(r"[a-f0-9]{40}\.(?:mp3|wav|m4a|ogg)")


class ArchiveError(Exception):
    pass


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(db, version):
    if version not in (1, 2, 3, 4, 5, 6) or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ArchiveError("数据库版本或完整性校验失败")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ArchiveError("数据库关联校验失败")
    entries = {}
    for table, rule in (("media", MEDIA_NAME), ("music", AUDIO_NAME)):
        if version == 1 and table == "music":
            continue
        for name, length in db.execute(f"SELECT filename,bytes FROM {table}"):
            if not rule.fullmatch(name):
                raise ArchiveError("备份包含无效文件名")
            entries[name] = length
            if table == "media":
                entries[name + ".thumb.jpg"] = None
    return entries


def check_size(path, expected):
    actual = path.stat().st_size
    if actual <= 0 or (expected is not None and actual != expected):
        raise ArchiveError("文件大小异常，请检查素材、音乐和缩略图")
    return actual


class Archives:
    def __init__(self, data):
        self.data = data
        self.root = data / "backups"
        self.lock = threading.Lock()
        self._pending_name = None

    @contextmanager
    def exclusive(self):
        # Files are immutable after upload. Prevent deletion and restore while
        # the copy reads them. Commands, reports, edits and uploads can continue.
        if not self.lock.acquire(blocking=False):
            raise ArchiveError("正在备份、校验、恢复或删除素材，请稍后重试")
        try:
            self._pending_name = None
            yield
        finally:
            self.lock.release()

    def names(self):
        names = [p.name for p in self.root.glob("*")
                 if NAME.fullmatch(p.name) and (p / "manifest.json").is_file()]
        # The directory rename precedes the audit commit. Do not offer the
        # new backup for verification while its creator still holds the lock.
        pending = self._pending_name
        if pending in names and self.lock.locked():
            names.remove(pending)
        return sorted(names, reverse=True)

    def create(self):
        self.root.mkdir(exist_ok=True)
        name = datetime.now(CST).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
        folder = self.root / (name + ".part")
        folder.mkdir()
        try:
            snapshot = folder / "snapshot.db"
            # Enumerate files from the copied database, never a second live view.
            with closing(sqlite3.connect(snapshot)) as copy:
                with closing(sqlite3.connect(self.data / "display.sqlite", timeout=10)) as source:
                    source.backup(copy)
                copy.execute("DELETE FROM sessions")
                if copy.execute("PRAGMA user_version").fetchone()[0] >= 3:
                    copy.execute("DELETE FROM upload_receipts")
                copy.execute("DELETE FROM system_settings WHERE key IN ('pair','setup')")
                copy.commit()
                copy.execute("PRAGMA journal_mode=DELETE")
                entries = inventory(copy, copy.execute("PRAGMA user_version").fetchone()[0])
            manifest = {"snapshot.db": checksum(snapshot)}
            for entry, length in entries.items():
                target = folder / entry
                shutil.copyfile(self.data / "media" / entry, target)
                check_size(target, length)
                manifest[entry] = checksum(target)
            (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
            self._pending_name = name
            folder.rename(self.root / name)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return name

    def verify(self, name):
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ArchiveError("请选择有效的备份")
        folder = self.root / name
        try:
            if folder.resolve().parent != self.root.resolve():
                raise ArchiveError("备份目录无效")
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
            snapshot = folder / "snapshot.db"
            if not isinstance(manifest, dict) or manifest.get("snapshot.db") != checksum(snapshot):
                raise ArchiveError("备份数据库校验失败")
            with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as copy:
                version = copy.execute("PRAGMA user_version").fetchone()[0]
                entries = inventory(copy, version)
                scenes = copy.execute("SELECT COUNT(*) FROM scenes").fetchone()[0]
            if set(manifest) != {"snapshot.db", *entries}:
                raise ArchiveError("备份清单与数据库记录不一致")
            size = snapshot.stat().st_size
            for entry, length in entries.items():
                target = folder / entry
                size += check_size(target, length)
                if checksum(target) != manifest[entry]:
                    raise ArchiveError("备份文件校验失败")
            return dict(name=name, version=version, scenes=scenes, files=len(manifest), bytes=size), manifest
        except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
            raise ArchiveError("备份无法读取，请检查文件和清单") from exc

    def missing(self, db, info, manifest):
        """Only match immutable records from the same installation, never a display name."""
        snapshot = self.root / info["name"] / "snapshot.db"
        matches = {}
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as saved:
            for table, label in (("media", "素材"), ("music", "音乐")):
                if table == "music" and info["version"] == 1:
                    continue
                fields = "id,filename,bytes,created"
                originals = set(saved.execute(f"SELECT {fields} FROM {table}"))
                for row in db.execute(f"SELECT {fields},name FROM {table} ORDER BY id"):
                    if row[:4] not in originals:
                        continue
                    for suffix in ("", ".thumb.jpg") if table == "media" else ("",):
                        entry = row["filename"] + suffix
                        if not os.path.lexists(self.data / "media" / entry):
                            kind = "缩略图" if suffix else label
                            matches[entry] = (manifest[entry], kind + " · " + row["name"])
        selection = json.dumps([info["name"], matches], sort_keys=True).encode()
        return matches, hashlib.sha256(selection).hexdigest()

    def refill(self, name, matches, rollback):
        """Install verified files atomically. Never truncate an existing path."""
        for entry, (expected, _) in matches.items():
            target = self.data / "media" / entry
            temporary = NamedTemporaryFile(dir=target.parent, suffix=".refill", delete=False)
            staged = Path(temporary.name)
            try:
                with temporary, (self.root / name / entry).open("rb") as source:
                    shutil.copyfileobj(source, temporary)
                if checksum(staged) != expected:
                    raise ArchiveError("备份文件已变化，请重新校验")
                if os.name == "nt":
                    staged.rename(target)  # Windows rejects an existing destination.
                else:
                    os.link(staged, target)
                rollback.callback(target.unlink, missing_ok=True)
            finally:
                staged.unlink(missing_ok=True)

    def stage(self, db, folder, cleanup):
        """Copy to fresh names. A rollback may only unlink files created by this attempt."""
        for table in ("media", "music"):
            for mid, filename in db.execute(f"SELECT id,filename FROM {table}").fetchall():
                rule = MEDIA_NAME if table == "media" else AUDIO_NAME
                if not rule.fullmatch(filename):
                    raise ArchiveError("备份包含无效文件名")
                replacement = secrets.token_hex(20) + Path(filename).suffix
                for suffix in ("", ".thumb.jpg") if table == "media" else ("",):
                    source = folder / (filename + suffix)
                    target = self.data / "media" / (replacement + suffix)
                    with source.open("rb") as original, target.open("xb") as output:
                        cleanup.callback(target.unlink, missing_ok=True)
                        shutil.copyfileobj(original, output)
                db.execute(f"UPDATE {table} SET filename=? WHERE id=?", (replacement, mid))
