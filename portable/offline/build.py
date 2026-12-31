"""Build a small, self-contained offline patch from verified player releases."""

import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = "SmartDisplay-Player-Windows-x64.zip"
PREVIOUS = ("v2.1.0", "v2.2.0", "v2.3.0", "v2.4.0", "v2.5.0", "v2.5.1", "v2.5.2", "v2.6.0", "v2.6.1", "v2.7.0", "v2.8.0")
HEADING = (HERE.parent / "Player.md").read_text(encoding="utf-8-sig").splitlines()[0]
TARGET, = re.findall(r"\bv\d+\.\d+\.\d+\b", HEADING)
VERSIONS = (*PREVIOUS, TARGET)
KIT = f"SmartDisplay-Offline-{TARGET}"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified(path, tag):
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf8")
    section, = [s for s in log.split("\n## ") if s.startswith(tag + " ")]
    checksum, = re.findall(r"(?m)^([0-9a-f]{64})$", section)
    with path.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != checksum:
            raise ValueError(f"{tag} 公开包与更新日志中的 SHA-256 不符")
    result = {}
    with zipfile.ZipFile(path) as src:
        for entry in src.namelist():
            folder, name = entry.split("/", 1)
            rel = Path(name)
            if (folder != "SmartDisplay-Player" or not rel.parts or rel.anchor or ".." in rel.parts
                    or rel.parts[0].lower() in ("data", "backups") or rel.name.lower() == "wordmark.png"
                    or name in result):
                raise ValueError("公开包目录不符合要求")
            result[name] = sha(src.read(entry))
    return result


def archive(entries, compress=True):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as out:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name)
            if compress:
                info.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(info, data)
    return stream.getvalue()


def doctor_pack(path):
    """Keep the optional private archive separate from every installed program file."""
    data = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        expanded = sum(entry.file_size for entry in bundle.infolist())
        if expanded > 512 * 1024**2 or bundle.getinfo("profiles.json").file_size > 2 * 1024**2:
            raise ValueError("医生资料包过大")
        doc = json.loads(bundle.read("profiles.json"))
        doctors = doc["doctors"]
        if doc["version"] != 1 or not isinstance(doctors, list) or not 1 <= len(doctors) <= 100:
            raise ValueError("医生资料包版本或人数无效")
        names = [row["photo"] for row in doctors]
        if (not all(re.fullmatch(r"[0-9]+\.(png|jpe?g|webp)", name) for name in names)
                or sorted(bundle.namelist()) != sorted(["profiles.json", *names])
                or len(names) != len(set(names)) or bundle.testzip()):
            raise ValueError("请只打包医生资料清单和对应单人照")
    return data, dict(sha256=sha(data), count=len(doctors), expanded=expanded)


def build(releases, output, doctors=None):
    paths = {v: releases / v / ARCHIVE for v in VERSIONS}
    versions = {v: verified(path, v) for v, path in paths.items()}
    target = versions.pop(TARGET)
    if any(old.keys() - target.keys() for old in versions.values()):
        raise ValueError("增量包不支持删除旧版文件")
    delta = sorted(n for n in target if any(old.get(n) != target[n] for old in versions.values()))
    # This updater runs using the old embedded interpreter. Never replace loaded binaries.
    if any(n.startswith("runtime/") and not n.endswith(".dist-info/RECORD") for n in delta):
        raise ValueError("运行库已变化，请改用完整免安装包迁移")
    if "launcher.py" in delta:
        raise ValueError("启动器已变化，请改用完整免安装包迁移")
    manifest = dict(target=TARGET, supported=list(versions), files=target, delta=delta)
    with zipfile.ZipFile(paths[TARGET]) as release:
        patch = {name: release.read("SmartDisplay-Player/" + name) for name in delta}
    kit = KIT
    guide = (HERE / "guide.txt").read_text(encoding="utf8")
    guide = guide.replace("@TARGET@", TARGET).replace("@SUPPORTED@", "、".join(versions))
    if doctors is not None:
        kit += "-Clinic"
        patch["doctors.zip"], manifest["doctors"] = doctor_pack(doctors)
        guide = (f"院内专用  |  含 {manifest['doctors']['count']} 位医生的单人照和资料，请勿外传。\n"
                 "请直接使用本包升级，不要先装同版本的普通包。\n"
                 "医生资料会加入互动展厅草稿，已有同名医生跳过。当前已发布的展厅保持不变。\n"
                 "草稿中将关闭内置虚拟医生，保留原有卡片。请在播控中心进入“互动展厅”，\n"
                 "核对肖像授权、职称、学术任职、项目和已有草稿，再预览并确认发布。\n\n" + guide)
    patch["manifest.json"] = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    payload = archive(patch)
    worker = (HERE / "install.py").read_bytes().replace(b"@PAYLOAD_SHA256@", sha(payload).encode())
    helper = (HERE.parent / "update.py").read_bytes()
    cmd = (HERE / "OfflineUpdate.cmd").read_text(encoding="utf8").replace("@TARGET@", TARGET)
    for marker, checksum in (("PYTHON", target["runtime/python.exe"]), ("WORKER", sha(worker)),
                             ("HELPER", sha(helper)), ("PAYLOAD", sha(payload))):
        cmd = cmd.replace("@" + marker + "_SHA256@", checksum)
    files = {"离线更新.cmd": cmd.replace("\n", "\r\n").encode("utf8"),
             "使用说明.txt": guide.replace("\n", "\r\n").encode("utf-8-sig"),
             "files/install.py": worker, "files/update.py": helper, "files/patch.zip": payload}
    output.mkdir(parents=True, exist_ok=True)
    path = output / (kit + ".zip")
    path.write_bytes(archive({kit + "/" + key: value for key, value in files.items()}))
    print(path, f"{len(delta)} changed / {len(target)} verified", path.stat().st_size, sha(path.read_bytes()))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path, default=ROOT / ".test-portable")
    parser.add_argument("--out", type=Path, default=ROOT / ".test-offline")
    parser.add_argument("--doctors", type=Path, help="院内专用医生资料 ZIP，仅用于本机交付")
    args = parser.parse_args()
    build(args.releases.resolve(), args.out.resolve(), args.doctors)
