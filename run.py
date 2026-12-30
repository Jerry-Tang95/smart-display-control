"""Single instance launcher for the Windows display host."""

import argparse
import asyncio
import ipaddress
import logging
import os
import socket
import tempfile
from contextlib import ExitStack
from logging.handlers import RotatingFileHandler

import uvicorn

from server import DATA, app


def listen(address, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((address, port))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


def publish_pid(pid):
    # The portable launcher reads this file as soon as it appears. Publish
    # complete digits in one operation, without replacing another instance.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="ascii", dir=pid.parent, prefix=".server-", delete_on_close=False
    ) as marker:
        marker.write(str(os.getpid()))
        marker.close()
        if os.name == "nt":
            os.rename(marker.name, pid)  # Windows refuses an existing target.
        else:
            os.link(marker.name, pid)


async def run(args):
    DATA.mkdir(parents=True, exist_ok=True)
    pid = DATA / "server.pid"
    endpoint = DATA / "server.port"
    stop = DATA / "server.stop"
    addresses = ["127.0.0.1"]
    if args.lan:
        ip = ipaddress.IPv4Address(args.lan)
        if not any(
            ip in ipaddress.ip_network(subnet) for subnet in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            raise ValueError("LAN must be a private IPv4 address")
        addresses.append(str(ip))
    with ExitStack() as stack:
        sockets = [stack.enter_context(listen(address, args.port)) for address in addresses]
        # Share only a successfully bound private address. Never derive a
        # phone login URL from the Host header, an adapter scan or LAN.txt.
        app.state.admin_address = f"http://{addresses[1]}:{args.port}/admin" if args.lan else None
        try:
            publish_pid(pid)
        except FileExistsError as exc:
            raise RuntimeError("Existing server.pid. Verify your instance before removing a stale file.") from exc
        stack.callback(pid.unlink, missing_ok=True)
        stop.unlink(missing_ok=True)
        stack.callback(stop.unlink, missing_ok=True)
        pending = endpoint.with_suffix(".port.tmp")
        pending.write_text(f"{os.getpid()}:{sockets[0].getsockname()[1]}", encoding="ascii")
        pending.replace(endpoint)
        stack.callback(endpoint.unlink, missing_ok=True)
        handler = RotatingFileHandler(DATA / "server.log", maxBytes=2097152, backupCount=3, encoding="utf8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.basicConfig(handlers=[handler], level=logging.INFO)
        config = uvicorn.Config(
            app,
            port=args.port,
            access_log=False,
            log_config=None,
            proxy_headers=False,
            timeout_graceful_shutdown=3,
            server_header=False,
        )
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve(sockets=sockets))
        while not task.done():
            if stop.exists():
                server.should_exit = True
            await asyncio.sleep(0.25)
        await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--lan")
    asyncio.run(run(parser.parse_args()))
