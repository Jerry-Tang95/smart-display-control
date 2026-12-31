"""Exercise published changes, including receipts created before schema 6."""
import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from time import time

from lottery_api import Lab, concurrent_posts, display, draw, grant, manage, publish, selection, single
from upgrade import earlier_version


def migrate_v5(lab, eid, seed=None):
    """Roll only the isolated fixture back to the layout of a published v2.7.0 event."""
    lab.stop()
    assert lab.data.name.startswith(".test-")
    path = lab.data / "display.sqlite"
    earlier_version(path, 5)
    with closing(sqlite3.connect(path)) as db, db:
        raw, = db.execute("SELECT config FROM lottery_events WHERE id=?", (eid,)).fetchone()
        config = json.loads(raw)
        for key in ("show_rules", "edition"):
            config.pop(key, None)
        for prize in config["prizes"]:
            prize.pop("slot", None)
        db.execute("UPDATE lottery_events SET config=? WHERE id=?", (json.dumps(config), eid))
        if seed:
            seed(db, eid)
    lab.start()
    lab.post("login", lab.credentials)
    lab.tv.reload()


def concurrent_changes(lab):
    manage(lab, "toggle", enabled=1)
    wins = revisions = 0
    for action in ["revise", "delete"] * 6:
        config = single(capacity=4, prizes=[dict(name="原奖品", rate=10000, stock=4, price=0, art="tea")])
        eid = publish(lab, config)
        grant(lab, eid)
        before = lab.get("lottery")
        payload = selection(lab)
        new = before["events"][0]["config"]
        new["rate"] = 5000
        new["prizes"][0].update(name="新奖品", art="lamp", rate=5000)
        mutation = dict(action=action, revision=before["revision"], id=eid,
                        total=0, printed=0, config=new, confirm=True)
        # A committed draw must make the stale event confirmation fail.
        # A committed edit or deletion must make the old grant unusable.
        admin_status, draw_status = concurrent_posts(lab, [
            (lab.admin, "", mutation), (lab.tv.request, "/draw", payload)])
        assert sorted([admin_status, draw_status]) == [200, 409]
        rows = lab.get(f"lottery/records?event={eid}")["records"]
        panel = lab.get("lottery")
        if draw_status == 200:
            wins += 1
            assert len(rows) == 1 and rows[0]["name"] == "原奖品"
            assert draw(lab, payload)["id"] == rows[0]["id"]
            assert panel["events"][0]["stats"]["left"] == [3]
        else:
            revisions += 1
            assert not rows
            draw(lab, payload, 409)
            if action == "delete":
                assert not panel["events"] and panel["deleted"][0]["id"] == eid
                continue
            assert panel["events"][0]["stats"]["left"] == [2]
            assert panel["events"][0]["config"]["prizes"][0]["name"] == "新奖品"
        manage(lab, "delete", id=eid, total=len(rows), printed=0, confirm=True)
    assert wins + revisions == 12
    print("Concurrent reveal vs edit/delete, consistent outcomes and stocks PASS", wins, revisions)


def expired_prize(lab):
    # Two different deadlines in one activity. Only the newer prize is still due.
    cfg = single(capacity=4, prizes=[dict(name="礼卡", art="pass", price=0, rate=10000, stock=4)])
    eid = publish(lab, cfg)
    manage(lab, "toggle", enabled=1)
    grant(lab, eid)
    original = draw(lab, selection(lab))
    lab.stop()
    assert lab.data.name.startswith(".test-")
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db, db:
        cutoff = int(time()) - 3600
        db.execute("UPDATE lottery_events SET config=json_set(config, '$.ends', ?, '$.claim_by', ?) WHERE id=?",
                   (cutoff - 60, cutoff, eid))
        db.execute("""UPDATE lottery_entries SET drawn=?,award=json_set(award, '$.claim_by', ?) WHERE id=?""",
                   (cutoff - 300, cutoff, original["id"]))
    lab.start()
    lab.post("login", lab.credentials)
    lab.tv.reload()
    ev = lab.get("lottery")["events"][0]
    assert ev["stats"]["expired"] == 1 and ev["stats"]["pending"] == 0
    assert not display(lab)["enabled"]
    config = dict(ev["config"], ends=0, claim_by=0)
    manage(lab, "revise", id=eid, config=config, confirm=True, total=1, printed=0)
    grant(lab, eid, 1)
    latest = draw(lab, selection(lab))
    stats = lab.get("lottery")["events"][0]["stats"]
    assert stats["expired"] == stats["pending"] == 1
    pending = lab.get(f"lottery/records?event={eid}&pending=1")["records"]
    assert [r["id"] for r in pending] == [latest["id"]]
    manage(lab, "claim", 409, id=eid, code=original["id"], confirm=True)
    manage(lab, "claim", id=eid, code=latest["id"], confirm=True)
    # Switch from staff to cards after two draws. Only two free slots are left.
    manage(lab, "revise", id=eid, config=dict(config, access="card"), confirm=True, total=2, printed=0)
    manage(lab, "cards", 400, id=eid, printed=0, count=3)
    assert len(manage(lab, "cards", id=eid, printed=0, count=2)["cards"]) == 2
    manage(lab, "delete", id=eid, confirm=True, total=2, printed=2)
    print("Expired prize excluded from pending, original deadline enforced and mixed admission limits PASS")


def check(lab):
    future = int(time()) + 3600
    original = single(capacity=6, access="card", ends=future, claim_by=future + 60,
                      prizes=[dict(name="原奖品", art="coaster", stock=6, price=2650, rate=10000,
                                   message="保留这份心意")])
    eid = publish(lab, original)
    manage(lab, "toggle", enabled=1)
    cards = manage(lab, "cards", id=eid, printed=0, count=3)["cards"]
    grant(lab, eid, code=cards[0]["id"])
    payload = selection(lab)
    first = draw(lab, payload)
    assert first["name"] == "原奖品" and first["price"] == 2650
    migrate_v5(lab, eid)

    def event():
        return next(e for e in lab.get("lottery")["events"] if e["id"] == eid)

    def receipts():
        return lab.get(f"lottery/records?event={eid}")["records"]

    def revise(config, expected=200, **kwargs):
        current = event()
        body = dict(id=eid, config=config, total=current["stats"]["total"], printed=current["printed"], confirm=True)
        return manage(lab, "revise", expected, **{**body, **kwargs})

    private = {"rules", "organizer", "contact", "prizes", "rate", "location", "claim_by", "name"}
    public = display(lab)["config"]
    assert public["show_rules"] == 0 and not private.intersection(public)
    initial = event()
    assert initial["stats"]["total"] == 1 and initial["unused"] == 2
    assert not initial["config"]["show_rules"] and not initial["config"]["edition"]
    assert draw(lab, payload) == first
    grant(lab, eid, 1, code=cards[1]["id"])
    stale = selection(lab)
    old_revision = lab.get("lottery")["revision"]
    updated = initial["config"]
    updated.update(name="春风礼遇", location="新的接待台", claim_by=future + 3600)
    updated["prizes"][0].update(name="山茶香水", art="perfume", price=3200)
    revise(updated, 400, confirm=False)
    revise(updated, 409, total=0)
    revise(updated, 409, printed=2)
    revise(dict(updated, capacity=2), 409)
    revise(dict(updated, access="self"), 409)
    revise(dict(updated, prizes=[dict(updated["prizes"][0], slot=1)]), 409)
    revise(dict(updated, prizes=[dict(updated["prizes"][0], art="../other")]), 400)
    assert selection(lab)["ticket"] == stale["ticket"]
    assert receipts()[0]["name"] == "原奖品"
    revise(updated)
    assert event()["status"] == "live" and event()["published"] == initial["published"]
    assert event()["stats"]["left"] == [5] and not display(lab)["ticket"]
    assert draw(lab, payload) == first
    draw(lab, stale, 409)
    manage(lab, "grant", 409, id=eid, total=1, code=cards[1]["id"], revision=old_revision)
    manage(lab, "cards", 409, id=eid, printed=3, count=1, revision=old_revision)
    revise(updated, 409, revision=old_revision)
    print("Migrated v5 winner, printed cards, slot identity, stale edits and original idempotent result PASS")

    grant(lab, eid, 1, code=cards[1]["id"])
    pending = selection(lab)
    manage(lab, "rules", id=eid, enabled=1)
    assert display(lab)["config"]["rules"] == original["rules"]
    assert display(lab)["ticket"] == pending["ticket"]
    manage(lab, "rules", id=eid, enabled=0)
    assert not private.intersection(display(lab)["config"])
    second = draw(lab, pending)
    assert second["name"] == "山茶香水" and second["art"] == "perfume"
    assert second["location"] == updated["location"]
    assert second["claim_by"] == updated["claim_by"] and second["price"] == 3200
    assert [r["event_name"] for r in receipts()] == [updated["name"], original["name"]]
    assert receipts()[1]["claim_by"] == original["claim_by"] and receipts()[1]["location"] == original["location"]
    # Both a finite allocation and a fixed probability stock must cover past draws.
    old = event()["config"]
    revise(dict(old, rate=1000, capacity=10, prizes=[dict(old["prizes"][0], rate=1000)]), 409)
    revise(dict(old, mode="fixed", prizes=[dict(old["prizes"][0], stock=1)]), 409)
    manage(lab, "pause", id=eid)
    changing = dict(old, name="暂停中调奖", prizes=[dict(name="新档", art="lion", stock=3, rate=5000, price=0),
                                                dict(old["prizes"][0], rate=5000)])
    revise(changing)
    assert event()["status"] == "paused" and event()["stats"]["counts"] == [0, 2]
    assert not display(lab)["enabled"]
    revised = event()["config"]
    assert [p["slot"] for p in revised["prizes"]] == [1, 0]
    revise(dict(revised, prizes=[dict(p, slot=0) for p in revised["prizes"]]), 400)
    revised["prizes"] = [dict(revised["prizes"][1], rate=10000)]
    revise(revised)
    assert event()["stats"]["counts"] == [2] and event()["stats"]["left"] == [4]
    manage(lab, "resume", id=eid)
    grant(lab, eid, 2, code=cards[2]["id"])
    attempted = selection(lab)
    print("Rules switch during a grant, validation, paused edits, tier move and history PASS")

    deletion = dict(id=eid, total=2, printed=3, confirm=True)
    manage(lab, "delete", 400, **dict(deletion, confirm=False))
    manage(lab, "delete", 409, **dict(deletion, total=1))
    assert display(lab)["ticket"]
    manage(lab, "delete", **deletion)
    assert not display(lab)["enabled"] and not lab.get("lottery")["events"]
    archived = lab.get("lottery")["deleted"][0]
    assert archived["status"] == "ended" and archived["deleted_at"] and not archived["gate"]
    draw(lab, attempted, 409)
    for action in ("delete", "resume", "revise", "rules"):
        manage(lab, action, 409, **deletion)
    another = publish(lab, single())
    grant(lab, another)
    unchanged = display(lab)
    claim = dict(id=eid, code=cards[0]["id"], pin=cards[0]["pin"], confirm=True)
    manage(lab, "claim", **claim)
    manage(lab, "claim", 409, **claim)
    assert receipts()[1]["claimed"]
    manage(lab, "restore_event", id=eid, confirm=True)
    assert event()["status"] == "ended" and not lab.get("lottery")["deleted"]
    manage(lab, "delete", **deletion)
    assert display(lab) == unchanged
    assert draw(lab, selection(lab))["won"]
    backup = lab.post("backup", {})["name"]
    lab.post("restore", dict(name=backup, confirm=True))
    lab.post("login", lab.credentials)
    assert lab.get("lottery")["frozen"] and lab.get("lottery")["deleted"][0]["id"] == eid
    manage(lab, "restore_event", 409, id=eid, confirm=True)
    manage(lab, "review", confirm=True)
    assert receipts()[1]["claimed"] and receipts()[1]["name"] == "原奖品"
    assert receipts()[0]["name"] == "山茶香水"
    print("Archive, restore as ended, old card redemption, other active event and backup review PASS")


if __name__ == "__main__":
    for scenario in (expired_prize, check, concurrent_changes):
        lab = Lab(8899)
        try:
            scenario(lab)
        finally:
            lab.close()
