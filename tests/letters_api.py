"""Letters stay separate from the playlist, hall publication and private inbox."""

from secrets import token_hex

from support import Lab


HEADERS = {"X-Display": "1"}


def display(lab, since=None):
    path = "/api/letters/display"
    response = lab.tv.request.get(path if since is None else f"{path}?since={since}")
    assert response.ok
    return response.json()


def submit(lab, data, expected=200):
    result = lab.tv.request.post("/api/letters/submit", data=data, headers=HEADERS)
    assert result.status == expected, result.status
    if result.ok:
        assert result.json() == {"ok": True}


def edit(lab, snapshot, action, expected=200, **fields):
    data = dict(action=action, version=snapshot["version"], **fields)
    result = lab.admin.post("/api/letters", data=data)
    assert result.status == expected, (action, result.status)
    if result.ok:
        return result.json()


def permissions(lab):
    actor = lab.pw.request.new_context(base_url=lab.url, extra_http_headers=HEADERS)
    auth = dict(name=token_hex(6), password=token_hex(15))
    lab.post("users", dict(**auth, role="operator"))
    for client, code in ((actor, 401), (lab.tv.request, 401), (actor, 403)):
        if code == 403:
            assert actor.post("/api/login", data=auth).ok
        assert client.get("/api/letters").status == code
        assert client.post("/api/letters", data={}, headers=HEADERS).status == code
    for client in (actor, lab.admin):
        assert client.get("/api/letters/display").status == 401
        assert client.post("/api/letters/submit", data={}).status == 401
    actor.dispose()
    print("Admin, operator, guest and paired screen permissions PASS")


def publication(lab):
    initial = lab.get("letters")
    screen = display(lab)
    assert screen["enabled"] and screen["falling"] and not screen["tapMode"] and screen["skin"] == 1
    assert {item["data"][0] for item in screen["items"]} == {"医院寄语", "员工祝福"}
    assert lab.get(f"letters?since={initial['version']}") == dict(version=initial["version"])
    assert display(lab, screen["version"]) == dict(version=screen["version"])
    data = ["员工祝福", "虚构标题", "虚构问候", "虚构员工"]
    for invalid in (["顾客留言", *data[1:]], data[:3], [*data[:2], "字" * 121, "署名"],
                    [data[0], " ", *data[2:]], [*data[:3], "字" * 17]):
        edit(lab, initial, "save", 400, data=invalid, status="草稿")
    draft = edit(lab, initial, "save", data=data, status="草稿")
    key = draft["records"][0]["id"]
    assert display(lab) == screen
    edit(lab, initial, "status", 409, id=key, status="已发布")
    published = edit(lab, draft, "status", id=key, status="已发布")
    assert display(lab, screen["version"])["items"][0] == dict(id=key, data=data)
    edit(lab, published, "save", 400, id=key, data=data, status="草稿")
    data[2] = "虚构问候（修订）"
    updated = edit(lab, published, "save", id=key, data=data, status="已发布")
    assert display(lab)["items"][0]["data"] == data
    withdrawn = edit(lab, updated, "status", id=key, status="已撤下")
    assert display(lab)["items"] == screen["items"]
    options = dict(falling=False, enabled=False, tapMode=True, skin=3)
    for invalid in (dict(skin=4), dict(skin=False), dict(tapMode=1), dict(enabled="true")):
        edit(lab, withdrawn, "settings", 400, **dict(options, **invalid))
    hidden = edit(lab, withdrawn, "settings", **options)
    screen_off = display(lab)
    assert screen_off == dict(version=screen_off["version"], items=[], **options)
    submit(lab, dict(text="虚构留言", consent=True, requestId=token_hex(16)), 403)
    edit(lab, hidden, "settings", **dict(options, enabled=True))
    assert display(lab)["items"] == screen["items"]
    print("Version checks, drafts, edits, publishing, withdrawal and switches PASS")


def create_request(lab):
    initial = lab.get("letters")
    payload = dict(data=["医院寄语", "重试测试", "测试寄语🌷", "测试落款"], status="草稿", requestId=token_hex(16))
    for invalid in (None, "", "x" * 81, 123):
        edit(lab, initial, "save", 400, **dict(payload, requestId=invalid))
    saved = edit(lab, initial, "save", **payload)
    assert saved["version"] == initial["version"] + 1
    assert edit(lab, initial, "save", **payload) == saved
    assert edit(lab, saved, "save", **payload) == saved
    edit(lab, saved, "save", 409, **dict(payload, status="已发布"))
    edit(lab, saved, "save", 409, **dict(payload, data=[*payload["data"][:3], "不同落款"]))
    edit(lab, saved, "save", 400, id=saved["records"][0]["id"], **payload)
    assert lab.get("letters") == saved and payload["requestId"] not in str(saved)
    # Intentionally creating the same content from a fresh form is a separate action.
    second = edit(lab, saved, "save", **dict(payload, requestId=token_hex(16)))
    assert len(second["records"]) == len(initial["records"]) + 2
    assert edit(lab, initial, "save", **payload) == second
    return payload


def moderation(lab):
    screen = display(lab)
    initial = lab.get("letters")
    public = dict(text="公示测试" * 30, consent=True, requestId=token_hex(16))
    private = dict(text="仅院内测试", consent=False, requestId=token_hex(16))
    rejected = dict(text="拒绝测试", consent=True, requestId=token_hex(16))
    for invalid in (dict(text=" "), dict(text="字" * 121), dict(text="字\0字"), dict(requestId=""),
                    dict(consent=1), dict(status="已发布")):
        submit(lab, dict(public, **invalid), 400)
    submit(lab, public)
    submit(lab, public)
    submit(lab, dict(public, consent=False), 409)
    submit(lab, dict(public, text="其他正文"), 409)
    submit(lab, private)
    submit(lab, rejected)
    assert display(lab) == screen
    pending = lab.get("letters")
    assert len(pending["records"]) == len(initial["records"]) + 3
    reject, internal, approve = pending["records"][:3]
    assert [r["status"] for r in (reject, internal, approve)] == ["待审核", "仅院内查看", "待审核"]
    for row in (approve, internal):
        assert "requestId" not in row
        edit(lab, pending, "save", 400, id=row["id"], status="已发布",
             data=["医院寄语", "虚构标题", "替换顾客原文", "虚构署名"])
    edit(lab, pending, "status", 400, id=internal["id"], status="已发布")
    reviewed = edit(lab, pending, "status", id=reject["id"], status="未通过")
    edit(lab, reviewed, "status", 400, id=reject["id"], status="已发布")
    assert display(lab) == screen
    published = edit(lab, reviewed, "status", id=approve["id"], status="已发布")
    visible = display(lab, screen["version"])
    assert visible["items"] == [dict(id=approve["id"], data=approve["data"]), *screen["items"]]
    assert approve["data"][2] == public["text"]
    edit(lab, published, "status", id=approve["id"], status="已撤下")
    assert display(lab)["items"] == screen["items"]
    catalog = lab.admin.get("/api/catalog").text()
    assert all(message["text"] not in catalog for message in (private, rejected, public))
    for _ in range(9):
        submit(lab, dict(private, requestId=token_hex(16)))
    submit(lab, dict(private, requestId=token_hex(16)), 429)
    submit(lab, private)
    print("Consent, immutable customer messages, approval, privacy, retries and throttling PASS")
    return private


def priority(lab, message):
    state = lab.get("status")["state"]
    event = dict(version=state["version"], index=0, fallback=True, error="模拟解码错误")
    assert lab.tv.request.post("/api/report", data=event, headers=HEADERS).json()["accepted"]
    assert not display(lab)["enabled"]
    submit(lab, message, 403)
    lab.post("control", dict(action="switch", id=1, minutes=5))
    assert display(lab) == dict(enabled=False, version=0, items=[])
    submit(lab, message, 403)
    lab.post("control", dict(action="auto"))
    assert display(lab, 0)["enabled"]
    lab.post("control", dict(action="insert", id=1, minutes=5))
    assert not display(lab)["enabled"]
    lab.post("control", dict(action="auto"))
    hall = lab.get("hall")
    lab.post("hall", dict(action="publish", edit=hall["edit"], approved=True,
                          config=dict(hall["live"], enabled=0)))
    assert lab.tv.request.get("/api/exhibit").status == 403 and display(lab)["enabled"]
    lab.post("settings", dict(default=1, standby=1, volume=45, name="测试屏"))
    assert not display(lab)["enabled"]
    plan = dict(id=0, scene=2, enabled=1, name="测试计划", priority=1, days="0123456",
                first="2000-01-01", last="2099-12-31", start="00:00", end="00:00")
    lab.post("schedules", dict(plan, special=0))
    assert lab.get("status")["state"]["mode"] == "定时播放" and display(lab)["enabled"]
    lab.post("schedules", dict(plan, special=1))
    assert lab.get("status")["state"]["mode"] == "特殊活动" and not display(lab)["enabled"]
    submit(lab, message, 403)
    print("Independent hall switch, fallback, takeover, insert, standby and schedule priority PASS")


def persistence(lab, message, create):
    snapshot = lab.get("letters")
    lab.stop()
    lab.start()
    submit(lab, message)
    assert edit(lab, snapshot, "save", **create) == snapshot
    assert lab.get("letters") == snapshot
    backup = lab.post("backup", {})["name"]
    assert lab.post("backup/verify", dict(name=backup))["version"] == 6
    edit(lab, snapshot, "settings", enabled=False, falling=True, skin=0, tapMode=False)
    lab.post("restore", dict(name=backup, confirm=True))
    lab.post("login", lab.credentials)
    assert lab.tv.request.get("/api/letters/display").status == 401
    pair = dict(code=(lab.data / "pair.txt").read_text())
    assert lab.tv.request.post("/api/pair", data=pair, headers=HEADERS).ok
    submit(lab, message)
    assert edit(lab, snapshot, "save", **create) == snapshot
    assert lab.get("letters") == snapshot
    print("Restart, persistent administrator and visitor deduplication and full backup/restore PASS")


if __name__ == "__main__":
    test = Lab(8894)
    try:
        test.tv.goto("about:blank")
        permissions(test)
        state_before = test.get("status")["state"]
        hall_before = test.get("hall")
        publication(test)
        create = create_request(test)
        receipt = moderation(test)
        assert test.get("status")["state"] == state_before and test.get("hall") == hall_before
        persistence(test, receipt, create)
        priority(test, receipt)
    finally:
        test.close()
