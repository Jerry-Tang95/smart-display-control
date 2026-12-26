"""Publication, isolation, snapshots and takeover in a fresh, disposable display."""

from copy import deepcopy
from secrets import token_hex

from acceptance import ack
from support import ROOT, Lab


def permissions(lab):
    actor = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    device = lab.tv.request
    for endpoint in ("hall", "exhibit", "guide"):
        assert actor.get("/api/" + endpoint).status == 401
    credentials = dict(name=token_hex(6), password=token_hex(15))
    lab.post("users", dict(**credentials, role="operator"))
    assert actor.post("/api/login", data=credentials).ok
    assert actor.get("/api/hall").status == 403
    assert actor.post("/api/hall", data={}).status == 403
    assert actor.get("/api/exhibit").status == 401
    assert device.get("/api/hall").status == 401
    assert device.get("/api/guide").status == 401
    directory = actor.get("/api/guide").json()
    assert directory["cards"] == [] and directory["revision"] == 0
    cue = dict(action="exhibit", target="doctors", detail=3, revision=0)
    assert actor.post("/api/control", data=cue).ok
    lab.tv.wait_for_selector(".g-detail h1")
    assert "皮肤科" in lab.tv.locator(".g-detail h1").inner_text()
    for invalid in (dict(detail=-1), dict(detail=4), dict(detail=True), dict(target="studio"), dict(revision=None)):
        assert actor.post("/api/control", data={**cue, **invalid}).status == 400
    assert actor.post("/api/control", data=dict(cue, revision=1)).status == 409
    assert device.post("/api/hall", data={}, headers={"X-Display": "1"}).status == 401
    initial = device.get("/api/exhibit").json()
    assert initial["enabled"] and not initial["camera"] and not initial["cards"]
    assert actor.post("/api/control", data=dict(action="exhibit", target="camera")).status == 400
    assert actor.post("/api/control", data=dict(action="exhibit", target="projects")).ok
    actor.dispose()
    print("Operator, guest and device permissions PASS")


def item(mid):
    return dict(
        kind="doctors",
        department="jaw",
        title="示意人物",
        subtitle="科室介绍",
        body="虚构资料",
        question="面诊可以了解哪些内容？",
        media=[dict(id=mid, caption="示意", kind="video", url="file:ignored")],
    )


def publish(lab):
    device = lab.tv.request
    mid, other = [lab.upload(ROOT / f"demo/{i}.jpg", "illustration.jpg", "image/jpeg") for i in (1, 2)]
    db = lab.get("hall")
    original = lab.get("status")["state"]
    config = dict(db["live"], camera=1, idle=45, cards=[item(mid)])
    doc = dict(edit=db["edit"], config=config, action="publish", approved=True)
    for bad in (
        dict(idle=0),
        dict(idle=True),
        dict(camera=2),
        dict(logo=-1),
        dict(logo=True),
        dict(logo=5),  # Video.
        dict(logo=999999),
        dict(original=2),
        dict(cards=[None]),
        dict(cards=[dict(item(mid), media=[])]),
        dict(cards=[item(mid + 9000)]),
        dict(cards=[dict(item(mid), department="unknown")]),
        dict(cards=[dict(item(mid), jaw_groups="orthognathic")]),
        dict(cards=[dict(item(mid), jaw_groups=["unknown"])]),
        dict(cards=[dict(item(mid), department="skin", jaw_groups=["maxillofacial"])]),
        dict(cards=[dict(item(mid), kind="hospital", jaw_groups=["genioplasty"])]),
        dict(samples=[]),
        dict(cards=[dict(item(mid), kind="projects", regions=["invalid"])]),
        dict(cards=[dict(item(mid), related=[1])]),
        dict(cards=[dict(item(mid), related=[42])]),
        dict(cards=[dict(item(mid), ref=2), dict(item(mid), ref=2)]),
        dict(cards=[dict(item(mid), related=[2]), dict(item(mid), kind="cases", department="skin")]),
        dict(cards=[dict(item(mid), media=item(mid)["media"] * 2)]),
    ):
        rejected = dict(doc, config=dict(config, **bad))
        assert lab.admin.post("/api/hall", data=rejected).status == 400, bad.keys()
    assert lab.admin.post("/api/hall", data=dict(doc, approved=False)).status == 400
    saved = lab.post("hall", dict(doc, action="draft"))
    assert lab.get("guide")["cards"] == []
    assert lab.get("hall")["draft"]["cards"][0]["media"] == [dict(id=mid, kind="image", caption="示意")]
    assert device.get(f"/thumb/{mid}").status == 403
    assert device.get(f"/media/{mid}").status == 403
    assert lab.admin.delete(f"/api/media/{mid}").status == 409
    assert lab.admin.post("/api/hall", data=doc).status == 409
    doc.update(saved)
    doc.update(lab.post("hall", doc))
    state = lab.get("status")["state"]
    assert state["cursor"] == original["cursor"] and state["scene"] == original["scene"]
    assert state["hall"]["camera"] and state["hall"]["idle"] == 45
    ack(lab, state["version"])
    live = device.get("/api/exhibit").json()
    assert live["revision"] == doc["edit"] and live["cards"][0]["title"] == "示意人物"
    assert set(lab.get("guide")["cards"][0]) == {"kind", "department", "title", "subtitle"}
    expired = dict(action="exhibit", target="doctors", detail=0, revision=0)
    assert lab.admin.post("/api/control", data=expired).status == 409
    assert device.get(f"/media/{mid}").ok and device.get(f"/thumb/{mid}").ok
    assert device.get(f"/media/{other}").status == 403
    lab.post("folders", dict(ids=[mid, other], category="新目录"))
    assert device.get("/api/exhibit").json() == live
    metadata = next(m for m in lab.get("catalog")["media"] if m["id"] == mid)
    assert lab.admin.post("/api/metadata", data=dict(metadata, enabled=0)).status == 409
    assert lab.admin.delete(f"/api/media/{mid}").status == 409
    print("Validation, approval, stale edit, fixed membership and reference protection PASS")
    draft = deepcopy(config)
    draft["cards"][0] = item(other)
    doc.update(lab.post("hall", dict(doc, config=draft, action="draft")))
    assert device.get("/api/exhibit").json() == live
    assert device.get(f"/media/{other}").status == 403
    doc.update(lab.post("hall", dict(doc, action="discard")))
    assert lab.get("hall")["draft"] is None
    lab.post("control", dict(action="switch", id=2, minutes=5))
    assert lab.admin.get("/api/guide").status == 409
    assert lab.admin.post("/api/control", data=dict(action="exhibit", target="home")).status == 409
    assert device.get("/api/exhibit").status == 403 and device.get(f"/media/{mid}").status == 403
    lab.post("control", dict(action="auto"))
    assert device.get("/api/exhibit").json() == live
    groups = ["orthognathic", "genioplasty"]
    tagged = dict(config, cards=[dict(item(mid), jaw_groups=[*groups, groups[0]])])
    doc.update(lab.post("hall", dict(doc, config=tagged, action="draft")))
    assert lab.get("hall")["draft"]["cards"][0]["jaw_groups"] == groups
    assert "jaw_groups" not in lab.get("guide")["cards"][0]
    assert device.get("/api/exhibit").json() == live
    doc.update(lab.post("hall", dict(doc, config=tagged)))
    assert device.get("/api/exhibit").json()["cards"][0]["jaw_groups"] == groups
    entry = lab.get("guide")["cards"][0]
    assert set(entry) == {"kind", "department", "title", "subtitle", "jaw_groups"}
    assert entry["jaw_groups"] == groups
    print("Jaw group validation, draft isolation and published guide metadata PASS")
    doc.update(lab.post("hall", dict(doc, config=dict(config, cards=[], enabled=0))))
    assert lab.admin.get("/api/guide").status == 409
    assert device.get("/api/exhibit").status == 403 and device.get(f"/media/{mid}").status == 403
    assert lab.admin.delete(f"/api/media/{mid}").ok
    print("Draft revocation, takeover priority, disable and unpublish PASS")


if __name__ == "__main__":
    test = Lab(8782)
    try:
        permissions(test)
        publish(test)
    finally:
        test.close()
