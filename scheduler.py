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
        if now.toordinal() == 1:
            return False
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
    # An overlap begins at one of the starts. The earlier plan's last overnight
    # window can still be active on the next calendar day. Check the first day
    # (which may lack a preceding night) and one complete weekly cycle.
    first = datetime.fromisoformat(max(a["first"], b["first"])).toordinal()
    last = datetime.fromisoformat(min(a["last"], b["last"])).toordinal()
    end = min(first + 7, last + 1, datetime.max.toordinal())
    for day in range(first, end + 1):
        base = datetime.fromordinal(day).date()
        for plan in (a, b):
            when = datetime.fromisoformat(f"{base}T{plan['start']}")
            if matches(a, when) and matches(b, when):
                return True
    return False
