from datetime import datetime, time, timedelta
from itertools import combinations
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


def day_schedule(plans, day):
    """The automatic schedule, split only when the ordered matches change.

    Scheduling has minute resolution. A match can change only at midnight or
    a start/end boundary, including the tail of yesterday's overnight window.
    None represents the default scene. Manual overrides are displayed separately.
    """
    start = datetime.combine(day, time.min, tzinfo=CST)
    boundaries = {0, 1440}
    relevant = []
    today = day.isoformat()
    yesterday = (day - timedelta(days=1)).isoformat() if day.toordinal() > 1 else today
    for plan in plans:
        if not plan["enabled"] or plan["first"] > today or plan["last"] < yesterday:
            continue
        relevant.append(plan)
        for value in (plan["start"], plan["end"]):
            boundaries.add(int(value[:2]) * 60 + int(value[3:]))
    cuts = sorted(boundaries)
    spans = []
    for left, right in zip(cuts, cuts[1:]):
        matches_now = eligible(relevant, start + timedelta(minutes=left))
        ids = [p["id"] for p in matches_now]
        if spans and spans[-1]["plans"] == ids:
            spans[-1]["end"] = right
        else:
            spans.append(dict(start=left, end=right, plans=ids))
    return spans


def annotate_conflicts(plans):
    groups = {}
    for plan in plans:
        plan["conflicts"] = []
        if plan["enabled"]:
            groups.setdefault((plan["special"], plan["priority"]), []).append(plan)
    for group in groups.values():
        for first, second in combinations(group, 2):
            if overlap(first, second):
                first["conflicts"].append(second["id"])
                second["conflicts"].append(first["id"])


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
