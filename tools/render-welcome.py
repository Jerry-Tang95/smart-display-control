"""Render the four synthetic welcome screens and ten-second silent preview with Edge.

Developer tool only. Requires Playwright and an ffmpeg executable with libx264.
The player ships pre-rendered assets and uses neither tool at runtime.
"""

import argparse
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "demo" / "guangda"
PORTRAIT = HERE.parent / "web" / "hall" / "portrait"


def posters(output, width, height, brand=False):
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        for index, name in enumerate(("welcome", "city", "care", "team")):
            page.goto((HERE / "welcome.html").as_uri() + ("?brand" if brand else "") + "#" + name)
            page.evaluate(
                "async()=>{await document.fonts.ready; await Promise.all([...document.images].map(i=>i.decode()))}"
            )
            assert page.locator("section:target").count() == 1
            if brand:
                page.wait_for_selector(".gd-wordmark[role=img]", timeout=4000)
            else:
                assert not page.locator(".gd-wordmark").count()
            page.screenshot(path=output / f"{index}.jpg", quality=94, type="jpeg")
        browser.close()


def preview(output):
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for index in (1, 0, 2, 3):
        command.extend(["-loop", "1", "-framerate", "25", "-t", "2.8", "-i", str(output / f"{index}.jpg")])
    graph = ";".join(f"[{i}:v]scale=1280:720:flags=lanczos,format=yuv444p,setsar=1[v{i}]" for i in range(4))
    graph += (
        ";[v0][v1]xfade=transition=fade:duration=0.4:offset=2.4[t1]"
        ";[t1][v2]xfade=transition=fade:duration=0.4:offset=4.8[t2]"
        ";[t2][v3]xfade=transition=fade:duration=0.4:offset=7.2,format=yuv420p[out]"
    )
    command.extend(
        [
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-t",
            "10",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "17",
            "-preset",
            "medium",
            "-movflags",
            "+faststart",
            str(output / "tour.mp4"),
        ]
    )
    subprocess.run(command, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--portrait-only", action="store_true")
    parser.add_argument("--branded", action="store_true", help="Render local presentation copies outside Git")
    options = parser.parse_args()
    # Runtime draws the selected wordmark on top of the unbranded artwork.
    local = HERE.parent / ".test-guangda-touch" / "welcome"
    target = local if options.branded else OUT
    if not options.portrait_only:
        posters(target, 1600, 900, options.branded)
        preview(target)
    posters(local / "portrait" if options.branded else PORTRAIT, 1080, 1920, options.branded)
