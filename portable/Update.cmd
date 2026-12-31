@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "runtime\python.exe" (
  echo Place Update.cmd next to Start.cmd in the player folder.
  pause
  exit /b 1
)
set "work=..\.update-%random%-%random%"
set "runner=import sys,pathlib; p=pathlib.Path(sys.argv[1]); exec(compile(p.read_text(encoding='utf8').split('\n# Python updater\n',1)[1],str(p),'exec'),dict(__file__=str(p),__name__='__main__'))"
"runtime\python.exe" -B -X utf8 -c "%runner%" "%~f0" "%work%" || exit /b 1
"%work%\runtime\python.exe" -B -X utf8 "%work%\worker.py" "%~f0"
set "result=%errorlevel%"
(
  if "%result%"=="0" if exist "%work%\new\Update.cmd" move /y "%work%\new\Update.cmd" "Update.cmd" >nul
  "runtime\python.exe" -B -X utf8 -c "import pathlib,shutil,sys; p=pathlib.Path(sys.argv[1]).resolve(); assert p.parent==pathlib.Path.cwd().parent and p.name.startswith('.update-') and (p/'worker.py').is_file(); shutil.rmtree(p)" "%work%"
  if not defined DISPLAY_UPDATE_TEST pause
  exit /b %result%
)
# Python updater
"""On-demand update of a single unpacked Windows player from GitHub Releases."""
import hashlib
import ipaddress
import json
import msvcrt
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

REPO = "Jerry-Tang95/smart-display-control"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ARCHIVE = "SmartDisplay-Player-Windows-x64.zip"
MARK = Path("web/hall/wordmark.png")
DATABASE = Path("data/display.sqlite")
REQUIRED = {"Start.cmd", "Start-LAN.cmd", "Stop.cmd", "Open-Admin.cmd", "README.md",
            "launcher.py", "run.py", "server.py", "runtime/python.exe", "web/admin.js",
            "web/display.js", "web/admin.html", "web/display.html"}
DIRECTORIES = {"web", "demo", "licenses", "runtime", "migrations"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def version(tag):
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag)
    require(match, "无法识别正式版本号")
    return tuple(map(int, match.groups()))


def installed_version(root):
    heading = (root / "README.md").read_text(encoding="utf-8-sig").splitlines()[0]
    match = re.search(r"\bv\d+\.\d+\.\d+\b", heading)
    if match:
        return match.group()
    # Some v2.1.0 installations kept the earlier unversioned player guide.
    # Identify that build by its application files, never by the guide alone.
    legacy = {
        "server.py": "19aa5d8a3f468637a4d1f9c753a4a69a7a3f773443e12698aec3fb08ab0f5f79",
        "web/admin.js": "5f65b6f440e746b28c7531a157d44d5b9f626fe9126cf360216da35ed6dda5db",
        "web/hall/app.js": "4efb02b2aae38652be249aca754ea31c06b704f23a3151f3cf669ac42b67760d",
    }
    require(all(digest(root / path) == value for path, value in legacy.items()),
            "无法核对已安装的版本，请检查播放器目录中的 README.md")
    return "v2.1.0"


def latest():
    request = urllib.request.Request(LATEST, headers={
        "User-Agent": "SmartDisplay-Player", "Accept": "application/vnd.github+json"
    })
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as err:
        if err.code not in (403, 429):
            raise
    # Shared hospital gateways may exhaust the anonymous GitHub API quota.
    # The official Latest page redirects to the exact stable release tag.
    with urllib.request.urlopen(f"https://github.com/{REPO}/releases/latest", timeout=20) as reply:
        url = reply.geturl()
    prefix = f"https://github.com/{REPO}/releases/tag/"
    require(url.startswith(prefix), "无法核对 GitHub 正式发布地址")
    tag = url[len(prefix):]
    version(tag)
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": None}


def published_checksum(tag):
    url = f"https://raw.githubusercontent.com/{REPO}/{tag}/CHANGELOG.md"
    with urllib.request.urlopen(url, timeout=20) as reply:
        log = reply.read(1024**2).decode("utf8")
    section = log.split("\n## ")[1].split("\n## ")[0]
    require(section.startswith(tag + " ") and f"/releases/download/{tag}/{ARCHIVE}" in section,
            "找不到对应的发布记录")
    matches = re.findall(r"(?m)^([a-f0-9]{64})$", section)
    require(len(matches) == 1, "发布记录缺少唯一的 SHA-256")
    return "sha256:" + matches[0]


def release_info(release):
    tag = release["tag_name"]
    version(tag)
    require(release["draft"] is False and release["prerelease"] is False, "请使用正式版本")
    url = f"https://github.com/{REPO}/releases/download/{tag}/{ARCHIVE}"
    if release["assets"] is None:
        return tag, {"browser_download_url": url, "digest": published_checksum(tag)}
    assets = [a for a in release["assets"] if a["name"] == ARCHIVE]
    require(len(assets) == 1, "未找到唯一的 Windows 免安装包")
    asset = assets[0]
    require(asset["browser_download_url"] == url and asset["state"] == "uploaded", "附件地址或状态异常")
    checksum = asset.get("digest") or ""
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", checksum), "发布附件缺少 SHA-256")
    require(0 < asset["size"] <= 512 * 1024**2, "发布包大小异常")
    return tag, asset


def download(asset, target):
    print("下载新版，播放服务继续运行。", flush=True)
    with urllib.request.urlopen(asset["browser_download_url"], timeout=60) as source, target.open("xb") as out:
        while chunk := source.read(1024 * 256):
            require(out.tell() + len(chunk) <= asset.get("size", 512 * 1024**2), "下载超出发布包大小")
            out.write(chunk)


def unpack(package, asset, target):
    require(("size" not in asset or package.stat().st_size == asset["size"])
            and "sha256:" + digest(package) == asset["digest"],
            "下载不完整或 SHA-256 校验失败")
    names = set()
    with zipfile.ZipFile(package) as archive:
        require(sum(i.file_size for i in archive.infolist()) <= 1024**3, "解压大小异常")
        for info in archive.infolist():
            parts = info.filename.split("/")
            require(len(parts) >= 2 and parts[0] == "SmartDisplay-Player" and
                    all(p and p not in (".", "..") and p == p.rstrip(" .") and
                        not Path(p).is_reserved() and not re.search(r'[\x00-\x1f<>:"\\|?*]', p)
                        for p in parts[1:]) and not stat.S_ISLNK(info.external_attr >> 16),
                    "压缩包路径异常")
            rel = Path(*parts[1:])
            key = rel.as_posix().lower()
            require(key not in names and rel != MARK and
                    (parts[1] in DIRECTORIES or (len(parts) == 2 and
                     (parts[1] in REQUIRED or parts[1] == "Update.cmd" or rel.suffix == ".py"
                      or parts[1] == "requirements.txt"))), "压缩包含重复或非程序文件")
            names.add(key)
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    require(all((target / f).is_file() for f in REQUIRED) and (target / "Update.cmd").is_file(),
            "发布包缺少程序或更新入口")
    require((target / "migrations").is_dir(), "发布包缺少数据库迁移文件")
    subprocess.run([str(target / "runtime/python.exe"), "-B", "-c", "import run, launcher"],
                   cwd=target, timeout=45, check=True, capture_output=True)


def files(root):
    result = {}
    for path in root.rglob("*"):
        require(not path.is_junction() and not path.is_symlink(), "请检查目录中的链接")
        if path.is_file():
            result[path.relative_to(root)] = path
    return result


def snapshot(root, backup):
    print("备份并核对程序、数据和院标。", flush=True)
    original = files(root)
    require(shutil.disk_usage(root.parent).free > sum(p.stat().st_size for p in original.values()),
            "备份空间不足")
    shutil.copytree(root, backup)
    saved = files(backup)
    require(saved.keys() == original.keys() and
            all(digest(path) == digest(saved[rel]) for rel, path in original.items()), "备份校验失败")
    check_database(backup)


def check_database(root):
    path = root / DATABASE
    require(path.is_file(), "找不到播放器数据库")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        require(db.execute("PRAGMA quick_check").fetchone() == ("ok",) and
                not db.execute("PRAGMA foreign_key_check").fetchone(), "数据库校验失败")
        return db.execute("PRAGMA user_version").fetchone()[0]


def service_state(launcher):
    pid = launcher.running(launcher.SERVER, launcher.PYTHON)
    screen = launcher.running(launcher.PLAYER, launcher.edge_path()) if launcher.PLAYER.exists() else None
    require(not screen or pid, "播放窗口与服务状态不一致")
    if not pid:
        require(not launcher.SERVER.exists() and not (launcher.DATA / "server.port").exists(), "请检查服务状态")
        return None, None, False
    port = launcher.local_port(None)
    base = f"http://127.0.0.1:{port}"
    require(launcher.ready(base), "原服务暂不可用")
    lan = None
    address = launcher.DATA / "LAN.txt"
    if address.is_file():
        url = urllib.parse.urlsplit(address.read_text(encoding="ascii").strip())
        lan = str(ipaddress.IPv4Address(url.hostname))
        require(url.geturl() == f"http://{lan}:{port}/admin" and launcher.ready(f"http://{lan}:{port}"),
                "局域网入口与原服务不一致")
    return port, lan, bool(screen)


def stop(launcher):
    # A just-spawned service can still be writing the PID marker during rollback.
    for attempt in range(30):
        try:
            launcher.stop()
            break
        except ValueError:
            if attempt == 29:
                raise
            time.sleep(.1)
    # Edge can take longer to release its profile than the launcher's wait.
    # Check the recorded process without deleting markers or killing windows.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not any((launcher.DATA / name).exists() for name in ("server.pid", "server.port", "server.stop")):
            if not launcher.PLAYER.exists() or not launcher.running(launcher.PLAYER, launcher.edge_path()):
                return
        time.sleep(.25)
    raise RuntimeError("原服务或专用播放窗口仍在运行，请先正常关闭播放器再试。")


def restart(launcher, state):
    port, lan, screen = state
    if not port:
        return
    base = f"http://127.0.0.1:{port}"
    launcher.start_service(base, port, lan)
    if lan:
        require(launcher.ready(f"http://{lan}:{port}"), "局域网服务未恢复")
    with launcher.HTTP.open(base + "/assets/admin.js", timeout=5) as response:
        require(response.read() == (launcher.ROOT / "web/admin.js").read_bytes(), "实际服务版本不符")
    if screen:
        launcher.start_player(base, launcher.edge_path())
        until = time.monotonic() + 35
        while time.monotonic() < until:
            with closing(sqlite3.connect((launcher.ROOT / DATABASE).as_uri() + "?mode=ro", uri=True)) as db:
                if db.execute("SELECT 1 FROM devices WHERE seen>?", (time.time() - 15,)).fetchone():
                    return
            time.sleep(.25)
        raise RuntimeError("大屏未回报")


def apply(root, staged, backup, launcher):
    state = service_state(launcher)
    pending = files(staged)
    changed = []
    stopped = False
    starting = False
    try:
        if state[0]:
            print("短暂暂停播放，准备更新。", flush=True)
            stopped = True
            stop(launcher)
        snapshot(root, backup)
        require(service_state(launcher) == (None, None, False), "备份期间播放器已重启")
        for rel, source in pending.items():
            dest = root / rel
            require(dest.resolve() == dest and dest.is_relative_to(root), "安装路径异常")
            if dest.is_file() and digest(dest) == digest(source):
                continue
            if rel.name == "Update.cmd":
                # The currently executing batch file must stay readable through exit.
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, dest)
            changed.append(rel)
        if (backup / MARK).is_file():
            require(digest(root / MARK) == digest(backup / MARK), "院标校验失败")
        starting = bool(state[0])
        restart(launcher, state)
        check_database(root)
    except Exception:
        if changed:
            if starting and (launcher.SERVER.exists() or launcher.PLAYER.exists()):
                stop(launcher)
            for rel in reversed(changed):
                original = backup / rel
                if original.is_file():
                    shutil.copy2(original, root / rel)
                else:
                    (root / rel).replace(staged / rel)
            for suffix in (("", "-shm", "-wal") if starting else ()):
                dbfile = Path(str(DATABASE) + suffix)
                if (backup / dbfile).is_file():
                    shutil.copy2(backup / dbfile, root / dbfile)
                elif (root / dbfile).exists():
                    (root / dbfile).replace(staged / dbfile.name)
            print("已恢复更新前的程序和数据库。", flush=True)
        if stopped and not launcher.SERVER.exists():
            restart(launcher, state)
        raise


def update(root, work):
    require(all((root / name).is_file() for name in REQUIRED) and (root / DATABASE).is_file(),
            "请将 Update.cmd 放在已初始化的播放器目录中")
    current = installed_version(root)
    print(f"当前版本 {current}，正在检查 GitHub 正式版。", flush=True)
    release = latest()
    tag = release["tag_name"]
    if version(tag) <= version(current):
        print(f"GitHub 最新版 {tag}，无需更新。")
        return
    _, asset = release_info(release)
    package = work / ARCHIVE
    download(asset, package)
    staged = work / "new"
    unpack(package, asset, staged)
    require(installed_version(staged) == tag, "包内版本与 GitHub 标签不同")
    sys.path.insert(0, str(root))
    import launcher
    require(launcher.ROOT == root, "播放器目录不匹配")
    backup = root.parent / (root.name + "-backups") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    require(backup.resolve() == backup, "备份路径异常")
    apply(root, staged, backup, launcher)
    print(f"已更新至 {tag}。备份位置 {backup}")


def prepare(work):
    root = Path(__file__).resolve().parent
    # The running interpreter locks its DLLs. Hand off to a temporary copy
    # outside the player's directory before touching any installed files.
    require(work.parent == root.parent and work.name.startswith(".update-"), "临时目录无效")
    work.mkdir()
    runtime = work / "runtime"
    runtime.mkdir()
    for path in (root / "runtime").iterdir():
        if path.is_file():
            shutil.copy2(path, runtime / path.name)
    worker = work / "worker.py"
    worker.write_text(Path(__file__).read_text(encoding="utf8").split("\n# Python updater\n", 1)[1],
                      encoding="utf8")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3:
            prepare(Path(sys.argv[2]).resolve())
        else:
            root = Path(sys.argv[1]).resolve().parent
            work = Path(__file__).resolve().parent
            with (root.parent / (root.name + ".update.lock")).open("a+b") as lock:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                update(root, work)
    except Exception as error:
        print("更新未完成。", error if isinstance(error, RuntimeError) else type(error).__name__)
        sys.exit(1)
