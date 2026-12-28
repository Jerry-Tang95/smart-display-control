"""Cover generation for old and new media, including the paired player's actual image sizes."""
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageDraw

from acceptance import ack, wait
from hall import guest, report
from hall_api import item
from support import Lab, ROOT


def dimensions(response):
    assert response.ok
    with Image.open(BytesIO(response.body())) as image:
        return image.size


def check(lab):
    tv = lab.tv
    fixture = lab.data / "portrait.jpg"
    image = Image.new("RGB", (1080, 1920), "#fff9dc")
    ImageDraw.Draw(image).text((20, 20), "Synthetic cover", fill="navy")
    image.save(fixture)
    portrait = lab.upload(fixture, "portrait.jpg", "image/jpeg")
    video = lab.upload(ROOT / "demo/guangda/tour.mp4", "studio.mp4", "video/mp4")
    project = dict(item(portrait), kind="projects", title="项目示意")
    case = dict(item(video), kind="cases", title="视频示意")
    hall = lab.get("hall")
    doc = dict(config=dict(hall["live"], cards=[project, case]), edit=hall["edit"], approved=True)
    draft = lab.post("hall", dict(doc, action="draft"))
    assert tv.request.get(f"/thumb/{video}?cover=1").status == 403
    lab.post("hall", dict(doc, **draft, action="publish"))
    ack(lab, lab.get("status")["version"])
    assets = {m["id"]: m for m in lab.get("catalog")["media"]}
    folder = lab.data / "media"
    paths = [folder / assets[mid]["filename"] for mid in (portrait, video)]
    covers = [p.with_name(p.name + ".cover-v1.jpg") for p in paths]
    wait(lambda: all(p.is_file() for p in covers), 20)
    assert dimensions(lab.admin.get(f"/thumb/{portrait}")) == (152, 270)
    assert dimensions(tv.request.get(f"/thumb/{portrait}?cover=1")) == (1080, 1920)
    assert dimensions(tv.request.get(f"/thumb/{video}?cover=1")) == (1280, 720)
    print("New portrait, video, library thumbnail and protected draft PASS")
    before = [sha256(p.read_bytes()).digest() for p in paths]
    original = lab.get("hall")
    tv.goto("about:blank")
    lab.stop()
    for path in covers:
        path.unlink()
    lab.start()
    wait(lambda: all(p.is_file() for p in covers), 20)
    assert [sha256(p.read_bytes()).digest() for p in paths] == before
    assert original == lab.get("hall")
    tv.goto(lab.url + "/display")
    tv.wait_for_selector("#touchEntry")
    tv.click("#touchEntry")
    report(lab, "home")
    for section, mid, size in [("projects", portrait, [1080, 1920]), ("cases", video, [1280, 720])]:
        guest(tv, section)
        img = tv.locator(f'img[src="/thumb/{mid}?cover=1"]').first
        img.scroll_into_view_if_needed()
        wait(lambda: img.evaluate("e=>e.naturalWidth>0"))
        assert img.evaluate("e=>[e.naturalWidth,e.naturalHeight]") == size
    guest(tv, "detail:0")
    assert tv.locator("video").get_attribute("poster") == f"/thumb/{video}?cover=1"
    print("Legacy rebuild, original bytes, published links, project and case display, video poster PASS")
    tv.goto("about:blank")
    lab.stop()
    times = [p.stat().st_mtime_ns for p in covers]
    lab.start()
    assert times == [p.stat().st_mtime_ns for p in covers]
    assert lab.admin.delete(f"/api/media/{video}").status == 409
    print("Restart reuse and existing reference protection PASS")


if __name__ == "__main__":
    lab = Lab(8845)
    try:
        check(lab)
    finally:
        lab.close()
