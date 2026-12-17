from __future__ import annotations

from pathlib import Path

import pytest

import transcano.resources as resources
from transcano.resources import (
    asset_path,
    data_dir,
    find_ffmpeg,
    find_font,
    model_cache_dir,
)


def test_assets_are_available_in_the_package():
    for name in (
        "NotoSans-Bold.ttf",
        "transcano.ico",
        "transcano.png",
        "licenses/NotoSans-LICENSE.txt",
    ):
        assert asset_path(name).is_file(), name


def test_find_font_prefers_bundled_font():
    font = Path(find_font())
    assert font == asset_path("NotoSans-Bold.ttf").resolve() or font == asset_path(
        "NotoSans-Bold.ttf"
    )


def test_find_ffmpeg_returns_usable_executable():
    executable = Path(find_ffmpeg())
    assert executable.is_file()


def test_find_ffmpeg_respects_override_and_rejects_missing(tmp_path, monkeypatch):
    fake = tmp_path / "ffmpeg-falso"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setenv("TRANCANO_FFMPEG", str(fake))
    assert find_ffmpeg() == str(fake)

    monkeypatch.setenv("TRANCANO_FFMPEG", str(tmp_path / "no-existe"))
    with pytest.raises(FileNotFoundError, match="TRANCANO_FFMPEG"):
        find_ffmpeg()


def test_data_dir_on_linux_uses_xdg_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(resources.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert data_dir() == tmp_path / "Transcano"

    cache = model_cache_dir()
    assert cache == tmp_path / "Transcano" / "models"
    assert cache.is_dir()


def test_data_dir_on_windows_uses_localappdata(tmp_path, monkeypatch):
    monkeypatch.setattr(resources.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert data_dir() == tmp_path / "Transcano"
