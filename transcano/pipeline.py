"""Motor común de Transcano, compartido por la CLI y la interfaz gráfica."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path

from .events import (
    CancelCheck,
    ProgressCallback,
    ProgressEvent,
    raise_if_cancelled,
    report,
)

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}

# Adelanto por defecto: los timestamps de whisper suelen ir ~150 ms tarde.
DEFAULT_OFFSET = 0.15
MIN_OFFSET = -10.0
MAX_OFFSET = 10.0


class PipelineError(Exception):
    """Error esperable del procesamiento con un mensaje para el usuario."""


class InvalidInputError(PipelineError):
    """El vídeo no existe, no es un archivo o tiene una extensión no soportada."""


class NoSpeechDetectedError(PipelineError):
    """No se encontró voz que transcribir en el vídeo."""


@dataclass(frozen=True)
class ProcessResult:
    """Resumen de un vídeo procesado correctamente."""

    input_path: Path
    output_path: Path
    segment_count: int
    transcribe_seconds: float
    burn_seconds: float


def validate_input(video_path: str | Path) -> Path:
    """Valida el vídeo de entrada y devuelve su ruta absoluta."""
    input_path = Path(video_path).expanduser().resolve()

    if not input_path.exists():
        raise InvalidInputError(f"No existe el archivo «{input_path}».")

    if not input_path.is_file():
        raise InvalidInputError(f"«{input_path}» no es un archivo.")

    if input_path.suffix.lower() not in VIDEO_EXTENSIONS:
        extensiones = ", ".join(sorted(VIDEO_EXTENSIONS))
        raise InvalidInputError(
            f"La extensión «{input_path.suffix or '(sin extensión)'}» no está "
            f"soportada. Formatos válidos: {extensiones}."
        )

    return input_path


def resolve_output_path(input_path: Path) -> Path:
    """Devuelve <stem>_subtitulado.mp4 sin sobrescribir si ya existe."""
    output = input_path.with_name(f"{input_path.stem}_subtitulado.mp4")
    if not output.exists():
        return output

    counter = 2
    while True:
        candidate = input_path.with_name(
            f"{input_path.stem}_subtitulado_{counter}.mp4"
        )
        if not candidate.exists():
            return candidate
        counter += 1


def process_video(
    video_path: str | Path,
    *,
    offset: float = DEFAULT_OFFSET,
    progress: ProgressCallback | None = None,
    should_cancel: CancelCheck | None = None,
) -> ProcessResult:
    """Transcribe un vídeo y quema los subtítulos en un MP4 nuevo."""
    if not math.isfinite(offset):
        raise InvalidInputError("El adelanto de subtítulos debe ser un número válido.")
    if not MIN_OFFSET <= offset <= MAX_OFFSET:
        raise InvalidInputError(
            f"El adelanto debe estar entre {MIN_OFFSET:g} y {MAX_OFFSET:g} segundos."
        )

    input_path = validate_input(video_path)
    output_path = resolve_output_path(input_path)
    raise_if_cancelled(should_cancel)

    # Las importaciones pesadas se hacen al procesar, no al abrir la interfaz.
    from .burn import burn_subtitles
    from .resources import model_cache_dir
    from .transcribe import transcribe

    report(
        progress,
        ProgressEvent(
            stage="preparing",
            message=f"Preparando «{input_path.name}»…",
        ),
    )

    start = time.perf_counter()
    segments = transcribe(
        str(input_path),
        lead_seconds=offset,
        progress=progress,
        should_cancel=should_cancel,
        download_root=model_cache_dir(),
    )
    transcribe_seconds = time.perf_counter() - start
    raise_if_cancelled(should_cancel)

    if not segments:
        raise NoSpeechDetectedError("No se detectó voz en el vídeo.")

    start = time.perf_counter()
    burn_subtitles(
        str(input_path),
        segments,
        str(output_path),
        progress=progress,
        should_cancel=should_cancel,
    )
    burn_seconds = time.perf_counter() - start

    # El vídeo ya está en su ubicación definitiva: un clic tardío en Cancelar
    # no debe ocultar que el procesamiento terminó correctamente.
    report(
        progress,
        ProgressEvent(
            stage="done",
            message="Vídeo subtitulado listo.",
            percent=100.0,
        ),
    )

    return ProcessResult(
        input_path=input_path,
        output_path=output_path,
        segment_count=len(segments),
        transcribe_seconds=transcribe_seconds,
        burn_seconds=burn_seconds,
    )
