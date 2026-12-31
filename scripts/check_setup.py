"""Check native imports and the MediaPipe Tasks API without using hardware."""

import argparse
import importlib
import os
import platform
import struct

from shared.config import Settings
from shared.paths import CACHE_ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["client", "server", "all"], default="all")
    args = parser.parse_args()
    # Some MediaPipe wheels import Matplotlib; keep its writable cache local.
    os.environ.setdefault("MPLCONFIGDIR", str(CACHE_ROOT / "matplotlib"))
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    failed = False
    print(f"Python {platform.python_version()} ({struct.calcsize('P') * 8}-bit)")
    if platform.python_version_tuple()[:2] != ("3", "12") or struct.calcsize("P") != 8:
        print("FAIL: This project targets 64-bit Python 3.12.")
        failed = True

    modules = ["pydantic_settings"]
    if args.target in {"client", "all"}:
        modules.extend(["numpy", "cv2", "mediapipe", "pygame", "websockets"])
    if args.target in {"server", "all"}:
        modules.extend(["fastapi", "uvicorn"])
    for name in modules:
        try:
            module = importlib.import_module(name)
            if name == "mediapipe":
                _ = module.tasks.vision.HandLandmarker
            print(f"OK: {name} {getattr(module, '__version__', '')}")
        except Exception as exc:
            print(f"FAIL: {name}: {exc}")
            failed = True
    try:
        settings = Settings()
        print("OK: environment configuration")
        if args.target in {"client", "all"} and not settings.hand_model_path.is_file():
            print(
                r"INFO: Model missing. Install: .\.venv\Scripts\python.exe "
                "-m scripts.download_hand_model"
            )
    except ValueError as exc:
        print(f"FAIL: configuration: {exc}")
        failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
