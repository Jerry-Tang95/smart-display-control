"""Single-screen event pools. The caller owns the request's SQLite transaction."""
import hashlib
import json
import re
import secrets
import time
from pathlib import Path

from starlette.exceptions import HTTPException

TABLES = ("lottery_settings", "lottery_staff", "lottery_events", "lottery_entries", "lottery_audit")
STYLES = ("kapok", "silk", "window", "moon")
BASIS = 10_000  # 100.00 percent, exact integers throughout.
MAX_ID = 2**53 - 1
MAX_ENTRIES = 100_000


def check(ok, message, status=400):
    if not ok:
        raise HTTPException(status, message)


def integer(value, low=0, high=MAX_ID):
    check(type(value) is int and low <= value <= high, "请检查整数、数量或百分比范围")
    return value


def text(value, limit, required=True):
    check(isinstance(value, str) and len(value) <= limit and (not required or value.strip())
          and not re.search(r"[\x00-\x09\x0b-\x1f\ud800-\udfff]", value.replace("\r\n", "\n")),
          f"请检查必填文字和长度（最多 {limit} 字）")
    return value.strip()


def choice(value, allowed):
    check(value in allowed, "请检查抽奖方式、领取方式或红包样式")
    return value


def presentation(data, access):
    check(isinstance(data, dict), "请检查展示设置")
    check(access != "self" or data.get("visibility") != "grant", "自助参与请选持续悬浮或间歇显示")
    return dict(
        style=choice(data.get("style"), (*STYLES, "choice", "random")),
        visibility=choice(data.get("visibility"), ("always", "periodic", "grant")),
        x=integer(data.get("x"), 5, 95), y=integer(data.get("y"), 12, 80),
        size=integer(data.get("size"), 65, 150),
        seconds=integer(data.get("seconds"), 5, 120),
        sound=integer(data.get("sound"), 0, 1), fast=integer(data.get("fast"), 0, 1),
    )


def validate(db, raw, folder, publish):
    check(isinstance(raw, dict), "活动内容无效")
    config = presentation(raw, raw.get("access"))
    config.update(
        name=text(raw.get("name"), 24),
        organizer=text(raw.get("organizer"), 80, publish),
        contact=text(raw.get("contact"), 100, publish),
        location=text(raw.get("location"), 80, publish),
        rules=text(raw.get("rules"), 800, publish),
        miss=text(raw.get("miss"), 80),
        access=choice(raw.get("access"), ("staff", "card", "self")),
        mode=choice(raw.get("mode"), ("pool", "fixed")),
        capacity=integer(raw.get("capacity"), 1, MAX_ENTRIES),
        rate=integer(raw.get("rate"), 0, BASIS),
        prizes=[],
    )
    for key in ("starts", "ends", "claim_by"):
        config[key] = integer(raw.get(key), 0, 253402271999)
    start, end, claim = (config[k] for k in ("starts", "ends", "claim_by"))
    if publish:
        check(not end or end > max(start, time.time()), "活动结束时间须晚于开始时间及当前时间")
        check(not claim or (end and claim >= end), "限定兑奖日期时须设置活动结束时间，且兑奖不得提前截止")
    prizes = raw.get("prizes")
    check(isinstance(prizes, list) and 1 <= len(prizes) <= 12, "请设置 1 至 12 项奖品")
    for i, item in enumerate(prizes, 1):
        check(isinstance(item, dict), "奖项无效")
        art = item.get("art")
        if art not in ("gift", "coaster", "bookmark", "flower"):
            mid = integer(art, 1)
            row = db.execute("SELECT filename,enabled FROM media WHERE id=? AND kind='image'", (mid,)).fetchone()
            check(row and row["enabled"] and (Path(folder) / row["filename"]).is_file(),
                  f"第 {i} 项奖品图片不可用，请重新选择")
        rate = integer(item.get("rate"), 0, BASIS)
        stock = integer(item.get("stock"), 0, MAX_ENTRIES)
        if publish:
            check(rate and stock, f"第 {i} 项概率和库存需大于零，请移除不用的奖项")
            if config["mode"] == "pool":
                count, remainder = divmod(config["capacity"] * rate, BASIS)
                check(not remainder, f"第 {i} 项换算后不是整份，请调整比例或总次数")
                check(count <= stock, f"第 {i} 项库存不足，需要 {count} 份")
        config["prizes"].append(dict(
            name=text(item.get("name"), 36), art=art, rate=rate, stock=stock,
            price=integer(item.get("price"), 0, 5_000_000),
            message=text(item.get("message", ""), 80, False),
        ))
    if publish:
        total = sum(p["rate"] for p in config["prizes"])
        check(total == config["rate"] and 0 < total <= BASIS, "奖项合计必须等于总中奖率，且在 0% 至 100% 之间（不含 0%）")
        check(len({p["name"] for p in config["prizes"]}) == len(prizes), "奖品名称不能重复")
    return config


def settings(db):
    return dict(db.execute("SELECT * FROM lottery_settings WHERE id=1").fetchone())


def permitted(db, account):
    return account["role"] == "admin" or bool(db.execute(
        "SELECT 1 FROM lottery_staff WHERE user_id=?", (account["id"],)
    ).fetchone())


def unpack(row):
    if row:
        return dict(row, config=json.loads(row["config"]))


def event(db, event_id):
    result = unpack(db.execute("SELECT * FROM lottery_events WHERE id=?", (integer(event_id, 1),)).fetchone())
    check(result, "活动不存在，请刷新", 404)
    return result


def current_event(db):
    return unpack(db.execute("SELECT * FROM lottery_events WHERE status IN ('live','paused')").fetchone())


def summary(db, ev):
    counts = [0] * len(ev["config"]["prizes"])
    total = won = claimed = 0
    latest = 0
    for r in db.execute("""SELECT outcome,count(*) n,count(claimed) claimed,max(drawn) latest
                           FROM lottery_entries WHERE event=? AND drawn IS NOT NULL GROUP BY outcome""", (ev["id"],)):
        total += r["n"]
        latest = max(latest, r["latest"])
        if r["outcome"] >= 0:
            counts[r["outcome"]] = r["n"]
            won += r["n"]
            claimed += r["claimed"]
    return dict(counts=counts, total=total, won=won, claimed=claimed, latest=latest)


def remaining(config, stats):
    cap = config["capacity"]
    pool = config["mode"] == "pool"
    counts = [(cap * p["rate"] // BASIS if pool else p["stock"]) - n
              for p, n in zip(config["prizes"], stats["counts"])]
    return counts


def reason(meta, ev, stats, now):
    if meta["frozen"]:
        return "恢复后待对账"
    if not meta["enabled"]:
        return "总开关已关闭"
    if ev is None:
        return "尚无已发布活动"
    config = ev["config"]
    if ev["status"] != "live":
        return {"paused": "已暂停", "draft": "草稿", "ended": "已结束"}[ev["status"]]
    if config["starts"] > now:
        return "未到开始时间"
    if config["ends"] and config["ends"] <= now:
        return "已到结束时间"
    if stats["total"] >= config["capacity"]:
        return "本场名额已用完"
    if config["mode"] == "fixed" and min(remaining(config, stats)) <= 0:
        return "固定概率奖项已抽完，停止新抽奖"
    return ""


def granted(db, eid, now):
    return db.execute("""SELECT id,token,expires FROM lottery_entries WHERE event=?
                         AND drawn IS NULL AND expires>? AND token IS NOT NULL""", (eid, now)).fetchone()


def screen(db, playable):
    meta = settings(db)
    off = dict(enabled=False, revision=meta["screen_revision"])
    if not playable or not meta["enabled"] or meta["frozen"]:
        return off
    ev = current_event(db)
    if not ev:
        return off
    now = time.time()
    stats = summary(db, ev)
    block = reason(meta, ev, stats, now)
    if ev["status"] == "live" and (stats["total"] == ev["config"]["capacity"] or
                                    block.startswith("固定概率")):
        return dict(off, depleted=ev["id"])
    if block:
        return off
    config = ev["config"]
    grant = granted(db, ev["id"], now)
    free = config["access"] == "self"
    ticket = f'{ev["id"]}:{stats["total"]}' if free else (grant["token"] if grant else "")
    counts = remaining(config, stats)
    public = dict(config)
    public["prizes"] = [
        dict(name=p["name"], price=p["price"], rate=p["rate"], sold=counts[i] <= 0)
        for i, p in enumerate(config["prizes"])
    ]
    return dict(enabled=True, revision=meta["screen_revision"], id=ev["id"], config=public,
                ticket=ticket, total=stats["total"], available_in=max(0, stats["latest"] + 8 - now) if free else 0)


def result(entry, config):
    idx = entry["outcome"]
    prize = config["prizes"][idx] if idx >= 0 else None
    return dict(id=entry["id"], style=entry["style"], won=prize is not None,
                name=prize["name"] if prize else "本次未中奖",
                art=prize["art"] if prize else "flower",
                message=prize["message"] if prize else config["miss"],
                location=config["location"] if prize else "", claim_by=config["claim_by"] if prize else 0)


def pick(config, stats):
    # A loss is a real slot. Never redraw or redistribute the unused share.
    pool = config["mode"] == "pool"
    weights = remaining(config, stats) if pool else [p["rate"] for p in config["prizes"]]
    point = secrets.randbelow(config["capacity"] - stats["total"] if pool else BASIS)
    for i, weight in enumerate(weights):
        if point < weight:
            return i
        point -= weight
    return -1


def draw(db, body, playable):
    check(playable, "当前播放状态不允许抽奖", 409)
    now = time.time()
    request = text(body.get("request"), 64)
    check(re.fullmatch("[a-f0-9]{32}", request), "请重新确认本次操作")
    ev = event(db, body.get("id"))
    config = ev["config"]
    ticket = text(body.get("ticket"), 100)
    style = choice(body.get("style"), STYLES)
    existing = db.execute("SELECT * FROM lottery_entries WHERE request=?", (request,)).fetchone()
    if existing:
        check(existing["event"] == ev["id"] and existing["token"] == ticket and existing["style"] == style,
              "本次请求与原记录不一致", 409)
        return result(existing, config)
    meta = settings(db)
    stats = summary(db, ev)
    block = reason(meta, ev, stats, now)
    check(not block, block, 409)
    check(integer(body.get("revision")) == meta["screen_revision"], "活动已经更新，请重新进入", 409)
    check(config["style"] in ("choice", "random", style), "所选封面不可用", 409)
    if config["access"] == "self":
        check(ticket == f'{ev["id"]}:{stats["total"]}', "本轮已完成，请勿重复抽奖", 409)
        check(now >= stats["latest"] + 8, "请稍等片刻再拆下一封", 409)
        eid = db.execute("INSERT INTO lottery_entries(event,created,token,issued_by) VALUES(?,?,?,'自助')",
                         (ev["id"], now, ticket)).lastrowid
    else:
        grant = granted(db, ev["id"], now)
        check(grant and grant["token"] == ticket, "本轮未放行或已超时，请工作人员重新放行", 409)
        eid = grant["id"]
    outcome = pick(config, stats)
    changed = db.execute("""UPDATE lottery_entries SET request=?,style=?,outcome=?,drawn=?
                            WHERE id=? AND drawn IS NULL""", (request, style, outcome, now, eid))
    check(changed.rowcount == 1, "本轮已完成", 409)
    return result(db.execute("SELECT * FROM lottery_entries WHERE id=?", (eid,)).fetchone(), config)


def panel(db, actor, playable):
    check(permitted(db, actor), "请联系管理员授权红包核销", 403)
    admin = actor["role"] == "admin"
    meta = settings(db)
    where = "" if admin else "WHERE status<>'draft'"
    events = []
    now = time.time()
    for row in db.execute(f"SELECT * FROM lottery_events {where} ORDER BY id DESC"):
        ev = unpack(row)
        config = ev["config"]
        stats = summary(db, ev)
        gate = granted(db, ev["id"], now)
        stats["left"] = remaining(config, stats)
        printed, last_card = db.execute("""SELECT count(*),max(id) FROM lottery_entries
            WHERE event=? AND pin_hash IS NOT NULL""", (ev["id"],)).fetchone()
        ev.update(stats=stats, printed=printed, last_card=last_card, reason=reason(meta, ev, stats, now),
                  gate=dict(id=gate["id"], expires=gate["expires"]) if gate else None)
        if not admin:
            ev["config"] = {k: config[k] for k in ("name", "access", "starts", "ends", "claim_by", "location")}
        events.append(ev)
    payload = dict(events=events, now=now, admin=admin, playable=playable, **meta)
    if admin:
        payload["staff"] = [dict(r) for r in db.execute("""SELECT id,name,user_id IS NOT NULL AS allowed
            FROM users LEFT JOIN lottery_staff ON id=user_id WHERE role='operator' AND enabled=1 ORDER BY id""")]
    return payload


def receipts(db, actor, eid, code=0, before=0, pending=False, export=False):
    admin = actor["role"] == "admin"
    check(admin or (permitted(db, actor) and not export), "没有查看权限", 403)
    ev = event(db, eid)
    check(ev["status"] != "draft", "草稿没有抽奖记录", 409)
    where = ["event=?", "drawn IS NOT NULL"]
    args = [eid]
    if code:
        where.append("id=?")
        args.append(integer(code, 1))
    if before:
        where.append("(drawn,id)<(SELECT drawn,id FROM lottery_entries WHERE event=? AND id=?)")
        args.extend([eid, integer(before, 1)])
    if pending:
        where.append("outcome>=0 AND claimed IS NULL")
    sql = """SELECT id,outcome,style,drawn,claimed,issued_by,claimed_by,pin_hash IS NOT NULL AS card
             FROM lottery_entries WHERE """ + " AND ".join(where)
    # The printed number may be lower than a previously drawn card.
    sql += " ORDER BY drawn DESC,id DESC"
    if not export:
        sql += " LIMIT 100"
    data = []
    for row in db.execute(sql, args):
        idx = row["outcome"]
        record = dict(row, name=ev["config"]["prizes"][idx]["name"] if idx >= 0 else "未中奖")
        if not admin:
            record.pop("issued_by")
            record.pop("claimed_by")
        data.append(record)
    history = []
    if admin and not export:
        history = [dict(r) for r in db.execute("""SELECT entry,at,actor,action FROM lottery_audit
            WHERE event=? ORDER BY id DESC LIMIT 30""", (eid,))]
    return dict(records=data, history=history)


def audit(db, name, message, eid=None, entry=None):
    db.execute("INSERT INTO lottery_audit(event,entry,at,actor,action) VALUES(?,?,?,?,?)",
               (eid, entry, time.time(), name, message))
    return {"notice": message}


def invalidate(db):
    db.execute("UPDATE lottery_entries SET token=NULL,expires=NULL WHERE drawn IS NULL AND token IS NOT NULL")


def release(db, body):
    """A delayed return to playback must never revoke the next guest's grant."""
    eid = integer(body.get("id"), 1)
    ticket = text(body.get("ticket"), 100)
    row = db.execute("""UPDATE lottery_entries SET token=NULL,expires=NULL
                        WHERE event=? AND drawn IS NULL AND token=? RETURNING id""", (eid, ticket)).fetchone()
    if row:
        audit(db, "播放端", "退出未开封，已收回放行资格", eid, row["id"])
    return {"released": bool(row)}


def after_restore(db):
    invalidate(db)
    db.execute("""UPDATE lottery_settings SET enabled=0,revision=revision+1,screen_revision=screen_revision+1,
                  frozen=EXISTS(SELECT 1 FROM lottery_events WHERE status<>'draft')""")


def edit(db, actor, body, folder):
    check(actor["role"] == "admin", "仅管理员可配置抽奖", 403)
    meta = settings(db)
    check(integer(body.get("revision")) == meta["revision"], "活动已更新，请刷新后核对", 409)
    action = body.get("action")
    eid = integer(body.get("id", 0))
    name = actor["name"]
    now = time.time()
    check(not meta["frozen"] or action == "review", "恢复后请先核对记录再继续", 409)
    if action == "review":
        check(meta["frozen"] and body.get("confirm") is True, "请先核对恢复前的流水")
        db.execute("UPDATE lottery_settings SET frozen=0")
        message = "已确认恢复后对账"
    elif action == "access":
        staff = body.get("staff")
        check(isinstance(staff, list) and len(staff) <= 500, "授权名单无效")
        db.execute("DELETE FROM lottery_staff")
        for uid in set(integer(i, 1) for i in staff):
            check(db.execute("SELECT 1 FROM users WHERE enabled=1 AND role='operator' AND id=?", (uid,)).fetchone(),
                  "播控员账号已变更，请刷新", 409)
            db.execute("INSERT INTO lottery_staff VALUES(?)", (uid,))
        message = "已更新现场放行与核销权限"
    elif action == "toggle":
        enabled = integer(body.get("enabled"), 0, 1)
        db.execute("UPDATE lottery_settings SET enabled=?", (enabled,))
        if not enabled:
            invalidate(db)
        message = "已开启抽奖入口" if enabled else "已关闭抽奖入口"
    elif action in ("save", "publish"):
        if eid:
            check(event(db, eid)["status"] == "draft", "已发布的奖池和规则不能修改，请复制新活动", 409)
        publish = action == "publish"
        config = validate(db, body.get("config"), folder, publish)
        if publish:
            check(body.get("confirm") is True, "请确认发布及锁定规则")
            check(not current_event(db), "已有活动，请先结束上一场再发布", 409)
        values = ("live" if publish else "draft", json.dumps(config, ensure_ascii=False), now if publish else None)
        if eid:
            db.execute("UPDATE lottery_events SET status=?, config=?, published=? WHERE id=?", (*values, eid))
        else:
            eid = db.execute("""INSERT INTO lottery_events(status,config,published,created) VALUES(?,?,?,?)""",
                             (*values, now)).lastrowid
        message = "已发布活动并锁定奖池" if publish else "已保存抽奖草稿"
        if publish and not meta["enabled"]:
            message += "，请开启总开关"
    elif action == "discard":
        check(event(db, eid)["status"] == "draft" and body.get("confirm") is True, "只能删除确认过的草稿", 409)
        db.execute("UPDATE lottery_audit SET event=NULL WHERE event=?", (eid,))
        db.execute("DELETE FROM lottery_events WHERE id=?", (eid,))
        eid = 0
        message = "已删除未发布草稿"
    else:
        ev = event(db, eid)
        check(ev["status"] in ("live", "paused"), "当前活动无法编辑", 409)
        if action == "appearance":
            c = ev["config"]
            c.update(presentation(body.get("config"), c["access"]))
            db.execute("UPDATE lottery_events SET config=? WHERE id=?", (json.dumps(c, ensure_ascii=False), eid))
            message = "已更新红包外观"
        elif action in ("pause", "resume", "end"):
            target = {"pause": "paused", "resume": "live", "end": "ended"}[action]
            check(target != ev["status"], "活动状态已变化", 409)
            check(action != "end" or body.get("confirm") is True, "请确认结束本场活动")
            db.execute("UPDATE lottery_events SET status=?, ended=? WHERE id=?",
                       (target, now if action == "end" else None, eid))
            invalidate(db)
            message = {"pause": "已暂停抽奖", "resume": "已恢复本场活动", "end": "已结束本场活动"}[action]
        else:
            raise HTTPException(400, "未知的活动操作")
    # An unrelated draft or staff list must not invalidate a guest's choice.
    visible = action not in ("save", "discard", "access")
    db.execute("UPDATE lottery_settings SET revision=revision+1,screen_revision=screen_revision+?", (int(visible),))
    return dict(audit(db, name, message, eid or None), selected=eid)


def pin_digest(salt, pin):
    return salt + "." + hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 150000).hex()


def card_batch(db, actor, body):
    check(actor["role"] == "admin", "仅管理员可制作活动卡", 403)
    ev = event(db, body.get("id"))
    check(not settings(db)["frozen"] and ev["status"] in ("live", "paused")
          and ev["config"]["access"] == "card", "当前活动无法制卡", 409)
    eid = ev["id"]
    count = db.execute("SELECT count(*) FROM lottery_entries WHERE event=? AND pin_hash IS NOT NULL",
                       (eid,)).fetchone()[0]
    check(count == integer(body.get("printed")), "制卡数量已变化，请先核对", 409)
    if body.get("action") == "void":
        return eid, 0
    qty = integer(body.get("count"), 1, 100)
    check(count + qty <= ev["config"]["capacity"], "制卡数量超过剩余活动名额")
    return eid, qty


def prepare_pins(qty):
    # Expensive work stays outside the single playback writer. The caller
    # rechecks the account, activity and capacity in the commit transaction.
    pins = []
    for _ in range(qty):
        pin = f"{secrets.randbelow(100_000_000):08d}"
        pins.append((pin, pin_digest(secrets.token_hex(16), pin)))
    return pins


def issue_cards(db, actor, body, pins):
    eid, qty = card_batch(db, actor, body)
    if not qty:
        start = integer(body.get("first"), 1)
        end = integer(body.get("last"), start, start + 99)
        check(body.get("confirm") is True, "请确认作废卡号")
        # Refuse the entire range on a gap, already drawn card or active grant.
        cursor = db.execute("""UPDATE lottery_entries SET pin_hash=NULL,token=NULL,expires=NULL
            WHERE event=? AND id BETWEEN ? AND ? AND drawn IS NULL AND pin_hash IS NOT NULL
            AND (expires IS NULL OR expires<=?)""", (eid, start, end, time.time()))
        check(cursor.rowcount == end-start+1, "范围内有无效、已放行或已抽过的卡，本次未作废任何卡", 409)
        return audit(db, actor["name"], f"已作废未开封活动卡 {start} 至 {end} 号，可重新制卡", eid)
    check(len(pins) == qty, "请重新核对制卡数量")
    now = time.time()
    cards = []
    for pin, digest in pins:
        code = db.execute("INSERT INTO lottery_entries(event,created,pin_hash) VALUES(?,?,?)",
                          (eid, now, digest)).lastrowid
        cards.append(dict(id=code, pin=pin))
    batch = f"已生成 {qty} 张活动卡 · {cards[0]['id']} 至 {cards[-1]['id']} 号"
    return dict(audit(db, actor["name"], batch, eid), cards=cards)


def operate(db, actor, body, playable):
    check(permitted(db, actor), "请联系管理员授权", 403)
    meta = settings(db)
    check(not meta["frozen"], "请先在管理端核对恢复前的流水", 409)
    ev = event(db, body.get("id"))
    eid, config, name = ev["id"], ev["config"], actor["name"]
    action = body.get("action")
    now = time.time()
    check(ev["status"] != "draft", "草稿不能用于真实抽奖", 409)
    if action == "grant":
        stats = summary(db, ev)
        block = reason(meta, ev, stats, now)
        check(not block, block, 409)
        check(integer(body.get("total")) == stats["total"], "上轮操作已完成，请刷新后核对", 409)
        check(playable, "请先恢复普通轮播并退出其他互动", 409)
        check(config["access"] != "self", "自助模式不需要放行")
        check(not granted(db, eid, now), "上一位尚未开封，请先收回或等待超时", 409)
        if config["access"] == "card":
            code = integer(body.get("code"), 1)
            row = db.execute("SELECT drawn FROM lottery_entries WHERE event=? AND id=? AND pin_hash IS NOT NULL",
                             (eid, code)).fetchone()
            check(row, "未找到本场有效活动卡", 404)
            check(not row["drawn"], "本卡已经抽过，请查原记录", 409)
        else:
            code = db.execute("INSERT INTO lottery_entries(event,created) VALUES(?,?)", (eid, now)).lastrowid
        db.execute("""UPDATE lottery_entries SET token=?,issued_by=?,expires=? WHERE id=?""",
                   (secrets.token_urlsafe(24), name, now + 120, code))
        return audit(db, name, f"已放行本轮 · {code} 号", eid, code)
    code = integer(body.get("code"), 1)
    record = db.execute("SELECT * FROM lottery_entries WHERE event=? AND id=?", (eid, code)).fetchone()
    check(record, "未找到本场记录", 404)
    if action == "revoke":
        check(record["token"] and record["drawn"] is None and record["expires"] == body.get("expires"),
              "放行已变化，请刷新后核对", 409)
        db.execute("UPDATE lottery_entries SET token=NULL,expires=NULL WHERE id=?", (code,))
        return audit(db, name, "已收回本轮资格", eid, code)
    check(record["drawn"] and record["outcome"] >= 0, "该记录没有待核销奖品", 409)
    if action == "correct":
        check(actor["role"] == "admin", "仅管理员可更正", 403)
        check(record["claimed"] and record["claimed"] == body.get("claimed"), "核销状态已变更", 409)
        note = text(body.get("note"), 120)
        db.execute("UPDATE lottery_entries SET claimed=NULL,claimed_by=NULL WHERE id=?", (code,))
        return audit(db, name, "核销更正 · " + note, eid, code)
    check(action == "claim" and body.get("confirm") is True, "请确认交付并核销")
    check(not record["claimed"], "该奖品已经核销，不能重复交付", 409)
    check(not config["claim_by"] or now < config["claim_by"], "已超过兑奖期限", 409)
    if record["pin_hash"]:
        pin = text(body.get("pin"), 8)
        check(re.fullmatch("[0-9]{8}", pin), "请输入原卡上的 8 位核销码")
        check(now >= record["blocked_until"], "核对次数过多，请稍后再试", 429)
        salt = record["pin_hash"].partition(".")[0]
        if not secrets.compare_digest(record["pin_hash"], pin_digest(salt, pin)):
            # Return an error after the transaction commits its attempt counter.
            db.execute("""UPDATE lottery_entries SET attempts=(attempts+1)%5,
                          blocked_until=CASE WHEN attempts>=4 THEN ? ELSE 0 END WHERE id=?""", (now + 60, code))
            return {"error": "核销码不符，请核对原卡"}
    db.execute("UPDATE lottery_entries SET claimed=?,claimed_by=? WHERE id=?", (now, name, code))
    return audit(db, name, "核销成功，请交付礼品", eid, code)
