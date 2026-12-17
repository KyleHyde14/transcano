"""Autocomprobación de los recursos incluidos en el ejecutable."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .resources import find_ffmpeg, find_font


def run_selfcheck() -> list[str]:
    """Comprueba imports nativos, fuente, FFmpeg y un render sin usar el modelo."""
    checks: list[str] = []

    import av  # noqa: F401
    import ctranslate2  # noqa: F401
    import faster_whisper  # noqa: F401
    import numpy as np
    import onnxruntime  # noqa: F401
    import PIL  # noqa: F401
    import tokenizers  # noqa: F401
    from faster_whisper.vad import get_speech_timestamps

    checks.append(f"Transcano {__version__}")
    checks.append(
        "faster-whisper, CTranslate2, AV, NumPy, Pillow y Tokenizers importados"
    )

    # El filtro VAD está siempre activo; carga su modelo ONNX de verdad para
    # detectar DLLs o recursos ausentes en el ejecutable de Windows.
    get_speech_timestamps(np.zeros(16_000, dtype=np.float32))
    checks.append(f"Detector de voz con ONNX Runtime {onnxruntime.__version__} operativo")

    font = Path(find_font())
    if not font.is_file():
        raise FileNotFoundError(f"No se encontró la fuente: {font}")
    checks.append(f"Fuente: {font.name}")

    ffmpeg = find_ffmpeg()
    completed = subprocess.run(
        [ffmpeg, "-version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "El FFmpeg incluido no pudo ejecutarse: "
            f"{completed.stderr.strip() or completed.returncode}"
        )
    checks.append(f"FFmpeg: {ffmpeg}")

    # Configura MoviePy con el binario portátil e importa sus clases principales.
    from .burn import _load_moviepy, burn_subtitles
    from .transcribe import Segment

    _load_moviepy()
    checks.append("MoviePy y sus dependencias importados")

    # Genera un vídeo mínimo y ejecuta el mismo quemado que usa la aplicación.
    # Así se detectan también fallos de recursos dinámicos dentro del .exe.
    with tempfile.TemporaryDirectory(prefix="transcano-selfcheck-") as temp_dir:
        folder = Path(temp_dir)
        source = folder / "entrada.mp4"
        output = folder / "salida.mp4"
        generated = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=0x1F2937:s=320x180:r=10:d=0.6",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-t",
                "0.6",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(source),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        if generated.returncode != 0 or not source.is_file():
            raise RuntimeError(
                "No se pudo generar el vídeo de autocomprobación: "
                f"{generated.stderr.strip() or generated.returncode}"
            )

        burn_subtitles(
            str(source),
            [Segment(start=0.0, end=0.55, text="Hola")],
            str(output),
        )
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("El renderizado de autocomprobación no generó vídeo.")
    checks.append("Renderizado de prueba con MoviePy, Pillow y FFmpeg")

    return checks
