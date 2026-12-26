"""Paired-player interruptions, old data, camera and volume in an isolated lab."""

import json
import sqlite3
from contextlib import closing
from urllib.parse import urlsplit

from acceptance import ack, wait
from hall_camera import VIRTUAL_CAMERA, click, stopped
from support import Lab


def legacy(lab):
    current = lab.get("status")["state"]
    # Leave the SSE connection and stop heartbeat writes before changing an
    # isolated Windows WAL database to emulate an older installation.
    lab.tv.goto("about:blank")
    lab.stop()
    # Simulate a pre-upgrade database: no new-install opt-in and no hall field
    # on the persisted playback snapshot. Never open the user's runtime database.
    assert lab.data.name.startswith(".test-")
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db, db:
        db.execute("DELETE FROM system_settings WHERE key='hall_initial'")
        state = json.loads(db.execute("SELECT state FROM playback_state").fetchone()[0])
        state.pop("hall")
        db.execute("UPDATE playback_state SET state=?", (json.dumps(state),))
    lab.start()
    lab.tv.goto(lab.url + "/display")
    after = lab.get("status")["state"]
    ack(lab, after["version"])
    assert not lab.tv.locator("#touchEntry").is_visible()
    assert not lab.get("hall")["live"]["enabled"]
    assert "welcome" not in after["hall"]
    assert not lab.tv.locator("body > img[data-welcome]").count()
    assert current["scene"] == after["scene"] and current["cursor"] == after["cursor"]
    assert lab.tv.request.get("/api/exhibit").status == 403
    print("Old installation retained the existing playlist with the new entry off PASS")


def publish(lab, **changes):
    data = lab.get("hall")
    config = dict(data["live"], **changes)
    lab.post("hall", dict(edit=data["edit"], action="publish", approved=True, config=config))
    ack(lab, lab.get("status")["state"]["version"])


def delayed_report(lab):
    """A slow acknowledgement must not reopen a section on the operator's phone."""
    page = lab.tv
    page.locator("#touchEntry").click()
    wait(lambda: lab.get("status")["screen"]["report"].get("hall") == "home")
    page.evaluate("""() => {
      const send = window.fetch;
      const test = window.reportTest = { active: 0, max: 0, pages: [], restore: () => window.fetch = send };
      window.fetch = async (url, opts) => {
        if (url !== "/api/report") return send(url, opts);
        const section = JSON.parse(opts.body).hall;
        test.pages.push(section);
        test.max = Math.max(++test.active, test.max);
        try {
          if (section === "doctors" && !test.release)
            await new Promise(resolve => { test.release = resolve });
          return await send(url, opts);
        } finally { test.active-- }
      };
    }""")
    click(page, "doctors")
    wait(lambda: page.evaluate("!!reportTest.release"))
    page.evaluate("""() => {
      const go = key => document.querySelector('[data-g="' + key + '"]').click();
      for (let i = 0; i < 8; i++) {
        go("cases"); go("detail:0"); go("projects"); go("doctors");
      }
      go("hospital"); go("finish");
    }""")
    assert page.locator("#hall").is_hidden()
    page.evaluate("reportTest.release()")
    wait(lambda: page.evaluate("!reportTest.active && reportTest.pages.at(-1) === ''"))
    # A periodic heartbeat may already have reported "home" before the held request.
    pages = page.evaluate("reportTest.pages")
    assert page.evaluate("reportTest.max") == 1
    assert set(pages[pages.index("doctors") + 1:]) == {""}, pages
    assert lab.get("status")["screen"]["report"]["hall"] == ""
    page.evaluate("reportTest.restore(); delete window.reportTest")
    print("Delayed acknowledgement, rapid section changes and final return to playback PASS")


def check(lab):
    page = lab.tv
    errors = []
    unexpected = []
    page.set_default_timeout(8500)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: unexpected.append(urlsplit(r.url).path)
        if not r.url.startswith(lab.url + "/")
        or (r.method != "GET" and urlsplit(r.url).path != "/api/report")
        else None,
    )
    page.add_init_script(VIRTUAL_CAMERA)
    publish(lab, enabled=1, camera=1)
    page.reload()
    page.locator("#touchEntry").wait_for()
    lab.post("settings", dict(default=1, standby=1, volume=48, name="测试屏"))
    page.wait_for_selector("#touchEntry", state="hidden")
    assert page.request.get("/api/exhibit").status == 403
    lab.post("settings", dict(default=1, standby=7, volume=48, name="测试屏"))
    page.locator("#touchEntry").click()
    click(page, "studio", "mirror")
    page.evaluate("labCamera.draw('expression',1)")
    click(page, "consent", "allow")
    page.wait_for_selector(".g-feed:not([hidden])")
    lab.post("control", dict(action="switch", id=3, minutes=5))
    stopped(page)
    page.wait_for_selector("#hall", state="hidden")
    assert not page.locator("#touchEntry").is_visible()
    assert not page.locator("#moreEntry").is_visible()
    lab.post("control", dict(action="auto"))
    page.locator("#touchEntry").click()
    click(page, "studio", "mirror", "consent", "allow")
    page.wait_for_selector(".g-feed:not([hidden])")
    publish(lab, camera=0)
    stopped(page)
    assert not page.locator("#hall").is_visible()
    print("Standby, manual takeover and publication shut down the real inference pipeline PASS")

    card = dict(kind="hospital", title="虚构巡览", subtitle="视频音量", body="仅测试使用", media=[{"id": 5}])
    publish(lab, cards=[card])
    page.click("#touchEntry")
    click(page, "hospital", "detail:0")
    movie = page.locator("#hall video")
    movie.evaluate("v=>v.play()")
    wait(lambda: movie.evaluate("v=>v.currentTime>.1"))
    assert movie.evaluate("v=>v.volume<=.48 && v.muted")
    lab.post("control", dict(action="volume", volume=50))
    wait(lambda: movie.evaluate("v=>Math.abs(v.volume-.24)<.001"))
    movie.evaluate("v=>v.volume=1")
    wait(lambda: movie.evaluate("v=>v.volume<=.24"))
    assert not movie.evaluate("v=>v.paused")
    click(page, "finish")
    assert not page.locator("#hall video").count()
    print("Volume ceiling and uninterrupted guest playback PASS")

    page.route("**/api/exhibit", lambda route: route.fulfill(status=503, body="offline"))
    page.click("#touchEntry")
    page.get_by_text("轻触重试").wait_for()
    assert page.evaluate("!!active && !exhibit.pending")
    page.unroute("**/api/exhibit")
    page.click("#touchEntry")
    page.wait_for_selector(".g-hero")
    click(page, "finish")
    delayed_report(lab)
    assert not unexpected and not errors, (unexpected, errors)
    print("Unavailable exhibit, successful retry and same-origin requests PASS")


if __name__ == "__main__":
    test = Lab(8785)
    try:
        legacy(test)
        check(test)
    finally:
        test.close()
