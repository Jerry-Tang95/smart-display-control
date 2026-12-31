"""Migrate a nearly full event and check the actual browser CSV at the 100,000 draw limit."""
import csv
from time import time

from acceptance import login
from lottery_api import Lab, display, draw, manage, publish, sample, selection
from lottery_changes import migrate_v5


def seed_entries(db, eid):
    # 19,999 prizes and 80,000 misses. The single remaining slot must win.
    db.execute("""WITH RECURSIVE series(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM series WHERE n<99999)
                  INSERT INTO lottery_entries(event,created,request,style,outcome,drawn,issued_by)
                  SELECT ?,?+n,printf('%032x', n),'silk',CASE WHEN n%5=0 THEN 0 ELSE -1 END,?+n,'自助'
                  FROM series""", (eid, int(time()) - 100100, int(time()) - 100100))


def check(lab):
    config = sample(capacity=100000, access="self", fast=1, location="原礼宾台",
                    prizes=[dict(name="原礼品", art="gift", rate=2000, stock=20000, price=9900)])
    eid = publish(lab, config)
    manage(lab, "toggle", enabled=1)
    migrate_v5(lab, eid, seed_entries)
    event = lab.get("lottery")["events"][0]
    assert event["stats"]["left"] == [1] and event["stats"]["pending"] == 19999
    config = event["config"]
    config.update(name="新场次名称", location="新礼宾台")
    config["prizes"][0].update(name="新礼品", art="lion", price=8800)
    manage(lab, "revise", id=eid, total=99999, printed=0, config=config, confirm=True)
    ticket = selection(lab, "moon")
    won = draw(lab, ticket)
    assert won["id"] == 100000 and won["name"] == "新礼品" and won["price"] == 8800
    assert draw(lab, ticket) == won and display(lab)["depleted"] == eid
    path = f"lottery/records?event={eid}&pending=1"
    first = lab.get(path)["records"]
    second = lab.get(path + f"&before={first[-1]['id']}")["records"]
    assert len(first) == len(second) == 100 and second[0]["id"] == 99500
    manage(lab, "delete", id=eid, total=100000, printed=0, confirm=True)
    for code in [5, 100000]:
        manage(lab, "claim", id=eid, code=code, confirm=True)
    stats = lab.get("lottery")["deleted"][0]["stats"]
    assert stats["total"] == 100000 and stats["claimed"] == 2 and stats["pending"] == 19998
    print("99,999 v5 records, changed last prize, sold out, pagination and archived redemption PASS")

    page = login(lab)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.click('#nav [data-id="10"]')
    page.click('[data-lt="trash"]')
    page.click('.lt-tabs [data-tab="list"]')
    with page.expect_download(timeout=60000) as download:
        page.click('[data-lt="export"]')
    try:
        with download.value.path().open(encoding="utf-8-sig", newline="") as f:
            rows = csv.reader(f)
            assert len(next(rows)) == 11
            for i in range(100000, 0, -1):
                row = next(rows)
                assert len(row) == 11 and row[1] == str(i)
                assert row[0] == ("新场次名称" if i == 100000 else "木棉之约")
                assert bool(row[9]) == (i in (5, 100000))
                if i % 5:
                    assert row[4:7] == ["未中奖", "", ""]
                elif i == 100000:
                    assert row[4] == "新礼品" and float(row[5]) == 88 and row[6] == "新礼宾台"
                else:
                    assert row[4] == "原礼品" and float(row[5]) == 99 and row[6] == "原礼宾台"
            assert next(rows, None) is None and not errors
    finally:
        download.value.delete()
    print("All 100,000 browser CSV rows, original and new awards, locations and claims PASS")


if __name__ == "__main__":
    fixture = Lab(8902)
    try:
        check(fixture)
    finally:
        fixture.close()
