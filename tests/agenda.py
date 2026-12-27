"""Whole-day comparison against the live scheduler and read-only Edge controls."""
import random
import secrets
import sys
from datetime import date, datetime, timedelta, time

from acceptance import command
from support import Lab, ROOT

sys.path.insert(0, str(ROOT))
from scheduler import CST, day_schedule, eligible


def plan(name, start, end, *, first="2030-01-08", last="2030-01-08", days="1", priority=5,
         scene=3, special=0, enabled=1):
    return dict(name=name, scene=scene, days=days, start=start, end=end, priority=priority,
                special=special, enabled=enabled, first=first, last=last)


def check_minutes(plans, day):
    spans = day_schedule(plans, day)
    cursor = 0
    for span in spans:
        assert span["start"] == cursor and span["end"] > cursor
        for minute in range(cursor, span["end"]):
            instant = datetime.combine(day, time.min, tzinfo=CST) + timedelta(minutes=minute)
            actual = [p["id"] for p in eligible(plans, instant)]
            assert span["plans"] == actual, (instant, actual, span)
        cursor = span["end"]
    assert cursor == 1440


def times():
    rng = random.Random(181)
    instants = ["00:00", "00:01", "07:00", "11:30", "18:15", "21:00", "23:59"]
    plans = [
        dict(plan(f"时段 {i}", rng.choice(instants), rng.choice(instants), first="2029-12-31",
                  last=rng.choice(("2030-01-06", "2030-01-07", "2030-01-08", "2030-01-10")),
                  days=rng.choice(("0", "1", "0123456", "1234")), enabled=int(i % 7 > 0),
                  special=i % 2, priority=i % 5), id=i+1) for i in range(40)
    ]
    for n in range(6):
        check_minutes(plans, date(2030, 1, 6) + timedelta(days=n))
    for day in (date.min, date.max):
        check_minutes([dict(plan("边界", "16:00", "16:00", first=day.isoformat(), last=day.isoformat(),
                                 days="0123456"), id=1)], day)
    print("8 full days, 11520 minutes, overnight, all-day, disabled plans, priorities and date limits PASS")


def exercise(lab):
    url = "/api/agenda?day=2030-01-08"
    other = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    assert other.get(url).status == 401 and lab.tv.request.get(url).status == 401
    user = dict(name=secrets.token_hex(6), password=secrets.token_hex(18))
    lab.post("users", dict(user, role="operator"))
    assert other.post("/api/login", data=user).ok
    assert other.get(url).status == 403
    assert other.get("/api/catalog?view=plans").status == 403
    assert lab.admin.get("/api/agenda?day=2030-02-30").status == 400
    assert lab.admin.get("/api/agenda?day=20300108").status == 400
    assert lab.get("agenda?day=2030-01-08")["spans"] == [dict(start=0, end=1440, plans=[])]
    for p in (
        plan("前夜接待", "22:00", "02:00", first="2030-01-07", last="2030-01-07", days="0", scene=2),
        plan("日常导览", "08:30", "18:00", priority=99),
        plan("午间访客", "11:00", "13:00", scene=4),
        plan("特别活动", "11:30", "12:15", priority=1, scene=5, special=1),
        plan("第二场活动", "11:30", "12:15", priority=1, scene=6, special=1),
        plan("已关闭", "00:00", "00:00", special=1, enabled=0),
    ):
        lab.post("schedules", p)
    state = lab.get("status")["state"]
    spans = lab.get("agenda?day=2030-01-08")["spans"]
    assert [s["start"] for s in spans] == [0, 120, 510, 660, 690, 735, 780, 1080]
    assert spans[4]["plans"] == [4, 5, 2, 3]
    assert spans[5]["plans"] == [2, 3]
    assert spans[-1]["end"] == 1440
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), has_touch=True)
    page.route("**/wordmark.png", lambda route: route.abort())
    page.set_default_timeout(7000)
    page.goto(lab.url + "/admin")
    page.click('#nav [data-id="3"]')
    calendar = page.locator(".agenda input[type=date]")
    calendar.fill("2030-01-08")
    page.locator(".agenda-spans button").nth(7).wait_for()
    page.locator(".agenda input[type=time]").fill("11:42")
    focus = page.locator(".agenda-focus")
    focus.get_by_text("节日活动", exact=True).wait_for()
    focus.locator("summary").click()
    assert "同级，创建较晚" in focus.inner_text()
    assert "特殊活动优先" in focus.inner_text()
    assert page.locator(".agenda input[type=range]").input_value() == "702"
    out = lab.data / "screenshots"
    out.mkdir()
    page.set_viewport_size({"width": 1440, "height": 1024})
    page.screenshot(path=out / "agenda.png", style="#profile {visibility:hidden!important}")
    for w in (1440, 1024, 768, 411, 390, 360, 320):
        page.set_viewport_size({"width": w, "height": 820})
        assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
            ['.agenda','.agenda-calendar','.agenda-spans'].every(selector => {
                const el = document.querySelector(selector); return el.scrollWidth <= el.clientWidth + 1;
            })"""), w
    page.locator(".agenda-spans button").first.tap()
    assert "前夜接待" in focus.inner_text()
    page.locator(".agenda input[type=range]").focus()
    page.keyboard.press("End")
    assert "默认场景" in focus.inner_text()
    page.tap('[data-day="1"]')
    page.locator(".agenda-spans [data-span='1']").wait_for(state="detached")
    assert calendar.input_value() == "2030-01-09"
    page.tap('[data-day="-1"]')
    page.locator(".agenda-spans button").nth(7).wait_for()
    assert lab.get("status")["state"] == state
    command(lab, "switch", id=2, minutes=5)
    manual = lab.get("status")["state"]
    page.tap('[data-day="refresh"]')
    page.locator(".agenda-spans button").nth(4).tap()
    assert "特别活动" in focus.inner_text()
    assert lab.get("status")["state"] == manual
    print("Admin only, date picker and slider, seven widths, no playback or takeover changes PASS")


if __name__ == "__main__":
    times()
    test = Lab(8825)
    try:
        exercise(test)
    finally:
        test.close()
