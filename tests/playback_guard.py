"""Fault priority, one-off cues and unbiased first rounds with isolated Edge and synthetic media."""

import os
import subprocess

from acceptance import ack, command, wait
from hall_camera import VIRTUAL_CAMERA, click, stopped
from hall_operations import publish
from support import ROOT, Lab


def first_round(lab):
    # Drive both possible outcomes of shuffle() deterministically. A statistical
    # assertion on a handful of actual random draws would sometimes fail by chance.
    test = """
from unittest.mock import patch
from server import random_order

items = [{"id": i} for i in range(3)]
for anchor in range(3):
    a, b = (anchor+1) % 3, (anchor+2) % 3
    with patch("server.random.shuffle", side_effect=lambda order: None):
        unchanged = random_order(items, anchor, start=True)
    with patch("server.random.shuffle", side_effect=lambda order: order.reverse()):
        flipped = random_order(items, anchor, start=True)
    assert sorted([unchanged, flipped]) == sorted([[anchor, a, b], [anchor, b, a]])
    duplicates = [items[0], items[0], items[1]]
    with patch("server.random.shuffle", side_effect=lambda order: None):
        assert random_order(duplicates, 0, start=True) == [0, 2, 1]
"""
    subprocess.run(
        [str(ROOT / ".venv/Scripts/python.exe"), "-B", "-c", test],
        check=True, cwd=ROOT, env=dict(os.environ, DISPLAY_DATA=str(lab.data)),
    )
    print("Both possible first-round orders for every three-item starting position PASS")


def state(lab):
    return lab.get("status")["state"]


def report(lab):
    return lab.get("status")["screen"]["report"]


def set_scene(lab, ids, sid=1):
    scene = next(s for s in lab.get("catalog")["scenes"] if s["id"] == sid)
    items = [dict(id=mid, seconds=120) for mid in ids]
    lab.post("scenes", dict(scene, items=items, loop=int(sid == 1), fade=0, muted=0))
    return command(lab, "auto") if sid == 1 else command(lab, "switch", id=sid, minutes=5)


def one_shot(lab):
    page = lab.tv
    cue = dict(action="exhibit", target="doctors", detail=0, revision=0)
    version = lab.post("control", cue)["version"]
    assert ack(lab, version)["hall"] == "doctors"
    page.wait_for_selector(".g-detail h1")
    click(page, "finish")
    wait(lambda: not report(lab)["hall"])
    assert "cue" not in state(lab) and state(lab)["version"] == version
    page.reload()
    page.wait_for_selector("#touchEntry")
    wait(lambda: page.evaluate("applied") == version)
    assert page.locator("#hall").is_hidden()
    # Simulate finishing and refreshing before the server can receive the ack.
    page.route("**/api/report", lambda route: route.abort())
    version = lab.post("control", dict(cue, detail=1))["version"]
    page.wait_for_selector(".g-detail h1")
    click(page, "finish")
    assert state(lab)["cue"]["serial"] == version
    page.unroute("**/api/report")
    page.reload()
    assert not ack(lab, version)["hall"]
    assert page.locator("#hall").is_hidden() and "cue" not in state(lab)
    assert command(lab, "exhibit", target="doctors", detail=1, revision=0)["hall"] == "doctors"
    click(page, "finish")
    print("Consumed cue, immediate refresh, lost acknowledgement and fresh staff selection PASS")


def camera_fallback(lab):
    page = lab.tv
    page.add_init_script(VIRTUAL_CAMERA)
    publish(lab, camera=1)
    set_scene(lab, [1])
    page.reload()
    page.wait_for_selector("#touchEntry")
    wait(lambda: page.evaluate("!!active"))
    page.click("#touchEntry")
    click(page, "doctors", "detail:0", "bookmark", "studio", "mirror")
    assert page.locator(".g-ask em").inner_text() == "1"
    page.evaluate("labCamera.draw('expression',1)")
    click(page, "consent", "allow")
    page.wait_for_selector(".g-feed:not([hidden])")
    page.evaluate("window.lastFeed = document.querySelector('.g-feed')")
    page.route("**/media/**", lambda route: route.fulfill(status=404, body="missing"))
    page.evaluate("advance()")
    wait(lambda: report(lab).get("fallback"))
    stopped(page)
    assert page.evaluate("""() => lastFeed.hidden && !lastFeed.isConnected &&
        !lastFeed.getContext('2d').getImageData(0,0,lastFeed.width,lastFeed.height).data.some(Boolean)
    """)
    assert not report(lab)["hall"] and page.locator("#hall").is_hidden()
    assert page.locator("#touchEntry").is_hidden() and page.locator("#moreEntry").is_hidden()
    assert page.locator("#safe").is_visible() and not page.evaluate("!!active")
    assert lab.admin.get("/api/guide").status == 409
    assert page.request.get("/api/exhibit").status == 403
    assert lab.admin.post("/api/control", data=dict(action="exhibit", target="home")).status == 409
    page.unroute("**/media/**")
    # Wait for the actual 15-second recovery. The failed cursor must be usable again.
    wait(lambda: not report(lab)["fallback"] and not report(lab)["error"], 24)
    page.click("#touchEntry")
    page.wait_for_selector(".g-hero")
    assert not page.locator(".g-ask em").count()
    assert page.evaluate("labCamera.requests.length===1")
    click(page, "finish")
    print("Local fallback closes the mirror, clears pixels and choices, blocks guides, then recovers PASS")


def video_failure(lab):
    page = lab.tv
    other = lab.upload(ROOT / "test.mp4", "second.mp4", "video/mp4")
    page.evaluate("""() => {
        const original = HTMLVideoElement.prototype.play;
        window.restoreVideo = () => { HTMLVideoElement.prototype.play = original };
        window.rejected = [];
        HTMLVideoElement.prototype.play = function() {
            // Bound the fixture as well, so a regression cannot spin indefinitely.
            if (rejected.length >= 12) return original.call(this);
            rejected.push(this.item.id);
            return Promise.reject(new DOMException("Decoder unavailable", "NotSupportedError"));
        };
    }""")
    try:
        for sid in (1, 3):
            page.evaluate("rejected.length = 0")
            result = set_scene(lab, [5, other], sid)
            assert result["fallback"] and result["error"] and not result["id"]
            seen = page.evaluate("rejected")
            assert set(seen) == {5, other} and all(seen.count(item) <= 2 for item in set(seen))
            page.wait_for_timeout(300)
            assert page.evaluate("rejected") == seen and not page.evaluate("!!active")
        page.evaluate("rejected.length = 0")
        assert set_scene(lab, [1, 5], 3)["id"] == 1
        page.evaluate("advance()")
        wait(lambda: report(lab)["ended"])
        held = report(lab)
        assert held["id"] == 1 and held["error"] and not held["fallback"]
        assert 1 <= len(page.evaluate("rejected")) <= 2
        print("Decoder rejects play after loading, bounded loop and single pass, last usable frame PASS")
    finally:
        page.evaluate("restoreVideo()")
    assert set_scene(lab, [other])["id"] == other
    wait(lambda: page.evaluate("active.currentTime>.2"))
    print("Valid video resumes after decoder failure PASS")


def delayed_video(lab):
    """Hold a real decoder's start acknowledgement across newer commands."""
    page = lab.tv
    set_scene(lab, [1])
    scene = next(s for s in lab.get("catalog")["scenes"] if s["id"] == 3)
    lab.post("scenes", dict(scene, items=[dict(id=5, seconds=120)], muted=0, fade=0))
    page.evaluate("""() => {
        const original = HTMLVideoElement.prototype.play;
        window.restoreVideo = () => { HTMLVideoElement.prototype.play = original };
        HTMLVideoElement.prototype.play = async function() {
            await original.call(this);
            return new Promise(resolve => { window.held = { el: this, resolve }; });
        };
    }""")
    try:
        for action in ("mute", "auto"):
            lab.post("control", dict(action="switch", id=3, minutes=5))
            wait(lambda: page.evaluate("!!window.held"))
            assert page.evaluate("!held.el.muted && !held.el.paused")
            version = lab.post("control", dict(action=action))["version"]
            wait(lambda: page.evaluate("state.version") == version)
            assert page.evaluate("held.el.muted || held.el.paused"), "old video still audible"
            page.evaluate("() => { held.resolve(); window.held = null; }")
            latest = ack(lab, version)
            if action == "mute":
                assert latest["id"] == 5 and latest["muted"]
                assert command(lab, "auto")["id"] == 1
            else:
                assert latest["id"] == 1 and not latest["fallback"]
    finally:
        page.evaluate("restoreVideo()")
    print("Pending video obeys mute and cannot outlive a newer scene PASS")


def stalled_video(lab):
    """Freeze a real decoder after it has produced frames, without a media error."""
    page = lab.tv
    assert set_scene(lab, [5, 1])["id"] == 5
    wait(lambda: page.evaluate("active.currentTime > .1"))
    command(lab, "pause")
    assert page.evaluate("""() => {
        lastFrame = { mediaTime: active.currentTime, sample: now(), since: now() - 30 };
        checkVideo();
        return !lastFrame && !busy && active.paused && index === 0;
    }""")
    command(lab, "resume")
    page.evaluate("""() => {
        active.pause();
        lastFrame = { mediaTime: active.currentTime, sample: now() - 25, since: now() - 30 };
        checkVideo();
    }""")
    assert page.evaluate("!busy && lastFrame.since > now()-3")
    wait(lambda: report(lab)["id"] == 1, 22)
    assert report(lab)["error"] and not report(lab)["fallback"]
    assert page.evaluate("index === 1 && !document.querySelector('body > video')")
    print("Post-start stall skipped, operator pause and missed samples are not counted PASS")


def buffered_successor(lab):
    page = lab.tv
    set_scene(lab, [1, 2, 3])
    page.evaluate("() => { window.expected = next; return next.ready; }")
    command(lab, "volume", volume=55)
    page.evaluate("advance()")
    wait(lambda: report(lab)["id"] == 2)
    assert page.evaluate("active === expected && active.item === state.scene.items[1]")
    page.evaluate("delete window.expected")
    print("Buffered media reused after volume command with a new scene object PASS")


if __name__ == "__main__":
    test = Lab(8811)
    try:
        errors = []
        test.tv.on("pageerror", lambda error: errors.append(str(error)))
        test.tv.set_default_timeout(12000)
        first_round(test)
        one_shot(test)
        camera_fallback(test)
        video_failure(test)
        delayed_video(test)
        stalled_video(test)
        buffered_successor(test)
        assert not errors, errors
    finally:
        test.close()
