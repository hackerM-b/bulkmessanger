"""Build script for Apaka Legal Bulk Messenger standalone EXE and Inno Setup installer."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"


def run(cmd: list[str]) -> None:
    print(">>", " ".join(cmd))
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def find_iscc() -> Path | None:
    which = shutil.which("iscc")
    if which:
        return Path(which)
    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def main() -> int:
    run([sys.executable, str(ROOT / "scripts" / "generate_assets.py")])

    run([
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        str(ROOT / "scripts" / "counselreach.spec"),
    ])

    exe_path = DIST / "ApakaLegalBulkMessenger" / "ApakaLegalBulkMessenger.exe"
    if not exe_path.exists():
        print("ERROR: ApakaLegalBulkMessenger.exe was not produced!")
        return 1

    print(f"SUCCESS: Built {exe_path} ({exe_path.stat().st_size / (1024*1024):.1f} MB)")

    iscc = find_iscc()
    iss = ROOT / "scripts" / "counselreach_installer.iss"
    if iscc and iss.exists():
        run([str(iscc), str(iss)])
        setup_exe = DIST / "ApakaLegalBulkMessenger-Setup.exe"
        if setup_exe.exists():
            print(f"SUCCESS: Built installer {setup_exe} ({setup_exe.stat().st_size / (1024*1024):.1f} MB)")
    else:
        print("NOTE: Inno Setup (ISCC.exe) not found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
