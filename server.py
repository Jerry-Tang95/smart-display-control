import asyncio
import hashlib
import json
import logging
import math
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime
from pathlib import Path

import av
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from starlette.exceptions import HTTPException

from scheduler import CST, eligible, overlap

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DISPLAY_DATA", ROOT / "data")).resolve()
MEDIA = DATA / "media"
DB = DATA / "display.sqlite"
LIMIT = int(os.getenv("DISPLAY_MB", "512")) * 1024**2
QUOTA = int(os.getenv("DISPLAY_QUOTA_MB", "20480")) * 1024**2
DEVICE = "hall"
logger = logging.getLogger("display")
Image.MAX_IMAGE_PIXELS = 34000000


def fail(message, status=400):
    raise HTTPException(status, message)


@contextmanager
def transaction():
    db = sqlite3.connect(DB, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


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


def generate_key(db, key):
    value = secrets.token_urlsafe(24)
    put(db, key, digest(value))
    target = DATA / (key + ".txt")
    pending = target.with_suffix(".new")
    pending.write_text(value, encoding="ascii")
    pending.replace(target)


def initialize():
    MEDIA.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as db:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        for migration in sorted((ROOT / "migrations").glob("*.sql")):
            if int(migration.stem) > version:
                db.executescript(migration.read_text(encoding="utf-8-sig"))
    with transaction() as db:
        if not setting(db, "default"):
            from seed import seed

            seed(db, MEDIA)
        if not one(db, "SELECT 1 FROM users") and (
            not setting(db, "setup") or not (DATA / "setup.txt").is_file()
        ):
            generate_key(db, "setup")
        if not setting(db, "pair") or not (DATA / "pair.txt").is_file():
            generate_key(db, "pair")
        db.execute("UPDATE devices SET seen=0")
        db.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        db.execute("DELETE FROM operation_logs WHERE id < (SELECT max(id)-10000 FROM operation_logs)")
        resolve(db)


def scenes(db):
    result = rows(db, "SELECT * FROM scenes ORDER BY id")
    for scene in result:
        scene["items"] = rows(
            db,
            """SELECT m.id,m.name,m.kind,m.duration,i.seconds
            FROM scene_items i JOIN media m ON i.media=m.id
            WHERE i.scene=? AND m.enabled=1 ORDER BY i.position""",
            scene["id"],
        )
    return result


def current(db):
    saved = one(db, "SELECT * FROM playback_state WHERE device=?", DEVICE)
    return json.loads(saved["state"]), saved["version"]


def resolve(db, command=None, actor="调度"):
    now = time.time()
    old, version = current(db)
    plans = eligible(rows(db, "SELECT * FROM schedules"), datetime.fromtimestamp(now, CST))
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
            items=[dict(item, seconds=10)] if item else [],
        )
    else:
        scene = next((s for s in scenes(db) if s["id"] == scene_id and s["enabled"]), None)
    if (
        (not command or action not in ("auto", "switch", "insert"))
        and old.get("scene", {}).get("id") == scene_id
        and old.get("mode") == mode
        and scene
    ):
        # A saved edit is a draft until the next explicit switch or scheduled activation.
        if manual or old.get("plan") == (plans[0]["id"] if plans else None):
            scene = old["scene"]
    if not scene or not scene["items"]:
        if action in ("switch", "insert"):
            fail("场景不可用或没有可播放素材")
        scene = dict(id=-1, name="安全保底", items=[], loop=1, muted=1, volume=0, fit="contain", fade=0)
        mode, manual = "安全保底", None
    changed = scene != old.get("scene") or action in ("switch", "insert", "auto") or mode != old.get("mode")
    state = dict(
        scene=scene,
        mode=mode,
        manual=manual,
        plan=plans[0]["id"] if plans else None,
        master=int(setting(db, "volume", 100)),
        paused=False if changed else old.get("paused", False),
        muted=bool(scene["muted"]) if changed else old.get("muted", True),
        volume=scene["volume"] if changed else old.get("volume", 100),
        cursor=old.get("cursor", 0) + int(changed),
        index=0 if changed else old.get("index", 0),
    )
    if action in ("next", "prev", "replay"):
        report = json.loads(one(db, "SELECT report FROM devices WHERE id=?", DEVICE)[0])
        index = report.get("index", 0) if report.get("cursor") == state["cursor"] else state["index"]
        if not scene["items"]:
            fail("当前没有可播放素材")
        state["index"] = (index + {"next": 1, "prev": -1, "replay": 0}[action]) % len(scene["items"])
        state["cursor"] += 1
        state["paused"] = False
    elif action in ("pause", "resume"):
        state["paused"] = action == "pause"
    elif action == "mute":
        state["muted"] = not state["muted"]
    elif action == "volume":
        state["volume"] = number(command["volume"], 0, 100)
    elif action and action not in ("switch", "insert", "auto"):
        fail("未知指令")
    if state != old or command:
        version += 1
        db.execute(
            "UPDATE playback_state SET version=?,state=?,takeover_until=? WHERE device=?",
            (version, json.dumps(state), manual and manual["until"], DEVICE),
        )
        log(db, actor, f"#{version} {action or mode} · {scene['name']}")
    return dict(state, version=version)


async def tick():
    while True:
        try:
            await asyncio.to_thread(scheduled)
        except sqlite3.Error:
            logger.exception("Playback scheduler failed")
            await asyncio.sleep(1)
        await asyncio.sleep(0.5)


def scheduled():
    with transaction() as db:
        resolve(db)


@asynccontextmanager
async def lifespan(app):
    initialize()
    task = asyncio.create_task(tick())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse({"error": exc.detail}, exc.status_code)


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
            maximum = LIMIT + 65536 if request.url.path == "/api/media" else 1024**2
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or int(length) > maximum:
                return JSONResponse({"error": "文件或请求超过大小限制"}, 413)
            if request.url.path == "/api/media":
                try:
                    await asyncio.to_thread(check_upload, request)
                except HTTPException as exc:
                    return await error(request, exc)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def check_upload(request):
    with transaction() as db:
        user(db, request, True)


@app.get("/")
@app.get("/admin")
@app.get("/display")
def page(request: Request):
    name = "display" if request.url.path == "/display" else "admin"
    return FileResponse(ROOT / "web" / (name + ".html"))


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


def user(db, request, admin=False):
    token = digest(request.cookies.get("session", ""))
    row = one(
        db,
        """SELECT u.id,u.name,u.role FROM sessions s JOIN users u ON u.id=s.user_id
        WHERE s.token=? AND s.expires>? AND u.enabled=1""",
        token,
        time.time(),
    )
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


@app.get("/api/setup")
def setup():
    with transaction() as db:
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
        row = one(db, "SELECT * FROM users WHERE name=? AND enabled=1", name)
        if not row or not secrets.compare_digest(
            password(body.get("password"), row["password"].split(":")[0]), row["password"]
        ):
            fail("用户名或密码错误", 401)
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
    with transaction() as db:
        token = str(body.get("code"))
        if digest(token) != setting(db, "pair"):
            fail("配对码错误", 403)
    response = JSONResponse({"ok": True})
    response.set_cookie("screen", token, httponly=True, samesite="strict", max_age=31536000)
    return response


@app.get("/api/status")
def status(request: Request):
    with transaction() as db:
        account = user(db, request)
        return snapshot(db, account)


def snapshot(db, account):
    state, version = current(db)
    screen = dict(one(db, "SELECT * FROM devices WHERE id=?", DEVICE))
    screen["report"] = json.loads(screen["report"])
    screen["online"] = time.time() - screen["seen"] < 7
    return dict(account=account, state=dict(state, version=version), screen=screen, now=time.time())


@app.get("/api/catalog")
def catalog(request: Request):
    with transaction() as db:
        account = user(db, request)
        result = dict(
            scenes=scenes(db), default=int(setting(db, "default")), standby=int(setting(db, "standby"))
        )
        if account["role"] == "operator":
            result["scenes"] = [s for s in result["scenes"] if s["enabled"] and s["id"] != result["standby"]]
            return result
        plans = rows(db, "SELECT * FROM schedules ORDER BY special DESC,priority DESC,id")
        for p in plans:
            p["conflicts"] = [a["id"] for a in plans if p != a and overlap(a, p)]
        result.update(
            plans=plans,
            media=rows(db, "SELECT * FROM media ORDER BY id DESC"),
            users=rows(db, "SELECT id,name,enabled,role FROM users"),
            logs=rows(db, "SELECT * FROM operation_logs ORDER BY id DESC LIMIT 200"),
            limit=LIMIT,
            quota=QUOTA,
            free=shutil.disk_usage(DATA).free,
        )
        return result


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
        state = resolve(db, body, account["name"])
        return {"version": state["version"], "online": snapshot(db, account)["screen"]["online"]}


@app.get("/api/screen")
def screen(request: Request):
    with transaction() as db:
        device(db, request)
        return resolve(db)


@app.get("/api/events")
def events(request: Request):
    with transaction() as db:
        device(db, request)

    async def stream():
        last = -1
        heartbeat = 0
        while not await request.is_disconnected():
            try:
                state, version = await asyncio.to_thread(read_screen, request)
            except HTTPException:
                return
            if version != last:
                yield "data: " + json.dumps(dict(state, version=version)) + "\n\n"
                last = version
            if time.monotonic() - heartbeat > 10:
                yield ": alive\n\n"
                heartbeat = time.monotonic()
            await asyncio.sleep(0.2)

    return StreamingResponse(stream(), media_type="text/event-stream")


def read_screen(request):
    with transaction() as db:
        device(db, request)
        return current(db)


@app.post("/api/report")
def report(request: Request, body: dict):
    with transaction() as db:
        device(db, request)
        state, version = current(db)
        previous = json.loads(one(db, "SELECT report FROM devices WHERE id=?", DEVICE)[0])
        if body.get("version") != version:
            return {"accepted": False}
        index = number(body.get("index"), 0, 100000)
        for field in ("position", "duration"):
            value = body.get(field, 0)
            if type(value) not in (int, float) or not 0 <= value <= 1e9 or not math.isfinite(value):
                fail("进度数据无效")
        items = state["scene"]["items"]
        if not body.get("error") and (index >= len(items) or items[index]["id"] != body.get("id")):
            fail("素材与播放指令不符")
        status = dict(
            version=version,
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
        )
        if previous.get("version") != version or previous.get("error") != status["error"]:
            log(db, "展厅主屏", f"#{version} " + (status["error"] or "已执行 · " + status["scene"]))
        db.execute("UPDATE devices SET seen=?,report=? WHERE id=?", (time.time(), json.dumps(status), DEVICE))
        return {"accepted": True}


@app.get("/media/{item}")
@app.get("/thumb/{item}")
def content(item: int, request: Request):
    thumb = request.url.path.startswith("/thumb/")
    with transaction() as db:
        row = one(db, "SELECT * FROM media WHERE id=?", item)
        if not row:
            fail("素材不存在", 404)
        try:
            account = user(db, request)
            if account["role"] != "admin" and not one(
                db,
                """SELECT 1 FROM scene_items i JOIN scenes s ON s.id=i.scene
                WHERE i.media=? AND s.enabled=1""",
                item,
            ):
                fail("权限不足", 403)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
            device(db, request)
            if item not in [i["id"] for i in current(db)[0]["scene"]["items"]]:
                fail("未授权素材", 403)
        file = MEDIA / (row["filename"] + (".thumb.jpg" if thumb else ""))
        if not file.is_file():
            fail("文件缺失", 404)
    return FileResponse(file, media_type="image/jpeg" if thumb else None)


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


@app.post("/api/media")
def upload(request: Request, file: UploadFile, category: str = Form("")):
    with transaction() as db:
        account = user(db, request, True)
    name = label(file.filename, 180)
    category = folder_name(category)
    suffix = Path(name).suffix.lower()
    if any(ch in name for ch in "/\\:") or not file.size or file.size > LIMIT:
        fail("文件名或大小不符合限制")
    target = MEDIA / (secrets.token_hex(20) + suffix)
    temp = MEDIA / (target.name + ".part")
    preview = Path(str(temp) + ".thumb.jpg")
    try:
        with temp.open("xb") as out:
            shutil.copyfileobj(file.file, out)
        try:
            kind, width, height, duration = inspect_media(temp, suffix, file.content_type)
        except (
            OSError,
            ValueError,
            StopIteration,
            Image.DecompressionBombError,
            av.FFmpegError,
            SyntaxError,
        ):
            fail("文件无法解码，请重新导出图片或 MP4 H.264 + AAC")
        with transaction() as db:
            user(db, request, True)
            if (
                one(db, "SELECT coalesce(sum(bytes),0) FROM media")[0] + file.size > QUOTA
                or shutil.disk_usage(DATA).free < 512 * 1024**2
            ):
                fail("存储空间不足")
            temp.replace(target)
            preview.replace(str(target) + ".thumb.jpg")
            item = db.execute(
                """INSERT INTO media(filename,name,kind,bytes,width,height,duration,created,category)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (target.name, name, kind, file.size, width, height, duration, time.time(), category),
            ).lastrowid
            log(db, account["name"], "上传 " + name + (" · " + category if category else ""))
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
    for index, item in enumerate(items):
        mid = number(item["id"], 1, 2**53)
        if not one(db, "SELECT 1 FROM media WHERE id=? AND enabled=1", mid):
            fail("素材已停用或不存在")
        db.execute(
            "INSERT INTO scene_items VALUES(?,?,?,?)", (scene, index, mid, number(item["seconds"], 1, 86400))
        )
    return name


def save_plan(db, body):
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
    plan_id = number(body.get("id", 0), 0, 2**53)
    if plan_id:
        if not one(db, "SELECT 1 FROM schedules WHERE id=?", plan_id):
            fail("计划不存在或已删除", 409)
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
        except (KeyError, TypeError, ValueError, OverflowError, sqlite3.IntegrityError):
            fail("请检查输入、名称或关联数据")
        log(db, account["name"], message)
        return resolve(db)


def check_reference(db, mid):
    refs = rows(db, "SELECT s.name FROM scenes s JOIN scene_items i ON i.scene=s.id WHERE i.media=?", mid)
    if refs:
        fail("素材关联场景：" + "、".join(r["name"] for r in refs), 409)
    if any(item["id"] == mid for item in current(db)[0]["scene"]["items"]):
        fail("素材正在播放", 409)


@app.delete("/api/{resource}/{item}")
def remove(resource: str, item: int, request: Request):
    with transaction() as db:
        account = user(db, request, True)
        if resource == "media":
            check_reference(db, item)
            row = one(db, "SELECT filename FROM media WHERE id=?", item)
            if not row:
                fail("素材不存在", 404)
            db.execute("DELETE FROM media WHERE id=?", (item,))
        elif resource == "schedules":
            db.execute("DELETE FROM schedules WHERE id=?", (item,))
        else:
            fail("未知操作")
        log(db, account["name"], f"删除 {resource} #{item}")
        resolve(db)
    if resource == "media":
        for suffix in ("", ".thumb.jpg"):
            (MEDIA / (row[0] + suffix)).unlink(missing_ok=True)
    return {"ok": True}


BACKUPS = DATA / "backups"


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup(db):
    BACKUPS.mkdir(exist_ok=True)
    name = datetime.now(CST).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
    folder = BACKUPS / (name + ".part")
    folder.mkdir()
    try:
        with closing(sqlite3.connect(DB)) as source, closing(sqlite3.connect(folder / "snapshot.db")) as copy:
            source.backup(copy)
            copy.execute("DELETE FROM sessions")
            copy.execute("DELETE FROM system_settings WHERE key='pair'")
            copy.commit()
            copy.execute("PRAGMA journal_mode=DELETE")
        files = [folder / "snapshot.db"]
        for row in db.execute("SELECT filename FROM media"):
            for suffix in ("", ".thumb.jpg"):
                filename = row[0] + suffix
                shutil.copyfile(MEDIA / filename, folder / filename)
                files.append(folder / filename)
        manifest = {file.name: checksum(file) for file in files}
        (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
        folder.rename(BACKUPS / name)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return name


@app.get("/api/backups")
def backups(request: Request):
    with transaction() as db:
        user(db, request, True)
        return sorted((p.name for p in BACKUPS.glob("*") if (p / "manifest.json").is_file()), reverse=True)


@app.post("/api/backup")
def create_backup(request: Request, body: dict):
    with transaction() as db:
        actor = user(db, request, True)
        try:
            name = backup(db)
        except OSError:
            fail("备份失败，请检查磁盘空间和素材文件")
        log(db, actor["name"], "备份 " + name)
        return {"name": name}


@app.post("/api/restore")
def restore(request: Request, body: dict):
    name = body.get("name", "")
    with transaction() as db:
        actor = user(db, request, True)
        if (
            body.get("confirm") is not True
            or not isinstance(name, str)
            or not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{8}", name)
        ):
            fail("请确认备份名称和恢复操作")
        folder = BACKUPS / name
        try:
            manifest = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
            if not isinstance(manifest, dict) or "snapshot.db" not in manifest:
                fail("备份清单不完整")
            for file, sha in manifest.items():
                if Path(file).name != file or checksum(folder / file) != sha:
                    fail("备份校验失败")
            db.execute("ATTACH DATABASE ? AS saved", (str(folder / "snapshot.db"),))
            if (
                one(db, "PRAGMA saved.integrity_check")[0] != "ok"
                or one(db, "PRAGMA saved.user_version")[0] != one(db, "PRAGMA user_version")[0]
            ):
                fail("数据库版本或完整性校验失败")
            before = backup(db)
            prior = rows(db, "SELECT filename FROM media")
            version = current(db)[1]
            tables = (
                "users",
                "media",
                "scenes",
                "scene_items",
                "schedules",
                "devices",
                "playback_state",
                "system_settings",
            )
            for table in ("sessions", *reversed(tables)):
                db.execute(f"DELETE FROM main.{table}")
            for table in tables:
                db.execute(f"INSERT INTO main.{table} SELECT * FROM saved.{table}")
            for row in rows(db, "SELECT id,filename FROM media"):
                filename = row["filename"]
                if not re.fullmatch(r"(?:demo[0-3]|tour|[a-f0-9]{40})\.(?:jpe?g|webp|png|mp4)", filename):
                    fail("备份包含无效路径")
                replacement = secrets.token_hex(20) + Path(filename).suffix
                for suffix in ("", ".thumb.jpg"):
                    if filename + suffix not in manifest:
                        fail("备份缺少媒体文件")
                    shutil.copyfile(folder / (filename + suffix), MEDIA / (replacement + suffix))
                db.execute("UPDATE media SET filename=? WHERE id=?", (replacement, row["id"]))
            db.execute("UPDATE devices SET seen=0,report='{}'")
            db.execute(
                "UPDATE playback_state SET version=?,state=json_set(state,'$.cursor',?)",
                (version + 1, version + 1),
            )
            generate_key(db, "pair")
            resolve(db)
            log(db, actor["name"], f"恢复 {name} · 恢复前备份 {before}")
        except (OSError, sqlite3.Error, ValueError, TypeError):
            fail("恢复失败，请检查备份和磁盘空间")
    for row in prior:
        for suffix in ("", ".thumb.jpg"):
            (MEDIA / (row["filename"] + suffix)).unlink(missing_ok=True)
    return {"backup": before}


app.post("/api/{resource}")(update)
