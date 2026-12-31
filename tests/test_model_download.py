"""Model downloads fail safely and never replace a valid existing file silently."""

import hashlib
from io import BytesIO

import pytest

from scripts import download_hand_model as downloader


def test_verified_model_install_and_offline_reuse(monkeypatch, tmp_path):
    content = b"test model fixture"
    monkeypatch.setattr(downloader, "MODEL_SHA256", hashlib.sha256(content).hexdigest())
    monkeypatch.setattr(downloader, "urlopen", lambda *_args, **_kwargs: BytesIO(content))
    destination = tmp_path / "models" / "hand.task"
    assert downloader.download_model(destination) == destination
    assert destination.read_bytes() == content

    def unexpected_download(*_args, **_kwargs):
        raise AssertionError("An installed verified model should not access the network")

    monkeypatch.setattr(downloader, "urlopen", unexpected_download)
    assert downloader.download_model(destination) == destination


def test_corrupt_download_is_not_installed(monkeypatch, tmp_path):
    monkeypatch.setattr(downloader, "urlopen", lambda *_args, **_kwargs: BytesIO(b"corrupt"))
    destination = tmp_path / "hand.task"
    with pytest.raises(ValueError, match="integrity check failed"):
        downloader.download_model(destination)
    assert list(tmp_path.iterdir()) == []


def test_existing_custom_model_is_preserved(tmp_path):
    destination = tmp_path / "hand.task"
    destination.write_bytes(b"custom model")
    with pytest.raises(ValueError, match="differs from the pinned model"):
        downloader.download_model(destination)
    assert destination.read_bytes() == b"custom model"
