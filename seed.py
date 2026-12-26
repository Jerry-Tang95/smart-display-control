import shutil
import time
from pathlib import Path

from PIL import Image


WELCOME = Path(__file__).parent / "demo" / "guangda"


def seed(db, media):
    titles = ["广大医院 · 光影之间", "走进广大", "颌面外科 · 立体展台", "医生团队 · 虚拟导览"]
    for i, title in enumerate(titles):
        source = WELCOME / f"{i}.jpg"
        filename = f"demo{i}.jpg"
        shutil.copyfile(source, media / filename)
        with Image.open(source) as image:
            image.thumbnail((480, 270))
            image.save(media / (filename + ".thumb.jpg"))
        db.execute(
            """INSERT INTO media(filename,name,category,kind,bytes,width,height,created)
            VALUES(?,?,'演示','image',?,1600,900,?)""",
            (filename, title + " · 演示", source.stat().st_size, time.time()),
        )
    video = seed_video(db, media)
    for name, playlist in [
        ("日常营业", [1, 4, 2]),
        ("领导参观", [2, video, 4]),
        ("客户接待", [4, 1]),
        ("专项介绍", [3, 4]),
        ("节日活动", [3, 1]),
        ("临时插播", [1]),
        ("待机模式", [2]),
    ]:
        scene = db.execute(
            """INSERT INTO scenes(name,enabled,loop,fit,fade,muted,volume)
            VALUES(?,1,1,'contain',1,1,80)""",
            (name,),
        ).lastrowid
        for pos, item in enumerate(playlist):
            db.execute("INSERT INTO scene_items(scene,position,media,seconds) VALUES(?,?,?,?)", (scene, pos, item, 15))
    db.execute("INSERT INTO system_settings VALUES('default','1'),('standby','7'),('volume','100')")
    # Only new installations show the guest entry before an operator publishes.
    db.execute("INSERT INTO system_settings VALUES('hall_initial','1')")


def seed_video(db, media):
    source = WELCOME / "tour.mp4"
    filename = "tour.mp4"
    shutil.copyfile(source, media / filename)
    shutil.copyfile(media / "demo1.jpg.thumb.jpg", media / (filename + ".thumb.jpg"))
    return db.execute(
        """INSERT INTO media(filename,name,category,kind,bytes,width,height,duration,created)
        VALUES(?,?,'演示','video',?,1280,720,10,?)""",
        (filename, "展厅巡览 · 演示", source.stat().st_size, time.time()),
    ).lastrowid
