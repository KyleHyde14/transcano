from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from transcano import burn as burn_module
from transcano.burn import (
    _fit_text_image,
    _render_text_image,
    _wrap_text,
    burn_subtitles,
)
from transcano.events import ProcessingCancelled, ProgressEvent
from transcano.resources import find_ffmpeg, find_font
from transcano.transcribe import Segment


def test_bundled_font_is_used():
    font_path = Path(find_font())
    assert font_path.is_file()
    assert font_path.name == "NotoSans-Bold.ttf"
    assert font_path.parent.name == "assets"


def test_wrap_text_respects_width():
    font = ImageFont.truetype(find_font(), 24)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    text = "Esta es una frase bastante larga que debe ocupar varias líneas"
    wrapped = _wrap_text(draw, text, font, 220)

    lines = wrapped.splitlines()
    assert len(lines) > 1
    assert all(draw.textlength(line, font=font) <= 220 for line in lines)
    assert " ".join(lines) == text


def test_wrap_text_splits_overlong_words():
    font = ImageFont.truetype(find_font(), 24)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    long_word = "https://ejemplo.com/" + "subtitulos" * 8
    wrapped = _wrap_text(draw, f"Enlace: {long_word}", font, 220)

    lines = wrapped.splitlines()
    assert len(lines) > 2
    assert all(draw.textlength(line, font=font) <= 220 for line in lines)
    assert "".join(lines) == f"Enlace:{long_word}"


def test_fit_text_image_reduces_oversized_block():
    font_path = find_font()
    text = "esto es una prueba larga"
    original = _render_text_image(text, font_path, 80, 400, 9)
    assert original.shape[0] > 240 * 0.60

    array = _fit_text_image(
        text,
        font_path,
        base_size=80,
        video_width=400,
        video_height=240,
    )
    assert array.ndim == 3
    assert array.shape[2] == 4
    assert array.shape[0] < original.shape[0]
    assert array.shape[0] <= 240 * 0.60


def _decode_ok(video_path: Path) -> bool:
    completed = subprocess.run(
        [
            find_ffmpeg(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(video_path),
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    return completed.returncode == 0


def _video_stream_description(video_path: Path) -> str:
    completed = subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-i", str(video_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    for line in completed.stderr.splitlines():
        if "Video: h264" in line:
            return line
    return ""


def test_burn_subtitles_creates_valid_video(tiny_video, tmp_path):
    output = tmp_path / "resultado.mp4"
    events: list[ProgressEvent] = []
    segments = [
        Segment(start=0.0, end=0.6, text="Hola mundo"),
        Segment(start=0.6, end=1.15, text="Esto es una prueba de subtítulos"),
    ]

    burn_subtitles(
        str(tiny_video),
        segments,
        str(output),
        progress=events.append,
    )

    assert output.is_file() and output.stat().st_size > 0
    assert _decode_ok(output)
    stream = _video_stream_description(output)
    assert "yuv420p" in stream
    assert "320x180" in stream
    rendering_events = [e for e in events if e.stage == "rendering"]
    assert rendering_events[0].percent is None
    percentages = [e.percent for e in rendering_events if e.percent is not None]
    assert percentages
    assert percentages == sorted(percentages)
    assert percentages[-1] == pytest.approx(100.0)
    assert list(tmp_path.glob(".*.tmp.mp4")) == []
    assert list(tmp_path.glob("*.log")) == []


def test_burn_cancel_before_starting_does_not_create_files(tiny_video, tmp_path):
    output = tmp_path / "cancelado.mp4"
    with pytest.raises(ProcessingCancelled):
        burn_subtitles(
            str(tiny_video),
            [Segment(start=0.0, end=0.5, text="Hola")],
            str(output),
            should_cancel=lambda: True,
        )
    assert not output.exists()
    assert list(tmp_path.iterdir()) == []


def test_burn_cancel_during_export_cleans_partial_file(tiny_video, tmp_path):
    output = tmp_path / "cancelado-durante.mp4"
    cancelled = False

    def progress(event: ProgressEvent) -> None:
        nonlocal cancelled
        if event.stage == "rendering" and event.percent is not None:
            cancelled = True

    with pytest.raises(ProcessingCancelled):
        burn_subtitles(
            str(tiny_video),
            [Segment(start=0.0, end=1.1, text="Hola mundo")],
            str(output),
            progress=progress,
            should_cancel=lambda: cancelled,
        )

    assert not output.exists()
    assert list(tmp_path.iterdir()) == []


def test_burn_with_non_ascii_paths_and_spaces(tiny_video, tmp_path):
    folder = tmp_path / "vídeos de prueba ñ"
    folder.mkdir()
    source = folder / "entrada con espacios.mp4"
    shutil.copyfile(tiny_video, source)
    output = folder / "salida ñ.mp4"

    burn_subtitles(
        str(source),
        [Segment(start=0.0, end=1.1, text="¿Qué tal, niño? áéíóú")],
        str(output),
    )

    assert output.is_file() and output.stat().st_size > 0
    assert _decode_ok(output)
    assert list(folder.glob(".*.tmp.mp4")) == []


def test_burn_makes_odd_dimensions_compatible(odd_video, tmp_path):
    output = tmp_path / "impar-subtitulado.mp4"

    burn_subtitles(
        str(odd_video),
        [Segment(start=0.0, end=0.7, text="Hola mundo")],
        str(output),
    )

    assert _decode_ok(output)
    stream = _video_stream_description(output)
    assert "yuv420p" in stream
    assert "320x180" in stream


def test_burn_preserves_destination_if_replace_fails(
    tiny_video, tmp_path, monkeypatch
):
    output = tmp_path / "ocupado.mp4"
    output.write_bytes(b"contenido original")

    def broken_replace(source, destination):
        raise PermissionError("el destino está bloqueado")

    monkeypatch.setattr(burn_module.os, "replace", broken_replace)

    with pytest.raises(PermissionError, match="bloqueado"):
        burn_subtitles(
            str(tiny_video),
            [Segment(start=0.0, end=0.5, text="Hola")],
            str(output),
        )

    assert output.read_bytes() == b"contenido original"
    assert list(tmp_path.glob(".*.tmp.mp4")) == []


def test_burn_removes_partial_output_on_error(tiny_video, tmp_path, monkeypatch):
    output = tmp_path / "error.mp4"

    class BrokenComposite:
        def __init__(self, *args, **kwargs):
            pass

        def write_videofile(self, filename, **kwargs):
            Path(filename).write_bytes(b"parcial")
            raise RuntimeError("fallo simulado de exportación")

        def close(self):
            pass

    class FakeClip:
        def __init__(self, *args, **kwargs):
            pass

        def with_start(self, *args):
            return self

        def with_duration(self, *args):
            return self

        def with_position(self, *args):
            return self

        def close(self):
            pass

    class FakeVideo:
        size = (320, 180)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def close(self):
            pass

    monkeypatch.setattr(
        burn_module,
        "_load_moviepy",
        lambda: (BrokenComposite, FakeClip, lambda _path: FakeVideo()),
    )

    with pytest.raises(RuntimeError, match="fallo simulado"):
        burn_subtitles(
            str(tiny_video),
            [Segment(start=0.0, end=0.5, text="Hola")],
            str(output),
        )

    assert not output.exists()
    assert list(tmp_path.iterdir()) == []
