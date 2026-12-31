"""Only disposable, fictional activities; do not log session, admission or claim secrets."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from http.client import HTTPConnection
from json import dumps
from secrets import token_hex
from threading import Barrier
from time import time

from support import Lab, ROOT

HEAD = {"X-Display": "1"}


def sample(**changes):
    data = dict(name="木棉之约", mode="pool", access="staff", style="choice",
                visibility="always", x=93, y=69, size=100, seconds=15, sound=0, fast=0,
                capacity=200, rate=2000, starts=0, ends=0, claim_by=0,
                organizer="虚构活动", contact="接待处", location="礼宾台",
                rules="每张活动卡可参加一次", miss="愿你今天也有好心情。",
                prizes=[dict(name=name, art=art, rate=rate, stock=stock, price=100)
                        for name, art, rate, stock in [("限定礼盒", "gift", 100, 2),
                                                       ("花窗杯垫", "coaster", 400, 8),
                                                       ("木棉书签", "bookmark", 1500, 30)]])
    data.update(changes)
    return data


def single(**changes):
    cfg = sample(capacity=1, rate=10000, prizes=[dict(name="小花", art="flower", rate=10000, stock=1, price=25)])
    cfg.update(changes)
    return cfg


def manage(lab, action, expected=200, **body):
    if "revision" not in body:
        body["revision"] = lab.get("lottery")["revision"]
    r = lab.admin.post("/api/lottery", data=dict(action=action, **body))
    assert r.status == expected, (action, r.status, r.json().get("error"))
    return r.json()


def display(lab):
    return lab.tv.request.get("/api/lottery/display").json()


def grant(lab, event, total=0, **extra):
    return manage(lab, "grant", id=event, total=total, **extra)


def selection(lab, style="kapok"):
    data = display(lab)
    return dict(id=data["id"], revision=data["revision"], ticket=data["ticket"],
                request=token_hex(16), style=style)


def draw(lab, payload, expected=200):
    r = lab.tv.request.post("/api/lottery/draw", headers=HEAD, data=payload)
    assert r.status == expected, (r.status, r.json().get("error"))
    return r.json()


def publish(lab, config):
    return manage(lab, "publish", config=config, confirm=True)["selected"]


def race(lab, client, path, bodies):
    return sorted(concurrent_posts(lab, [(client, path, body) for body in bodies]))


def concurrent_posts(lab, requests):
    # Playwright contexts stay on their owner thread. Separate sockets carry
    # the admin and device cookies only to the disposable loopback service.
    def prepare(client, path, body):
        cookie = "; ".join(c["name"] + "=" + c["value"] for c in client.storage_state()["cookies"])
        return path, dumps(body), cookie

    batch = [prepare(*req) for req in requests]
    start = Barrier(len(batch), timeout=10)

    def send(args):
        path, body, cookie = args
        with closing(HTTPConnection("127.0.0.1", lab.port, timeout=12)) as conn:
            conn.connect()
            start.wait()
            conn.request("POST", "/api/lottery" + path, body=body,
                         headers=dict(HEAD, Cookie=cookie, **{"Content-Type": "application/json"}))
            res = conn.getresponse()
            res.read()
            return res.status

    with ThreadPoolExecutor(max_workers=len(batch)) as pool:
        return list(pool.map(send, batch))


def check(lab):
    assert not display(lab)["enabled"]
    before = lab.get("status")["version"]
    operator = lab.pw.request.new_context(base_url=lab.url, extra_http_headers=HEAD)
    assert operator.get("/api/lottery").status == 401
    assert lab.admin.get("/api/lottery/display").status == 401
    assert lab.admin.post("/api/lottery/draw", data={}).status == 401
    assert lab.admin.post("/api/lottery/release", data={}).status == 401
    assert lab.tv.request.get("/api/lottery").status == 401
    account = dict(name=token_hex(6), password=token_hex(15))
    lab.post("users", dict(account, role="operator"))
    assert operator.post("/api/login", data=account).ok
    assert operator.get("/api/lottery").status == 403
    uid = lab.get("lottery")["staff"][0]["id"]
    manage(lab, "access", staff=[uid])
    assert operator.get("/api/lottery").ok
    for action in ("save", "publish", "toggle", "access", "cards", "revise", "delete", "restore_event", "rules"):
        assert operator.post("/api/lottery", data=dict(action=action)).status == 403
    pic = lab.upload(ROOT / "demo/0.jpg", "示意礼品.jpg", "image/jpeg")
    config = sample()
    config["prizes"][0]["art"] = pic
    for invalid in (sample(rate=10001), sample(rate=0), sample(capacity=201), sample(rate=2500),
                    sample(ends=int(time()) - 1), sample(style="unknown"), sample(fast=True),
                    sample(prizes=[]), sample(x=-2), sample(visibility="unknown"),
                    sample(show_rules=True), sample(show_rules=2), sample(access="self", visibility="grant")):
        manage(lab, "publish", 400, config=invalid, confirm=True)
    bad = deepcopy(config)
    bad["prizes"][0]["stock"] = 1
    manage(lab, "publish", 400, config=bad, confirm=True)
    initial = lab.get("lottery")
    eid = manage(lab, "save", config=config)["selected"]
    assert not operator.get("/api/lottery").json()["events"]
    assert not display(lab)["enabled"]
    assert lab.tv.request.get(f"/api/lottery/art/{eid}/{pic}").status == 403
    assert lab.admin.delete(f"/api/media/{pic}").status == 409
    manage(lab, "publish", 409, id=eid, revision=initial["revision"], config=config, confirm=True)
    manage(lab, "publish", id=eid, config=config, confirm=True)
    manage(lab, "publish", 409, config=config, confirm=True)
    manage(lab, "save", 409, id=eid, config=config)
    assert not display(lab)["enabled"]
    manage(lab, "toggle", enabled=1)
    assert lab.tv.request.get(f"/api/lottery/art/{eid}/{pic}").ok
    assert not display(lab)["ticket"]
    draw(lab, dict(selection(lab), ticket="invalid"), 409)
    grant(lab, eid)
    manage(lab, "grant", 409, id=eid, total=0)
    stale = selection(lab)
    manage(lab, "pause", id=eid)
    draw(lab, stale, 409)
    manage(lab, "resume", id=eid)
    draw(lab, stale, 409)
    assert before == lab.get("status")["version"]
    # Consume a real finite pool, including blanks. All guest/staff operations use the HTTP boundary.
    results = []
    for i in range(200):
        grant(lab, eid, i)
        payload = selection(lab, ["kapok", "silk", "window", "moon"][i % 4])
        if i in (0, 199):
            codes = race(lab, lab.tv.request, "/draw", [dict(payload, request=token_hex(16)) for _ in range(6)])
            assert codes == [200] + [409] * 5, codes
            continue
        res = draw(lab, payload)
        if i == 5:
            assert draw(lab, payload) == res
            draw(lab, dict(payload, style="kapok"), 409)
        if res["won"]:
            results.append(res)
        else:
            assert res["name"] == "本次未中奖" and not res["location"]
    assert display(lab)["depleted"] == eid
    stats = lab.get("lottery")["events"][0]["stats"]
    assert (stats["total"], stats["counts"], stats["won"]) == (200, [2, 8, 30], 40)
    print("Permissions, locked draft, media, exhausted pool, 200 real draws, exact allocation, double taps PASS")
    first = lab.get(f"lottery/records?event={eid}")["records"]
    second = lab.get(f"lottery/records?event={eid}&before={first[-1]['id']}")["records"]
    assert len({r["id"] for r in first + second}) == 200
    assert operator.get(f"/api/lottery/records?event={eid}&export=1").status == 403
    claim = dict(action="claim", id=eid, code=results[0]["id"], confirm=True)
    assert race(lab, lab.admin, "", [claim] * 6) == [200] + [409] * 5
    row = lab.get(f"lottery/records?event={eid}&code={claim['code']}")["records"][0]
    assert row["claimed"]
    fix = dict(id=eid, code=row["id"], claimed=row["claimed"], note="模拟更正")
    assert operator.post("/api/lottery", data=dict(action="correct", **fix)).status == 403
    manage(lab, "correct", **fix)
    assert operator.post("/api/lottery", data=claim).ok
    manage(lab, "end", id=eid, confirm=True)
    fixed = publish(lab, single(mode="fixed", capacity=20))
    grant(lab, fixed)
    draw(lab, selection(lab))
    assert display(lab)["depleted"] == fixed
    assert "固定概率" in lab.get("lottery")["events"][0]["reason"]
    manage(lab, "end", id=fixed, confirm=True)
    self_service = publish(lab, single(access="self", capacity=2,
        prizes=[dict(name="演练花", art="flower", rate=10000, stock=2, price=0)]))
    payload = selection(lab)
    assert draw(lab, payload) == draw(lab, payload)
    assert 0 < display(lab)["available_in"] <= 8
    draw(lab, dict(payload, request=token_hex(16)), 409)
    draw(lab, selection(lab), 409)
    manage(lab, "end", id=self_service, confirm=True)
    print("Record pages, permissions, concurrent redemption, correction, shortage and self-service receipts PASS")
    paper = publish(lab, single(access="card"))
    card = manage(lab, "cards", id=paper, printed=0, count=1)["cards"][0]
    manage(lab, "cards", 409, id=paper, printed=0, count=1)
    grant(lab, paper, code=card["id"])
    def release(ticket):
        return lab.tv.request.post("/api/lottery/release", headers=HEAD,
                                   data=dict(id=paper, ticket=ticket)).json()["released"]
    old_ticket = display(lab)["ticket"]
    assert release(old_ticket)
    grant(lab, paper, code=card["id"])
    assert not release(old_ticket)
    assert card["pin"] not in str(display(lab))
    payload = selection(lab)
    assert draw(lab, payload)["won"]
    assert not release(payload["ticket"])
    manage(lab, "toggle", enabled=0)
    assert not display(lab)["enabled"]
    wrong = str((int(card["pin"]) + 1) % 100_000_000).zfill(8)
    manage(lab, "claim", 409, id=paper, code=card["id"], pin=wrong, confirm=True)
    manage(lab, "claim", id=paper, code=card["id"], pin=card["pin"], confirm=True)
    manage(lab, "toggle", enabled=1)
    backup = lab.post("backup", {})["name"]
    assert lab.post("backup/verify", dict(name=backup))["version"] == 6
    lab.post("restore", dict(name=backup, confirm=True))
    lab.post("login", lab.credentials)
    assert lab.tv.request.get("/api/lottery/display").status == 401
    pair = dict(code=(lab.data / "pair.txt").read_text())
    assert lab.tv.request.post("/api/pair", data=pair, headers=HEAD).ok
    assert not display(lab)["enabled"]
    panel = lab.get("lottery")
    assert panel["frozen"] and not panel["enabled"] and panel["events"][0]["stats"]["claimed"] == 1
    manage(lab, "toggle", 409, enabled=1)
    manage(lab, "review", confirm=True)
    assert not lab.get("lottery")["frozen"]
    print("Paper card, hidden PIN, shutdown with pending claim, v6 backup/restore and reconciliation PASS")
    manage(lab, "end", id=paper, confirm=True)
    manage(lab, "toggle", enabled=1)
    future = int(time()) + 3600
    manage(lab, "publish", 400, config=single(ends=future, claim_by=future - 1), confirm=True)
    later = publish(lab, single(starts=future, ends=future + 60, claim_by=future + 120))
    assert not display(lab)["enabled"]
    manage(lab, "grant", 409, id=later, total=0)
    manage(lab, "end", id=later, confirm=True)
    locked = publish(lab, single(access="card"))
    item = manage(lab, "cards", id=locked, printed=0, count=1)["cards"][0]
    grant(lab, locked, code=item["id"])
    assert draw(lab, selection(lab))["won"]
    wrong = str((int(item["pin"]) + 1) % 100_000_000).zfill(8)
    for _ in range(5):
        manage(lab, "claim", 409, id=locked, code=item["id"], pin=wrong, confirm=True)
    manage(lab, "claim", 429, id=locked, code=item["id"], pin=item["pin"], confirm=True)
    assert not lab.get("lottery")["events"][0]["stats"]["claimed"]
    print("Deferred start, redemption window, expired grant protection and repeated error lockout PASS")


if __name__ == "__main__":
    lab = Lab(8891)
    try:
        check(lab)
    finally:
        lab.close()
