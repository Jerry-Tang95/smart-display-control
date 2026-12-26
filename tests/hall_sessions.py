"""Repeated visitor changes on one player. The camera source is synthetic."""
import time

from acceptance import wait
from hall import report
from hall_camera import VIRTUAL_CAMERA, stopped
from support import Lab


def guest(page, *steps):
    # Playwright's element previews can pin detached subtrees in DevTools.
    # Only send actions and read primitives for this lifetime test.
    page.evaluate("""async keys => {
      for (const key of keys) {
        document.querySelector('[data-g="' + key + '"]').click();
        await new Promise(resolve => setTimeout(resolve, 16));
      }
    }""", list(steps))


def run(lab):
    page = lab.tv
    errors = []
    page.add_init_script(VIRTUAL_CAMERA)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: errors.append("external") if not r.url.startswith(lab.url + "/") else None)
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    config = dict(lab.get("hall")["live"], camera=1)
    lab.post("hall", dict(edit=0, action="publish", config=config, approved=True))
    page.reload()
    wait(lambda: page.evaluate("!document.getElementById('touchEntry').hidden && !!active"))
    session = page.context.new_cdp_session(page)
    page.evaluate("window.oldShells = []")
    start = time.monotonic()
    for i in range(40):
        page.evaluate("document.querySelector('#touchEntry').click()")
        wait(lambda: page.evaluate("!!document.querySelector('.g-hero')"))
        page.evaluate("oldShells.push(new WeakRef(document.querySelector('.g-shell')))")
        assert not page.evaluate("!!document.querySelector('.g-ask em')")
        guest(page, "cases", "detail:0", "bookmark", "add", "projects", "faceMap", "angle:1", "spot:eyes",
              "doctors", f"detail:{i % 4}", "bookmark", "list")
        assert "已选 3 项" in page.evaluate("document.querySelector('.g-list').innerText")
        if i % 5 == 0:
            page.evaluate("labCamera.draw('expression',1)")
            guest(page, "studio", "mirror", "consent", "allow")
            wait(lambda: page.evaluate("!!document.querySelector('.g-feed:not([hidden])')"))
        elif i % 5 == 1:
            guest(page, "studio", "model")
            wait(lambda: page.evaluate("!!document.querySelector('.g-model canvas[data-renderer]')"))
            guest(page, "part:lower", "right")
        elif i % 5 == 2:
            guest(page, "studio", "light", "petal:0", "petal:2", "petal:1", "petal:3", "visit")
        elif i % 5 == 3:
            guest(page, "hospital", "tab:1", "tab:2", "specialty:plastic")
        else:
            guest(page, "studio", "browse", "album:doctors", "nextPage", "readMore")
        if i % 4 == 0:
            lab.post("control", dict(action="exhibit", target="hospital", detail=1, revision=1))
            wait(lambda: page.evaluate("!!document.querySelector('.g-timeline')"))
            assert page.evaluate("document.querySelector('.g-ask em').innerText") == "3"
            lab.post("control", dict(action="exhibit", target="close"))
        else:
            guest(page, "finish")
        wait(lambda: page.evaluate("document.querySelector('#hall').hidden"))
        stopped(page)
        assert page.evaluate("labCamera.tracks.every(track => track.onended === null)")
        assert page.evaluate("document.querySelector('#hall').childElementCount === 0 && !fault")
        assert page.evaluate("document.querySelectorAll('body > img,body > video').length <= 2")
        if (i + 1) % 10 == 0:
            session.send("HeapProfiler.collectGarbage")
            print("Sessions", i + 1, "elapsed", round(time.monotonic() - start, 1),
                  "DOM", session.send("Memory.getDOMCounters")["nodes"], flush=True)
        assert not errors, errors
    assert page.evaluate("labCamera.requests.length") == 8
    report(lab, "")

    def released():
        session.send("HeapProfiler.collectGarbage")
        return not page.evaluate("oldShells.some(ref => ref.deref())")

    wait(released)
    print("All guest shells collected", session.send("Memory.getDOMCounters"))
    assert not errors, errors
    print("Forty sessions, ten assisted visits, eight virtual camera and eight model visits PASS")


if __name__ == "__main__":
    test = Lab(8789)
    try:
        run(test)
    finally:
        test.close()
