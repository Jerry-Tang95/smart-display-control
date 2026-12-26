from acceptance import command, wait
from support import EDGE, Lab


def audio(lab):
    ids = lab.playlist()
    scene = lab.get("catalog")["scenes"][0]
    scene["items"] = [dict(id=ids[-1], seconds=5)]
    scene["muted"] = 0
    lab.post("scenes", scene)
    command(lab, "auto")
    wait(lambda: lab.tv.evaluate("active?.currentTime") > 0.3)
    lab.tv.mouse.click(50, 50)
    print(
        "First activation",
        lab.tv.evaluate("[active.muted,active.volume,active.paused,active.currentTime,fault]"),
    )
    lab.browser.close()
    profile = lab.data / "audio-profile"
    for run in range(2):
        ctx = lab.pw.chromium.launch_persistent_context(
            profile,
            executable_path=EDGE,
            headless=True,
            ignore_default_args=["--mute-audio", "--autoplay-policy=no-user-gesture-required"],
            args=["--autoplay-policy=user-gesture-required", "--mute-audio"],
        )
        try:
            page = ctx.pages[0]
            page.goto(lab.url + "/display#" + (lab.data / "pair.txt").read_text())
            wait(lambda: page.evaluate("active?.currentTime || 0") > 0.3)
            print(
                "Edge start",
                run,
                page.evaluate("[active.muted,active.volume,active.paused,active.currentTime,fault]"),
            )
            page.mouse.click(100, 100)
            wait(lambda: not page.evaluate("active.muted"))
            print("After click", page.evaluate("[active.muted,active.volume,active.currentTime,fault]"))
        finally:
            ctx.close()


if __name__ == "__main__":
    lab = Lab(8772)
    try:
        audio(lab)
    finally:
        lab.close()
