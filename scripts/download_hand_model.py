"""Install a verified, versioned Google Hand Landmarker model; no webcam access."""

import hashlib
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

from shared.config import Settings

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MAX_MODEL_BYTES = 16 * 1024 * 1024


def download_model(destination: Path) -> Path:
    """Verify an existing model or atomically install a new official model.

    An existing unexpected file is never silently replaced. Changing the pinned
    model requires updating its versioned URL and trusted digest together.
    """
    if destination.exists():
        if hashlib.sha256(destination.read_bytes()).hexdigest() != MODEL_SHA256:
            raise ValueError(
                f"Existing model differs from the pinned model: {destination}. "
                "Move it elsewhere before installing the official version."
            )
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        digest = hashlib.sha256()
        size = 0
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, suffix=".download", delete=False
        ) as out:
            temporary = Path(out.name)
            with urlopen(MODEL_URL, timeout=30) as response:
                while chunk := response.read(64 * 1024):
                    size += len(chunk)
                    if size > MAX_MODEL_BYTES:
                        raise ValueError("Model download exceeds the expected size limit.")
                    digest.update(chunk)
                    out.write(chunk)
        if digest.hexdigest() != MODEL_SHA256:
            raise ValueError("Model integrity check failed; the download was not installed.")
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination


def main() -> int:
    try:
        path = download_model(Settings().hand_model_path)
        print(f"OK: verified Hand Landmarker model: {path}")
        return 0
    except Exception as exc:
        print(f"Model setup failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
