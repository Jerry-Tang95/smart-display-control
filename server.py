import asyncio
import hashlib
import json
import logging
import math
import os
import random
import re
import secrets
import shutil
import threading
import time
import zipfile
from contextlib import ExitStack, asynccontextmanager, closing, nullcontext
from datetime import date, datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import av
import lottery
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from starlette.exceptions import HTTPException

from archives import ArchiveError, Archives
from covers import CoverWorker, MEDIA_SUFFIXES, PORTRAITS, SUFFIX, available, render as render_cover
from diagnostics import file_issues, preflight, references
from scheduler import CST, annotate_conflicts, day_schedule, eligible
from sqlite_runtime import sqlite3
from storage import Storage

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DISPLAY_DATA", ROOT / "data")).resolve()
MEDIA = DATA / "media"
DB = DATA / "display.sqlite"
storage = Storage(DB)
archives = Archives(DATA)
covers = CoverWorker(MEDIA, storage, archives)
transaction = storage.transaction
LIMIT = int(os.getenv("DISPLAY_MB", "512")) * 1024**2
QUOTA = int(os.getenv("DISPLAY_QUOTA_MB", "20480")) * 1024**2
RECEIPT_TTL = 24 * 60 * 60
DEVICE = "hall"
logger = logging.getLogger("display")
Image.MAX_IMAGE_PIXELS = 34000000


def fail(message, status=400):
    raise HTTPException(status, message)


def rows(db, sql, *values):
    return [dict(r) for r in db.execute(sql, values)]


def one(db, sql, *values):
    return db.execute(sql, values).fetchone()


def setting(db, key, default=None):
    row = one(db, "SELECT value FROM system_settings WHERE key=?", key)
    return row[0] if row else default


def put(db, key, value):
    db.execute("INSERT OR REPLACE INTO system_settings VALUES(?,?)", (key, str(value)))


def log(db, actor, action):
    seq = db.execute(
        "INSERT INTO operation_logs(time,actor,action) VALUES(?,?,?)", (time.time(), actor, action)
    ).lastrowid
    if seq % 100 == 0:
        db.execute("DELETE FROM operation_logs WHERE id<=?", (seq - 10000,))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def write_key(target, value):
    pending = target.with_suffix(".new")
    try:
        pending.write_text(value, encoding="ascii")
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def generate_key(db, key):
    value = secrets.token_urlsafe(24)
    put(db, key, digest(value))
    write_key(DATA / (key + ".txt"), value)


def initialize():
    MEDIA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        for migration in sorted((ROOT / "migrations").glob("*.sql")):
            if int(migration.stem) > version:
                db.executescript(migration.read_text(encoding="utf-8-sig"))
    with transaction() as db:
        if not setting(db, "default"):
            from seed import seed

            seed(db, MEDIA)
        initialize_letters(db)
        if not one(db, "SELECT 1 FROM users") and (
            not setting(db, "setup") or not (DATA / "setup.txt").is_file()
        ):
            generate_key(db, "setup")
        if not setting(db, "pair") or not (DATA / "pair.txt").is_file():
            generate_key(db, "pair")
        db.execute("UPDATE devices SET seen=0")
        lottery.invalidate(db)
        db.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        db.execute("DELETE FROM upload_receipts WHERE created<?", (time.time() - RECEIPT_TTL,))
        db.execute("DELETE FROM operation_logs WHERE id < (SELECT max(id)-10000 FROM operation_logs)")
        resolve(db)


def scenes(db, *, summary=False, operator=False):
    """Read full editors in two queries, or only the fields used by the remote."""
    where = " WHERE enabled=1 AND id<>?" if operator else ""
    args = (int(setting(db, "standby")),) if operator else ()
    if summary:
        return rows(db, """SELECT id,name,revision,enabled,
            (SELECT i.media FROM scene_items i JOIN media m ON m.id=i.media
              WHERE i.scene=scenes.id AND m.enabled=1 ORDER BY i.position LIMIT 1) AS cover_id
            FROM scenes""" + where + " ORDER BY id", *args)
    result = rows(db, "SELECT * FROM scenes" + where + " ORDER BY id", *args)
    by_id = {s["id"]: s for s in result}
    for scene in result:
        scene["items"] = []
    for row in db.execute("""SELECT i.scene,m.id,m.name,m.kind,m.duration,i.seconds,i.music_id
        FROM scene_items i JOIN media m ON i.media=m.id
        WHERE m.enabled=1 ORDER BY i.scene,i.position"""):
        if row["scene"] in by_id:
            item = dict(row)
            by_id[item.pop("scene")]["items"].append(item)
    return result


def scene_entries(db, scene_id):
    return rows(db, """SELECT m.id,m.name,m.kind,m.duration,i.seconds,i.music_id
        FROM scene_items i JOIN media m ON i.media=m.id
        WHERE i.scene=? AND m.enabled=1 ORDER BY i.position""", scene_id)


def scene_directory(db):
    return rows(db, """SELECT s.id,s.name,s.revision,s.enabled,s.loop,s.volume,s.muted,s.music_enabled,
        COUNT(m.id) AS item_count,
        COALESCE(SUM(CASE WHEN m.kind='video' THEN m.duration WHEN m.id IS NOT NULL THEN i.seconds END),0) AS seconds,
        (SELECT f.media FROM scene_items f JOIN media p ON p.id=f.media
            WHERE f.scene=s.id AND p.enabled=1 ORDER BY f.position LIMIT 1) AS cover_id
        FROM scenes s LEFT JOIN scene_items i ON i.scene=s.id LEFT JOIN media m ON m.id=i.media AND m.enabled=1
        GROUP BY s.id ORDER BY s.id""")


def active_scene(db, scene_id, retained):
    row = one(db, "SELECT * FROM scenes WHERE id=? AND enabled=1", scene_id)
    if not row:
        return None
    if retained is not None:
        return retained
    return dict(row, items=scene_entries(db, scene_id))


def current(db):
    saved = one(db, "SELECT * FROM playback_state WHERE device=?", DEVICE)
    return json.loads(saved["state"]), saved["version"]


def scene_music_ids(scene):
    return {item.get("music_id") for item in scene.get("items", [])} | {scene.get("music_id")}


def music_id(db, value):
    if value is None or value == 0:
        return None
    mid = number(value, 1, 2**53)
    if not one(db, "SELECT 1 FROM music WHERE id=?", mid):
        fail("背景音乐不存在，请重新选择")
    return mid


def bump_catalog(db):
    put(db, "scene_epoch", int(setting(db, "scene_epoch", 0)) + 1)


def music_state(db, scene, previous, command):
    music = previous or dict(
        enabled=bool(scene.get("music_enabled")),
        volume=scene.get("music_volume", 30),
        loop=bool(scene.get("music_loop", 1)),
        override=None,
    )
    if command and command["action"] == "music":
        music = dict(music)
        if "id" in command:
            music["override"] = music_id(db, command["id"])
        for field in ("enabled", "loop"):
            if field in command:
                music[field] = bool(number(command[field], 0, 1))
        if "volume" in command:
            music["volume"] = number(command["volume"], 0, 100)
        if music["enabled"] and not (music["override"] or any(scene_music_ids(scene))):
            fail("请先选择背景音乐")
    return music


def allowed_music(state):
    return scene_music_ids(state["scene"]) | {state.get("music", {}).get("override")}


def operator_music(db):
    ids = allowed_music(current(db)[0])
    standby = int(setting(db, "standby"))
    ids.update(row[0] for row in db.execute("""
        SELECT music_id FROM scenes WHERE enabled=1 AND id<>? AND music_id IS NOT NULL
        UNION SELECT i.music_id FROM scene_items i JOIN scenes s ON s.id=i.scene
        WHERE s.enabled=1 AND s.id<>? AND i.music_id IS NOT NULL""", (standby, standby)))
    return ids


HALL_KINDS = ("cases", "projects", "doctors", "hospital")
# Keep in step with the local catalogue. tests/hall.py checks each section.
HALL_SAMPLES = {"cases": 8, "projects": 12, "doctors": 4, "hospital": 3}
HALL_DEPARTMENTS = ("jaw", "plastic", "aesthetic", "skin")
JAW_GROUPS = ("orthognathic", "maxillofacial", "genioplasty")
# The sample cards follow the approved custom cards, in web/hall/catalog.js order.
SAMPLE_JAW_GROUPS = {
    "cases": (("orthognathic", "genioplasty"), ("maxillofacial",)),
    "projects": (("orthognathic",), ("maxillofacial",), ("maxillofacial",), ("genioplasty",)),
    "doctors": (JAW_GROUPS,),
}
HALL_REGIONS = ("brow", "eyes", "nose", "cheek", "skin", "jaw", "chin")
PROFILE_REGIONS = (*HALL_REGIONS, "body", "neck", "face")
HALL_ROUTES = ("home", *HALL_KINDS, "studio", "model", "close")


def hall_settings(db):
    raw = setting(db, "hall_settings")
    if raw:
        return json.loads(raw)
    return dict(revision=0, enabled=int(setting(db, "hall_initial", 0)), idle=90, camera=0, shortcuts={})


def hall_shortcuts(config):
    """Only the first published card featuring a playing asset owns its deep link."""
    shortcuts = {}
    counts = {kind: 0 for kind in HALL_KINDS}
    for card in config["cards"]:
        kind = card["kind"]
        for media in card["media"]:
            if "id" in media:
                shortcuts.setdefault(str(media["id"]), [kind, counts[kind]])
        counts[kind] += 1
    return shortcuts


def hall_live(db):
    raw = setting(db, "hall_live")
    return json.loads(raw) if raw else dict(**hall_settings(db), samples=list(HALL_KINDS), cards=[])


def hall_media(config):
    ids = {item["id"] for card in config["cards"] for item in card["media"] if "id" in item}
    if config.get("logo"):
        ids.add(config["logo"])
    return ids


@lru_cache(maxsize=256)
def portrait_alpha(filename):
    # Uploads have immutable random filenames, including after a backup restore.
    if not filename.lower().endswith((".png", ".webp")):
        return 0
    try:
        with Image.open(MEDIA / filename) as image:
            if "A" in image.getbands():
                return int(image.getchannel("A").getextrema()[0] < 255)
            return int("transparency" in image.info)
    except (ValueError, OSError, Image.DecompressionBombError):
        return 0


def doctor_profile(raw, filename):
    """Accept plain editorial fields only. No markup, image URLs or supplied diagrams."""
    if not isinstance(raw, dict):
        fail("医生档案格式无效")

    def entries(key, limit):
        values = raw.get(key, [])
        if not isinstance(values, list) or len(values) > limit or not all(isinstance(v, dict) for v in values):
            fail("请检查医生资历或特色项目的条目及数量")
        return values

    def optional(data, key, limit):
        return "" if data.get(key, "") == "" else label(data[key], limit)

    credits = [dict(org=label(row.get("org"), 70), role=optional(row, "role", 32))
               for row in entries("credits", 8)]
    topics = []
    for row in entries("topics", 6):
        if row.get("region") not in PROFILE_REGIONS:
            fail("请选择特色项目的展示部位")
        topics.append(dict(
            region=row["region"], title=label(row.get("title"), 32),
            subtitle=optional(row, "subtitle", 60), body=label(row.get("body"), 400),
            question=optional(row, "question", 80), link=number(row.get("link", 0), 0, 2**31 - 1),
        ))
    return dict(role=optional(raw, "role", 32), position=optional(raw, "position", 48),
                x=number(raw.get("x", 50), 0, 100), y=number(raw.get("y", 0), 0, 100),
                scale=number(raw.get("scale", 100), 70, 150), credits=credits, topics=topics,
                transparent=portrait_alpha(filename))


def hall_public(config):
    """One projection defines ordering for the preview, guide, device and command checks."""
    hidden = {c["ref"] for c in config["cards"] if c.get("hidden")}
    cards = []
    features = []
    for c in config["cards"]:
        if c.get("hidden"):
            continue
        if hidden and "related" in c:
            c = dict(c, related=[ref for ref in c["related"] if ref not in hidden])
        cards.append(c)
        for topic in c.get("profile", {}).get("topics", []):
            region = topic["region"]
            # Editor refs are positive 31-bit integers. Derived refs cannot collide.
            project = dict(
                ref=2**31 + len(features), related=[c["ref"]], department=c["department"],
                kind="projects", title=topic["title"], subtitle=topic["subtitle"],
                body=topic["body"], question=topic["question"],
                feature=dict(region=region, doctor=c["ref"], link=topic["link"]),
                regions=[region] if region in HALL_REGIONS else [],
                media=[dict(kind="image", diagram=region, caption="部位示意")],
            )
            groups = c.get("jaw_groups")
            if groups:
                match = {"chin": "genioplasty", "cheek": "maxillofacial"}.get(region)
                project["jaw_groups"] = [match] if match in groups else groups
            features.append(project)
    return dict(config, cards=cards + features)


def guide_cards(live):
    fields = ("kind", "department", "title", "subtitle", "jaw_groups")
    doctors = {c["ref"]: c["title"] for c in live["cards"] if c.get("profile")}
    for card in live["cards"]:
        item = {k: card[k] for k in fields if k in card}
        prefix = (doctors.get(card.get("feature", {}).get("doctor"))
                  or card.get("profile", {}).get("role"))
        if prefix and prefix not in item["subtitle"]:
            item["subtitle"] = " · ".join(filter(None, (prefix, item["subtitle"])))
        yield item


def hall_open(state):
    hall = state.get("hall", {})
    return hall.get("enabled") and not hall.get("standby") and state["mode"] in ("默认播放", "定时播放")


def hall_available(db, state):
    if not hall_open(state):
        return False
    return not decoder_failed(db, state)


def decoder_failed(db, state):
    # Local decoder failure is separate from the scheduled safety scene.
    last = json.loads(one(db, "SELECT report FROM devices WHERE id=?", DEVICE)[0])
    return last.get("fallback") and last.get("cursor") == state["cursor"]


def guide_detail(live, target, command):
    if target not in HALL_KINDS:
        fail("请选择可展示的资料")
    if number(command.get("revision"), 0, 2**53) != live["revision"]:
        fail("展厅内容已更新，请重新打开导览选择资料", 409)
    cards = [c for c in live["cards"] if c["kind"] == target]
    count = len(cards) + (HALL_SAMPLES[target] if target in live["samples"] else 0)
    detail = number(command.get("detail"), 0, count - 1)
    result = {"detail": detail}
    if "jaw_group" in command:
        group = command["jaw_group"]
        if detail < len(cards):
            allowed = cards[detail].get("jaw_groups", [])
        else:
            samples = SAMPLE_JAW_GROUPS.get(target, ())
            offset = detail - len(cards)
            allowed = samples[offset] if offset < len(samples) else ()
        if group not in allowed:
            fail("该资料与所选子分类不符，请重新选择")
        result["jaw_group"] = group
    return result


def hall_document(db, body, *, publishing=False):
    """Build an allowlisted snapshot. Media links never depend on a folder or client URL."""
    if not isinstance(body, dict):
        fail("展厅配置无效")
    config = dict(
        enabled=number(body.get("enabled"), 0, 1),
        idle=number(body.get("idle"), 30, 600),
        camera=number(body.get("camera"), 0, 1),
        logo=number(body.get("logo", 0), 0, 2**53),
        original=number(body.get("original", 0), 0, 1),
    )
    assets = {}

    def asset(mid):
        if mid not in assets:
            row = one(db, "SELECT name,filename,bytes,kind FROM media WHERE id=? AND enabled=1", mid)
            if row and publishing and config["enabled"]:
                problems = file_issues(MEDIA, row)
                if problems:
                    fail(f"无法发布，{row['name']} {'、'.join(problems)}。请在设备管理中运行播放自检。", 409)
            assets[mid] = row
        return assets[mid]

    if config["logo"] and (not asset(config["logo"]) or asset(config["logo"])["kind"] != "image"):
        fail("请重新选择可用的院标图片")
    cards, samples = body.get("cards"), body.get("samples")
    if not isinstance(samples, list) or any(key not in HALL_KINDS for key in samples):
        fail("内置栏目无效")
    if not isinstance(cards, list) or len(cards) > 130:
        fail("展厅最多 130 张卡片，含 30 个医生档案专用位置")
    config["samples"] = list(dict.fromkeys(samples))
    config["cards"] = []
    by_ref = {}
    for index, raw in enumerate(cards, start=1):
        if not isinstance(raw, dict) or raw.get("kind") not in HALL_KINDS:
            fail("展厅栏目无效")
        kind, department = raw["kind"], raw.get("department")
        if kind != "hospital" and department not in HALL_DEPARTMENTS:
            fail("请选择展示科室")
        ref = number(raw.get("ref", index), 1, 2**31 - 1)
        links = raw.get("related", [])
        if ref in by_ref or not isinstance(links, list) or len(links) > 129:
            fail("请检查展厅卡片编号与关联关系")
        card = dict(
            ref=ref,
            related=list(dict.fromkeys(number(target, 1, 2**31 - 1) for target in links)),
            kind=kind,
            department=department if kind != "hospital" else "",
            title=label(raw.get("title"), 32),
            subtitle=label(raw.get("subtitle"), 60),
            body=label(raw.get("body"), 400),
            question=label(raw["question"], 80) if raw.get("question") else "",
            media=[],
        )
        groups = raw.get("jaw_groups", [])
        if (not isinstance(groups, list) or len(groups) > len(JAW_GROUPS)
                or any(group not in JAW_GROUPS for group in groups)
                or (groups and card["department"] != "jaw")):
            fail("请选择有效的颌面外科子分类")
        if groups:
            card["jaw_groups"] = list(dict.fromkeys(groups))
        if kind == "projects":
            regions = raw.get("regions", [])
            if not isinstance(regions, list) or any(key not in HALL_REGIONS for key in regions):
                fail("请选择有效的项目部位")
            card["regions"] = list(dict.fromkeys(regions))
        files = raw.get("media")
        if not isinstance(files, list) or not 1 <= len(files) <= 12:
            fail("每张展厅卡片需关联 1 至 12 份素材")
        used = set()
        for item in files:
            if not isinstance(item, dict):
                fail("展厅素材无效")
            mid = number(item.get("id"), 1, 2**53)
            row = asset(mid)
            if not row or mid in used:
                fail("请检查展厅素材是否可用或重复")
            used.add(mid)
            caption = label(item["caption"], 24) if item.get("caption") else ""
            card["media"].append(dict(id=mid, kind=row["kind"], caption=caption))
        if kind == "doctors":
            if number(raw.get("hidden", 0), 0, 1):
                card["hidden"] = 1
            if "profile" in raw:
                photo = card["media"][0]
                if photo["kind"] != "image":
                    fail("医生档案的首份素材须为已授权的形象照片")
                card["profile"] = doctor_profile(raw["profile"], asset(photo["id"])["filename"])
        config["cards"].append(card)
        by_ref[ref] = card
    if sum("profile" not in c for c in config["cards"]) > 100:
        fail("普通展厅卡片最多 100 张，另有 30 个医生档案专用位置")
    for card in config["cards"]:
        for topic in card.get("profile", {}).get("topics", []):
            other = by_ref.get(topic["link"])
            if topic["link"] and (not other or other["kind"] != "projects"
                                  or other["department"] != card["department"]):
                fail("特色项目只能关联同科室的项目卡片")
        for link in card["related"]:
            other = by_ref.get(link)
            if (not other or other["kind"] == card["kind"]
                    or other["department"] != card["department"]):
                fail("只可关联同科室的其他栏目卡片")
    return config


def random_order(items, anchor, *, start=False, previous=None):
    """Permute playlist positions, retaining per-occurrence timing and music."""
    order = list(range(len(items)))
    if start:
        order.remove(anchor)
    random.shuffle(order)
    # Avoid an immediate repeat even if the scene intentionally uses one file twice.
    for i, pos in enumerate(order):
        if items[pos]["id"] != items[anchor]["id"]:
            order[0], order[i] = order[i], order[0]
            break
    if start:
        order.insert(0, anchor)
    elif len(order) > 2 and order == previous:
        order[1], order[2] = order[2], order[1]
    return order


def playback_order(db, state, old, command, changed, version):
    """Keep the active order separate from the immutable published scene."""
    action = command.get("action") if command else None
    items = state["scene"]["items"]
    if not changed and old.get("shuffle") and not state["hall"].get("standby"):
        state["shuffle"] = old["shuffle"]
        for key in ("previous_order", "next_order"):
            if key in old:
                state[key] = old[key]
    if action not in ("next", "prev", "replay", "shuffle", "jump"):
        return
    screen = one(db, "SELECT report,seen FROM devices WHERE id=?", DEVICE)
    report = json.loads(screen["report"])
    if report.get("cursor") != state["cursor"]:
        report = {}
    if action == "jump":
        # A queue position, not an arbitrary asset ID. Duplicate items may
        # have different timing and soundtracks. Never target another round.
        if (changed or number(command.get("version"), 0, 2**53) != version
                or number(command.get("cursor"), 0, 2**53) != state["cursor"]
                or report.get("version") != version or time.time() - screen["seen"] >= 7):
            fail("播放队列已更新或大屏未同步，请重新预览后再播放", 409)
        if (state["hall"].get("standby") or report.get("fallback") or report.get("hall")
                or state["scene"]["id"] <= 0 or len(items) < 2):
            fail("当前不能跳播，请先确认大屏已恢复正常轮播", 409)
        target = number(command.get("index"), 0, len(items) - 1)
        slot = number(command.get("slot"), 0, len(items) - 1)
        order = report.get("order") or state.get("shuffle")
        if ((order[slot] if order else slot) != target
                or number(command.get("id"), 1, 2**53) != items[target]["id"]):
            fail("队列顺序或素材已变化，请重新预览后再播放", 409)
        if order:
            if order != state["shuffle"]:
                state.pop("next_order", None)
            state.update(shuffle=order, previous_order=report.get("previous_order"))
        state.update(index=target, cursor=state["cursor"] + 1, paused=False)
        return
    index = report.get("index", state["index"])
    if not items:
        fail("当前没有可播放素材")
    if not 0 <= index < len(items):
        index = state["index"]
    if action == "shuffle":
        enabled = number(command.get("enabled"), 0, 1)
        if number(command.get("cursor"), 0, 2**53) != state["cursor"]:
            fail("播放内容已切换，请刷新后重试", 409)
        if enabled and (state["hall"].get("standby") or len({i["id"] for i in items}) < 2):
            fail("请在含两种以上素材的非待机场景中开启随机播放")
        if bool(enabled) == bool(state.get("shuffle")):
            return
        # No new cursor: keep the current frame, pause, soundtrack and guest session.
        state["index"] = index
        if enabled:
            state["shuffle"] = random_order(items, index, start=True)
        else:
            for key in ("shuffle", "previous_order", "next_order"):
                state.pop(key, None)
        return

    step = {"next": 1, "prev": -1, "replay": 0}[action]
    if state.get("shuffle"):
        order = report.get("order") or state["shuffle"]
        before = report.get("previous_order") if report.get("order") else state.get("previous_order")
        after = state.get("next_order") if order == state["shuffle"] else None
        pos = order.index(index) + step
        if pos == len(order):
            before, order, after = order, after or random_order(items, index, previous=order), None
        elif pos < 0 and before:
            before, order, after = None, before, order
        state.update(shuffle=order, previous_order=before, next_order=after)
        state["index"] = order[pos % len(order)]
    else:
        state["index"] = (index + step) % len(items)
    state["cursor"] += 1
    state["paused"] = False


def resolve(db, command=None, actor="调度"):
    now = time.time()
    old, version = current(db)
    plans = eligible(rows(db, "SELECT * FROM schedules WHERE enabled=1"), datetime.fromtimestamp(now, CST))
    plan_id = plans[0]["id"] if plans else None
    manual = old.get("manual")
    if manual and manual["until"] and now >= manual["until"]:
        manual = None
    action = command["action"] if command else ""
    if action == "auto":
        manual = None
    elif action in ("switch", "insert"):
        minutes = command["minutes"]
        if minutes not in (0, 5, 15, 30, 60):
            fail("接管时间无效")
        manual = {
            "scene": command["id"],
            "insert": action == "insert",
            "until": now + minutes * 60 if minutes else None,
        }
        if action == "insert":
            manual["music_id"] = music_id(db, command.get("music_id"))
    scene_id = plans[0]["scene"] if plans else int(setting(db, "default"))
    mode = ("特殊活动" if plans[0]["special"] else "定时播放") if plans else "默认播放"
    if manual:
        scene_id, mode = manual["scene"], "人工接管"
    if manual and manual["insert"]:
        item = one(db, "SELECT id,name,kind,duration FROM media WHERE id=? AND enabled=1", scene_id)
        scene = dict(
            name="临时插播",
            id=0,
            loop=1,
            muted=1,
            volume=100,
            fit="contain",
            fade=1,
            music_id=manual.get("music_id"),
            music_enabled=bool(manual.get("music_id")),
            items=[dict(item, seconds=10)] if item else [],
        )
    else:
        # A saved edit is a draft until the next explicit switch or scheduled activation.
        keep = (action not in ("auto", "switch", "insert") and old.get("mode") == mode
                and old.get("scene", {}).get("id") == scene_id and (manual or old.get("plan") == plan_id))
        scene = active_scene(db, scene_id, old["scene"] if keep else None)
    if not scene or not scene["items"]:
        if action in ("switch", "insert"):
            fail("场景不可用或没有可播放素材")
        scene = dict(id=-1, name="安全保底", items=[], loop=1, muted=1, volume=0, fit="contain", fade=0)
        mode, manual = "安全保底", None
    changed = (scene != old.get("scene") or action in ("switch", "insert", "auto")
               or mode != old.get("mode") or (not manual and plan_id != old.get("plan")))
    state = dict(
        scene=scene,
        mode=mode,
        manual=manual,
        plan=plan_id,
        master=int(setting(db, "volume", 100)),
        paused=False if changed else old.get("paused", False),
        muted=bool(scene["muted"]) if changed else old.get("muted", True),
        volume=scene["volume"] if changed else old.get("volume", 100),
        music=music_state(db, scene, None if changed else old.get("music"), command),
        cursor=old.get("cursor", 0) + int(changed),
        index=0 if changed else old.get("index", 0),
        hall=hall_settings(db),
    )
    if setting(db, "hall_initial", 0):
        state["hall"]["welcome"] = True
    if scene["id"] == int(setting(db, "standby")):
        state["hall"]["standby"] = True
    playback_order(db, state, old, command, changed, version)
    if action in ("pause", "resume"):
        state["paused"] = action == "pause"
    elif action == "mute":
        state["muted"] = not state["muted"]
    elif action == "volume":
        state["volume"] = number(command.get("volume"), 0, 100)
    elif action == "exhibit":
        if not hall_available(db, state):
            fail("请先启用展厅并恢复常规自动播放", 409)
        target = command.get("target")
        if target not in HALL_ROUTES:
            fail("展厅入口无效")
        # A short-lived cue, never a new playback scene or a camera command.
        state["cue"] = dict(target=target, serial=version + 1, until=now + 15)
        if "detail" in command or "jaw_group" in command:
            state["cue"].update(guide_detail(hall_public(hall_live(db)), target, command))
    elif action and action not in ("switch", "insert", "auto", "music", "shuffle", "next", "prev", "replay", "jump"):
        fail("未知指令")
    if (not command and not changed and old.get("cue") and old.get("hall") == state["hall"]
            and old["cue"]["until"] > now):
        state["cue"] = old["cue"]
    if state != old or command:
        if mode not in ("默认播放", "定时播放") or state["hall"].get("standby") or action == "exhibit":
            lottery.invalidate(db)
        version += 1
        db.execute(
            "UPDATE playback_state SET version=?,state=?,takeover_until=? WHERE device=?",
            (version, json.dumps(state, ensure_ascii=False), manual and manual["until"], DEVICE),
        )
        db.playback_changed = True
        log(db, actor, f"#{version} {action or mode} · {scene['name']}")
    return dict(state, version=version)


async def tick():
    # Plans have minute precision. Only takeovers and guide cues can expire
    # earlier. Recheck the wall clock after sleep, including backward changes.
    with storage.subscribe() as changed:
        due = previous = 0
        while True:
            now = time.time()
            try:
                if now >= due or now < previous or changed.is_set():
                    changed.clear()
                    if now >= due or now < previous:
                        state = await asyncio.to_thread(scheduled)
                    else:
                        state = await asyncio.to_thread(read_schedule)
                    due = next_check(now, state)
                previous = now
                await asyncio.sleep(max(0, min(0.5, due - time.time())))
            except sqlite3.Error:
                logger.exception("Playback scheduler failed")
                due = 0
                await asyncio.sleep(1)


def next_check(now, state):
    deadlines = [(now // 60 + 1) * 60]
    for key in ("manual", "cue"):
        until = (state.get(key) or {}).get("until")
        if until:
            deadlines.append(until)
    return min(deadlines)


def read_schedule():
    with storage.read() as db:
        return current(db)[0]


def scheduled():
    with transaction() as db:
        return resolve(db)


def queue_covers():
    # Upgrade existing libraries without re-uploading photos or republishing the hall.
    try:
        with storage.read() as db:
            for key in ("hall_live", "hall_draft"):
                config = json.loads(setting(db, key, "null"))
                if config:
                    covers.doctors(config["cards"])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, sqlite3.Error):
        # An unreadable old draft must not stop the player or an otherwise valid restore.
        logger.warning("Could not schedule doctor previews")
    covers.pending.put(None)


@asynccontextmanager
async def lifespan(app):
    initialize()
    with storage.online():
        task = asyncio.create_task(tick())
        covers.stop.clear()
        queue_covers()
        worker = threading.Thread(target=covers.run, name="hall-covers")
        worker.start()
        try:
            yield
        finally:
            covers.stop.set()
            covers.pending.put(None)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.to_thread(worker.join)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code)


@app.exception_handler(ArchiveError)
async def archive_error(request, exc):
    return JSONResponse({"error": str(exc)}, 409)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"error": "请求参数或文件无效"}, 422)


@app.exception_handler(sqlite3.Error)
async def database_error(request, exc):
    logger.error("Database failure: %s", exc)
    return JSONResponse({"error": "数据库暂不可用，请稍后重试"}, 503)


@app.middleware("http")
async def security(request, call_next):
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if request.headers.get("x-display") != "1" or (
            origin and origin != str(request.base_url).rstrip("/")
        ):
            return JSONResponse({"error": "来源校验失败"}, 403)
        if request.method == "POST":
            uploading = request.url.path in ("/api/media", "/api/music")
            maximum = LIMIT + 65536 if uploading else (6 if request.url.path == "/api/hall" else 1) * 1024**2
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or int(length) > maximum:
                return JSONResponse({"error": "文件或请求超过大小限制"}, 413)
            if uploading:
                try:
                    await asyncio.to_thread(check_upload, request)
                except HTTPException as exc:
                    return await error(request, exc)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    # WebAssembly is confined to the local vision worker. No inline/eval scripts in the UI.
    camera_worker = request.url.path == "/assets/hall/vision-worker.js"
    wasm_policy = "; script-src 'self' 'wasm-unsafe-eval'" if camera_worker else ""
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        + wasm_policy
    )
    response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
    # Only redistributable application assets may be revalidated with ETags.
    # Keep local branding, all API responses and protected media out of caches.
    public_asset = request.url.path.startswith("/assets/") and not request.url.path.lower().endswith("wordmark.png")
    response.headers["Cache-Control"] = "private, no-cache" if public_asset else "no-store"
    return response


def check_upload(request):
    with storage.read() as db:
        user(db, request, True)


def admin_html(root):
    # The packager copies portable/Player.md to README.md. Use the same
    # first-line release identifier as Update.cmd, even without a network.
    guide = root / "portable" / "Player.md"
    if not guide.is_file():
        guide = root / "README.md"
    template = (root / "web" / "admin.html").read_text(encoding="utf-8")
    try:
        with guide.open(encoding="utf-8-sig") as source:
            version = re.search(r"\bv[0-9]+\.[0-9]+\.[0-9]+\b", source.readline())
    except (OSError, UnicodeError):
        version = None
    return template.replace("光影展厅", f"光影展厅 {version[0]}") if version else template


@app.get("/")
@app.get("/admin")
def admin_page():
    return HTMLResponse(admin_html(ROOT))


@app.get("/display")
def display_page():
    return FileResponse(ROOT / "web" / "display.html")


def number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        fail("数字超出范围")
    return value


def label(value, limit=100):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        fail("请检查名称或文本长度")
    return value.strip()


def password(text, salt=None):
    if not isinstance(text, str) or not 12 <= len(text) <= 128:
        fail("密码须为 12 至 128 个字符")
    salt = salt or secrets.token_hex(16)
    return (
        salt
        + ":"
        + hashlib.scrypt(text.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1, maxmem=67108864).hex()
    )


def session_user(db, token):
    return one(
        db,
        """SELECT u.id,u.name,u.role FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE s.token=? AND s.expires>? AND u.enabled=1""",
        token,
        time.time(),
    )


def user(db, request, admin=False):
    row = session_user(db, digest(request.cookies.get("session", "")))
    if not row:
        fail("请先登录", 401)
    if admin and row["role"] != "admin":
        fail("仅管理员可操作", 403)
    return dict(row)


def device(db, request):
    if not secrets.compare_digest(digest(request.cookies.get("screen", "")), setting(db, "pair", "-")):
        fail("设备未配对", 401)


def local(request):
    if request.client.host not in ("127.0.0.1", "::1"):
        fail("请在播放电脑本机操作", 403)


attempts = {}
attempt_lock = threading.Lock()


def limit_login(ip, now):
    with attempt_lock:
        recent = [t for t in attempts.get(ip, []) if now - t < 60]
        if len(recent) >= 8:
            fail("尝试过多，请一分钟后再试", 429)
        recent.append(now)
        attempts[ip] = recent


def verify_staff(db, name, secret):
    row = one(db, "SELECT * FROM users WHERE name=? AND enabled=1", name)
    if not row or not secrets.compare_digest(
        password(secret, row["password"].split(":")[0]), row["password"]
    ):
        fail("用户名或密码错误", 401)
    return row


@app.get("/api/setup")
def setup():
    with storage.read() as db:
        return {"needed": not one(db, "SELECT 1 FROM users")}


@app.post("/api/login")
def login(request: Request, body: dict):
    ip = request.client.host
    now = time.time()
    limit_login(ip, now)
    name = label(body.get("name"))
    with transaction() as db:
        if not one(db, "SELECT 1 FROM users"):
            local(request)
            if digest(str(body.get("code"))) != setting(db, "setup"):
                fail("初始化码错误", 403)
            db.execute(
                "INSERT INTO users(name,password,role) VALUES(?,?,'admin')",
                (name, password(body.get("password"))),
            )
            db.execute("DELETE FROM system_settings WHERE key='setup'")
        row = verify_staff(db, name, body.get("password"))
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), row["id"], now + 43200))
        log(db, name, "登录")
    (DATA / "setup.txt").unlink(missing_ok=True)
    with attempt_lock:
        attempts.pop(ip, None)
    response = JSONResponse({"ok": True})
    response.set_cookie(
        "session",
        token,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
        max_age=43200,
    )
    return response


@app.post("/api/logout")
def logout(request: Request):
    with transaction() as db:
        db.execute("DELETE FROM sessions WHERE token=?", (digest(request.cookies.get("session", "")),))
    response = JSONResponse({"ok": True})
    response.delete_cookie("session")
    return response


@app.post("/api/pair")
def pair(request: Request, body: dict):
    local(request)
    with storage.read() as db:
        token = str(body.get("code"))
        if digest(token) != setting(db, "pair"):
            fail("配对码错误", 403)
    response = JSONResponse({"ok": True})
    response.set_cookie("screen", token, httponly=True, samesite="strict", max_age=31536000)
    return response


@app.get("/api/status")
def status(request: Request, since: int | None = None):
    with storage.read() as db:
        account = user(db, request)
        data = snapshot(db, account, since)
    return JSONResponse(data)


@app.get("/api/hall")
def hall_admin(request: Request):
    with storage.read() as db:
        user(db, request, True)
        draft = json.loads(setting(db, "hall_draft", "null"))
        if request.query_params.get("preview") == "1":
            return dict(preview=hall_public(draft or hall_live(db)))
        return dict(edit=int(setting(db, "hall_edit", 0)), live=hall_live(db), draft=draft)


@app.post("/api/hall")
def save_hall(request: Request, body: dict):
    with transaction() as db:
        account = user(db, request, True)
        edit = int(setting(db, "hall_edit", 0))
        if number(body.get("edit"), 0, 2**53) != edit:
            fail("另一位管理员已更新展厅，请重新载入", 409)
        action = body.get("action")
        if action == "draft":
            config = hall_document(db, body.get("config"))
            put(db, "hall_draft", json.dumps(config, ensure_ascii=False))
            message = "保存互动展厅草稿"
        elif action == "discard":
            db.execute("DELETE FROM system_settings WHERE key='hall_draft'")
            message = "撤销互动展厅草稿"
        elif action == "publish":
            if body.get("approved") is not True:
                fail("请确认公开展示内容已审核")
            config = hall_document(db, body.get("config"), publishing=True)
            public = hall_public(config)
            if config["enabled"]:
                for kind in HALL_KINDS:
                    if kind not in config["samples"] and not any(c["kind"] == kind for c in public["cards"]):
                        fail("停用内置内容前请补齐对应栏目的展示资料")
            config["revision"] = edit + 1
            put(db, "hall_live", json.dumps(config, ensure_ascii=False))
            settings = {k: config[k] for k in ("revision", "enabled", "camera", "idle", "logo", "original")}
            settings["shortcuts"] = hall_shortcuts(public) if config["enabled"] else {}
            put(db, "hall_settings", json.dumps(settings))
            db.execute("DELETE FROM system_settings WHERE key='hall_draft'")
            message = "发布互动展厅" if config["enabled"] else "关闭互动展厅"
            resolve(db)
        else:
            fail("无效的展厅操作")
        put(db, "hall_edit", edit + 1)
        log(db, account["name"], message)
    if action != "discard":
        covers.doctors(config["cards"])
    return dict(edit=edit + 1)


@app.get("/api/exhibit")
def hall_player(request: Request):
    with storage.read() as db:
        device(db, request)
        if not hall_available(db, current(db)[0]):
            fail("当前未开放互动展厅", 403)
        return hall_public(hall_live(db))


def initialize_letters(db):
    if setting(db, "letters"):
        return
    config = dict(version=1, public=1, enabled=True, falling=True, tapMode=False, skin=1)
    put(db, "letters", json.dumps(config))
    db.executemany(
        """INSERT INTO letters(kind,title,body,author,status,created)
           VALUES(?,?,?,?,'已发布',?)""",
        [
            ("医院寄语", "给陪伴家人的你", "谢谢你抽出时间陪家人来一趟。等候时也记得喝口水，坐下来歇一会儿。需要帮忙时，请告诉我们。",
             "广大医院", time.time()),
            ("员工祝福", "给第一次来院的你", "出门前写下的问题，到了面前一时想不起来也没关系。祝你今天能从容地问完每一个想问的问题。",
             "导诊员工", time.time()),
            ("医院寄语", "给今天到院的你", "欢迎来到广大医院。第一次来，如果找不到路，或是有些问题还没想好，随时可以来前台找我们。慢慢来，我们陪你一起走。",
             "广大医院", time.time()),
        ],
    )


def guest_playable(db):
    state, _ = current(db)
    return (
        state["mode"] in ("默认播放", "定时播放")
        and not state.get("hall", {}).get("standby")
        and not decoder_failed(db, state)
    )


def letter_list(db, config, since=None, *, public=False):
    # Pending messages and private feedback must not invalidate a public screen.
    version = config["public" if public else "version"]
    if since == version:
        return dict(version=version)
    result = dict(version=version, enabled=config["enabled"], falling=config["falling"],
                  tapMode=config["tapMode"], skin=config["skin"])
    if public:
        entries = result["items"] = []
        if not config["enabled"]:
            return result
        query = """SELECT id,kind,title,body,author FROM letters
                   WHERE status='已发布' AND (kind<>'顾客留言' OR consent=1) ORDER BY id DESC"""
    else:
        entries = result["records"] = []
        query = "SELECT id,kind,title,body,author,status,created FROM letters ORDER BY id DESC"
    for row in db.execute(query):
        entry = dict(id=row["id"], data=[row["kind"], row["title"], row["body"], row["author"]])
        if not public:
            entry.update(status=row["status"], created=row["created"])
        entries.append(entry)
    return result


def letter_text(value, maximum):
    text = label(value, maximum)
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", text):
        fail("寄语包含无法显示的字符")
    return text


def save_letter(db, body):
    status = body.get("status")
    fields = body.get("data")
    if not isinstance(fields, list) or len(fields) != 4 or fields[0] not in ("医院寄语", "员工祝福"):
        fail("请选择医院寄语或员工祝福")
    if status not in ("草稿", "已发布"):
        fail("请选择保存草稿或发布")
    kind, title, text, author = fields
    values = (kind, letter_text(title, 20), letter_text(text, 120), letter_text(author, 16), status)
    if body.get("id") is None:
        return db.execute(
            "INSERT INTO letters(kind,title,body,author,status,created) VALUES(?,?,?,?,?,?)",
            (*values, time.time()),
        ).lastrowid
    key = number(body["id"], 1, 2**53)
    result = db.execute(
        """UPDATE letters SET kind=?,title=?,body=?,author=?,status=?
           WHERE id=? AND kind<>'顾客留言' AND (status<>'已发布' OR ?='已发布')""",
        (*values, key, status),
    )
    if result.rowcount != 1:
        fail("仅能编辑院方寄语，已发布的内容请先撤下再转为草稿")
    return key


def moderate_letter(db, body):
    key = number(body.get("id"), 1, 2**53)
    current_row = one(db, "SELECT status FROM letters WHERE id=?", key)
    transitions = {
        "待审核": ("已发布", "未通过"),
        "草稿": ("已发布",),
        "已撤下": ("已发布",),
        "已发布": ("已撤下",),
    }
    status = body.get("status")
    if not current_row or status not in transitions.get(current_row["status"], ()):
        fail("当前寄语不能执行此操作")
    db.execute("UPDATE letters SET status=? WHERE id=?", (status, key))
    return key


def lottery_playable(db):
    if not guest_playable(db):
        return False
    state, version = current(db)
    if (state.get("cue") or {}).get("until", 0) > time.time() and state["cue"].get("target") != "close":
        return False
    screen = one(db, "SELECT seen,report FROM devices WHERE id=?", DEVICE)
    last = json.loads(screen["report"])
    return not (time.time() - screen["seen"] < 7 and last.get("version") == version and last.get("hall"))


@app.get("/api/lottery")
def lottery_admin(request: Request):
    with storage.read() as db:
        return lottery.panel(db, user(db, request), lottery_playable(db))


@app.post("/api/lottery")
def lottery_action(request: Request, body: dict):
    action = body.get("action")
    pins = []
    if action == "cards":
        with storage.read() as db:
            _, qty = lottery.card_batch(db, user(db, request, True), body)
        pins = lottery.prepare_pins(qty)
    with transaction() as db:
        actor = user(db, request)
        if action in ("grant", "revoke", "claim", "correct"):
            response = lottery.operate(db, actor, body, lottery_playable(db))
        elif action in ("cards", "void"):
            response = lottery.issue_cards(db, actor, body, pins)
        else:
            response = lottery.edit(db, actor, body, MEDIA)
        if "error" in response:
            return JSONResponse(response, 409)
        log(db, actor["name"], "红包抽奖 · " + response["notice"])
        return response


@app.get("/api/lottery/records")
def lottery_history(request: Request, event: int, code: int = 0, before: int = 0,
                    pending: bool = False, export: bool = False):
    with storage.read() as db:
        return lottery.receipts(db, user(db, request), event, code, before, pending, export)


@app.get("/api/lottery/display")
def lottery_display(request: Request):
    with storage.read() as db:
        device(db, request)
        return lottery.screen(db, lottery_playable(db))


@app.post("/api/lottery/draw")
def draw_lottery(request: Request, body: dict):
    with transaction() as db:
        device(db, request)
        return lottery.draw(db, body, lottery_playable(db))


@app.post("/api/lottery/release")
def release_lottery(request: Request, body: dict):
    with transaction() as db:
        device(db, request)
        return lottery.release(db, body)


@app.get("/api/lottery/art/{event_id}/{item}")
def lottery_picture(request: Request, event_id: int, item: int):
    with storage.read() as db:
        device(db, request)
        ev = lottery.current_event(db)
        if not (ev and ev["id"] == event_id and ev["status"] == "live" and lottery_playable(db)
                and lottery.settings(db)["enabled"] and any(p["art"] == item for p in ev["config"]["prizes"])):
            fail("本场奖品图片不可用", 403)
        row = one(db, "SELECT filename FROM media WHERE id=? AND kind='image' AND enabled=1", item)
        if not row or not (MEDIA / row["filename"]).is_file():
            fail("奖品图片不可用", 404)
        return FileResponse(MEDIA / row["filename"])


@app.get("/api/letters")
def letters_admin(request: Request, since: int | None = None):
    with storage.read() as db:
        user(db, request, True)
        return letter_list(db, json.loads(setting(db, "letters")), since)


@app.post("/api/letters")
def edit_letters(request: Request, body: dict):
    with transaction() as db:
        actor = user(db, request, True)
        config = json.loads(setting(db, "letters"))
        action = body.get("action")
        version = number(body.get("version"), 1, 2**53)
        # A lost response can leave the editor with the version before its own
        # insert. Match the original submission before testing that version.
        receipt = None
        if "requestId" in body:
            token = body["requestId"]
            if (action != "save" or body.get("id") is not None or not isinstance(token, str)
                    or not re.fullmatch(r"[\w-]{16,80}", token, re.ASCII)):
                fail("请检查新增寄语的提交编号")
            receipt = f"letter_create:{actor['id']}:{token}"
            signature = digest(json.dumps([body.get("status"), body.get("data")]))
            saved = setting(db, receipt)
            if saved is not None:
                if saved != signature:
                    fail("这次新增的寄语已保存，请关闭窗口后在列表中核对或编辑。", 409)
                return letter_list(db, config)
        if version != config["version"]:
            fail("寄语列表已更新，请核对后重新提交", 409)
        if action == "settings":
            for key in ("enabled", "falling", "tapMode"):
                if type(body.get(key)) is not bool:
                    fail("请检查寄语开关")
                config[key] = body[key]
            config["skin"] = number(body.get("skin"), 0, 3)
            log(db, actor["name"], "更新寄语设置")
        elif action in ("save", "status"):
            key = save_letter(db, body) if action == "save" else moderate_letter(db, body)
            if receipt:
                put(db, receipt, signature)
            log(db, actor["name"], f"寄语 #{key} · {body['status']}")
        else:
            fail("未知寄语操作")
        config["version"] += 1
        if action == "settings" or body["status"] in ("已发布", "已撤下"):
            config["public"] += 1
        put(db, "letters", json.dumps(config))
        return letter_list(db, config)


@app.get("/api/letters/display")
def letters_display(request: Request, since: int | None = None):
    with storage.read() as db:
        device(db, request)
        if not guest_playable(db):
            return dict(version=0, enabled=False, items=[])
        return letter_list(db, json.loads(setting(db, "letters")), since, public=True)


@app.post("/api/letters/submit")
def submit_letter(request: Request, body: dict):
    with transaction() as db:
        device(db, request)
        config = json.loads(setting(db, "letters"))
        if not config["enabled"] or not guest_playable(db):
            fail("当前未开放寄语", 403)
        request_id, consent = body.get("requestId"), body.get("consent")
        if (set(body) != {"text", "consent", "requestId"} or type(consent) is not bool
                or not isinstance(request_id, str) or not re.fullmatch(r"[\w-]{16,80}", request_id, re.ASCII)):
            fail("请检查留言内容和公开意愿")
        text = letter_text(body["text"], 120)
        saved = one(db, "SELECT body,consent FROM letters WHERE request_id=?", request_id)
        if saved:
            if (saved["body"], saved["consent"]) != (text, consent):
                fail("留言编号已使用，请重新提交", 409)
            return {"ok": True}
        now = time.time()
        recent = one(db, "SELECT count(*) FROM letters WHERE kind='顾客留言' AND created>?", now - 60)
        if recent[0] >= 12:
            fail("提交过于频繁，请稍后再试", 429)
        db.execute(
            """INSERT INTO letters(kind,title,body,author,status,created,request_id,consent)
               VALUES('顾客留言','写给广大医院',?,'一位到院顾客',?,?,?,?)""",
            (text, "待审核" if consent else "仅院内查看", now, request_id, consent),
        )
        config["version"] += 1
        put(db, "letters", json.dumps(config))
    return {"ok": True}


@app.get("/api/guide")
def guide_index(request: Request):
    """An operator can find public cards without access to drafts or the media library."""
    with storage.read() as db:
        user(db, request)
        if not hall_available(db, current(db)[0]):
            fail("请先启用展厅并恢复常规自动播放", 409)
        live = hall_public(hall_live(db))
        return dict(
            revision=live["revision"],
            samples=live["samples"],
            cards=list(guide_cards(live)),
        )


def snapshot(db, account, since=None):
    # The report can advance many times without a change to the published scene.
    version = one(db, "SELECT version FROM playback_state WHERE device=?", DEVICE)[0]
    state = None if since == version else dict(current(db)[0], version=version)
    screen = dict(one(db, "SELECT * FROM devices WHERE id=?", DEVICE))
    screen["report"] = json.loads(screen["report"])
    screen["online"] = time.time() - screen["seen"] < 7
    return dict(account=account, state=state, version=version, screen=screen, now=time.time(),
                lottery_staff=lottery.permitted(db, account),
                scene_epoch=int(setting(db, "scene_epoch", 0)))


def usage_map(db, state, only=None):
    draft = json.loads(setting(db, "hall_draft", "null"))
    uses = references(db, state, hall_live(db), draft, only)
    if not only or only[0] == "media":
        for row in db.execute("SELECT config FROM lottery_events WHERE status<>'ended'"):
            config = json.loads(row["config"])
            for prize in config["prizes"]:
                key = ("media", prize["art"])
                if isinstance(prize["art"], int) and (not only or key == only):
                    uses.setdefault(key, []).append("红包抽奖 · " + config["name"])
    return uses


@app.get("/api/diagnostics")
def diagnostics(request: Request):
    with storage.read() as db:
        account = user(db, request, True)
        data = snapshot(db, account)
        inventory = rows(db, """SELECT 'media' AS area,id,name,filename,bytes,enabled FROM media
            UNION ALL SELECT 'music',id,name,filename,bytes,1 FROM music""")
        uses = usage_map(db, data["state"])
    return JSONResponse(preflight(MEDIA, data, inventory, uses, shutil.disk_usage(DATA).free, QUOTA))


@app.get("/api/admin-code")
def admin_code(request: Request):
    with storage.read() as db:
        user(db, request, True)
    address = getattr(request.app.state, "admin_address", None)
    if not address:
        fail("当前仅本机可访问", 409)
    from qrcodegen import QrCode

    qr = QrCode.encode_text(address, QrCode.Ecc.MEDIUM)
    side = qr.get_size() + 8
    pixels = bytes(0 if qr.get_module(x - 4, y - 4) else 255
                   for y in range(side) for x in range(side))
    code = Image.frombytes("L", (side, side), pixels)
    buffer = BytesIO()
    code.resize((side * 10, side * 10), Image.Resampling.NEAREST).save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png")


@app.get("/api/usage/{kind}/{item}")
def usage(kind: str, item: int, request: Request):
    with storage.read() as db:
        user(db, request, True)
        if kind not in ("media", "music") or not one(db, f"SELECT 1 FROM {kind} WHERE id=?", item):
            fail("素材不存在", 404)
        key = (kind, item)
        return {"refs": usage_map(db, current(db)[0], key).get(key, [])}


def plan_revision(row):
    # Compare only stored fields, not independently changing conflicts.
    return digest(json.dumps(dict(row), sort_keys=True))


def checked_plan(db, plan_id, revision):
    row = one(db, "SELECT * FROM schedules WHERE id=?", plan_id)
    if not row or revision != plan_revision(row):
        fail("计划已更新或删除，请重新打开播放计划后再操作", 409)
    return row


@app.get("/api/catalog")
def catalog(request: Request, view: str = "all"):
    with storage.read() as db:
        account = user(db, request)
        if view not in ("all", "dashboard", "media", "scenes", "plans", "devices", "settings", "logs", "music", "hall"):
            fail("目录视图无效")
        operator = account["role"] == "operator"
        if operator and view not in ("all", "dashboard"):
            fail("仅管理员可操作", 403)
        result = dict(scene_epoch=int(setting(db, "scene_epoch", 0)))
        if view in ("all", "dashboard", "scenes", "plans", "settings"):
            result.update(default=int(setting(db, "default")), standby=int(setting(db, "standby")))
            if view == "scenes":
                result["scenes"] = scene_directory(db)
            elif view in ("plans", "settings"):
                result["scenes"] = rows(db, "SELECT id,name,enabled,loop FROM scenes ORDER BY id")
            else:
                result["scenes"] = scenes(db, summary=view == "dashboard", operator=operator)
        if view in ("all", "dashboard", "music", "media"):
            result["music"] = rows(db, "SELECT id,name,bytes,duration,created FROM music ORDER BY id DESC")
            if operator:
                tracks = operator_music(db)
                result["music"] = [track for track in result["music"] if track["id"] in tracks]
        if not operator:
            result["limit"] = LIMIT
            if view == "devices":
                result["admin_address"] = getattr(request.app.state, "admin_address", None)
            if view in ("all", "plans"):
                result["plans"] = rows(db, "SELECT * FROM schedules ORDER BY special DESC,priority DESC,id")
            if view in ("all", "media", "hall"):
                result["media"] = rows(db, "SELECT * FROM media ORDER BY id DESC")
            if view in ("all", "settings"):
                result.update(users=rows(db, "SELECT id,name,enabled,role FROM users"),
                              quota=QUOTA, free=shutil.disk_usage(DATA).free,
                              used=one(db, "SELECT coalesce(sum(bytes),0) FROM "
                                       "(SELECT bytes FROM media UNION ALL SELECT bytes FROM music)")[0])
            if view in ("all", "logs"):
                result["logs"] = rows(db, "SELECT * FROM operation_logs ORDER BY id DESC LIMIT 200")
    # CPU work and encoding do not need to pin an open SQLite snapshot.
    if "plans" in result:
        for plan in result["plans"]:
            plan["revision"] = plan_revision(plan)
        annotate_conflicts(result["plans"])
    return JSONResponse(result)


@app.get("/api/scenes/{item}")
def scene_detail(item: int, request: Request, revision: int = 0, preview: bool = False):
    with storage.read() as db:
        user(db, request, True)
        content = {"scene": None}
        if item:
            scene = one(db, "SELECT * FROM scenes WHERE id=?", item)
            if not scene or scene["revision"] != revision:
                fail("场景已被修改，请刷新列表后重新选择", 409)
            content["scene"] = dict(scene, items=scene_entries(db, item))
        if not preview:
            content["media"] = rows(db, """SELECT id,name,category,tags,kind,duration,enabled
                FROM media WHERE enabled=1 ORDER BY id DESC""")
            content["music"] = rows(db, "SELECT id,name FROM music ORDER BY id DESC")
    return JSONResponse(content)


@app.get("/api/agenda")
def agenda(request: Request, day: str):
    with storage.read() as db:
        user(db, request, True)
        try:
            selected = date.fromisoformat(day)
        except ValueError:
            fail("请选择有效的日期")
        if selected.isoformat() != day:
            fail("请选择有效的日期")
        plans = rows(db, "SELECT * FROM schedules WHERE enabled=1")
        scenes_by_id = rows(db, "SELECT id,name FROM scenes WHERE enabled=1")
        default = int(setting(db, "default"))
    spans = day_schedule(plans, selected)
    visible = {pid for span in spans for pid in span["plans"]}
    return dict(day=day, default=default, spans=spans, scenes=scenes_by_id,
                plans=[{key: p[key] for key in ("id", "name", "scene", "special", "priority")}
                       for p in plans if p["id"] in visible])


def check_scene_switch(db, body):
    scene = one(db, "SELECT revision FROM scenes WHERE id=? AND enabled=1", body["id"])
    standby = body["id"] == int(setting(db, "standby"))
    if (not scene or type(body.get("revision")) is not int or body["revision"] != scene["revision"]
            or (body.get("confirm") is True) != standby):
        fail("场景或待机设置已更新，请核对最新场景后再切换", 409)


def picker_staff(db, request):
    account = session_user(db, digest(request.cookies.get("session", "")))
    if account:
        return account
    # The short-lived kiosk ticket cannot authenticate a management session.
    return session_user(db, "picker:" + digest(request.cookies.get("picker", "")))


@app.get("/api/scene-picker")
def scene_picker(request: Request):
    local(request)
    with storage.read() as db:
        device(db, request)
        return dict(
            scenes=rows(db, "SELECT id,name,revision FROM scenes WHERE enabled=1 AND id<>? ORDER BY id",
                        int(setting(db, "standby"))),
            unlocked=bool(picker_staff(db, request)),
            version=current(db)[1],
        )


@app.post("/api/scene-picker")
def choose_scene(request: Request, body: dict):
    local(request)
    with transaction() as db:
        device(db, request)
        account = picker_staff(db, request)
        ticket = None
        if not account:
            if "name" not in body:
                fail("请先验证工作人员身份", 401)
            now = time.time()
            limit_login(request.client.host, now)
            account = verify_staff(db, label(body["name"]), body.get("password"))
            with attempt_lock:
                attempts.pop(request.client.host, None)
            ticket = secrets.token_urlsafe(32)
        state = resolve(db)
        if number(body.get("version"), 0, 2**53) != state["version"]:
            fail("播放状态已更新，请重新选择场景", 409)
        if body.get("action") == "switch":
            command = dict(action="switch", id=number(body.get("id"), 1, 2**53),
                           revision=body.get("revision"), minutes=15)
            check_scene_switch(db, command)
        elif body.get("action") == "auto" and state["manual"]:
            command = dict(action="auto")
        else:
            fail("请选择播放场景或恢复自动")
        result = resolve(db, command, account["name"])
        response = JSONResponse(result)
        if ticket:
            db.execute("DELETE FROM sessions WHERE expires<?", (now,))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", ("picker:" + digest(ticket), account["id"], now + 60))
            response.set_cookie("picker", ticket, path="/api/scene-picker", httponly=True,
                                samesite="strict", secure=request.url.scheme == "https", max_age=60)
        return response


@app.post("/api/control")
def control(request: Request, body: dict):
    with transaction() as db:
        account = user(db, request, body.get("action") == "insert")
        if not isinstance(body.get("action"), str):
            fail("未知指令")
        if body.get("action") == "switch" and body.get("id") == int(setting(db, "standby")):
            if account["role"] != "admin" or body.get("confirm") is not True:
                fail("待机须由管理员确认", 403)
        if body.get("action") in ("insert", "switch"):
            number(body.get("id"), 1, 2**53)
            number(body.get("minutes"), 0, 60)
        # Browsers must identify the scene shown. Existing local scripts
        # without a browser Origin may still address the latest version by ID.
        if body["action"] == "switch" and ("revision" in body or request.headers.get("origin")):
            check_scene_switch(db, body)
        if body["action"] == "music" and "id" in body and account["role"] != "admin":
            number(body["id"], 0, 2**53)
            approved = operator_music(db)
            if body["id"] and body["id"] not in approved:
                fail("播控员只能使用已启用场景的音乐", 403)
        state = resolve(db, body, account["name"])
        seen = one(db, "SELECT seen FROM devices WHERE id=?", DEVICE)[0]
        return {"version": state["version"], "online": time.time() - seen < 7}


@app.get("/api/screen")
def screen(request: Request):
    state, version = read_screen(request)
    return JSONResponse(dict(state, version=version))


@app.get("/api/events")
def events(request: Request):
    with storage.read() as db:
        device(db, request)

    async def stream():
        last = -1
        with storage.subscribe() as ready:
            while not await request.is_disconnected():
                ready.clear()
                try:
                    state, version = await asyncio.to_thread(read_screen, request)
                except HTTPException:
                    return
                if version != last:
                    yield "data: " + json.dumps(dict(state, version=version), ensure_ascii=False) + "\n\n"
                    last = version
                else:
                    yield ": alive\n\n"
                try:
                    await asyncio.wait_for(ready.wait(), timeout=10)
                except TimeoutError:
                    pass

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


def read_screen(request):
    with storage.read() as db:
        device(db, request)
        state, version = current(db)
    # A reconnect can land just before the next scheduler tick.
    until = (state.get("manual") or {}).get("until")
    if until and until <= time.time():
        with transaction() as db:
            device(db, request)
            state = resolve(db)
            version = state.pop("version")
    if state.get("cue") and state["cue"]["until"] <= time.time():
        state.pop("cue")
    return state, version


@app.post("/api/report")
def report(request: Request, body: dict):
    with transaction() as db:
        device(db, request)
        state, version = current(db)
        previous = json.loads(one(db, "SELECT report FROM devices WHERE id=?", DEVICE)[0])
        if type(body.get("version")) is not int or body["version"] != version:
            return {"accepted": False}
        index = number(body.get("index"), 0, 100000)
        for field in ("position", "duration"):
            value = body.get(field, 0)
            if type(value) not in (int, float) or not 0 <= value <= 1e9 or not math.isfinite(value):
                fail("进度数据无效")
        items = state["scene"]["items"]
        if body.get("fallback") is not True and (
            index >= len(items) or type(body.get("id")) is not int or items[index]["id"] != body["id"]
        ):
            fail("素材与播放指令不符")
        music = body.get("music", {})
        if not isinstance(music, dict) or (music.get("id") is not None and
                number(music["id"], 1, 2**53) not in allowed_music(state)):
            fail("背景音乐与播放指令不符")
        if music.get("playing") and not (state["music"]["enabled"] and music.get("id")):
            fail("背景音乐回报与开关状态不符")
        hall = body.get("hall", "")
        fallback = body.get("fallback") is True
        if fallback and (hall or not body.get("error") or body.get("id") is not None):
            fail("保底状态与当前画面不符")
        if hall and (not hall_open(state) or hall not in (*HALL_ROUTES[:-1], "list", "mirror", "light", "browse", "find")):
            fail("展厅状态与当前指令不符")
        status = dict(
            version=version,
            hall=hall or "",
            fallback=fallback,
            cursor=state["cursor"],
            index=index,
            id=body.get("id"),
            scene=state["scene"]["name"],
            mode=state["mode"],
            paused=state["paused"],
            ended=body.get("ended") is True and not state["scene"]["loop"],
            error=str(body.get("error", ""))[:200],
            position=float(body.get("position", 0)),
            duration=float(body.get("duration", 0)),
            muted=bool(body.get("muted")),
            music=dict(id=music.get("id"), playing=music.get("playing") is True,
                       error=str(music.get("error", ""))[:160]),
        )
        if (hall and not previous.get("hall")) or (fallback and not previous.get("fallback")):
            lottery.invalidate(db)
        packet = body.get("lottery")
        if isinstance(packet, dict) and not fallback and not hall and packet.get("stage") in (
                "entry", "choice", "seal", "drawing", "result", "rules", "waiting"):
            status["lottery"] = dict(stage=packet["stage"], id=number(packet.get("id"), 1, 2**53),
                                     revision=number(packet.get("revision"), 1, 2**53))
        if state.get("shuffle"):
            order = body.get("order")
            if (not isinstance(order, list) or len(order) != len(items)
                    or any(type(pos) is not int for pos in order) or set(order) != set(range(len(items)))):
                fail("随机播放顺序无效，请刷新播放端")
            status["order"] = order
            if previous.get("cursor") == state["cursor"] and previous.get("order"):
                status["previous_order"] = (
                    previous.get("previous_order") if previous["order"] == order else previous["order"]
                )
            else:
                status["previous_order"] = state.get("previous_order")
        if previous.get("version") != version or previous.get("error") != status["error"]:
            log(db, "展厅主屏", f"#{version} " + (status["error"] or "已执行 · " + status["scene"]))
        if status["music"]["error"] and previous.get("music", {}).get("error") != status["music"]["error"]:
            log(db, "展厅主屏", f"#{version} " + status["music"]["error"])
        # A cue is a one-off action. Retire it on the first matching acknowledgement
        # without changing the playback version or restarting the timeline.
        if state.get("cue") and body.get("cue") == state["cue"]["serial"]:
            del state["cue"]
            db.execute("UPDATE playback_state SET state=? WHERE device=?", (json.dumps(state), DEVICE))
        db.execute("UPDATE devices SET seen=?,report=? WHERE id=?", (time.time(), json.dumps(status), DEVICE))
        return {"accepted": True}


@app.get("/media/{item}")
@app.get("/thumb/{item}")
def content(item: int, request: Request):
    thumb = request.url.path.startswith("/thumb/")
    with storage.read() as db:
        account = session_user(db, digest(request.cookies["session"])) if request.cookies.get("session") else None
        if not account:
            device(db, request)
        row = one(db, "SELECT filename FROM media WHERE id=?", item)
        if not row:
            fail("素材不存在", 404)
        if not account or account["role"] != "admin":
            state = current(db)[0]
            branding = state.get("hall", {})
            is_logo = branding.get("enabled") and branding.get("logo") == item
            playing = any(i["id"] == item for i in state["scene"]["items"])
            if account and not is_logo:
                # A saved edit must not break preview of the still-playing snapshot.
                if not (playing and not branding.get("standby")) and not one(
                    db,
                    """SELECT 1 FROM scene_items i JOIN scenes s ON s.id=i.scene
                    WHERE i.media=? AND s.enabled=1 AND s.id<>?""",
                    item, int(setting(db, "standby")),
                ):
                    fail("权限不足", 403)
            elif not account and not (is_logo or playing):
                # Every published card asset has a shortcut. Older snapshots
                # without the index still use the published document.
                index = branding.get("shortcuts")
                if not hall_available(db, state) or not (
                    str(item) in index if index else item in hall_media(hall_public(hall_live(db)))
                ):
                    fail("未授权素材", 403)
        file = MEDIA / (row["filename"] + (".thumb.jpg" if thumb else ""))
        if thumb and request.query_params.get("cover") == "1":
            cover = MEDIA / (row["filename"] + SUFFIX)
            if available(cover):
                file = cover
        if not file.is_file():
            fail("文件缺失", 404)
        # Same authorization as the source, including hidden drafts and takeover.
        # Never block playback on a conversion during the first background scan.
        suffix = PORTRAITS.get(request.query_params.get("doctor"))
        if not thumb and suffix:
            view = MEDIA / (row["filename"] + suffix)
            if available(view):
                return FileResponse(view, media_type="image/webp")
    return FileResponse(file, media_type="image/jpeg" if thumb else None)


AUDIO_TYPES = {
    ".mp3": ("audio/mpeg", {"mp3", "mp3float"}),
    ".wav": ("audio/wav", {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "pcm_u8"}),
    ".m4a": ("audio/mp4", {"aac"}),
    ".ogg": ("audio/ogg", {"vorbis", "opus"}),
}


@app.get("/music/{item}")
def audio_content(item: int, request: Request):
    with storage.read() as db:
        try:
            account = user(db, request)
            limited = account["role"] != "admin"
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
            device(db, request)
            limited = True
        if limited and item not in allowed_music(current(db)[0]):
            fail("未授权背景音乐", 403)
        row = one(db, "SELECT filename FROM music WHERE id=?", item)
        if not row or not (MEDIA / row[0]).is_file():
            fail("音乐文件缺失", 404)
        path = MEDIA / row[0]
    return FileResponse(path, media_type=AUDIO_TYPES[path.suffix][0])


def inspect_audio(path, suffix, mime):
    expected, codecs = AUDIO_TYPES[suffix]
    aliases = {".wav": "audio/x-wav", ".m4a": "audio/x-m4a"}
    if not mime or mime not in {expected, "application/octet-stream", aliases.get(suffix)}:
        fail("文件类型与音乐格式不符")
    with av.open(str(path)) as audio:
        if not audio.streams.audio or audio.streams.video or not audio.duration or audio.duration <= 0:
            fail("请上传独立音频文件")
        stream = audio.streams.audio[0]
        if stream.codec_context.name not in codecs:
            fail("音频编码不兼容，请导出为 MP3 或 WAV")
        next(audio.decode(stream))
        return audio.duration / 1000000


def inspect_media(path, suffix, mime):
    formats = {".jpeg": "JPEG", ".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    image_types = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
    if suffix == ".mp4" and mime == "video/mp4":
        with path.open("rb") as stream_file:
            if stream_file.read(8)[4:8] != b"ftyp":
                fail("请上传标准 MP4 文件")
        with av.open(str(path), format="mp4") as video:
            if not video.streams.video or not video.duration:
                fail("视频缺少画面或时长")
            stream = video.streams.video[0]
            if stream.codec_context.name != "h264" or any(
                a.codec_context.name != "aac" for a in video.streams.audio
            ):
                fail("请导出为 MP4 H.264 + AAC")
            width, height = stream.width, stream.height
            if max(width, height) > 4096 or min(width, height) < 1:
                fail("视频尺寸须在 4096 像素以内")
            frame = next(video.decode(stream))
            image = frame.to_image()
            duration = video.duration / 1000000
            kind = "video"
    elif suffix in formats and mime == image_types[formats[suffix]]:
        with Image.open(path) as source:
            if (
                source.format != formats[suffix]
                or max(source.size) > 8192
                or source.width * source.height > 34000000
            ):
                fail("图片格式或尺寸不符")
            source.verify()
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            width, height = image.size
        duration, kind = None, "image"
    else:
        fail("仅支持 JPG、PNG、WebP 和 MP4")
    image.thumbnail((480, 270))
    image.save(str(path) + ".thumb.jpg")
    return kind, width, height, duration


def folder_name(value):
    if not isinstance(value, str) or len(value.strip()) > 60:
        fail("文件夹名称最多 60 个字符")
    return value.strip()


def _doctor_photo(db, bundle, entry, dest, category):
    suffix = dest.suffix
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    with bundle.open(entry["photo"]) as src, dest.open("xb") as out:
        shutil.copyfileobj(src, out)
    kind, width, height, _ = inspect_media(dest, suffix, mime[suffix])
    with dest.with_name(dest.name + SUFFIX).open("xb") as out:
        out.write(render_cover(dest, kind))
    return db.execute(
        """INSERT INTO media(filename,name,kind,bytes,width,height,created,category)
        VALUES(?,?,?,?,?,?,?,?)""",
        (dest.name, label(entry["title"], 32) + "_形象照" + suffix, kind, dest.stat().st_size,
         width, height, time.time(), category),
    ).lastrowid


def import_doctor_pack(pack_path, journal_path):
    """Offline worker only. The player must be backed up and stopped. No remote import API."""
    if not DB.is_file() or not MEDIA.is_dir() or MEDIA.resolve() != MEDIA or (DATA / "server.pid").exists():
        raise RuntimeError("请先停止所选播放器，核实其数据及素材目录。")
    with zipfile.ZipFile(pack_path) as bundle, ExitStack() as rollback:
        with transaction() as db:
            _append_doctors(db, bundle, Path(journal_path), rollback)
        # Keep cleanup armed through SQLite COMMIT, including disk-full failures.
        rollback.pop_all()


def _append_doctors(db, bundle, journal_path, rollback):
    if setting(db, "hall_doctors_v1"):
        with journal_path.open("x", encoding="utf8") as stream:
            stream.write("[]")
        return
    if bundle.getinfo("profiles.json").file_size > 4 * 1024**2:
        raise RuntimeError("医生资料清单过大。")
    package = json.loads(bundle.read("profiles.json"))
    entries = package["doctors"]
    if (package.get("version") != 1 or not isinstance(entries, list) or not 1 <= len(entries) <= 100
            or len({d["title"].strip() for d in entries}) != len(entries)):
        raise RuntimeError("医生资料包格式错误或姓名重复。")
    live = hall_live(db)
    draft = json.loads(setting(db, "hall_draft", "null")) or live
    # A deliberate omission from an existing draft is respected as well.
    known = {c["title"].strip() for doc in (live, draft) for c in doc["cards"] if c["kind"] == "doctors"}
    pending = [d for d in entries if d["title"].strip() not in known]
    if len(draft["cards"]) + len(pending) > 130:
        raise RuntimeError("展厅剩余的医生档案位置不足，原有资料未改动。")
    paths, records = [], []
    size = 0
    for entry in pending:
        photo = entry["photo"]
        if not re.fullmatch(r"[0-9]+\.(png|jpe?g|webp)", photo) or not 0 < bundle.getinfo(photo).file_size <= LIMIT:
            raise RuntimeError("医生单人照格式或大小无效。")
        size += bundle.getinfo(photo).file_size
        dest = MEDIA / (secrets.token_hex(20) + Path(photo).suffix)
        paths.extend(dest.with_name(dest.name + suffix) for suffix in ("", ".thumb.jpg", SUFFIX))
        records.append((entry, dest))
    used = one(db, "SELECT coalesce(sum(bytes),0) FROM (SELECT bytes FROM media UNION ALL SELECT bytes FROM music)")[0]
    if size and (size + used > QUOTA or shutil.disk_usage(DATA).free < size + 512 * 1024**2):
        raise RuntimeError("请检查原播放器的素材配额和剩余磁盘空间。")
    if any(os.path.lexists(path) or path.resolve() != path for path in paths):
        raise RuntimeError("检测到目标文件冲突。")
    with journal_path.open("x", encoding="utf8") as stream:
        json.dump([p.relative_to(DATA).as_posix() for p in paths], stream)
        stream.flush()
        os.fsync(stream.fileno())
    for p in paths:
        rollback.callback(p.unlink, missing_ok=True)
    categories = {r[0] for r in db.execute("SELECT DISTINCT category FROM media")}
    category, counter = "展厅医生", 1
    while category in categories:
        counter += 1
        category = f"展厅医生 {counter}"
    refs = {c.get("ref", i) for i, c in enumerate(draft["cards"], 1)}
    free = (i for i in range(1, 2**31) if i not in refs)
    incoming = []
    for entry, dest in records:
        mid = _doctor_photo(db, bundle, entry, dest, category)
        incoming.append(dict(entry, ref=next(free), kind="doctors", hidden=0, related=[],
                             media=[dict(id=mid, caption="形象照")]))
    if incoming:
        # Validate newly installed cards only. Preserve every existing draft field and order.
        block = hall_document(db, dict(draft, cards=incoming))
        if any("profile" not in card for card in block["cards"]):
            raise RuntimeError("医生档案缺少详情。")
        draft["cards"].extend(block["cards"])
        draft["samples"] = [s for s in draft["samples"] if s != "doctors"]
        put(db, "hall_draft", json.dumps(draft, ensure_ascii=False))
        put(db, "hall_edit", int(setting(db, "hall_edit", 0)) + 1)
    put(db, "hall_doctors_v1", len(incoming))


def upload_receipt(db, owner, key, signature=None):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{32}", key):
        fail("上传标识无效")
    row = one(db, """SELECT * FROM upload_receipts
        WHERE owner=? AND request_id=? AND created>=?""", owner, key, time.time() - RECEIPT_TTL)
    if not row:
        return None
    if signature is not None and signature != row["signature"]:
        fail("上传内容已改变，请重新选择文件", 409)
    table = "music" if row["resource"] == "music" else "media"
    if not one(db, f"SELECT 1 FROM {table} WHERE id=?", row["item"]):
        fail("文件已上传后被移除，请核对素材库", 409)
    return {"id": row["item"], "resource": table}


@app.post("/api/uploads/receipt")
def receipt(request: Request, body: dict):
    with storage.read() as db:
        actor = user(db, request, True)
        return {"saved": upload_receipt(db, actor["id"], body.get("key"))}


@app.post("/api/music")
@app.post("/api/media")
def upload(request: Request, file: UploadFile, category: str = Form("")):
    with storage.read() as db:
        account = user(db, request, True)
    key = request.headers.get("x-upload-id")
    if key is not None and not re.fullmatch("[0-9a-f]{32}", key):
        fail("上传标识无效")
    name = label(file.filename, 180)
    category = folder_name(category)
    suffix = Path(name).suffix.lower()
    is_music = request.url.path == "/api/music"
    resource = "music" if is_music else "media"
    if is_music and suffix not in AUDIO_TYPES:
        fail("请选择 MP3、WAV、M4A 或 OGG 文件")
    if any(ch in name for ch in "/\\:") or not file.size or file.size > LIMIT:
        fail("文件名或大小不符合限制")
    target = MEDIA / (secrets.token_hex(20) + suffix)
    temp = MEDIA / (target.name + ".part")
    preview = Path(str(temp) + ".thumb.jpg")
    try:
        signature = hashlib.sha256(json.dumps([resource, name, category]).encode()) if key else None
        with temp.open("xb") as out:
            for chunk in iter(lambda: file.file.read(1024 * 1024), b""):
                out.write(chunk)
                if signature:
                    signature.update(chunk)
        try:
            if is_music:
                duration = inspect_audio(temp, suffix, file.content_type)
            else:
                kind, width, height, duration = inspect_media(temp, suffix, file.content_type)
        except (
            OSError,
            ValueError,
            StopIteration,
            Image.DecompressionBombError,
            av.FFmpegError,
            SyntaxError,
        ):
            fail("音乐无法解码，请重新导出为 MP3 或 WAV" if is_music else "文件无法解码，请重新导出图片或 MP4 H.264 + AAC")
        with transaction() as db:
            actor = user(db, request, True)
            if actor["id"] != account["id"]:
                fail("登录状态已变化，请重新选择文件", 401)
            if key:
                existing = upload_receipt(db, actor["id"], key, signature.hexdigest())
                if existing:
                    return {"id": existing["id"]}
            if (
                one(db, "SELECT coalesce(sum(bytes),0) FROM (SELECT bytes FROM media UNION ALL SELECT bytes FROM music)")[0] + file.size > QUOTA
                or shutil.disk_usage(DATA).free < 512 * 1024**2
            ):
                fail("存储空间不足")
            temp.replace(target)
            if is_music:
                item = db.execute(
                    "INSERT INTO music(filename,name,bytes,duration,created) VALUES(?,?,?,?,?)",
                    (target.name, name, file.size, duration, time.time()),
                ).lastrowid
                log(db, account["name"], "上传背景音乐 " + name)
                bump_catalog(db)
            else:
                preview.replace(str(target) + ".thumb.jpg")
                item = db.execute(
                    """INSERT INTO media(filename,name,kind,bytes,width,height,duration,created,category)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (target.name, name, kind, file.size, width, height, duration, time.time(), category),
                ).lastrowid
                log(db, account["name"], "上传 " + name + (" · " + category if category else ""))
            if key:
                db.execute("DELETE FROM upload_receipts WHERE created<?", (time.time() - RECEIPT_TTL,))
                db.execute("INSERT INTO upload_receipts VALUES(?,?,?,?,?,?)",
                           (actor["id"], key, resource, item, signature.hexdigest(), time.time()))
        if not is_music:
            if kind == "image" and category == "医生形象照":
                covers.pending.put({item: ("card", "detail")})
            covers.pending.put(item)
        return {"id": item}
    except BaseException:
        target.unlink(missing_ok=True)
        Path(str(target) + ".thumb.jpg").unlink(missing_ok=True)
        raise
    finally:
        temp.unlink(missing_ok=True)
        preview.unlink(missing_ok=True)


def save_scene(db, body):
    name = label(body["name"])
    items = body["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        fail("列表须包含 1 至 500 条素材")
    if body["fit"] not in ("contain", "cover"):
        fail("展示比例无效")
    fields = (
        name,
        int(body["enabled"]),
        int(body["loop"]),
        body["fit"],
        int(body["fade"]),
        int(body["muted"]),
        number(body["volume"], 0, 100),
    )
    if any(flag not in (0, 1) for flag in (fields[1], fields[2], fields[4], fields[5])):
        fail("场景开关无效")
    track = music_id(db, body.get("music_id"))
    enabled = number(body.get("music_enabled", 0), 0, 1)
    music_volume = number(body.get("music_volume", 30), 0, 100)
    music_loop = number(body.get("music_loop", 1), 0, 1)
    if enabled and not (track or any(item.get("music_id") for item in items)):
        fail("请先为场景或单条素材选择背景音乐")
    scene = number(body.get("id", 0), 0, 2**53)
    if scene:
        existing = one(db, "SELECT revision FROM scenes WHERE id=?", scene)
        if not existing or existing[0] != body["revision"]:
            fail("场景已被修改，请刷新", 409)
        if not fields[2] and str(scene) in (setting(db, "default"), setting(db, "standby")):
            fail("默认和待机场景须循环播放")
        if not fields[1] and (
            str(scene) in (setting(db, "default"), setting(db, "standby"))
            or one(db, "SELECT 1 FROM schedules WHERE scene=? AND enabled=1", scene)
        ):
            fail("请先调整关联计划、默认或待机场景")
        db.execute(
            """UPDATE scenes SET name=?,enabled=?,loop=?,fit=?,fade=?,muted=?,volume=?,revision=revision+1
            WHERE id=?""",
            (*fields, scene),
        )
        db.execute("DELETE FROM scene_items WHERE scene=?", (scene,))
    else:
        scene = db.execute(
            "INSERT INTO scenes(name,enabled,loop,fit,fade,muted,volume) VALUES(?,?,?,?,?,?,?)", fields
        ).lastrowid
    db.execute("UPDATE scenes SET music_id=?,music_enabled=?,music_volume=?,music_loop=? WHERE id=?",
               (track, enabled, music_volume, music_loop, scene))
    entries = [
        (scene, i, number(item["id"], 1, 2**53), number(item["seconds"], 1, 86400),
         None if item.get("music_id") is None else number(item["music_id"], 0, 2**53) or None)
        for i, item in enumerate(items)
    ]
    # Bound parameters by the 500-entry limit, even when many positions repeat.
    mids = {entry[2] for entry in entries}
    tracks = {entry[4] for entry in entries if entry[4]}
    marks = ",".join("?" for _ in mids)
    if one(db, f"SELECT count(*) FROM media WHERE enabled=1 AND id IN ({marks})", *mids)[0] != len(mids):
        fail("素材已停用或不存在")
    if tracks:
        marks = ",".join("?" for _ in tracks)
        if one(db, f"SELECT count(*) FROM music WHERE id IN ({marks})", *tracks)[0] != len(tracks):
            fail("背景音乐不存在，请重新选择")
    db.executemany("INSERT INTO scene_items(scene,position,media,seconds,music_id) VALUES(?,?,?,?,?)", entries)
    return name


def save_plan(db, body):
    plan_id = number(body.get("id", 0), 0, 2**53)
    if plan_id:
        previous = checked_plan(db, plan_id, body.get("revision"))
        if set(body) == {"id", "revision", "enabled"}:
            enabled = number(body["enabled"], 0, 1)
            if enabled and not one(db, "SELECT 1 FROM scenes WHERE id=? AND enabled=1", previous["scene"]):
                fail("请先启用计划关联的场景")
            db.execute("UPDATE schedules SET enabled=? WHERE id=?", (enabled, plan_id))
            return previous["name"]
    name = label(body["name"])
    scene = number(body["scene"], 1, 2**53)
    if not one(db, "SELECT 1 FROM scenes WHERE id=? AND enabled=1", scene):
        fail("请选择已启用场景")
    first, last = body["first"], body["last"]
    for value in (first, last):
        if datetime.strptime(value, "%Y-%m-%d").date().isoformat() != value:
            fail("日期无效")
    start, end = body["start"], body["end"]
    for value in (start, end):
        if datetime.strptime(value, "%H:%M").strftime("%H:%M") != value:
            fail("时间无效")
    days = body["days"]
    if first > last or not days or not re.fullmatch("[0-6]{1,7}", days):
        fail("请检查日期和星期")
    fields = (
        name,
        scene,
        int(body["enabled"]),
        int(body["special"]),
        number(body["priority"], 0, 9999),
        first,
        last,
        days,
        start,
        end,
    )
    if fields[2] not in (0, 1) or fields[3] not in (0, 1):
        fail("计划开关无效")
    if plan_id:
        db.execute(
            """UPDATE schedules SET name=?,scene=?,enabled=?,special=?,priority=?,first=?,last=?,days=?,start=?,end=? WHERE id=?""",
            (*fields, plan_id),
        )
    else:
        db.execute("INSERT INTO schedules VALUES(NULL,?,?,?,?,?,?,?,?,?,?)", fields)
    return name


def update(resource: str, request: Request, body: dict):
    with transaction() as db:
        account = user(db, request, True)
        try:
            if resource == "scenes":
                message = "保存场景 " + save_scene(db, body)
            elif resource == "schedules":
                message = "保存计划 " + save_plan(db, body)
            elif resource == "settings":
                for key in ("default", "standby"):
                    scene = number(body[key], 1, 2**53)
                    if not one(db, "SELECT 1 FROM scenes WHERE id=? AND enabled=1 AND loop=1", scene):
                        fail("请使用已启用的循环场景")
                    put(db, key, scene)
                put(db, "volume", number(body["volume"], 0, 100))
                db.execute("UPDATE devices SET name=? WHERE id=?", (label(body["name"]), DEVICE))
                message = "修改系统设置"
            elif resource == "users":
                name = label(body["name"])
                role = body["role"]
                if role not in ("admin", "operator"):
                    fail("角色无效")
                uid = number(body.get("id", 0), 0, 2**53)
                if uid:
                    number(body["enabled"], 0, 1)
                    if not one(db, "SELECT 1 FROM users WHERE id=?", uid):
                        fail("账号不存在")
                    if uid == account["id"] and (role != "admin" or not body["enabled"]):
                        fail("不能停用或降级当前账号")
                    db.execute(
                        "UPDATE users SET name=?,role=?,enabled=? WHERE id=?",
                        (name, role, int(body["enabled"]), uid),
                    )
                    if body.get("password"):
                        db.execute(
                            "UPDATE users SET password=? WHERE id=?", (password(body["password"]), uid)
                        )
                    db.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
                    if not body["enabled"] or role != "operator":
                        db.execute("DELETE FROM lottery_staff WHERE user_id=?", (uid,))
                else:
                    db.execute(
                        "INSERT INTO users(name,password,role) VALUES(?,?,?)",
                        (name, password(body["password"]), role),
                    )
                message = "更新账号 " + name
            elif resource == "folders":
                category = label(body["category"], 60)
                ids = body["ids"]
                if not isinstance(ids, list) or not ids:
                    fail("请先选择素材")
                ids = {number(item, 1, 2**53) for item in ids}
                affected = db.executemany(
                    "UPDATE media SET category=? WHERE id=?", [(category, i) for i in ids]
                )
                if affected.rowcount != len(ids):
                    fail("有素材已被删除，请刷新后重试", 409)
                message = f"移动 {len(ids)} 份素材到文件夹 {category}"
            elif resource == "music-name":
                mid = music_id(db, body["id"])
                name = label(body["name"])
                db.execute("UPDATE music SET name=? WHERE id=?", (name, mid))
                message = "修改音乐名称 " + name
            elif resource == "metadata":
                mid = number(body["id"], 1, 2**53)
                if not one(db, "SELECT 1 FROM media WHERE id=?", mid):
                    fail("素材不存在", 404)
                name = label(body["name"])
                number(body["enabled"], 0, 1)
                if not isinstance(body["category"], str) or not isinstance(body["tags"], str):
                    fail("分类和标签应为文本")
                if not body["enabled"]:
                    check_reference(db, mid)
                db.execute(
                    "UPDATE media SET name=?,category=?,tags=?,enabled=? WHERE id=?",
                    (name, folder_name(body["category"]), body["tags"][:200], int(body["enabled"]), mid),
                )
                message = "编辑素材 " + name
            else:
                fail("未知操作", 404)
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, sqlite3.IntegrityError):
            fail("请检查输入、名称或关联数据")
        if resource in ("scenes", "settings", "music-name"):
            bump_catalog(db)
        log(db, account["name"], message)
        return resolve(db)


def media_references(db, mid=None):
    only = ("media", mid) if mid is not None else None
    uses = usage_map(db, current(db)[0], only)
    # During a transition the screen may still show the previous item.
    screen = one(db, "SELECT seen,report FROM devices WHERE id=?", DEVICE)
    if time.time() - screen["seen"] < 7:
        playing = json.loads(screen["report"]).get("id")
        if playing and (mid is None or playing == mid) and ("media", playing) not in uses:
            uses["media", playing] = ["大屏仍在播放"]
    return uses


def check_reference(db, mid):
    refs = media_references(db, mid).get(("media", mid), [])
    if refs:
        fail("素材正在使用：" + "、".join(refs), 409)


def remove_media_files(filename):
    complete = True
    for suffix in MEDIA_SUFFIXES:
        try:
            (MEDIA / (filename + suffix)).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove a retired media file")
            complete = False
    return complete


@app.post("/api/media/batch-delete")
def batch_delete_media(request: Request, body: dict):
    with archives.exclusive():
        with transaction() as db:
            account = user(db, request, True)
            ids = body.get("ids")
            if not isinstance(ids, list) or not ids:
                fail("请先选择素材")
            ids = dict.fromkeys(number(mid, 1, 2**53) for mid in ids)
            # Check the whole selection against one snapshot under the same write lock as edits.
            uses = media_references(db)
            deleted, skipped = [], []
            for mid in ids:
                item = one(db, "SELECT id,name,filename FROM media WHERE id=?", mid)
                if not item:
                    skipped.append(dict(id=mid, reason="素材已不存在"))
                    continue
                refs = uses.get(("media", mid))
                if refs:
                    skipped.append(dict(id=mid, name=item["name"], reason="、".join(refs)))
                    continue
                deleted.append(item)
            db.executemany("DELETE FROM media WHERE id=?", [(item["id"],) for item in deleted])
            log(db, account["name"], f"批量删除素材 {len(deleted)} 份，跳过 {len(skipped)} 份")
        # Only remove files after a successful commit, while backups and cover writes are excluded.
        incomplete = [item["name"] for item in deleted if not remove_media_files(item["filename"])]
        return dict(deleted=len(deleted), skipped=skipped, incomplete=incomplete)


@app.delete("/api/{resource}/{item}")
def remove(resource: str, item: int, request: Request):
    with archives.exclusive() if resource in ("media", "music") else nullcontext():
        return remove_item(resource, item, request)


def delete_scene(db, scene_id, revision):
    scene = one(db, "SELECT name, revision FROM scenes WHERE id=?", scene_id)
    if not scene or revision != str(scene["revision"]):
        fail("场景已更新或删除，请刷新列表后重新核对", 409)
    if str(scene_id) in (setting(db, "default"), setting(db, "standby")):
        fail("请先在系统设置中更换默认场景或待机场景", 409)
    if current(db)[0]["scene"]["id"] == scene_id:
        fail("场景正在播放，请先切换到其他场景或恢复自动", 409)
    # Disabled plans also retain their scene reference and can be re-enabled later.
    plans = rows(db, "SELECT name FROM schedules WHERE scene=? ORDER BY id", scene_id)
    if plans:
        names = "、".join(plan["name"] for plan in plans[:3])
        fail(f"请先在播放计划中改选场景或删除关联计划（含已停用计划）· {names}", 409)
    # The foreign key cascades only to scene_items. Shared media and music stay in the library.
    db.execute("DELETE FROM scenes WHERE id=?", (scene_id,))
    bump_catalog(db)
    return scene["name"]


def remove_item(resource, item, request):
    with transaction() as db:
        account = user(db, request, True)
        if resource == "media":
            check_reference(db, item)
            row = one(db, "SELECT filename FROM media WHERE id=?", item)
            if not row:
                fail("素材不存在", 404)
            db.execute("DELETE FROM media WHERE id=?", (item,))
        elif resource == "music":
            refs = rows(db, """SELECT name FROM scenes WHERE music_id=? OR id IN
                       (SELECT scene FROM scene_items WHERE music_id=?)""", item, item)
            if refs:
                fail("音乐关联场景：" + "、".join(r["name"] for r in refs), 409)
            if item in allowed_music(current(db)[0]):
                fail("音乐正在使用，请先切换场景或取消选择", 409)
            row = one(db, "SELECT filename FROM music WHERE id=?", item)
            if not row:
                fail("音乐不存在", 404)
            db.execute("DELETE FROM music WHERE id=?", (item,))
            bump_catalog(db)
        elif resource == "scenes":
            name = delete_scene(db, item, request.query_params.get("revision"))
            log(db, account["name"], "删除场景 " + name)
            return {"ok": True}
        elif resource == "schedules":
            checked_plan(db, item, request.query_params.get("revision"))
            db.execute("DELETE FROM schedules WHERE id=?", (item,))
        else:
            fail("未知操作")
        log(db, account["name"], f"删除 {resource} #{item}")
        resolve(db)
    if resource == "media":
        if not remove_media_files(row[0]):
            fail("素材记录已删除，部分文件未能清理，请刷新素材库", 409)
    elif resource == "music":
        (MEDIA / row[0]).unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/backups")
def backups(request: Request):
    with storage.read() as db:
        user(db, request, True)
    return archives.names()


@app.post("/api/backup")
def create_backup(request: Request, body: dict):
    with storage.read() as db:
        actor = user(db, request, True)
    with archives.exclusive():
        try:
            name = archives.create()
        except (OSError, sqlite3.Error):
            fail("备份失败，请检查磁盘空间和素材文件")
        with transaction() as db:
            log(db, actor["name"], "备份 " + name)
    return {"name": name}


@app.post("/api/backup/verify")
def verify_backup(request: Request, body: dict):
    with storage.read() as db:
        user(db, request, True)
    with archives.exclusive():
        info, manifest = archives.verify(body.get("name"))
        with storage.read() as db:
            missing, selection = archives.missing(db, info, manifest)
        return dict(info, missing=[label for _, label in missing.values()], selection=selection)


@app.post("/api/backup/refill")
def refill_files(request: Request, body: dict):
    with storage.read() as db:
        user(db, request, True)
    if body.get("confirm") is not True:
        fail("请确认需要补回的文件")
    with archives.exclusive(), ExitStack() as rollback:
        info, manifest = archives.verify(body.get("name"))
        with storage.read() as db:
            missing, selection = archives.missing(db, info, manifest)
        if not missing or selection != body.get("selection"):
            fail("缺失文件清单已变化，请重新校验备份", 409)
        try:
            archives.refill(info["name"], missing, rollback)
        except OSError:
            fail("补回失败，请检查磁盘空间及文件是否已存在", 409)
        with transaction() as db:
            actor = user(db, request, True)
            log(db, actor["name"], f"从备份 {info['name']} 补回 {len(missing)} 个缺失文件")
        rollback.pop_all()
    queue_covers()
    return {"count": len(missing)}


def restore_tables(db, saved_version):
    tables = ("users", "media", "music", "scenes", "scene_items", "schedules",
              "devices", "playback_state", "system_settings")
    if saved_version >= 4:
        tables += ("letters",)
    else:
        db.execute("DELETE FROM letters")
    if saved_version >= 5:
        tables += lottery.TABLES
    else:
        for table in reversed(lottery.TABLES):
            db.execute(f"DELETE FROM main.{table}")
        db.execute("INSERT INTO lottery_settings(id) VALUES(1)")
    for table in ("sessions", "upload_receipts", *reversed(tables)):
        db.execute(f"DELETE FROM main.{table}")

    def available(table, column):
        if saved_version < 2 and column.startswith("music_"):
            return False
        return saved_version >= 6 or (table, column) not in (
            ("lottery_events", "deleted_at"), ("lottery_entries", "award"))

    for table in tables:
        if saved_version == 1 and table == "music":
            continue
        columns = ",".join(r["name"] for r in rows(db, f"PRAGMA main.table_info({table})")
                           if available(table, r["name"]))
        db.execute(f"INSERT INTO main.{table} ({columns}) SELECT {columns} FROM saved.{table}")
    initialize_letters(db)
    lottery.after_restore(db)


@app.post("/api/restore")
def restore(request: Request, body: dict):
    with storage.read() as db:
        user(db, request, True)
    if body.get("confirm") is not True:
        fail("请确认备份名称和恢复操作")
    with archives.exclusive():
        info, _ = archives.verify(body.get("name"))
        name = info["name"]
        folder = archives.root / name
        try:
            # Restoration is a maintenance operation. Preserve all changes up
            # to the point of replacement and roll back files if COMMIT fails.
            with ExitStack() as rollback:
                with transaction() as db:
                    actor = user(db, request, True)
                    before = archives.create()
                    db.execute("ATTACH DATABASE ? AS saved", (str(folder / "snapshot.db"),))
                    prior = rows(db, "SELECT filename,1 AS thumb FROM media UNION ALL SELECT filename,0 FROM music")
                    version = current(db)[1]
                    restore_tables(db, info["version"])
                    archives.stage(db, folder, rollback)
                    db.execute("UPDATE devices SET seen=0,report='{}'")
                    db.execute(
                        "UPDATE playback_state SET version=?,state=json_set(state,'$.cursor',?)",
                        (version + 1, version + 1),
                    )
                    db.playback_changed = True
                    resolve(db)
                    log(db, actor["name"], f"恢复 {name} · 恢复前备份 {before}")
                    target = DATA / "pair.txt"
                    if target.is_file():
                        rollback.callback(write_key, target, target.read_text(encoding="ascii"))
                    else:
                        rollback.callback(target.unlink, missing_ok=True)
                    generate_key(db, "pair")
                rollback.pop_all()
        except (OSError, sqlite3.Error, ValueError, TypeError):
            fail("恢复失败，请检查备份和磁盘空间")
        for row in prior:
            for suffix in MEDIA_SUFFIXES if row["thumb"] else ("",):
                try:
                    (MEDIA / (row["filename"] + suffix)).unlink(missing_ok=True)
                except OSError:
                    logger.warning("A retired media file is still in use after restore")
    queue_covers()
    return {"backup": before}


app.post("/api/{resource}")(update)
