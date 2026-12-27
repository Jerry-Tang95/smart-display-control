"""Repeatable local measurements. All scenes and commands use a disposable Lab."""
import argparse
import sqlite3
import statistics
import threading
import time
from contextlib import closing
from pathlib import Path

from acceptance import ack, wait
from support import Lab


def seed_catalog(lab):
    # Thousands of *other* playlist positions should not slow the current screen.
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db, db:
        for i in range(80):
            scene = db.execute(
                "INSERT INTO scenes(name,enabled,loop,fit,fade,muted,volume) VALUES(?,1,1,'contain',1,1,80)",
                (f"隔离场景 {i}",),
            ).lastrowid
            db.executemany(
                "INSERT INTO scene_items(scene,position,media,seconds) VALUES(?,?,?,10)",
                ((scene, k, k % 4 + 1) for k in range(250)),
            )
        db.executemany(
            """INSERT INTO schedules VALUES(NULL,?,1,1,0,?,'2031-01-01','2031-12-31','0123456','08:00','09:00')""",
            ((f"隔离计划 {i}", i % 5) for i in range(30)),
        )
    return scene


def measure(label, call, times=7):
    samples = []
    for i in range(times + 1):
        start = time.perf_counter()
        response = call()
        assert response.ok, response.status
        length = len(response.body())
        if i:
            samples.append((time.perf_counter() - start) * 1000)
        response.dispose()
    print(f"{label}: {length} bytes, median {statistics.median(samples):.1f} ms, max {max(samples):.1f} ms")
    return length


def writer_delay(lab):
    ready = threading.Event()
    release = threading.Event()

    def writer():
        with closing(sqlite3.connect(lab.data / "display.sqlite")) as db:
            db.execute("BEGIN IMMEDIATE")
            ready.set()
            release.wait(0.8)
            db.rollback()

    thread = threading.Thread(target=writer)
    thread.start()
    assert ready.wait(5)
    start = time.perf_counter()
    try:
        assert lab.admin.get("/api/status").ok
        delay = time.perf_counter() - start
        print(f"Status during an 800 ms writer: {delay * 1000:.1f} ms")
        return thread.is_alive()
    finally:
        release.set()
        thread.join()


def exercise(lab):
    scene = seed_catalog(lab)
    state = lab.get("status")["state"]
    ack(lab, state["version"])
    lab.post("control", dict(action="switch", id=scene, minutes=5))
    version = lab.get("status")["state"]["version"]
    ack(lab, version)
    print("80 extra scenes x 250 items, 30 schedules, 250 active positions")
    full = measure("Full status", lambda: lab.admin.get("/api/status"))
    small = measure("Unchanged status", lambda: lab.admin.get(f"/api/status?since={version}"))
    catalog = measure("Full catalog", lambda: lab.admin.get("/api/catalog"), 3)
    summary = measure("Dashboard catalog", lambda: lab.admin.get("/api/catalog?view=dashboard"), 3)
    directory = measure("Scene directory", lambda: lab.admin.get("/api/catalog?view=scenes"), 3)
    concurrent = writer_delay(lab)
    measure("Control", lambda: lab.admin.post("/api/control", data=dict(action="volume", volume=40)))
    ack(lab, lab.get("status")["state"]["version"])
    samples = []
    for volume in range(20, 30):
        start = time.perf_counter()
        result = lab.post("control", dict(action="volume", volume=volume))
        wait(lambda target=result["version"]: lab.tv.evaluate("applied") == target)
        samples.append((time.perf_counter() - start) * 1000)
    print(f"Command to player: median {statistics.median(samples):.1f} ms, max {max(samples):.1f} ms")
    lab.tv.route("**/api/events", lambda route: route.abort())
    lab.tv.reload()
    wait(lambda: lab.tv.evaluate("typeof active !== 'undefined' && !!active"))
    start = time.perf_counter()
    result = lab.post("control", dict(action="volume", volume=55))
    ack(lab, result["version"], 15)
    elapsed = time.perf_counter() - start
    print(f"Blocked SSE to acknowledged command: {elapsed:.2f} s")
    return small < full * 0.15 and max(summary, directory) < catalog * 0.05 and concurrent and elapsed < 4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", type=Path, help="Trusted local baseline source directory")
    parser.add_argument("--pairs", type=int, default=1, choices=range(1, 11))
    args = parser.parse_args()
    if args.reference:
        program = args.reference.resolve() / "run.py"
        if not program.is_file():
            parser.error("Expected run.py in the supplied reference")

        class Reference(Lab):
            def service_args(self):
                return [str(program), "--port", str(self.port)]

    for number in range(1, args.pairs + 1):
        for subject in ((Reference, Lab) if args.reference else (Lab,)):
            print("BENCH", number, "current" if subject is Lab else "reference")
            lab = subject(8821)
            try:
                improved = exercise(lab)
                if subject is Lab:
                    assert improved, "Check compact responses, WAL reader concurrency and polling recovery"
            finally:
                lab.close()
    print("All measurement rounds PASS")


if __name__ == "__main__":
    main()
