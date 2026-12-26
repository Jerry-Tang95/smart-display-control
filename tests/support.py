import os
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


class Lab:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"
        self.port = port
        self.data = ROOT / f".test-{port}-{int(time.time())}"
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(executable_path=EDGE, headless=True)
        self.admin = self.pw.request.new_context(base_url=self.url, extra_http_headers={"X-Display": "1"})
        self.start()
        self.credentials = dict(name="Lab", password="Test-" + os.urandom(12).hex())
        self.post("login", dict(self.credentials, code=(self.data / "setup.txt").read_text()))
        self.tv = self.browser.new_page(base_url=self.url, viewport={"width": 1920, "height": 1080})
        self.tv.on("pageerror", lambda error: print("PAGE ERROR", error, flush=True))
        self.tv.goto(self.url + "/display#" + (self.data / "pair.txt").read_text())
        self.tv.wait_for_selector("img", timeout=10000)

    def start(self):
        self.server = subprocess.Popen(
            [
                str(ROOT / ".venv/Scripts/python.exe"),
                "-m",
                "uvicorn",
                "server:app",
                "--port",
                str(self.port),
                "--no-access-log",
                "--log-level",
                "warning",
            ],
            cwd=ROOT,
            env=dict(os.environ, DISPLAY_DATA=str(self.data), DISPLAY_MB="4"),
        )
        for _ in range(100):
            try:
                if self.admin.get("/api/setup", timeout=500).ok:
                    return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("Startup failed")

    def stop(self):
        self.server.terminate()
        self.server.wait()

    def close(self):
        self.stop()
        self.browser.close()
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
