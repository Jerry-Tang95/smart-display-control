"""End-to-end shuffle checks, using only the isolated seed gallery and a silent track."""

import secrets
import wave
from collections import Counter
from urllib.parse import parse_qs, urlsplit

from acceptance import ack, command, login, wait
from support import Lab

BUTTON = '[data-action="shuffle"]'


def state(lab):
    return lab.get("status")["state"]


def report(lab):
    return lab.get("status")["screen"]["report"]


def configure(lab):
    # Long image holds let the test trigger a real end-of-item event explicitly.
    scenes = {s["id"]: s for s in lab.get("catalog")["scenes"]}

    def edit(scene_id, ids, **changes):
        items = [dict(id=i, seconds=180) for i in ids]
        lab.post("scenes", dict(scenes[scene_id], items=items, fade=0, **changes))

    path = lab.data / "silent.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", ""))
        stream.writeframes(bytes(32000 * 15))
    file = dict(name=path.name, mimeType="audio/wav", buffer=path.read_bytes())
    response = lab.admin.post("/api/music", multipart={"file": file})
    assert response.ok
    edit(1, [4, 1, 3, 2], music_id=response.json()["id"], music_enabled=1)
    edit(3, [3, 4, 2, 1], loop=0)
    edit(4, [1, 1, 1])
    edit(7, [3, 2])  # Standby is forbidden even with more than one distinct ID.
    command(lab, "auto")


def toggle(lab, enabled, client=None):
    data = dict(action="shuffle", cursor=state(lab)["cursor"], enabled=enabled)
    response = (client or lab.admin).post("/api/control", data=data)
    assert response.ok, response.status
    return ack(lab, response.json()["version"])


def sync_dashboard(lab, page):
    version = state(lab)["version"]
    wait(lambda: page.evaluate("status?.screen?.report?.version") == version)


def click_toggle(lab, page, enabled):
    sync_dashboard(lab, page)
    button = page.locator(BUTTON)
    wait(lambda: button.is_enabled() and button.get_attribute("aria-pressed") == str(not enabled).lower())
    with page.expect_response(lab.url + "/api/control") as result:
        button.click()
    assert result.value.ok, result.value.status
    current = ack(lab, result.value.json()["version"])
    wait(lambda: button.get_attribute("aria-pressed") == str(bool(enabled)).lower())
    return current


def advance(lab, last=False):
    # Automatic item changes keep the command version, so wait for the new
    # *reported* index/ended bit rather than acknowledging the old version.
    before = report(lab)
    lab.tv.evaluate("advance()")
    wait(lambda: report(lab)["ended"] if last else report(lab)["index"] != before["index"])
    current = report(lab)
    assert current["ended"] == last
    return current


def check_order(current, ids):
    order = current["order"]
    assert sorted(order) == list(range(len(ids)))
    assert current["id"] == ids[current["index"]]
    return order


def reject(lab, **fields):
    before = state(lab)
    response = lab.admin.post("/api/control", data=dict(action="shuffle", **fields))
    assert response.status in (400, 409, 422), response.status
    assert state(lab) == before


def check_reports(lab, current):
    def submit(order):
        return lab.tv.request.post("/api/report", headers={"X-Display": "1"}, data=dict(current, order=order))

    order = current["order"]
    assert submit(order).json()["accepted"]
    for malformed in (
        [*order[:-1], order[0]],
        [*order[:-1], len(order)],
        [*order[:-1], -1],
        [False if i == 0 else i for i in order],
        order[:-1],
        None,
    ):
        assert submit(malformed).status == 400
        assert report(lab)["order"] == order
    print("Malformed and out-of-range device orders rejected without overwriting the last report PASS")


def check_loop(lab, page):
    tv = lab.tv
    # Deliberately start from the *second* item after auto-advance. The stored
    # command index may differ from the current position on the display.
    assert advance(lab)["index"] == 1
    command(lab, "volume", volume=37)
    command(lab, "music", volume=24)
    wait(lambda: tv.evaluate("position() > 0.25 && trackId !== null"))
    paused = command(lab, "pause")
    old = state(lab)
    ids = [item["id"] for item in old["scene"]["items"]]
    original = tv.evaluate("() => {window.held = active; return [position(),trackId,background.currentTime]}")
    current = click_toggle(lab, page, 1)
    changed = state(lab)
    order = check_order(current, ids)
    assert order == changed["shuffle"] and order[0] == paused["index"] == current["index"]
    assert current["paused"] and current["muted"] == paused["muted"]
    for key in ("scene", "mode", "paused", "volume", "music", "muted"):
        assert changed[key] == old[key], key
    assert tv.evaluate("active === held && background.paused")
    assert tv.evaluate("[position(),trackId,background.currentTime]") == original
    queue = page.locator(".items [data-action=preview]")
    wait(lambda: queue.evaluate_all("els => els.map(el=>Number(el.dataset.id))") == [ids[i] for i in order])
    assert page.locator(".items .playing").get_attribute("data-id") == str(current["id"])
    check_reports(lab, current)
    assert command(lab, "next")["index"] == order[1]
    assert command(lab, "prev")["index"] == order[0]
    assert command(lab, "replay")["index"] == order[0]

    # Follow the device's reported permutation across three local round changes.
    for _ in range(3):
        for expected in order[1:]:
            actual = advance(lab)
            assert actual["index"] == expected and check_order(actual, ids) == order
        first = advance(lab)
        assert first["id"] != actual["id"]
        previous, order = order, check_order(first, ids)
        assert first["index"] == order[0]
        assert order != previous  # Four distinct entries have alternative permutations.
    back = command(lab, "prev")
    assert back["order"] == previous and back["index"] == previous[-1]
    forward = command(lab, "next")
    assert forward["order"] == order and forward["index"] == order[0]
    assert command(lab, "next")["index"] == order[1]
    assert command(lab, "prev")["index"] == order[0]
    wait(lambda: tv.evaluate("position() > 0.25"))
    pos = tv.evaluate("() => {window.held = active; return position()}")
    off = click_toggle(lab, page, 0)
    assert "shuffle" not in state(lab) and off["index"] == order[0]
    assert tv.evaluate("active === held && position()") >= pos
    assert command(lab, "next")["index"] == (off["index"] + 1) % len(ids)
    assert lab.get("catalog")["scenes"][0]["items"] == old["scene"]["items"]
    print("UI, current index, pause, progress, music, original scene and three shuffled rounds PASS")


def check_guest(lab):
    tv = lab.tv
    command(lab, "exhibit", target="doctors")
    tv.locator('[data-g="detail:0"]').first.click()
    tv.locator('[data-g="bookmark"]').click()
    tv.locator(".g-ask em").wait_for()
    tv.evaluate("window.guestView = document.querySelector('.g-detail')")
    for value in (1, 0):
        assert toggle(lab, value)["hall"] == "doctors"
        assert tv.evaluate("guestView && guestView.isConnected")
        assert tv.locator(".g-ask em").inner_text() == "1"
    command(lab, "exhibit", target="close")
    tv.locator("#hall").wait_for(state="hidden")
    print("Guest detail and selection survive enabling and disabling shuffle PASS")


def check_manual(lab):
    # A real video exercises HTMLMediaElement.currentTime, not just image timers.
    command(lab, "switch", id=2, minutes=5)
    stale = state(lab)["cursor"]
    command(lab, "next")
    wait(lambda: lab.tv.evaluate("active.currentTime > 0.2"))
    command(lab, "pause")
    before = state(lab)
    position = lab.tv.evaluate("active.currentTime")
    reject(lab, enabled=1, cursor=stale)
    for value in (1, 0):
        current = toggle(lab, value)
        assert current["paused"] and current["muted"] and current["index"] == 1
        assert lab.tv.evaluate("active.currentTime") == position
        assert state(lab)["manual"] == before["manual"]

    toggle(lab, 1)
    command(lab, "switch", id=3, minutes=5)
    before = state(lab)
    assert "shuffle" not in before
    ids = [item["id"] for item in before["scene"]["items"]]
    order = check_order(toggle(lab, 1), ids)
    for index in order[1:]:
        assert advance(lab)["index"] == index
    assert advance(lab, last=True)["index"] == order[-1]
    assert lab.tv.evaluate("active.item.id") == ids[order[-1]]
    assert state(lab)["manual"]["until"] == before["manual"]["until"]
    assert not command(lab, "replay")["ended"]
    command(lab, "auto")
    assert "shuffle" not in state(lab)
    print("Stale cursor, video pause, manual deadline, single pass, hold, replay and reset PASS")


def check_limits(lab, page):
    cursor = state(lab)["cursor"]
    for enabled in (None, True, "1", -1, 2):
        reject(lab, cursor=cursor, enabled=enabled)
    reject(lab, cursor=cursor)
    reject(lab, enabled=1)
    for scene_id in (4, 6, 7):
        command(lab, "switch", id=scene_id, confirm=True, minutes=5)
        reject(lab, cursor=state(lab)["cursor"], enabled=1)
        sync_dashboard(lab, page)
        wait(lambda: page.locator(BUTTON).is_disabled())
    command(lab, "auto")

    operator = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    data = dict(action="shuffle", cursor=state(lab)["cursor"], enabled=1)
    assert operator.post("/api/control", data=data).status == 401
    account = dict(name=secrets.token_hex(5), password=secrets.token_hex(16))
    lab.post("users", dict(**account, role="operator", enabled=1))
    assert operator.post("/api/login", data=account).ok
    assert toggle(lab, 1, operator)["order"]
    operator.dispose()
    assert "shuffle" in state(lab)
    print("Bad parameters, duplicate-only, single item, standby and operator access PASS")


def check_plans(lab):
    # Two active rules for the same scene isolate a pure schedule change,
    # independent of wall time and without editing the machine clock.
    plan = dict(
        scene=1,
        enabled=1,
        special=0,
        first="2000-01-01",
        last="2099-12-31",
        start="00:00",
        end="00:00",
        days="0123456",
    )
    previous = state(lab)
    for priority in (20, 40):
        assert previous.get("shuffle")
        saved = lab.post("schedules", dict(**plan, priority=priority, name=f"Plan {priority}"))
        ack(lab, saved["version"])
        active = state(lab)
        assert active["plan"] != previous["plan"]
        assert "shuffle" not in active
        if priority == 20:
            toggle(lab, 1)
            previous = state(lab)
    print("Schedule activation and same-scene plan handover reset shuffle PASS")


def check_faults(lab):
    tv = lab.tv
    broken, misses = set(), []

    def corrupt(route):
        request = urlsplit(route.request.url)
        media_id = int(request.path.rsplit("/", 1)[-1])
        if media_id not in broken:
            return route.continue_()
        misses.append((int(parse_qs(request.query)["cursor"][0]), media_id))
        route.fulfill(content_type="image/jpeg", body=b"invalid image", headers={"Cache-Control": "no-store"})

    tv.route("**/media/**", corrupt)
    try:
        # Replay with a fresh cursor after choosing the bad file. This also
        # invalidates the already preloaded next image without touching disk.
        command(lab, "switch", id=3, minutes=5)
        ids = [item["id"] for item in state(lab)["scene"]["items"]]
        order = check_order(toggle(lab, 1), ids)
        broken.add(ids[order[-1]])
        command(lab, "replay")
        for expected in order[1:-1]:
            assert advance(lab)["index"] == expected
        tv.evaluate("window.lastGood = active")
        last = advance(lab, last=True)
        assert last["error"] and last["index"] == order[-2] and last["id"] == ids[order[-2]]
        assert tv.evaluate("active === lastGood && active.isConnected")
        print("Broken final image holds the last usable frame and reports the end PASS")

        # Fix only the browser's next random draw so that an accidental
        # reshuffle during retries would choose a broken item again.
        broken.clear()
        command(lab, "auto")
        tv.evaluate("window.nativeRandom = Math.random; Math.random = () => 0")
        ids = [item["id"] for item in state(lab)["scene"]["items"]]
        order = check_order(toggle(lab, 1), ids)
        broken.update(ids[i] for i in order[1:])
        command(lab, "replay")
        tv.evaluate("advance()")
        wait(lambda: report(lab)["error"])
        recovered = report(lab)
        assert not recovered["ended"] and recovered["id"] == ids[order[0]]
        assert tv.evaluate("active !== null && !busy")
        print("Loop skips a broken suffix without losing the sole good item PASS")

        # Start the all-bad traversal in the middle of a shuffled round.
        broken.clear()
        command(lab, "auto")
        toggle(lab, 1)
        command(lab, "next")
        tv.clock.install()
        broken.update(ids)
        fallback = command(lab, "replay")
        assert fallback["error"] and tv.evaluate("active === null")
        attempts = Counter(mid for cursor, mid in misses if cursor == fallback["cursor"])
        # Each original index gets one visit, with at most one local load retry.
        assert set(attempts) == set(ids) and max(attempts.values()) <= 2, attempts
        for enabled in (0, 1):
            current = toggle(lab, enabled)
            assert current["error"] and bool(current.get("order")) == bool(enabled)
            assert tv.evaluate("active === null") and tv.locator("#safe").is_visible()
        broken.clear()
        tv.clock.fast_forward(16_000)
        wait(lambda: not report(lab)["error"] and tv.evaluate("active !== null && !busy"))
        check_order(report(lab), ids)
        print("Bounded retries, toggle acknowledgements during fallback and automatic recovery PASS")
    finally:
        tv.unroute("**/media/**", corrupt)
        tv.evaluate("if (window.nativeRandom) Math.random = window.nativeRandom")


if __name__ == "__main__":
    lab = Lab(8805)
    try:
        errors = []
        lab.tv.on("pageerror", lambda exc: errors.append(str(exc)))
        configure(lab)
        page = login(lab, mobile=True)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(7500)
        check_loop(lab, page)
        check_guest(lab)
        check_manual(lab)
        check_limits(lab, page)
        check_plans(lab)
        check_faults(lab)
        assert not errors, errors
    finally:
        lab.close()
