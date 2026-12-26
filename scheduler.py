from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

CST = ZoneInfo("Asia/Shanghai")


def matches(plan, now):
    clock = now.strftime("%H:%M")
    start, end = plan["start"], plan["end"]
    if start < end:
        if not start <= clock < end:
            return False
    elif clock >= start:
        pass
    elif clock < end:
        now -= timedelta(days=1)
    else:
        return False
    return plan["first"] <= now.date().isoformat() <= plan["last"] and str(now.weekday()) in plan["days"]


def eligible(plans, now):
    return sorted(
        (p for p in plans if p["enabled"] and matches(p, now)),
        key=lambda p: (-p["special"], -p["priority"], p["id"]),
    )


def overlap(a, b):
    if not a["enabled"] or not b["enabled"]:
        return False
    if (a["special"], a["priority"]) != (b["special"], b["priority"]):
        return False
    first = max(a["first"], b["first"])
    last = min(a["last"], b["last"])
    day = datetime.fromisoformat(first) - timedelta(days=1)
    for offset in range(9):
        base = day + timedelta(days=offset)
        if base.date().isoformat() > last:
            break
        for plan in (a, b):
            when = datetime.fromisoformat(base.date().isoformat() + "T" + plan["start"])
            if matches(a, when) and matches(b, when):
                return True
    return False
