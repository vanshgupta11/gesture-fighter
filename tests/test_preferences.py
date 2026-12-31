"""Client preference persistence and frozen resource/config location rules."""

from pathlib import Path

from shared import paths
from shared.config import Settings
from shared.preferences import save_client_settings


def test_preference_save_preserves_unrelated_values_and_replaces_duplicates(tmp_path):
    destination = tmp_path / ".env"
    destination.write_text(
        "# retained\nGF_SERVER_PORT=9001\nGF_CAMERA_INDEX=1\nexport GF_CAMERA_INDEX=2\n",
        encoding="utf-8",
    )
    save_client_settings(
        Settings(_env_file=None, camera_index=3, preview_mirror=False), destination
    )
    text = destination.read_text(encoding="utf-8")
    assert "# retained\nGF_SERVER_PORT=9001\n" in text
    assert text.count("GF_CAMERA_INDEX=") == 1
    assert "GF_CAMERA_INDEX=3" in text and "GF_PREVIEW_MIRROR=false" in text
    assert Settings(_env_file=destination).camera_index == 3


def test_frozen_paths_separate_assets_preferences_and_writable_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(paths.sys, "_MEIPASS", str(tmp_path / "_internal"), raising=False)
    monkeypatch.setattr(paths.sys, "executable", str(tmp_path / "GestureFighter.exe"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    resources, config, cache = paths.runtime_paths()
    assert resources == tmp_path / "_internal"
    assert config == tmp_path
    assert cache == Path(tmp_path / "user" / "GestureFighter" / "cache")
