import subprocess
import sys
from pathlib import Path

out = Path("demo")
out.mkdir(exist_ok=True)
for i, title in enumerate(["欢迎莅临", "品牌展厅", "四季 · 春", "空间与艺术"]):
    x, y = 836 * (i % 2), 470 * (i // 2)
    font = "fontfile='C\\:/Windows/Fonts/msyh.ttc':fontcolor=white"
    filters = f"crop=830:466:{x + 2}:{y + 2},scale=1600:900,drawbox=x=0:y=0:w=iw:h=ih:color=black@0.24:t=fill"
    filters += f",drawtext={font}:text='{title}':fontsize=104:x=108:y=365"
    filters += f",drawtext={font}:text='S M A R T   D I S P L A Y     /     演示':fontsize=30:x=115:y=510"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            sys.argv[1],
            "-vf",
            filters,
            "-frames:v",
            "1",
            str(out / f"{i}.jpg"),
        ],
        check=True,
    )

# Silent presentation with a slow push-in and dissolves, using the labeled demo pictures.
inputs = []
tracks = []
for i, source in enumerate([1, 3, 0]):
    inputs.extend(["-i", str(out / f"{source}.jpg")])
    tracks.append(
        f"[{i}:v]scale=3200:1800,zoompan=z='1+on*0.0008':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=96:s=1280x720:fps=24,format=yuv420p[v{i}]"
    )
tracks.extend(
    [
        "[v0][v1]xfade=transition=fade:duration=1:offset=3[a]",
        "[a][v2]xfade=transition=fade:duration=1:offset=6[video]",
    ]
)
subprocess.run(
    [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(tracks),
        "-map",
        "[video]",
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "22",
        "-movflags",
        "+faststart",
        str(out / "tour.mp4"),
    ],
    check=True,
)
