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
VERSIONS = ("v2.1.0", "v2.2.0", "v2.3.0", "v2.4.0")
TARGET = VERSIONS[-1]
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


def build(releases, output):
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
    patch["manifest.json"] = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    payload = archive(patch)
    worker = (HERE / "install.py").read_bytes().replace(b"@PAYLOAD_SHA256@", sha(payload).encode())
    helper = (HERE.parent / "update.py").read_bytes()
    cmd = (HERE / "OfflineUpdate.cmd").read_text(encoding="utf8")
    for marker, checksum in (("PYTHON", target["runtime/python.exe"]), ("WORKER", sha(worker)),
                             ("HELPER", sha(helper)), ("PAYLOAD", sha(payload))):
        cmd = cmd.replace("@" + marker + "_SHA256@", checksum)
    files = {"离线更新.cmd": cmd.replace("\n", "\r\n").encode("utf8"),
             "使用说明.txt": (HERE / "guide.txt").read_text(encoding="utf8").replace("\n", "\r\n").encode("utf-8-sig"),
             "files/install.py": worker, "files/update.py": helper, "files/patch.zip": payload}
    output.mkdir(parents=True, exist_ok=True)
    path = output / (KIT + ".zip")
    path.write_bytes(archive({KIT + "/" + key: value for key, value in files.items()}))
    print(path, f"{len(delta)} changed / {len(target)} verified", path.stat().st_size, sha(path.read_bytes()))
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--releases", type=Path, default=ROOT / ".test-portable")
    parser.add_argument("--out", type=Path, default=ROOT / ".test-offline")
    args = parser.parse_args()
    build(args.releases.resolve(), args.out.resolve())
