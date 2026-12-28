"""Rebuildable hall covers. The original and the small library thumbnail stay intact."""
import logging
import shutil
import threading
from io import BytesIO
from queue import SimpleQueue

import av
from PIL import Image, ImageOps, ImageStat

SUFFIX = ".cover-v1.jpg"
MAX_EDGE = 1920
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


def available(path):
    return path.is_file() and path.stat().st_size > 0


class CoverWorker:
    """One background decoder. Only the final cache write shares the archive lock."""

    def __init__(self, folder, storage, archives):
        self.folder = folder
        self.storage = storage
        self.archives = archives
        self.pending = SimpleQueue()
        self.stop = threading.Event()

    def run(self):
        while not self.stop.is_set():
            item = self.pending.get()
            if self.stop.is_set():
                break
            try:
                with self.storage.read() as db:
                    sql = "SELECT id,filename,kind,bytes FROM media"
                    items = (db.execute(sql + " ORDER BY id") if item is None else
                             db.execute(sql + " WHERE id=?", (item,))).fetchall()
                for row in items:
                    if self.stop.is_set():
                        break
                    try:
                        self.rebuild(row)
                    except (OSError, ValueError, SyntaxError, av.FFmpegError, Image.DecompressionBombError):
                        # One damaged source must not prevent later covers from being generated.
                        logger.warning("Could not generate hall cover for item %s", row["id"])
            except Exception:
                logger.exception("Hall cover scan failed")

    def rebuild(self, row):
        source = self.folder / row["filename"]
        target = source.with_name(source.name + SUFFIX)
        if available(target) or not source.is_file() or source.stat().st_size != row["bytes"]:
            return
        if shutil.disk_usage(self.folder).free < 512 * 1024**2:
            return
        payload = render(source, row["kind"])
        while not self.stop.is_set():
            if not self.archives.lock.acquire(timeout=.25):
                continue
            try:
                with self.storage.read() as db:
                    current = db.execute("SELECT filename FROM media WHERE id=?", (row["id"],)).fetchone()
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
