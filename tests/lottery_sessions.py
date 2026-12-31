"""100 consecutive fictional visits through the actual paired screen and paper card endpoints."""
from time import monotonic

from playwright.sync_api import expect

from lottery_api import Lab, display, grant, manage, publish, sample


def visits(lab):
    p = lab.tv
    p.set_viewport_size(dict(width=900, height=1200))
    p.set_default_timeout(8500)
    p.emulate_media(reduced_motion="reduce")
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    c = sample(capacity=100, access="card", visibility="grant", seconds=5, fast=1)
    eid = publish(lab,c)
    manage(lab,"toggle",enabled=1)
    bad = manage(lab,"cards",id=eid,printed=0,count=3)["cards"]
    first,last = bad[0]["id"], bad[-1]["id"]
    grant(lab,eid,code=first)
    manage(lab,"void",409,id=eid,printed=3,first=first,last=last,confirm=True)
    gate = lab.get("lottery")["events"][0]["gate"]
    assert gate and gate["id"]==first
    manage(lab,"revoke",id=eid,code=first,expires=gate["expires"])
    manage(lab,"void",id=eid,printed=3,first=first,last=last,confirm=True)
    manage(lab,"grant",404,id=eid,code=first,total=0)
    cards = manage(lab,"cards",id=eid,printed=0,count=100)["cards"]
    assert len(cards)==100 and cards[0]["id"]>last
    print("Invalid range rolls back, original cards void, replacement batch has new numbers PASS")
    entry = p.locator(".gd-float")
    began = monotonic()
    # Deliberately non-increasing to exercise receipt order independently of printed number.
    order = list(reversed(cards))
    winners = 0
    for i, card in enumerate(order):
        code = card["id"]
        if i==30:
            grant(lab, eid, i,code=code)
            lab.stop()
            lab.start()
            lab.post("login", lab.credentials)
            assert not display(lab)["ticket"]
            p.reload()
        if i in (18,76):
            grant(lab, eid, i,code=code)
            entry.click()
            lab.post("control",dict(action="insert", id=1,minutes=5))
            expect(p.locator(".gd-flowers")).to_have_count(0)
            lab.post("control",dict(action="auto"))
            for _ in range(80):
                if p.evaluate("state.mode==='默认播放' && !busy"):
                    break
                p.wait_for_timeout(100)
            else:
                raise AssertionError("Playback did not resume after the interruption")
            assert not display(lab)["ticket"]
        grant(lab,eid,i,code=code)
        entry.click()
        assert p.locator(".gd-flowers").count() == 1
        assert not p.locator(".gd-number").count()
        if i%9==0:
            p.click(".gd-pick[data-k=moon]")
            p.click(".gd-back")
        p.locator(".gd-pick").nth(i%4).click()
        if i%5==0:
            p.locator(".gd-open").evaluate("el=>{el.click();el.click();el.click()}")
        else:
            p.click(".gd-open")
        p.wait_for_selector('.gd-flowers[data-step=result]')
        won = bool(p.locator(".gd-number").count())
        assert card["pin"] not in p.locator(".gd-award").inner_text()
        if won:
            winners += 1
            assert str(code).zfill(4) in p.locator(".gd-number").inner_text()
        else:
            assert p.locator(".gd-award h2").inner_text() == "本次未中奖"
        if i==46:
            p.reload()
            expect(p.locator(".gd-flowers")).to_have_count(0)
        else:
            p.click(".gd-done")
        expect(entry).to_be_hidden()
        assert p.locator(".gd-flowers, .gd-award, .gd-number").count()==0
        if won:
            args = dict(id=eid, code=code, confirm=True, pin=card["pin"])
            manage(lab,"claim",**args)
            manage(lab,"claim",409,**args)
        if i%10==0:
            manage(lab,"void",409,id=eid,printed=100,first=code,last=code,confirm=True)
        if (i+1)%20==0:
            print(i+1,"visits",round(monotonic()-began,1),"seconds",flush=True)
    s = lab.get("lottery")["events"][0]["stats"]
    assert s["total"]==100 and s["counts"]==[1,4,15] and s["claimed"]==winners==20
    receipts = lab.get(f"lottery/records?event={eid}&export=1")["records"]
    assert len(receipts)==100 and {r["id"] for r in receipts}=={c["id"] for c in cards}
    assert not display(lab)["enabled"] and not errors
    print("100 visits, 20 exact prizes, receipts, restart, interruptions, duplicate input, no stale results PASS")


if __name__ == "__main__":
    test=Lab(8893)
    try:
        visits(test)
    finally:
        test.close()
