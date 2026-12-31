"""Build the Windows x64 player archive from source on a Windows build machine."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from sqlite_runtime import distribution

PYTHON_ZIP = "python-3.12.10-embed-amd64.zip"
PYTHON_HASH = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def update_script():
    # A single file also works as a drop-in for an existing v2.1.0 player.
    header = r"""@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "runtime\python.exe" (
  echo Place Update.cmd next to Start.cmd in the player folder.
  pause
  exit /b 1
)
set "work=..\.update-%random%-%random%"
set "runner=import sys,pathlib; p=pathlib.Path(sys.argv[1]); exec(compile(p.read_text(encoding='utf8').split('\n# Python updater\n',1)[1],str(p),'exec'),dict(__file__=str(p),__name__='__main__'))"
"runtime\python.exe" -B -X utf8 -c "%runner%" "%~f0" "%work%" || exit /b 1
"%work%\runtime\python.exe" -B -X utf8 "%work%\worker.py" "%~f0"
set "result=%errorlevel%"
(
  if "%result%"=="0" if exist "%work%\new\Update.cmd" move /y "%work%\new\Update.cmd" "Update.cmd" >nul
  "runtime\python.exe" -B -X utf8 -c "import pathlib,shutil,sys; p=pathlib.Path(sys.argv[1]).resolve(); assert p.parent==pathlib.Path.cwd().parent and p.name.startswith('.update-') and (p/'worker.py').is_file(); shutil.rmtree(p)" "%work%"
  if not defined DISPLAY_UPDATE_TEST pause
  exit /b %result%
)
# Python updater
"""
    return (header.replace("\n", "\r\n") + (HERE / "update.py").read_text(encoding="utf8")).encode("utf8")


def dependencies(cache):
    archive = cache / PYTHON_ZIP
    if not archive.exists():
        urllib.request.urlretrieve("https://www.python.org/ftp/python/3.12.10/" + PYTHON_ZIP, archive)
    if sha256(archive) != PYTHON_HASH:
        raise RuntimeError("Embedded Python archive checksum mismatch")
    sqlite = distribution(cache)
    wheels = cache / "wheels"
    pins = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    required = [line.replace("-", "_").replace("==", "-") for line in pins if "==" in line]
    if any(not next(wheels.glob(pin + "-*.whl"), None) for pin in required):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--no-deps",
                "-r",
                str(ROOT / "requirements.txt"),
                "-d",
                str(wheels),
            ],
            check=True,
        )
    return archive, wheels, sqlite


def player(folder, archive, wheels, sqlite, with_local_brand=False):
    for name in ("run.py", "server.py", "lottery.py", "scheduler.py", "storage.py", "diagnostics.py",
                 "archives.py", "covers.py", "sqlite_runtime.py", "seed.py", "requirements.txt"):
        shutil.copyfile(ROOT / name, folder / name)
    for name in ("web", "demo", "migrations"):
        shutil.copytree(
            ROOT / name,
            folder / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "wordmark.png"),
        )
    if with_local_brand:
        mark = Path("web/hall/wordmark.png")
        if not (ROOT / mark).is_file():
            raise FileNotFoundError("The optional local brand file web/hall/wordmark.png is missing.")
        shutil.copyfile(ROOT / mark, folder / mark)
    for name in ("Start.cmd", "Start-LAN.cmd", "Open-Admin.cmd", "Stop.cmd", "launcher.py"):
        shutil.copyfile(HERE / name, folder / name)
    updater = update_script()
    if (HERE / "Update.cmd").read_bytes() != updater:
        raise RuntimeError("Regenerate portable/Update.cmd from update_script() before release.")
    (folder / "Update.cmd").write_bytes(updater)
    shutil.copyfile(HERE / "Player.md", folder / "README.md")
    (folder / "licenses").mkdir()
    for name in ("COPYING.GPLv2", "COPYING.GPLv3", "COPYING.LGPLv2.1", "COPYING.LGPLv3"):
        shutil.copyfile(HERE / "licenses" / name, folder / "licenses" / name)
    runtime = folder / "runtime"
    with zipfile.ZipFile(archive) as embedded:
        embedded.extractall(runtime)
    # Python 3.12.10 bundles SQLite 3.49.1, predating the WAL-reset fix.
    (runtime / "sqlite3.dll").write_bytes(sqlite)
    (runtime / "python312._pth").write_text("python312.zip\n.\npackages\n..\n", encoding="ascii")
    packages = runtime / "packages"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-index",
            "--no-compile",
            "--no-deps",
            "--find-links",
            str(wheels),
            "--target",
            str(packages),
            "-r",
            str(ROOT / "requirements.txt"),
        ],
        check=True,
    )
    # pip may choose either layout. Its generated CLI launchers embed the
    # builder's absolute Python path. The player imports these modules directly.
    for name in ("Scripts", "bin"):
        launchers = packages / name
        if launchers.is_dir():
            shutil.rmtree(launchers)
    # pip records the generated EXEs with build-specific hashes. They are not
    # shipped, so remove just those rows and leave all installed hashes intact.
    for record in packages.glob("*.dist-info/RECORD"):
        rows = record.read_bytes().splitlines(keepends=True)
        kept = [row for row in rows if not row.startswith((b"../../bin/", b"../../Scripts/"))]
        if len(kept) != len(rows):
            record.write_bytes(b"".join(kept))
    subprocess.run(
        [
            str(runtime / "python.exe"),
            "-B",
            "-c",
            "import sys, server, run, av, sqlite3, qrcodegen; from scheduler import CST; "
            "from sqlite_runtime import VERSION; "
            "assert sys.flags.isolated and sqlite3.sqlite_version == VERSION; "
            "print(sys.version, sqlite3.sqlite_version, av.__version__, CST)",
        ],
        cwd=folder,
        check=True,
    )


def pack(folder, output):
    # The tagged changelog must already contain the digest when we rebuild it.
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    timestamp = time.gmtime(max(315532800, int(epoch)))[:6] if epoch else None
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                info = zipfile.ZipInfo.from_file(file, file.relative_to(folder.parent))
                if timestamp:
                    info.date_time = timestamp
                info.compress_type = zipfile.ZIP_DEFLATED
                with file.open("rb") as src, archive.open(info, "w") as dest:
                    shutil.copyfileobj(src, dest)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip():
            raise RuntimeError("Corrupt ZIP")
    print(output.name, output.stat().st_size, sha256(output))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / ".test-portable")
    parser.add_argument("--with-local-brand", action="store_true", help="Include the local hospital PNG for private deployment")
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(exist_ok=True, parents=True)
    archive, wheels, sqlite = dependencies(output)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        player_dir = Path(tmp) / "SmartDisplay-Player"
        player_dir.mkdir()
        player(player_dir, archive, wheels, sqlite, args.with_local_brand)
        pack(player_dir, output / (player_dir.name + "-Windows-x64.zip"))


if __name__ == "__main__":
    main()
