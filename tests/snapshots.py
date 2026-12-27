"""Read, write, rollback and notification guarantees with real concurrent SQLite connections."""

import asyncio
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlite_runtime import ARCHIVE, distribution, sqlite3, verify_dll
from storage import Storage


def version(db):
    return db.execute("SELECT value FROM counter").fetchone()[0]


def increment(store, notify=True):
    with store.transaction() as db:
        db.execute("UPDATE counter SET value=value+1")
        db.playback_changed = notify


async def notifications(store):
    with store.subscribe() as first, store.subscribe() as second:
        try:
            with store.transaction() as db:
                db.execute("UPDATE counter SET value=99")
                db.playback_changed = True
                raise ValueError("intentional rollback")
        except ValueError:
            pass
        await asyncio.sleep(0)
        assert not first.is_set() and not second.is_set()
        with store.read() as snapshot:
            assert version(snapshot) == 0
            try:
                snapshot.execute("UPDATE counter SET value=1")
            except sqlite3.OperationalError as error:
                assert "readonly" in str(error)
            else:
                raise AssertionError("Read-only connection accepted a write")
            await asyncio.to_thread(increment, store)
            await asyncio.wait_for(asyncio.gather(first.wait(), second.wait()), timeout=3)
            assert version(snapshot) == 0
        with store.read() as fresh:
            assert version(fresh) == 1
        first.clear()
        second.clear()
        await asyncio.to_thread(increment, store, False)
        await asyncio.sleep(0)
        assert not first.is_set() and not second.is_set()
    assert not store._streams
    print("Query-only snapshot, two after-commit listeners, rollback and unrelated write suppression PASS")


def concurrent(store):
    def writer():
        for _ in range(40):
            increment(store)

    def reader():
        seen = 0
        for _ in range(100):
            with store.read() as db:
                current = version(db)
                assert seen <= current and version(db) == current
                seen = current

    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = [pool.submit(writer) for _ in range(8)] + [pool.submit(reader) for _ in range(4)]
        for future in jobs:
            future.result(timeout=90)
    with store.read() as db:
        assert version(db) == 322
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print("8 writers, 4 readers, 320 increments, 400 snapshots and integrity check PASS")


def main():
    with TemporaryDirectory(dir=ROOT, prefix=".test-snapshots-") as temp:
        (Path(temp) / ARCHIVE).write_bytes(b"not a distribution")
        for check in (lambda: distribution(Path(temp), download=False), lambda: verify_dll(b"tampered")):
            try:
                check()
            except RuntimeError as error:
                assert "checksum mismatch" in str(error)
            else:
                raise AssertionError("Unverified project runtime would be accepted")
        print(f"SQLite {sqlite3.sqlite_version}, invalid archive and DLL rejected before loading PASS")
        path = Path(temp) / "isolated.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            db.execute("CREATE TABLE counter(value INTEGER NOT NULL)")
            db.execute("INSERT INTO counter VALUES(0)")
        store = Storage(path)
        with store.online():
            asyncio.run(notifications(store))
            concurrent(store)
            assert Path(str(path) + "-wal").is_file()
        assert not Path(str(path) + "-wal").exists()
        with store.read() as db:
            assert version(db) == 322
        print("WAL retained without pinning a transaction, clean shutdown and reopen PASS")


if __name__ == "__main__":
    main()
