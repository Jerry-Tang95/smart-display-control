"""Retries after an interrupted transfer and a lost response, including a service restart."""

import secrets
import sqlite3
from contextlib import closing

from acceptance import command, wait
from music import audio_file
from remote import operator
from support import Lab, ROOT


def ui(lab):
    errors = []
    page = lab.browser.new_page(storage_state=lab.admin.storage_state(), has_touch=True,
                                viewport=dict(width=390, height=844))
    page.set_default_timeout(9000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(lab.url + "/admin")
    page.wait_for_selector(".cards")
    page.tap("#menu")
    page.tap('nav [data-id="1"]')
    page.tap('[data-action="upload"]')
    page.fill('dialog [name=category]', "临时分组")
    # Let the real browser stream multipart bytes. Playwright route.fetch can
    # omit file-backed request bodies and would not simulate a committed upload.
    page.evaluate("""() => {
        window.requestsSeen = [];
        const send = XMLHttpRequest.prototype.send;
        const header = XMLHttpRequest.prototype.setRequestHeader;
        XMLHttpRequest.prototype.setRequestHeader = function(name, value) {
            if (name === 'X-Upload-Id') this.uploadKey = value;
            return header.call(this, name, value);
        };
        XMLHttpRequest.prototype.send = function(body) {
            requestsSeen.push(this.uploadKey);
            if (requestsSeen.length === 1) {
                const complete = this.onload;
                this.onload = () => this.status === 200 ? this.onerror() : complete.call(this);
            } else if (requestsSeen.length === 2) {
                setTimeout(() => this.onerror(), 1);
                return;
            }
            return send.call(this, body);
        };
    }""")
    page.set_input_files("#files", [ROOT / "demo/0.jpg", ROOT / "demo/1.jpg", ROOT / "demo/2.jpg"])
    page.wait_for_selector("#pauseUploads:text('继续上传')")
    assert page.evaluate("requestsSeen.length === 1") and len(lab.get("catalog")["media"]) == 6
    page.tap("#pauseUploads")
    wait(lambda: page.locator("#uploads .upload-error").count() == 2)
    page.wait_for_selector("#pauseUploads:text('继续上传')")
    page.tap("#pauseUploads")
    page.wait_for_selector("#retryUploads")
    assert len(lab.get("catalog")["media"]) == 7
    page.tap("#retryUploads")
    wait(lambda: "已完成 3 / 3" in page.inner_text("#uploadStatus"))
    assert "已核对" in page.inner_text("#uploads")
    assert page.evaluate("requestsSeen.length===4 && requestsSeen[1]===requestsSeen[3] && new Set(requestsSeen).size===3")
    assert len(lab.get("catalog")["media"]) == 8
    wait(lambda: page.locator(".tiles article").count() == 3)
    assert page.input_value("#category") == "folder:临时分组"
    assert page.evaluate("modal.scrollWidth <= modal.clientWidth")
    assert not errors, errors
    print("Mobile pause, resume, lost response, failed request, receipt check and selective retry without duplicates PASS")

    page.add_init_script("""const realSend = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.send = function(...args) {
            setTimeout(() => realSend.apply(this, args), 600);
        };""")
    page.reload()
    page.wait_for_selector(".cards")
    page.tap("#menu")
    page.tap('nav [data-id="1"]')
    page.tap('[data-action="upload"]')
    page.set_input_files("#files", [ROOT / "demo/1.jpg", ROOT / "demo/2.jpg"])
    page.tap("#pauseUploads")
    page.wait_for_selector("#pauseUploads:text('继续上传')")
    assert len(lab.get("catalog")["media"]) == 9
    page.tap("#pauseUploads")
    wait(lambda: page.inner_text("#uploads").count("上传完成") == 2)
    assert len(lab.get("catalog")["media"]) == 10
    page.close()
    print("User pause lets current file finish, no hidden next transfer, explicit resume PASS")


def api(lab):
    assert lab.data.name.startswith(".test-8831-")
    staff = operator(lab)
    key = secrets.token_hex(16)
    url = "/api/uploads/receipt"
    assert staff.post(url, data=dict(key=key)).status == 403
    assert lab.admin.post(url, data=dict(key=1)).status == 400
    assert lab.post("uploads/receipt", dict(key=key))["saved"] is None

    def send(path, name="重复.jpg"):
        return lab.admin.post("/api/media", multipart={
            "file": dict(name=name, mimeType="image/jpeg", buffer=path.read_bytes()),
        }, headers={"X-Upload-Id": key})

    orig = ROOT / "demo/1.jpg"
    item = send(orig).json()["id"]
    other = dict(name=secrets.token_hex(7), password=secrets.token_hex(18))
    lab.post("users", dict(other, role="admin"))
    second = lab.pw.request.new_context(base_url=lab.url, extra_http_headers={"X-Display": "1"})
    try:
        assert second.post("/api/login", data=other).ok
        assert second.post(url, data={"key": key}).json() == {"saved": None}
    finally:
        second.dispose()
    assert send(orig).json()["id"] == item
    assert send(ROOT / "demo/2.jpg").status == 409
    assert send(orig, "另一张.jpg").status == 409
    lab.tv.goto("about:blank")
    lab.stop()
    lab.start()
    lab.tv.goto(lab.url + "/display")
    command(lab, "auto")
    assert lab.post("uploads/receipt", dict(key=key))["saved"] == dict(id=item, resource="media")
    assert send(orig).json()["id"] == item
    assert lab.admin.delete(f"/api/media/{item}").ok
    assert send(orig).status == 409

    audio = lab.data / "示意音效.wav"
    audio_file(audio, 370)
    key = secrets.token_hex(16)
    ids = []
    for _ in range(2):
        response = lab.admin.post("/api/music", headers={"X-Upload-Id": key}, multipart={
            "file": dict(name=audio.name, mimeType="audio/wav", buffer=audio.read_bytes())
        })
        ids.append(response.json()["id"])
    assert ids[0] == ids[1] and len(lab.get("catalog")["music"]) == 1
    name = lab.post("backup", {})["name"]
    with closing(sqlite3.connect(lab.data / "backups" / name / "snapshot.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM upload_receipts").fetchone()[0] == 0
    assert lab.post("backup/verify", dict(name=name))["version"] == 4
    with closing(sqlite3.connect(lab.data / "display.sqlite")) as db, db:
        db.execute("UPDATE upload_receipts SET created=0 WHERE request_id=?", (key,))
    assert lab.post("uploads/receipt", dict(key=key))["saved"] is None
    assert lab.get("catalog")["music"][0]["id"] == ids[0]
    print("Receipt invisible to a different administrator and after simulated expiry, music retained PASS")
    assert not list((lab.data / "media").glob("*.part*"))
    print("Retry survives restart, rejects changed inputs and removed files, audio dedup and receipt-free backup PASS")


if __name__ == "__main__":
    lab = Lab(8831)
    try:
        ui(lab)
        api(lab)
    finally:
        lab.close()
