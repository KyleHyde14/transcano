from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from transcano.resources import find_ffmpeg


@pytest.fixture(scope="session")
def tiny_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Genera un MP4 pequeño con imagen y audio para probar el renderizado."""
    output = tmp_path_factory.mktemp("media") / "muestra.mp4"
    command = [
        find_ffmpeg(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x180:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100",
        "-t",
        "1.2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(f"No se pudo generar el vídeo de prueba: {completed.stderr}")
    assert output.is_file() and output.stat().st_size > 0
    return output


@pytest.fixture(scope="session")
def odd_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Genera un vídeo de dimensiones impares (321x181) en yuv444p."""
    output = tmp_path_factory.mktemp("media-odd") / "impar.mp4"
    command = [
        find_ffmpeg(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=321x181:rate=10",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100",
        "-t",
        "0.8",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv444p",
        "-c:a",
        "aac",
        "-shortest",
        str(output),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(f"No se pudo generar el vídeo impar: {completed.stderr}")
    assert output.is_file() and output.stat().st_size > 0
    return output
