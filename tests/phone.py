"""Both launch modes on loopback. Optional decoder runs only from a test dependency directory."""

import subprocess
import sys
from pathlib import Path

from acceptance import wait
from remote import operator
from support import Lab, ROOT

HOST = "192.168.11.203"
PORT = 8832
ADDRESS = f"http://{HOST}:{PORT}/admin"


class TwoSockets(Lab):
    def service_args(self):
        # No LAN listener. Substitute a second ephemeral loopback socket for
        # the configured LAN socket, while still exercising run.py's logic.
        code = f"""
import asyncio, run
from types import SimpleNamespace
listen = run.listen
def local(address, port):
    if address == "{HOST}":
        return listen("127.0.0.1", 0)
    return listen(address, port)
run.listen = local
asyncio.run(run.run(SimpleNamespace(lan="{HOST}", port={PORT})))
"""
        return ["-B", "-c", code]


def decode(path, decoder):
    env = Path(decoder).resolve()
    assert env.is_dir()
    subprocess.run([str(ROOT / ".venv/Scripts/python.exe"), "-B", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
from PIL import Image
import zxingcpp
with Image.open(sys.argv[2]) as image:
    result = zxingcpp.read_barcode(image)
    assert result and result.text == sys.argv[3]
""", str(env), str(path), ADDRESS], check=True)
    print("Independent ZXing decoder matched exact admin URL without credentials or pairing data PASS")


def check(lab, enabled):
    errors = []
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), viewport=dict(width=1280, height=850))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("**/wordmark.png", lambda route: route.abort())
    page.goto(lab.url + "/admin")
    page.click('nav [data-id="4"]')
    page.wait_for_selector("#deviceName")
    assert lab.tv.request.get("/api/admin-code").status == 401
    assert operator(lab).get("/api/admin-code").status == 403
    assert "admin_address" not in lab.get("catalog?view=dashboard")
    if not enabled:
        assert lab.admin.get("/api/admin-code").status == 409
        assert not page.locator("#showAddress").count()
        assert "仅限" in page.inner_text(".device-access")
        print("Local-only service does not generate or offer a LAN login code PASS")
        return
    assert page.input_value(".address-row input") == ADDRESS
    assert not page.locator("#loginQr img").count()
    page.click("#showAddress")
    wait(lambda: page.locator("#loginQr img").evaluate("img => img.naturalWidth > 0"))
    image = lab.admin.get("/api/admin-code")
    assert image.headers["content-type"] == "image/png" and image.headers["cache-control"] == "no-store"
    target = lab.data / "synthetic-qr.png"
    target.write_bytes(image.body())
    if len(sys.argv) > 1:
        decode(target, sys.argv[1])
    for width in (320, 390, 768, 1440):
        page.set_viewport_size(dict(width=width, height=844))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        box = page.locator("#loginQr img").bounding_box()
        assert box["width"] >= 230 and abs(box["width"] - box["height"]) < 1
    page.click("#showAddress")
    assert not page.locator("#loginQr img").count() and not errors
    print("Simulated LAN mode, administrator only, exact URL, on-demand reveal, hide and four layouts PASS")


if __name__ == "__main__":
    for factory in (Lab, TwoSockets):
        test = factory(PORT)
        try:
            check(test, factory is TwoSockets)
        finally:
            test.close()
