"""Atomic desktop preference updates that preserve unrelated environment values."""

import os
import re
import tempfile
from pathlib import Path

from shared.config import Settings
from shared.paths import CONFIG_ROOT

CLIENT_FIELDS = (
    "camera_index",
    "preview_mirror",
    "gesture_confidence",
    "camera_fps",
    "window_width",
    "window_height",
    "render_fps",
)


def save_client_settings(settings: Settings, path: Path | None = None):
    destination = path if path is not None else CONFIG_ROOT / ".env"
    updates = {f"GF_{key.upper()}": str(getattr(settings, key)).lower() for key in CLIENT_FIELDS}
    lines = destination.read_text(encoding="utf-8").splitlines() if destination.exists() else []
    output, seen = [], set()
    for line in lines:
        match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        key = match.group(1) if match else None
        if key in updates:
            if key not in seen:
                output.append(f"{key}={updates[key]}")
                seen.add(key)
        else:
            output.append(line)
    output.extend(f"{key}={value}" for key, value in updates.items() if key not in seen)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(output) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
