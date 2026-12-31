"""Rebuildable hall covers and doctor photos. Never replace the source or library thumbnail."""
import json
import logging
import shutil
import threading
from io import BytesIO
from queue import SimpleQueue

import av
from PIL import Image, ImageOps, ImageStat

SUFFIX = ".cover-v1.jpg"
MAX_EDGE = 1920
CARD_EDGE = 960
PORTRAITS = {"card": ".doctor-card-v1.webp", "detail": ".doctor-detail-v1.webp"}
MEDIA_SUFFIXES = ("", ".thumb.jpg", SUFFIX, *PORTRAITS.values())
logger = logging.getLogger("display")


def video_cover(path):
    # Sample the opening seconds, avoiding black slates and faded frames.
    # Keep one candidate and cap decoding even for high frame-rate material.
    with av.open(str(path), format="mp4") as video:
        stream = video.streams.video[0]
        best, score = None, -1
        for index, frame in enumerate(video.decode(stream)):
            if index >= 60 or (frame.time is not None and frame.time > 2 and index):
                break
            if index % 6:
                continue
            sample = frame.reformat(width=96, height=54, format="gray").to_image()
            stats = ImageStat.Stat(sample)
            quality = min(stats.mean[0], 70) + stats.stddev[0]
            if quality > score:
                best, score = frame, quality
            if score >= 105:
                break
        if best is None:
            raise ValueError("No decodable video frame")
        image = best.to_image()
        if best.rotation:
            image = image.rotate(best.rotation, expand=True)
        return image


def encode(image):
    image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    output = BytesIO()
    image.save(output, "JPEG", quality=92, subsampling=0, optimize=True)
    return output.getvalue()


def render(path, kind):
    if kind == "video":
        return encode(video_cover(path))
    with Image.open(path) as source:
        return encode(ImageOps.exif_transpose(source).convert("RGB"))


def doctor_views(path, sizes):
    """Render the requested views from one decode, preserving transparency and orientation."""
    with Image.open(path) as source:
        if getattr(source, "is_animated", False):
            return
        image = source
        if source.mode not in ("RGB", "RGBA") or "transparency" in source.info:
            image = source.convert("RGBA" if source.has_transparency_data else "RGB")
        # A square bound works before EXIF rotation and allows reduced JPEG decoding.
        edge = MAX_EDGE if "detail" in sizes else CARD_EDGE
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        ImageOps.exif_transpose(image, in_place=True)
        for size in ("detail", "card"):
            if size not in sizes:
                continue
            if size == "card":
                image.thumbnail((CARD_EDGE, CARD_EDGE), Image.Resampling.LANCZOS)
            output = BytesIO()
            # Keep the studio's RGB colour profile, without copying EXIF or GPS data.
            icc = source.info.get("icc_profile") if source.mode in ("RGB", "RGBA") else None
            image.save(output, "WEBP", quality=90, method=2, icc_profile=icc or b"")
            yield PORTRAITS[size], output.getvalue()


def available(path):
    try:
        if not path.is_file():
            return False
        size = path.stat().st_size
        if path.suffix != ".webp":
            return size > 0
        # Reject incomplete WebP previews without decoding any image on the request thread.
        with path.open("rb") as stream:
            header = stream.read(16)
        return (size >= 20 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
                and header[12:] in (b"VP8 ", b"VP8L", b"VP8X")
                and int.from_bytes(header[4:8], "little") + 8 == size)
    except OSError:
        return False


class CoverWorker:
    """One background decoder. Only the final cache write shares the archive lock."""

    def __init__(self, folder, storage, archives):
        self.folder = folder
        self.storage = storage
        self.archives = archives
        self.pending = SimpleQueue()
        self.stop = threading.Event()

    def doctors(self, cards):
        # The first photo appears on the wall. Only details need the remaining images.
        photos = [c["media"] for c in cards if c["kind"] == "doctors" and not c.get("hidden")]
        sizes = {items[0]["id"]: ("card", "detail") for items in photos if items and items[0].get("kind") == "image"}
        if len(sizes) > 1:
            # Finish the first row before spending time encoding the larger views.
            self.pending.put(dict.fromkeys(list(sizes)[:4], ("card",)))
        for items in photos:
            for entry in items[1:]:
                if entry.get("kind") == "image":
                    sizes.setdefault(entry["id"], ("detail",))
        if sizes:
            self.pending.put(sizes)

    def run(self):
        while not self.stop.is_set():
            item = self.pending.get()
            if self.stop.is_set():
                break
            try:
                with self.storage.read() as db:
                    sql = "SELECT id,filename,kind,bytes,width,height FROM media"
                    if isinstance(item, dict):
                        # Keep publication order and deduplicate shared photos.
                        rows = db.execute(sql + " WHERE kind='image' AND id IN (SELECT value FROM json_each(?))",
                                          (json.dumps(list(item)),))
                        photos = {row["id"]: row for row in rows}
                        items = [photos[mid] for mid in item if mid in photos]
                    else:
                        items = (db.execute(sql + " ORDER BY id") if item is None else
                                 db.execute(sql + " WHERE id=?", (item,))).fetchall()
                for row in items:
                    if self.stop.is_set():
                        break
                    try:
                        self.rebuild(row, item[row["id"]] if isinstance(item, dict) else None)
                    except (OSError, ValueError, SyntaxError, av.FFmpegError, Image.DecompressionBombError):
                        # One damaged source must not prevent later covers from being generated.
                        logger.warning("Could not generate hall cover for item %s", row["id"])
            except Exception:
                logger.exception("Hall cover scan failed")

    def rebuild(self, row, sizes=None):
        source = self.folder / row["filename"]
        if sizes:
            # A small, already compressed original needs no lossy second copy.
            edge = max(row["width"] or 0, row["height"] or 0)
            if row["bytes"] <= 128 * 1024:
                sizes = [s for s in sizes if edge > (CARD_EDGE if s == "card" else MAX_EDGE)]
            sizes = [s for s in sizes if not available(source.with_name(source.name + PORTRAITS[s]))]
            if not sizes:
                return
        elif available(source.with_name(source.name + SUFFIX)):
            return
        if not source.is_file() or source.stat().st_size != row["bytes"]:
            return
        if shutil.disk_usage(self.folder).free < 512 * 1024**2:
            return
        views = list(doctor_views(source, sizes)) if sizes else [(SUFFIX, render(source, row["kind"]))]
        for suffix, payload in views:
            self.store(row["id"], source, source.with_name(source.name + suffix), payload)

    def store(self, mid, source, target, payload):
        while not self.stop.is_set():
            if not self.archives.lock.acquire(timeout=.25):
                continue
            try:
                with self.storage.read() as db:
                    current = db.execute("SELECT filename FROM media WHERE id=?", (mid,)).fetchone()
                if not current or current[0] != source.name or available(target):
                    return
                pending = target.with_suffix(".part")
                try:
                    pending.write_bytes(payload)
                    pending.replace(target)
                finally:
                    pending.unlink(missing_ok=True)
                return
            finally:
                self.archives.lock.release()
