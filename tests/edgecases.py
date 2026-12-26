import time
from io import BytesIO

from acceptance import ack, command, login, wait
from PIL import Image
from support import Lab


def asset(lab, name, fmt, mime, size=(48, 32)):
    data = BytesIO()
    Image.new("RGB", size, "blue").save(data, fmt)
    return lab.admin.post(
        "/api/media", multipart={"file": dict(name=name, mimeType=mime, buffer=data.getvalue())}
    )


def exercise(lab):
    for name, fmt, mime in [
        ("a.jpeg", "JPEG", "image/jpeg"),
        ("b.webp", "WEBP", "image/webp"),
        ("c.png", "PNG", "image/png"),
    ]:
        r = asset(lab, name, fmt, mime)
        assert r.ok, r.text()
    assert asset(lab, "too-wide.png", "PNG", "image/png", (8193, 1)).status == 400
    assert asset(lab, "../test.jpg", "JPEG", "image/jpeg").status == 400
    r = asset(lab, "c:\\media.jpg", "JPEG", "image/jpeg")
    assert r.status == 400 or (r.ok and lab.get("catalog")["media"][0]["name"] == "media.jpg")
    last = lab.get("catalog")["media"][0]
    result = command(lab, "insert", id=last["id"], minutes=0)
    assert result["id"] == last["id"]
    assert lab.admin.delete("/api/media/" + str(last["id"])).status == 409
    command(lab, "auto")
    lab.post("metadata", dict(last, enabled=0))
    assert lab.admin.post("/api/control", data=dict(action="insert", minutes=0, id=last["id"])).status == 400
    assert lab.admin.delete("/api/media/" + str(last["id"])).ok
    print("WebP, PNG, JPEG, dimensions, traversal, insert, disable, delete PASS")
    snapshot = lab.get("catalog")["scenes"][0]
    assert (
        lab.admin.post(
            "/api/scenes", data=dict(snapshot, items=[dict(id=1, seconds=5), dict(id=100, seconds=5)])
        ).status
        == 400
    )
    assert lab.get("catalog")["scenes"][0] == snapshot
    lab.post("scenes", snapshot)
    assert lab.admin.post("/api/scenes", data=snapshot).status == 409
    print("Transactional rollback and stale revision PASS")
    page = login(lab)
    page.set_default_timeout(3000)
    page.click('nav [data-id="2"]')
    page.click('[data-action=editScene][data-id="1"]')
    page.drag_and_drop('dialog [data-index="0"]', 'dialog [data-index="2"]')
    page.click("dialog form > button.primary")
    page.wait_for_selector("dialog", state="hidden")
    assert lab.get("catalog")["scenes"][0]["items"][-1]["id"] == 1
    print("Drag and drop PASS")
    scene = lab.get("catalog")["scenes"][2]
    lab.post("scenes", dict(scene, loop=0, items=[dict(id=4, seconds=1)]))
    command(lab, "switch", id=scene["id"], minutes=5)
    wait(lambda: lab.get("status")["screen"]["report"].get("ended"))
    assert lab.tv.evaluate("active.item.id") == 4
    assert not command(lab, "replay")["ended"]
    print("Single run, hold frame and replay PASS")
    tv = lab.tv
    tv.route("**/api/events", lambda route: route.abort())
    tv.reload()
    tv.wait_for_selector("img")
    result = lab.post("control", dict(action="switch", id=2, minutes=0))
    start = time.monotonic()
    assert ack(lab, result["version"], 13)["id"] == 2
    print("Polling fallback PASS", round(time.monotonic() - start, 2), "s")
    tv.unroute("**/api/events")
    tv.reload()
    tv.wait_for_selector("img")
    tv.route("**/media/3?*", lambda route: (time.sleep(1.1), route.continue_()))
    result = lab.post("control", dict(action="switch", id=4, minutes=5))
    time.sleep(0.4)
    assert tv.evaluate("active.item.id") == 2
    assert ack(lab, result["version"])["id"] == 3
    print("Keep existing frame during slow load PASS")
    before = lab.get("status")["state"]["version"]
    first = lab.post("control", dict(action="switch", id=3, minutes=5))
    second = lab.post("control", dict(action="switch", id=2, minutes=5))
    assert second["version"] > first["version"] > before
    assert ack(lab, second["version"])["id"] == 2
    assert lab.tv.request.post(
        "/api/report", headers={"X-Display": "1"}, data={"version": first["version"]}
    ).json() == {"accepted": False}
    print("Superseded commands and stale report PASS")
    anonymous = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    for _ in range(8):
        assert (
            anonymous.post("/api/login", data=dict(name="missing", password="long-invalid-secret")).status
            == 401
        )
    assert anonymous.post("/api/login", data=lab.credentials).status == 429
    print("Login rate limit PASS")


if __name__ == "__main__":
    lab = Lab(8774)
    try:
        exercise(lab)
    finally:
        lab.close()
