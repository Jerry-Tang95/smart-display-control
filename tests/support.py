import os
import secrets
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


class Lab:
    def __init__(self, port):
        if port == 8765:
            raise ValueError("Lab requires an isolated port")
        self.url = f"http://127.0.0.1:{port}"
        self.port = port
        self.data = Path(tempfile.mkdtemp(prefix=f".test-{port}-", dir=ROOT))
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(executable_path=EDGE, headless=True)
        self.admin = self.pw.request.new_context(base_url=self.url, extra_http_headers={"X-Display": "1"})
        self.server = None
        try:
            self.start()
            self.credentials = dict(name=secrets.token_urlsafe(2), password=secrets.token_urlsafe(18))
            self.post("login", dict(self.credentials, code=(self.data / "setup.txt").read_text()))
            self.tv = self.browser.new_page(base_url=self.url, viewport={"width": 1920, "height": 1080})
            self.tv.on("pageerror", lambda error: print("PAGE ERROR", error, flush=True))
            self.tv.goto(self.url + "/display#" + (self.data / "pair.txt").read_text())
            self.tv.wait_for_selector("img", timeout=10000)
        except BaseException:
            self.close()
            raise

    def service_args(self):
        return ["run.py", "--port", str(self.port)]

    def start(self):
        self.ready = False
        with socket.socket() as probe:
            probe.settimeout(0.15)
            if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                raise RuntimeError(f"Lab port {self.port} is already in use")
        self.server = subprocess.Popen(
            [str(ROOT / ".venv/Scripts/python.exe"), *self.service_args()],
            cwd=ROOT,
            env=dict(os.environ, DISPLAY_DATA=str(self.data), DISPLAY_MB="4"),
        )
        until = time.monotonic() + 45
        while time.monotonic() < until:
            if self.server.poll() is not None:
                raise RuntimeError("Isolated service exited at startup")
            if not (self.data / "server.pid").is_file():
                time.sleep(0.05)
                continue
            try:
                if self.admin.get("/api/setup", timeout=500).ok:
                    self.ready = True
                    return
            except Exception:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError("Startup failed")

    def stop(self):
        if self.server is None or self.server.poll() is not None:
            return
        # On Windows the venv launcher and the Python process have different
        # PIDs. Killing only the launcher races the child's open WAL handles.
        # run.py clears old stop requests before publishing the port record.
        # A slow cold start must not miss a request sent during import.
        until = time.monotonic() + 45
        while self.server.poll() is None:
            if self.ready or (self.data / "server.port").is_file():
                (self.data / "server.stop").touch()
                self.server.wait(timeout=30)
                break
            if time.monotonic() >= until:
                raise RuntimeError("Isolated server has no port record after startup timeout")
            time.sleep(0.1)
        assert not (self.data / "server.pid").exists()

    def close(self):
        try:
            self.browser.close()
        finally:
            try:
                self.stop()
            finally:
                self.pw.stop()

    def post(self, path, data):
        r = self.admin.post("/api/" + path, data=data)
        assert r.ok, r.text()
        return r.json()

    def get(self, path):
        return self.admin.get("/api/" + path).json()

    def upload(self, path, name, mime):
        file = dict(name=name, mimeType=mime, buffer=path.read_bytes())
        r = self.admin.post("/api/media", multipart={"file": file})
        assert r.ok, r.text()
        return r.json()["id"]

    def playlist(self):
        items = [
            self.upload(ROOT / "demo/0.jpg", "test.jpg", "image/jpeg"),
            self.upload(ROOT / "demo/1.jpg", "test.jpg", "image/jpeg"),
            self.upload(ROOT / "test.mp4", "test.mp4", "video/mp4"),
        ]
        scene = self.get("catalog")["scenes"][0]
        scene["items"] = [dict(id=i, seconds=4) for i in items]
        self.post("scenes", scene)
        self.post("control", dict(action="auto"))
        return items
