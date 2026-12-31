"""Real player, synthetic high-resolution portraits. Never depend on a timing threshold."""
from io import BytesIO
from random import Random

from PIL import Image, ImageCms, ImageDraw

from acceptance import ack, wait
from hall import guest, report
from hall_api import item
from support import Lab


def fixtures(lab):
    # 6 megapixels with a deterministic texture and a cutout, below Lab's 4 MiB limit.
    size = (2048, 3072)
    pattern = Image.frombytes("L", (110, 165), Random(0).randbytes(110 * 165))
    channel = pattern.resize(size, Image.Resampling.BICUBIC).point(lambda x: x // 3 + 92)
    alpha = Image.new("L", size)
    ImageDraw.Draw(alpha).ellipse((128, 60, 1920, 3200), fill=255)
    image = Image.merge("RGBA", (channel, Image.new("L", size, 110), channel, alpha))
    path = lab.data / "synthetic.png"
    image.save(path, compress_level=3)
    cutout = lab.upload(path, path.name, "image/png")

    jpeg = lab.data / "sideways.jpg"
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "Synthetic only"
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    Image.new("RGB", (2400, 1600), "#3598ac").save(jpeg, exif=exif, icc_profile=icc)
    regular = lab.upload(jpeg, jpeg.name, "image/jpeg")

    indexed = Image.new("P", (1080, 2160))
    indexed.putpalette([0, 0, 0, 20, 50, 110])
    ImageDraw.Draw(indexed).rectangle((160, 100, 900, 1800), fill=1)
    indexed.save(path, transparency=0)
    gallery = lab.upload(path, "palette.png", "image/png")
    return cutout, regular, gallery


def check(lab):
    tv = lab.tv
    errors = []
    tv.on("pageerror", lambda error: errors.append(str(error)))
    cutout, regular, gallery = fixtures(lab)
    assets = {m["id"]: lab.data / "media" / m["filename"] for m in lab.get("catalog")["media"]}
    original = assets[cutout].read_bytes()

    def view(mid, size):
        path = assets[mid]
        return path.with_name(path.name + f".doctor-{size}-v1.webp")

    def check_image(result, dimensions, transparent):
        assert result.ok and result.headers["cache-control"] == "no-store"
        assert result.headers["content-type"] == "image/webp"
        with Image.open(BytesIO(result.body())) as image:
            assert image.size == dimensions, image.size
            if transparent:
                assert image.getpixel((0, 0))[3] == 0
                assert image.getpixel((image.width // 2, image.height // 2))[3] == 255

    def save(config, action="publish"):
        lab.post("hall", dict(edit=lab.get("hall")["edit"], action=action, approved=True, config=config))
        if action == "publish":
            ack(lab, lab.get("status")["version"])

    initial = lab.get("hall")["live"]
    profile = dict(position="示例职务", x=42, y=7, scale=110, topics=[
        dict(title="虚构专题" + str(i), body="说明", region=area)
        for i, area in enumerate(("eyes", "nose", "body", "face"))
    ])
    doctor = dict(item(cutout), profile=profile, title="示意甲", department="plastic")
    doctor["media"].append(dict(id=gallery))
    config = dict(initial, samples=[s for s in initial["samples"] if s != "doctors"],
                  cards=[doctor, dict(item(regular), title="示意乙")])
    save(config, "draft")
    paths = [view(mid, size) for mid in (cutout, regular) for size in ("card", "detail")]
    paths.append(view(gallery, "detail"))
    wait(lambda: all(p.is_file() for p in paths), 30)
    assert not view(gallery, "card").exists()
    url = f"/media/{cutout}"
    card = url + "?doctor=card"
    detail = url + "?doctor=detail"
    guest_api = lab.pw.request.new_context(base_url=lab.url)
    assert guest_api.get(card).status == 401
    guest_api.dispose()
    assert tv.request.get(detail).status == 403
    check_image(lab.admin.get(card), (640, 960), True)
    check_image(lab.admin.get(detail), (1280, 1920), True)
    check_image(lab.admin.get(f"/media/{regular}?doctor=card"), (640, 960), False)
    with Image.open(assets[regular]) as source, Image.open(view(regular, "card")) as card_image:
        assert card_image.info["icc_profile"] == source.info["icc_profile"] and not card_image.getexif()
    check_image(lab.admin.get(f"/media/{gallery}?doctor=detail"), (960, 1920), True)
    sizes = [view(cutout, kind).stat().st_size for kind in ("card", "detail")]
    assert 0 < sizes[0] < sizes[1] < len(original) // 3
    assert lab.admin.get(url).body() == original
    print(f"Original {len(original)}, card {sizes[0]}, detail {sizes[1]} bytes. Alpha, EXIF, ICC and draft isolation PASS")

    save(config)
    guide = lab.get("guide")
    assert len(guide["cards"]) == 6 and all("media" not in row for row in guide["cards"])
    assert tv.evaluate("doc=>Guangda.build(doc).doctors.length", guide) == 2
    history = []
    tv.on("request", lambda req: history.append(req.url.removeprefix(lab.url)))
    tv.click("#touchEntry")
    report(lab, "home")
    guest(tv, "doctors")
    tile = tv.locator('.g-card[data-g="detail:0"] img')
    tile.evaluate("img=>img.decode()")
    assert tile.get_attribute("src") == card
    assert tile.evaluate("e=>e.naturalWidth") == 640
    assert tile.evaluate("e=>e.style.objectPosition") == "42% 7%"

    # Hold only the detail image. The exact same card remains visible with no blank interval.
    waiting = []
    tv.route(lab.url + detail, lambda route: waiting.append(route))
    guest(tv, "detail:0")
    tv.wait_for_timeout(220)
    hero = tv.locator(".p-sitter img")
    before = hero.evaluate("e=>[e.currentSrc,e.naturalWidth]")
    for pending in waiting:
        pending.continue_()
    assert len(waiting) == 1 and before[1] == 640 and before[0].endswith(card), (len(waiting), before)
    wait(lambda: hero.evaluate("e=>e.naturalWidth") == 1280)
    tv.unroute(lab.url + detail)
    assert hero.evaluate("e=>e.naturalWidth") == 1280
    assert hero.evaluate("e=>e.style.transform") == "scale(1.1)"
    assert tv.locator(".p-topic").count() == 4
    for w, h, columns in ((1920, 1080, 4), (390, 844, 2), (320, 667, 2), (1366, 768, 4)):
        tv.set_viewport_size(dict(width=w, height=h))
        assert tv.locator(".p-choices").evaluate(
            "e=>getComputedStyle(e).gridTemplateColumns.split(' ').length"
        ) == columns
        assert tv.locator(".p-topic").last.evaluate(
            "e=>e.getBoundingClientRect().bottom <= document.querySelector('.g-nav').getBoundingClientRect().top"
        )
    guest(tv, "bio")
    photo = tv.locator(".g-media img")
    photo.evaluate("img=>img.decode()")
    assert photo.get_attribute("src") == detail and url not in history
    guest(tv, "zoom")
    photo.evaluate("img=>img.decode()")
    assert photo.get_attribute("src") == url and photo.evaluate("e=>e.naturalHeight") == 3072
    guest(tv, "media:1")
    assert photo.get_attribute("src") == f"/media/{gallery}?doctor=detail"
    guest(tv, "expand")
    assert photo.get_attribute("src") == f"/media/{gallery}"
    guest(tv, "expand", "bio", "adjacent:1")
    assert photo.get_attribute("src") == f"/media/{regular}?doctor=detail"
    guest(tv, "find")
    tv.locator(".gf-search input").fill("示意甲")
    assert tv.locator(".gf-result img").first.get_attribute("src") == card
    guest(tv, "finish")
    print("Paused detail, uninterrupted image, framing, gallery, zoom, legacy doctor and search PASS")

    # A delayed decode must not replace a different profile or survive a closed session.
    tv.click("#touchEntry")
    guest(tv, "doctors")
    tile.evaluate("img=>img.decode()")
    tv.evaluate("""() => {
        const decode = HTMLImageElement.prototype.decode;
        HTMLImageElement.prototype.decode = function() {
            if (!this.src.endsWith('?doctor=detail')) return decode.call(this);
            HTMLImageElement.prototype.decode = decode;
            return new Promise(resolve => {window.finishDecode = resolve});
        };
    }""")
    guest(tv, "detail:0", "adjacent:1")
    tv.evaluate("()=>window.finishDecode()")
    assert not hero.count() and photo.get_attribute("src") == f"/media/{regular}?doctor=detail"
    tv.set_viewport_size(dict(width=3840, height=2160))
    guest(tv, "back")
    assert tile.get_attribute("src") == detail
    guest(tv, "finish")
    tv.set_viewport_size(dict(width=1920, height=1080))
    tv.reload()
    tv.wait_for_selector("#touchEntry")
    # Simulate a decode failure on a direct phone cue with no wall image to carry over.
    tv.route(lab.url + detail, lambda route: route.fulfill(content_type="image/webp", body=b"bad"))
    lab.post("control", dict(action="exhibit", target="doctors", detail=0, revision=guide["revision"]))
    wait(lambda: hero.count() == 1 and hero.get_attribute("src") == url)
    hero.evaluate("img=>img.decode()")
    assert hero.is_visible() and hero.evaluate("img=>img.naturalHeight") == 3072
    tv.unroute(lab.url + detail)
    guest(tv, "finish")
    paths[0].write_bytes(b"RIFF\xff\x00\x00\x00WEBP")
    assert lab.admin.get(card).body() == original
    print("Delayed switch, UHD wall, phone cue, decode failure and truncated preview PASS")

    lab.post("control", dict(action="switch", id=2, minutes=5))
    assert tv.request.get(card).status == 403
    lab.post("control", dict(action="auto"))
    save(dict(config, cards=[dict(doctor, hidden=1), config["cards"][1]]))
    assert tv.request.get(detail).status == 403
    save(config)
    assert tv.request.get(card).ok
    assert not errors
    tv.goto("about:blank")
    lab.stop()
    protected = paths[1].stat().st_mtime_ns
    paths[0].unlink()
    paths[2].write_bytes(b"partial")
    paths[-1].write_bytes(b"")
    lab.start()
    wait(lambda: paths[0].exists() and paths[-1].stat().st_size > 0, 30)
    check_image(lab.admin.get(f"/media/{regular}?doctor=card"), (640, 960), False)
    assert paths[1].stat().st_mtime_ns == protected and assets[cutout].read_bytes() == original
    backup = lab.post("backup", {})["name"]
    assert not list((lab.data / "backups" / backup).rglob("*.doctor-*.webp"))
    lab.post("restore", dict(name=backup, confirm=True))
    assert all(not path.exists() for path in paths)
    lab.post("login", lab.credentials)
    restored = next(m for m in lab.get("catalog")["media"] if m["id"] == cutout)
    assets[cutout] = lab.data / "media" / restored["filename"]
    wait(lambda: view(cutout, "detail").exists(), 30)
    assert lab.admin.get(url).body() == original
    check_image(lab.admin.get(card), (640, 960), True)
    lab.post("hall", dict(edit=lab.get("hall")["edit"], action="publish", approved=True, config=initial))
    assert lab.admin.delete(f"/api/media/{cutout}").ok
    assert not any(assets[cutout].parent.glob(assets[cutout].name + "*"))
    print("Takeover, hidden doctor, restart, rebuild, backup, restore and removal PASS")


if __name__ == "__main__":
    test = Lab(8904)
    try:
        check(test)
    finally:
        test.close()
