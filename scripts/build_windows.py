"""Build and verify a self-contained Windows client folder and ZIP archive."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.download_hand_model import download_model
from shared.paths import PROJECT_ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "dist")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Build Windows artifacts on Windows")
    download_model(PROJECT_ROOT / "assets/models/hand_landmarker.task")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed", "--onedir",
               "--name", "GestureFighter", "--distpath", str(output),
               "--workpath", str(PROJECT_ROOT / ".cache/pyinstaller"),
               "--specpath", str(PROJECT_ROOT / ".cache"),
               "--paths", str(PROJECT_ROOT), "--add-data", f"{PROJECT_ROOT / 'assets'}:assets",
               "--collect-all", "mediapipe", "--collect-all", "pygame",
               "--collect-submodules", "websockets", "--copy-metadata", "mediapipe",
               "--exclude-module", "server", "--exclude-module", "pytest",
               str(PROJECT_ROOT / "packaging/client_entry.py")]
    subprocess.run(command, cwd=PROJECT_ROOT, check=True)
    folder = output / "GestureFighter"
    shutil.copyfile(PROJECT_ROOT / ".env.example", folder / ".env.example")
    shutil.copyfile(PROJECT_ROOT / "README.md", folder / "README.md")
    shutil.copytree(PROJECT_ROOT / "docs", folder / "docs", dirs_exist_ok=True)
    executable = folder / "GestureFighter.exe"
    environment = os.environ.copy()
    environment.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    for arguments in (["--local", "--smoke-test"], ["--online-setup", "--smoke-test"], ["--check-vision"]):
        subprocess.run([str(executable), *arguments], cwd=folder, env=environment,
                       timeout=90, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    archive = shutil.make_archive(str(output / "GestureFighter-Windows"), "zip", output, "GestureFighter")
    print(f"Verified Windows client: {executable}")
    print(f"Distributable archive: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
