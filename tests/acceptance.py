import time

from support import ROOT, Lab


def wait(predicate, timeout=12):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("timeout")


def ack(lab, version, timeout=12):
    wait(lambda: lab.get("status")["screen"]["report"].get("version") == version, timeout)
    return lab.get("status")["screen"]["report"]


def login(lab, mobile=False):
    page = lab.browser.new_page(
        viewport=dict(width=390, height=844) if mobile else dict(width=1440, height=960),
        has_touch=mobile,
    )
    page.on("pageerror", lambda error: print("ADMIN ERROR", error))
    setup = []

    def check_setup(request):
        if request.url == lab.url + "/api/setup":
            setup.append(request.method)

    page.on("request", check_setup)
    page.goto(lab.url + "/admin")
    page.fill("[name=name]", lab.credentials["name"])
    page.fill("[name=password]", lab.credentials["password"])
    assert setup == ["GET"], "Duplicate setup requests can erase a partially completed login form"
    page.remove_listener("request", check_setup)
    page.click("form button")
    page.wait_for_selector(".cards")
    return page


def command(lab, action, **data):
    result = lab.post("control", dict(action=action, **data))
    return ack(lab, result["version"])


def test_roles(lab):
    anonymous = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    assert anonymous.get("/api/status").status == 401
    assert anonymous.get("/media/1").status == 401
    assert anonymous.post("/api/control", data={"action": "auto"}).status == 401
    assert (
        lab.admin.post(
            "/api/control", data={"action": "auto"}, headers={"Origin": "https://example.org"}
        ).status
        == 403
    )
    account = dict(name="operator", password="test-account-" + str(time.time()), role="operator", enabled=1)
    lab.post("users", account)
    assert anonymous.post("/api/login", data=account).ok
    assert anonymous.get("/api/screen").status == 401
    for url in ("scenes", "schedules", "users", "settings", "metadata", "backup", "restore"):
        assert anonymous.post("/api/" + url, data={}).status == 403, url
    assert anonymous.post("/api/control", data=dict(action="insert", id=1, minutes=5)).status == 403
    assert (
        anonymous.post("/api/control", data=dict(action="switch", id=7, minutes=5, confirm=True)).status
        == 403
    )
    assert anonymous.post("/api/control", data=dict(action="switch", id=2, minutes=5)).ok
    assert anonymous.delete("/api/media/1").status == 403
    device = lab.tv.request
    assert device.get("/api/status").status == 401
    assert device.post("/api/control", data=dict(action="auto"), headers={"X-Display": "1"}).status == 401
    assert device.get("/media/3").status == 403
    assert device.get("/media/2").ok
    print("Anonymous, CSRF, operator, device permissions PASS")


def test_switches(lab, desktop, mobile):
    for page, scene, mid in [(mobile, 2, 2), (desktop, 3, 4), (mobile, 4, 3)]:
        start = time.perf_counter()
        page.click(f'.cards button[data-id="{scene}"]')
        wait(lambda: lab.tv.evaluate("active?.item.id") == mid, 3)
        shown = time.perf_counter() - start
        version = lab.get("status")["state"]["version"]
        result = ack(lab, version, 3)
        elapsed = time.perf_counter() - start
        assert result["id"] == mid
        page.wait_for_selector(f'.cards button.active[data-id="{scene}"]')
        print("SWITCH", result["scene"], "frame", round(shown, 3), "ack", round(elapsed, 3))
        assert elapsed < 3
    assert mobile.evaluate("document.documentElement.scrollWidth") <= 390
    desktop.click("[data-action=auto]")
    wait(lambda: lab.get("status")["screen"]["report"]["scene"] == "日常营业")
    print("Mobile, desktop, auto PASS")


def test_queue_preview(lab, mobile):
    version = lab.get("status")["state"]["version"]
    for item in (1, 4, 2):
        mobile.locator(f'.queue [data-id="{item}"]').tap()
        image = mobile.locator("dialog[open] img")
        wait(lambda: image.evaluate("el => el.naturalWidth") == 1600)
        assert image.get_attribute("src") == f"/media/{item}"
        mobile.locator("dialog [data-action=close]").tap()
    assert lab.get("status")["state"]["version"] == version
    print("Touch previews of all three queue entries without changing TV state PASS")


def test_media(lab, page):
    page.click('nav [data-id="1"]')
    page.click("[data-action=upload]")
    page.set_input_files("#files", [ROOT / "demo/0.jpg", ROOT / "demo/1.jpg", ROOT / "test.mp4"])
    wait(lambda: page.locator("#uploads").inner_text().count("上传完成") == 3)
    page.click("dialog [data-action=close]")
    files = lab.get("catalog")["media"]
    ids = [m["id"] for m in files[:3]][::-1]
    page.click(f'[data-action=preview][data-id="{ids[-1]}"]')
    wait(lambda: page.evaluate("document.querySelector('dialog video')?.currentTime") > 0)
    page.evaluate("document.querySelector('dialog video').currentTime=3")
    page.click("dialog [data-action=close]")
    page.click(f'[data-action=preview][data-id="{ids[0]}"]')
    page.wait_for_selector("dialog img")
    page.click("dialog [data-action=close]")
    r = lab.admin.get("/media/" + str(ids[-1]), headers={"Range": "bytes=10-99"})
    assert r.status == 206 and len(r.body()) == 90
    for name, mime, data, code in [
        ("bad.mp4", "video/mp4", b"bad", 400),
        ("bad.png", "image/png", b"bad", 400),
        ("big.jpg", "image/jpeg", bytes(5 * 1024 * 1024), 413),
        ("fake.jpg", "image/png", (ROOT / "demo/0.jpg").read_bytes(), 400),
    ]:
        r = lab.admin.post("/api/media", multipart={"file": dict(name=name, mimeType=mime, buffer=data)})
        assert r.status == code, (name, r.text())
    lab.upload(ROOT / "demo/0.jpg", "0.jpg", "image/jpeg")
    assert len([m for m in lab.get("catalog")["media"] if m["name"] == "0.jpg"]) == 2
    assert lab.admin.delete("/api/media/1").status == 409
    scene = lab.get("catalog")["scenes"][0]
    assert lab.admin.post("/api/scenes", data=dict(scene, items=[])).status == 400
    scene["items"] = [dict(id=i, seconds=3) for i in ids]
    lab.post("scenes", scene)
    assert lab.get("status")["state"]["scene"]["items"][0]["id"] == 1
    command(lab, "auto")
    print("Batch, preview, seek, range, invalid, quota, duplicate, empty, referenced, draft PASS")
    return ids


def test_playback(lab, ids):
    tv = lab.tv
    wait(lambda: tv.evaluate("active?.item.id") == ids[1])
    wait(lambda: tv.evaluate("active?.item.id") == ids[2])
    wait(lambda: tv.evaluate("active?.currentTime") > 0.4)
    before = tv.evaluate("active.currentTime")
    tv.evaluate("receive({...state,version:state.version-1,cursor:state.cursor+1}); receive(state)")
    assert tv.evaluate("active.currentTime") >= before
    command(lab, "pause")
    pos = tv.evaluate("active.currentTime")
    time.sleep(0.4)
    assert tv.evaluate("active.currentTime") == pos
    command(lab, "resume")
    wait(lambda: tv.evaluate("active.currentTime") > pos)
    command(lab, "volume", volume=30)
    assert tv.evaluate("active.volume") == 0.3
    command(lab, "mute")
    print("Unmute", tv.evaluate("active.muted"), lab.get("status")["screen"]["report"]["error"])
    command(lab, "mute")
    assert command(lab, "prev")["id"] == ids[1]
    assert command(lab, "next")["id"] == ids[2]
    assert command(lab, "replay")["id"] == ids[2]
    wait(lambda: tv.evaluate("active?.item.id") == ids[0])
    print("Loop, video controls, duplicate and stale commands PASS")


def test_disconnect(lab):
    tv = lab.tv
    command(lab, "switch", id=2, minutes=30)
    tv.context.set_offline(True)
    wait(lambda: not lab.get("status")["screen"]["online"], 10)
    assert tv.evaluate("active.item.id") == 2
    result = lab.post("control", dict(action="switch", id=3, minutes=5))
    assert not result["online"]
    tv.context.set_offline(False)
    assert ack(lab, result["version"], 20)["id"] == 4
    deadline = lab.get("status")["state"]["manual"]["until"]
    lab.stop()
    before = tv.evaluate("position()")
    time.sleep(1)
    assert tv.evaluate("position()") > before
    lab.start()
    wait(lambda: lab.get("status")["screen"]["online"], 15)
    current = lab.get("status")["state"]
    assert current["manual"]["until"] == deadline and current["version"] == result["version"]
    print("Offline, reconnect, backend restart, persisted deadline and version PASS")


def test_failures(lab, ids):
    media = lab.get("catalog")["media"]
    for mid in ids:
        path = lab.data / "media" / next(m["filename"] for m in media if m["id"] == mid)
        if mid == ids[-1]:
            path.write_bytes(b"broken")
        elif mid == ids[0]:
            path.unlink()
    report = command(lab, "auto")
    assert report["id"] == ids[1] and report["error"]
    report = command(lab, "next")
    assert report["id"] == ids[1] and report["error"]
    path = lab.data / "media" / next(m["filename"] for m in media if m["id"] == ids[1])
    path.unlink()
    report = command(lab, "auto")
    assert report["error"] and lab.tv.evaluate("active===null")
    assert lab.tv.locator("#safe").is_visible()
    print("Missing, corrupted video, skip, fallback PASS")


def test_backup(lab):
    backup = lab.post("backup", {})["name"]
    assert backup in lab.get("backups")
    m = lab.get("catalog")["media"][0]
    lab.post("metadata", dict(m, name="changed"))
    result = lab.post("restore", dict(name=backup, confirm=True))
    assert result["backup"]
    assert lab.admin.get("/api/catalog").status == 401
    lab.post("login", lab.credentials)
    assert lab.get("catalog")["media"][0]["name"] == m["name"]
    lab.tv.goto("about:blank")
    lab.tv.goto(lab.url + "/display#" + (lab.data / "pair.txt").read_text())
    lab.tv.wait_for_selector("img", timeout=10000)
    print("Backup, restore, re-authentication PASS")


if __name__ == "__main__":
    lab = Lab(8769)
    try:
        test_roles(lab)
        desktop = login(lab)
        mobile = login(lab, True)
        test_switches(lab, desktop, mobile)
        test_queue_preview(lab, mobile)
        ids = test_media(lab, desktop)
        test_playback(lab, ids)
        test_disconnect(lab)
        test_backup(lab)
        test_failures(lab, ids)
    finally:
        lab.close()
