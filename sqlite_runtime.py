"""Select the project's verified Windows SQLite library without changing system Python."""

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VERSION = "3.55.0"
ARCHIVE = "sqlite-dll-win-x64-3550000.zip"
SHA3 = "5f7a30b2c16df8173222e9f2d32713ee894c0b8bc71e378d5880043ed3820a14"
DLL_SHA256 = "1f6993a4eb45403b6bf7145a1f08193634aea21b69b84ee8ce5ce2861e7ac94d"
DLL = VENV / "display-sqlite" / VERSION / "sqlite3.dll"


def verify_dll(data):
    if hashlib.sha256(data).hexdigest() != DLL_SHA256:
        raise RuntimeError("SQLite x64 library checksum mismatch")


def distribution(cache, *, download=True):
    """Only the installer and the portable builder may download dependencies."""
    import io
    import zipfile

    archive = cache / ARCHIVE
    if archive.is_file() or not download:
        data = archive.read_bytes()
    else:
        from urllib.request import urlopen

        with urlopen("https://www.sqlite.org/2026/" + ARCHIVE, timeout=45) as response:
            data = response.read()
    if hashlib.sha3_256(data).hexdigest() != SHA3:
        raise RuntimeError("SQLite x64 archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        library = package.read("sqlite3.dll")
    verify_dll(library)
    if not archive.exists():
        cache.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(data)
    return library


def install():
    import argparse
    import sysconfig

    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, help="Existing offline package directory")
    args = parser.parse_args()
    if Path(sys.prefix).resolve() != VENV or sysconfig.get_platform() != "win-amd64":
        parser.error("Run install.ps1 using the Windows x64 project environment")
    if DLL.is_file() and hashlib.sha256(DLL.read_bytes()).hexdigest() == DLL_SHA256:
        return
    library = distribution(args.cache or DLL.parent.parent, download=args.cache is None)
    DLL.parent.mkdir(parents=True, exist_ok=True)
    staged = DLL.with_suffix(".tmp")
    staged.write_bytes(library)
    staged.replace(DLL)


def sqlite_module():
    # Load by verified absolute path before _sqlite3 resolves its dependency.
    # Embedded Python already searches its private runtime directory first.
    local = sys.platform == "win32" and Path(sys.prefix).resolve() == VENV and DLL.is_file()
    if local:
        import ctypes

        verify_dll(DLL.read_bytes())
        ctypes.WinDLL(str(DLL))
    import sqlite3

    if (local or Path(sys.prefix).resolve() == ROOT / "runtime") and sqlite3.sqlite_version != VERSION:
        raise RuntimeError("Unexpected SQLite version. Check the local runtime and restart.")
    return sqlite3


if __name__ == "__main__":
    install()
else:
    sqlite3 = sqlite_module()
