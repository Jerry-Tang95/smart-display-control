import sys
import time
from datetime import datetime, timedelta

from support import ROOT, Lab

sys.path.insert(0, str(ROOT))
from scheduler import CST, eligible, overlap


def plan(**kw):
    return dict(
        dict(
            id=1,
            enabled=1,
            scene=2,
            name="例行",
            special=0,
            priority=10,
            first="2026-01-01",
            last="2026-12-31",
            start="23:00",
            end="01:00",
            days="0",
        ),
        **kw,
    )


def boundaries():
    p = plan()
    start = datetime(2026, 1, 5, 23, 0, tzinfo=CST)
    for delta, expected in [(-1, False), (0, True), (60, True), (119, True), (120, False), (1440, False)]:
        assert bool(eligible([p], start + timedelta(minutes=delta))) == expected
    assert overlap(p, plan(days="1", start="00:30", end="04:00"))
    assert not overlap(p, plan(days="1", start="01:00", end="04:00"))
    assert eligible([p, plan(id=3, priority=100), plan(id=2, special=1, priority=1)], start)[0]["id"] == 2
    print("Midnight, weekday, exclusive end, overlap, special priority PASS")


def run():
    lab = Lab(8770)
    try:
        now = datetime.now(CST)
        begin = now + timedelta(minutes=1)
        end = begin + timedelta(minutes=10)
        spec = dict(
            first=begin.date().isoformat(),
            last=begin.date().isoformat(),
            start=begin.strftime("%H:%M"),
            end=end.strftime("%H:%M"),
            days="0123456",
        )
        for changes in [
            dict(scene=2, name="normal", priority=999),
            dict(scene=3, name="special", special=1),
            dict(scene=4, name="tie", special=1),
        ]:
            lab.post("schedules", plan(**changes, **spec, id=0))
        plans = lab.get("catalog")["plans"]
        assert plans[0]["conflicts"] == [plans[1]["id"]]
        until = begin.replace(second=0, microsecond=0).timestamp()
        while time.time() < until - 1:
            time.sleep(0.05)
        lab.post("control", dict(action="switch", id=5, minutes=5))
        state = lab.get("status")["state"]
        deadline = state["manual"]["until"]
        print("manual start", datetime.now(CST), "deadline", datetime.fromtimestamp(deadline, CST))
        last = -1
        while time.time() < deadline:
            report = lab.get("status")
            state = report["state"]
            if time.time() > deadline:
                break
            assert state["scene"]["id"] == 5, state
            if time.time() > until + 2:
                assert state["plan"] == plans[0]["id"]
                assert report["screen"]["report"]["scene"] == "节日活动"
            if state["version"] != last:
                print("manual version", state["version"], "underlying plan", state["plan"])
                last = state["version"]
            time.sleep(0.4)
        time.sleep(1.5)
        actual = lab.get("status")
        assert actual["state"]["scene"]["id"] == 3 and actual["screen"]["report"]["scene"] == "客户接待"
        print("actual timeout", datetime.now(CST), actual["screen"]["report"]["scene"])
        for p in plans:
            lab.post("schedules", dict(p, enabled=0))
        assert lab.get("status")["state"]["scene"]["id"] == 1
        print("disable all, fallback PASS")
    finally:
        lab.close()


if __name__ == "__main__":
    boundaries()
    run()
