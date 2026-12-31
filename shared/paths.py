"""Source and frozen-app locations; writable caches stay outside bundled assets."""

import os
import sys
import tempfile
from pathlib import Path


def runtime_paths():
    if getattr(sys, "frozen", False):
        resources = Path(sys._MEIPASS)
        config = Path(sys.executable).resolve().parent
        cache = (
            Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "GestureFighter" / "cache"
        )
    else:
        resources = config = Path(__file__).resolve().parents[1]
        cache = resources / ".cache"
    return resources, config, cache


PROJECT_ROOT, CONFIG_ROOT, CACHE_ROOT = runtime_paths()
