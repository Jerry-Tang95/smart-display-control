"""Offline patch worker, run by the selected player's embedded Python."""

import ctypes
import ipaddress
import json
import msvcrt
import os
import shutil
import socket
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from update import (DATABASE, MARK, check_database, digest, installed_version, require,
                    restart as restore_player, service_state, snapshot, version)

PATCH = HERE / "patch.zip"
PATCH_SHA = "@PAYLOAD_SHA256@"
CUSTOM_START = {"Start.cmd", "Start-LAN.cmd", "Stop.cmd", "Open-Admin.cmd"}


def local_only(event, args):
    # Service health checks may use loopback or the original LAN address of this PC.
    if event in ("socket.connect", "socket.getaddrinfo"):
        host = args[1][0] if event == "socket.connect" else args[0]
        address = ipaddress.ip_address(host)
        if not address.is_loopback:
            with socket.socket() as probe:
                probe.bind((str(address), 0))


def confirm(root, old, new, backup, state, size):
    detail = (f"播放器  {root}\n版本  {old} → {new}\n备份  {backup}\n"
              f"预计备份大小  {size / 1024**3:.2f} GB\n\n"
              "将先备份并校验，再更新程序。保留素材、配置和院标。\n")
    detail += "会短暂停播并按原设置恢复。" if state[0] else "更新后保持停止。"
    print(detail, flush=True)
    if sys.stdin.isatty():
        return ctypes.windll.user32.MessageBoxW(
            None, detail + "\n\n确认更新这个播放器吗？", "离线更新", 0x10000 | 0x100 | 0x24) == 6
    return input("确认更新请输 Y 并回车，其他输入取消。").strip().upper() == "Y"


def preflight(root, manifest):
    # Unchanged release files must already be present. Only the published delta can be written.
    files = manifest["files"]
    delta = set(manifest["delta"])
    require(delta <= files.keys() and not delta.intersection(CUSTOM_START), "更新清单异常")
    for name, expected in files.items():
        path = root / name
        require(path.is_relative_to(root) and path.resolve() == path and
                path.relative_to(root).parts[0].lower() != "data" and path != root / MARK,
                "播放器程序路径异常")
        if name not in delta and name not in CUSTOM_START:
            require(path.is_file() and digest(path) == expected,
                    f"原播放器缺少或修改了 {name}。请核对所选目录或使用完整免安装包迁移。")
    require((root / "launcher.py").is_file(), "未找到播放器启动器")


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
    # The launcher can return just before a slow Edge process releases its
    # profile. A leftover player.pid alone is not evidence of a live window.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not any((launcher.DATA / name).exists() for name in ("server.pid", "server.port", "server.stop")):
            if not launcher.PLAYER.exists() or not launcher.running(launcher.PLAYER, launcher.edge_path()):
                return
        time.sleep(.25)
    raise RuntimeError("原服务或专用播放窗口仍在运行，请先正常关闭播放器再试。")


def restart(launcher, state):
    def start_service(base, port, lan):
        try:
            launcher.start_service(base, port, lan)
        except ValueError:
            # The existing launcher can read server.pid between creation and
            # its first write. Wait for this child instead of starting a second.
            until = time.monotonic() + 30
            while time.monotonic() < until:
                try:
                    if (launcher.running(launcher.SERVER, launcher.PYTHON)
                            and launcher.local_port(port) == port and launcher.ready(base)):
                        return
                except (ValueError, RuntimeError, OSError):
                    pass
                time.sleep(.2)
            raise RuntimeError("未能核对原端口上的播放器服务，请检查启动状态。") from None

    # Retain the standard LAN, served-file and screen checks for both versions.
    player = SimpleNamespace(**vars(launcher))
    player.start_service = start_service
    restore_player(player, state)


def rollback(root, backup, changed, starting, launcher):
    if starting and (launcher.SERVER.exists() or launcher.PLAYER.exists()):
        stop(launcher)
    restore = list(reversed(changed))
    if starting:
        restore.extend(Path(str(DATABASE) + suffix) for suffix in ("", "-shm", "-wal"))
    for rel in restore:
        if (backup / rel).is_file():
            shutil.copy2(backup / rel, root / rel)
        else:
            (root / rel).unlink(missing_ok=True)


def install(root, backup, state, launcher, staged, manifest):
    changed = []
    starting = stopped = False
    try:
        require(service_state(launcher) == state, "播放状态已改变，请重新运行更新。")
        if state[0]:
            print("正在暂停播放。", flush=True)
            stopped = True
            stop(launcher)
        snapshot(root, backup)
        # Edge may leave a stale player.pid after its window has already exited.
        # Check the process and port just as we did before taking the backup.
        require(service_state(launcher) == (None, None, False), "备份期间播放器已重启")
        print("备份校验通过，正在更新程序。", flush=True)
        for name in manifest["delta"]:
            rel = Path(name)
            dest = root / rel
            require(dest.resolve() == dest and dest.is_relative_to(root), "目标路径已改变")
            if dest.is_file() and digest(dest) == manifest["files"][name]:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged / rel, dest)
            changed.append(rel)
        for name in manifest["delta"]:
            require(digest(root / name) == manifest["files"][name], "新版文件校验失败")
        if (backup / MARK).exists():
            require(digest(root / MARK) == digest(backup / MARK), "院标校验失败")
        require(installed_version(root) == manifest["target"], "版本校验失败")
        if state[0]:
            print("正在恢复原端口与播放状态。", flush=True)
            starting = True
            restart(launcher, state)
            check_database(root)
    except BaseException as exc:
        print(f"异常阶段  {type(exc).__name__}。备份位置  {backup}", flush=True)
        if changed:
            print("更新未通过，正在恢复原版。", flush=True)
            rollback(root, backup, changed, starting, launcher)
            print("已还原原版程序。", flush=True)
        if stopped and not launcher.SERVER.exists():
            restart(launcher, state)
        raise


def update_player(root):
    require(digest(PATCH) == PATCH_SHA, "离线包 SHA-256 校验失败，请重新复制。")
    with zipfile.ZipFile(PATCH) as patch:
        manifest = json.loads(patch.read("manifest.json"))
        tag = manifest["target"]
        current = installed_version(root)
        print(f"当前版本 {current}，离线包版本 {tag}。", flush=True)
        if version(current) >= version(tag):
            print("目前已是相同或更新版本，无需更新。")
            return
        require(current in manifest["supported"], "当前版本不适用此离线包，请使用完整免安装包迁移。")
        print("正在检查原播放器文件，请稍候。", flush=True)
        preflight(root, manifest)
        sys.path.insert(0, str(root))
        import launcher
        require(launcher.ROOT == root and launcher.DATA == root / "data", "原播放器位置不符")
        state = service_state(launcher)
        backup = root.parent / (root.name + "-backups") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        require(backup.resolve() == backup and not backup.exists(), "无法确认备份位置")
        size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
        require(shutil.disk_usage(root.parent).free > size + 64 * 1024**2,
                f"备份空间不足，请至少留出 {size / 1024**3 + 0.1:.2f} GB 后重试。")
        if not confirm(root, current, tag, backup, state, size):
            print("已取消，播放器未更改。")
            return
        with tempfile.TemporaryDirectory(dir=root.parent, prefix=".offline-") as temp:
            staged = Path(temp)
            for name in manifest["delta"]:
                dest = staged / name
                require(dest.resolve() == dest and dest.is_relative_to(staged), "离线包路径异常")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(patch.read(name))
                require(digest(dest) == manifest["files"][name], "离线文件损坏，请重新复制。")
            install(root, backup, state, launcher, staged, manifest)
        print(f"已更新至 {tag}。完整备份位于 {backup}\n请刷新管理后台。", flush=True)


def main():
    sys.addaudithook(local_only)
    start = Path(sys.argv[1]).resolve(strict=True)
    root = start.parent
    require(start.name.lower() == "start.cmd" and (root / DATABASE).is_file()
            and (root / "README.md").is_file() and (root / "runtime/python.exe") == Path(sys.executable).resolve(),
            "请选择已初始化的原播放器目录中的 Start.cmd。")
    require(not any(p.lower().endswith("-backups") for p in root.parts), "请不要更新备份目录。")
    require(not HERE.is_relative_to(root), "请先将离线包移到原播放器之外，例如桌面。")
    require(not (root / "data").is_junction() and not (root / "data").is_symlink()
            and (root / DATABASE).resolve() == root / DATABASE, "数据目录包含链接，请先检查。")
    lockfile = root.parent / (root.name + ".update.lock")
    require(lockfile.resolve() == lockfile, "更新锁位置异常")
    with lockfile.open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("已有更新在运行，请等待完成。") from exc
        update_player(root)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        if isinstance(error, PermissionError):
            message = "文件被占用或没有写入权限，请关闭正在打开的文件再试。"
        print("更新未完成。", message, flush=True)
        sys.exit(1)
