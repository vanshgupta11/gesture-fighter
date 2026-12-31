"""Windowed executable entry point with a writable diagnostic log."""

import sys

from shared.paths import CACHE_ROOT

if sys.stdout is None or sys.stderr is None:
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    stream = (CACHE_ROOT / "client.log").open("a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or stream
    sys.stderr = sys.stderr or stream

from client.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
