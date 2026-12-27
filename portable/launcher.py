"""Local launcher for the unpacked Windows player."""

import argparse
import ctypes
import ipaddress
import json
import os
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SERVER = DATA / "server.pid"
PLAYER = DATA / "player.pid"
PROFILE = DATA / "edge-profile"
PYTHON = ROOT / "runtime" / "python.exe"
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def edge_path():
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        path = Path(os.environ[key]) / "Microsoft/Edge/Application/msedge.exe"
        if path.is_file():
            return path
    raise RuntimeError("Microsoft Edge was not found. Install Edge or contact IT.")


def running(pid_file, expected):
    if not pid_file.exists():
        return None
    pid = int(pid_file.read_text(encoding="ascii"))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        if ctypes.get_last_error() == 87:
            return None
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        process = wintypes.HANDLE(handle)
        if kernel.WaitForSingleObject(process, 0) == 0:
            return None
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if not kernel.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)):
            error = ctypes.get_last_error()
            if kernel.WaitForSingleObject(process, 500) == 0:
                return None
            raise ctypes.WinError(error)
        if Path(buffer.value).resolve() != expected.resolve():
            raise RuntimeError("PID belongs to another application. Check " + pid_file.name)
        return pid
    finally:
        kernel.CloseHandle(process)


def ready(base):
    with HTTP.open(base + "/api/setup", timeout=1) as response:
        return isinstance(json.load(response).get("needed"), bool)


def local_port(requested):
    """Use the port bound by this copy, even when the user double-clicks Admin."""
    pid = running(SERVER, PYTHON)
    if pid:
        try:
            owner, port = map(int, (DATA / "server.port").read_text(encoding="ascii").split(":"))
        except (OSError, ValueError) as error:
            raise RuntimeError("Cannot verify this player's port. Wait for startup or restart it.") from error
        if owner != pid or not 1024 <= port <= 65535:
            raise RuntimeError("This player's port record is invalid. Restart this player.")
        if requested is not None and requested != port:
            raise RuntimeError(f"This player is using port {port}. Stop it before changing ports.")
        return port
    return 8765 if requested is None else requested


def start_service(base, port, lan):
    """Return True for a newly started service, False when reusing an existing one."""
    if running(SERVER, PYTHON):
        local_port(port)
        if not ready(base):
            raise RuntimeError("The local service did not respond.")
        if lan:
            raise RuntimeError("Stop the existing service before changing its LAN address.")
        return False
    if SERVER.exists() and not running(SERVER, PYTHON):
        SERVER.unlink(missing_ok=True)
    DATA.mkdir(exist_ok=True)
    args = [str(PYTHON), "-B", str(ROOT / "run.py"), "--port", str(port)]
    if lan:
        args.extend(["--lan", str(ipaddress.IPv4Address(lan))])
    env = dict(os.environ, DISPLAY_DATA=str(DATA))
    with (DATA / "startup.log").open("ab") as log:
        child = subprocess.Popen(
            args,
            cwd=ROOT,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    for _ in range(100):
        if child.poll() is not None:
            raise RuntimeError("Service start failed. Check data/startup.log and port " + str(port))
        if SERVER.exists() and int(SERVER.read_text()) == child.pid:
            try:
                if (DATA / "server.port").is_file() and local_port(port) == port and ready(base):
                    return True
            except (OSError, RuntimeError, ValueError):
                pass
        time.sleep(0.2)
    raise RuntimeError("Service startup timed out. Check data/server.log.")


def start_player(base, edge):
    if running(PLAYER, edge):
        return
    code = (DATA / "pair.txt").read_text(encoding="ascii").strip()
    child = subprocess.Popen(
        [
            str(edge),
            "--user-data-dir=" + str(PROFILE),
            "--no-first-run",
            # This dedicated display must be able to play remotely selected audio.
            "--autoplay-policy=no-user-gesture-required",
            # Edge can defer audio loading when another window covers the display.
            "--disable-backgrounding-occluded-windows",
            "--disable-features=CalculateNativeWinOcclusion",
            "--kiosk",
            base + "/display#" + code,
            "--edge-kiosk-type=fullscreen",
        ],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    PLAYER.write_text(str(child.pid), encoding="ascii")


def close_player():
    if not PLAYER.exists():
        return
    edge = edge_path()
    pid = running(PLAYER, edge)
    if pid:
        user = ctypes.windll.user32
        callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @callback
        def close(hwnd, unused):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user.IsWindowVisible(hwnd):
                user.PostMessageW(hwnd, 0x0010, 0, 0)
            return True

        user.EnumWindows(close, 0)
        for _ in range(30):
            if not running(PLAYER, edge):
                break
            time.sleep(0.1)
        else:
            print("If the kiosk remains open, close it with Alt+F4.")
            return
    PLAYER.unlink(missing_ok=True)


def stop():
    try:
        close_player()
    except OSError as error:
        print("Could not close the Edge window. Use Alt+F4.", error)
    if running(SERVER, PYTHON):
        (DATA / "server.stop").touch()
        for _ in range(100):
            if not SERVER.exists():
                return
            time.sleep(0.2)
        raise RuntimeError("Service did not stop. Check data/server.log.")
    SERVER.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["start", "stop", "admin", "lan"])
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    if args.port is not None and not 1024 <= args.port <= 65535:
        raise ValueError("Invalid port")
    if args.action == "stop":
        stop()
        return
    args.port = local_port(args.port)
    base = "http://127.0.0.1:" + str(args.port)
    if args.action == "admin":
        if not running(SERVER, PYTHON) or not ready(base):
            raise RuntimeError("Start this player first.")
        os.startfile(base + "/admin")
        return
    edge = edge_path()
    lan = None
    if args.action == "lan":
        lan = input("Approved LAN IPv4 address of this PC: ").strip()
        if not lan:
            raise ValueError("A LAN IPv4 address is required.")
    started = start_service(base, args.port, lan)
    if not started:
        print("Reusing the running service. Its network mode is unchanged.")
    elif lan:
        address = f"http://{lan}:{args.port}/admin"
        (DATA / "LAN.txt").write_text(address, encoding="ascii")
        print("LAN:", address)
    else:
        (DATA / "LAN.txt").unlink(missing_ok=True)
    start_player(base, edge)
    print("Admin:", base + "/admin")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        print("Smart Display:", error, file=sys.stderr)
        sys.exit(1)
