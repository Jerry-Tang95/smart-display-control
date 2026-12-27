"""Short SQLite snapshots and commit notifications for the single local service."""

import asyncio
import threading
from contextlib import closing, contextmanager, nullcontext

from sqlite_runtime import sqlite3


class Connection(sqlite3.Connection):
    playback_changed = False


class Storage:
    def __init__(self, path):
        self.path = path
        self._streams = set()
        self._lock = threading.Lock()
        self._writer = threading.Lock()

    @contextmanager
    def online(self):
        # An idle handle keeps SQLite from checkpointing and removing the WAL
        # after every last request. Never hold a read transaction on it.
        with closing(sqlite3.connect(self.path, isolation_level=None)) as keeper:
            keeper.execute("PRAGMA query_only=ON")
            keeper.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchall()
            yield

    @contextmanager
    def writer(self):
        # Keep commit and SQLite's automatic checkpoint together, including
        # on older Python installations. No application lock for WAL readers.
        if not self._writer.acquire(timeout=10):
            raise sqlite3.OperationalError("Local writer busy")
        try:
            yield
        finally:
            self._writer.release()

    @contextmanager
    def subscribe(self):
        """Register before the initial read. Events coalesce, SQLite holds the latest state."""
        ready = asyncio.Event()
        stream = (asyncio.get_running_loop(), ready)
        with self._lock:
            self._streams.add(stream)
        try:
            yield ready
        finally:
            with self._lock:
                self._streams.discard(stream)

    def _notify(self):
        with self._lock:
            for loop, ready in self._streams:
                # A server can shut down just as a worker finishes a commit.
                try:
                    loop.call_soon_threadsafe(ready.set)
                except RuntimeError:
                    if not loop.is_closed():
                        raise

    @contextmanager
    def transaction(self, *, readonly=False):
        gate = nullcontext() if readonly else self.writer()
        with gate, closing(sqlite3.connect(
            self.path, timeout=10, isolation_level=None, factory=Connection
        )) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if readonly:
                db.execute("PRAGMA query_only=ON")
            with db:
                db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
                yield db
            # A rejected command must never wake a screen with an uncommitted version.
            if db.playback_changed:
                self._notify()

    def read(self):
        return self.transaction(readonly=True)
