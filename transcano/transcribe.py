"""Transcripción de un vídeo a segmentos de texto con faster-whisper (CPU)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from faster_whisper import WhisperModel

from .events import (
    CancelCheck,
    ProgressCallback,
    ProgressEvent,
    raise_if_cancelled,
    report,
)

MODEL_SIZE = "medium"
DEVICE = "cpu"
COMPUTE_TYPE = "int8"
CPU_THREADS = 8
LANGUAGE = "es"


@dataclass(frozen=True)
class Segment:
    """Un fragmento de subtítulo con sus tiempos en segundos."""

    start: float
    end: float
    text: str


def format_timestamp(seconds: float) -> str:
    """Convierte segundos a formato SRT: HH:MM:SS,mmm."""
    milliseconds = int(round(seconds * 1000))
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def transcribe(
    video_path: str,
    lead_seconds: float = 0.0,
    *,
    progress: ProgressCallback | None = None,
    should_cancel: CancelCheck | None = None,
    model_size: str = MODEL_SIZE,
    download_root: str | Path | None = None,
) -> list[Segment]:
    """Transcribe el audio del vídeo y devuelve la lista de segmentos.

    ``lead_seconds`` adelanta (resta) ese tiempo a todos los subtítulos para
    compensar el pequeño retraso de los timestamps de whisper.
    """
    raise_if_cancelled(should_cancel)

    report(
        progress,
        ProgressEvent(
            stage="model",
            message=(
                f"Cargando el modelo «{model_size}» "
                "(la primera vez puede tardar y descargar ~1,5 GB)…"
            ),
        ),
    )

    threads = max(1, min(CPU_THREADS, os.cpu_count() or 1))
    model = WhisperModel(
        model_size,
        device=DEVICE,
        compute_type=COMPUTE_TYPE,
        cpu_threads=threads,
        download_root=str(download_root) if download_root is not None else None,
    )

    raise_if_cancelled(should_cancel)
    report(
        progress,
        ProgressEvent(stage="transcribing", message="Transcribiendo el audio…"),
    )

    segments_iter, info = model.transcribe(
        video_path, vad_filter=True, language=LANGUAGE
    )
    duration = info.duration or 0.0

    segments: list[Segment] = []
    for seg in segments_iter:
        raise_if_cancelled(should_cancel)
        text = seg.text.strip()
        if not text:
            continue
        segments.append(Segment(start=seg.start, end=seg.end, text=text))
        percent = min(100.0, seg.end / duration * 100.0) if duration else None
        report(
            progress,
            ProgressEvent(
                stage="transcribing",
                message="Transcribiendo el audio…",
                percent=percent,
            ),
        )

    raise_if_cancelled(should_cancel)

    if segments and duration:
        # Puede quedar silencio al final; la barra debe completarse igualmente.
        report(
            progress,
            ProgressEvent(
                stage="transcribing",
                message="Transcribiendo el audio…",
                percent=100.0,
            ),
        )

    if lead_seconds:
        segments = [
            Segment(
                start=max(0.0, seg.start - lead_seconds),
                end=max(0.05, seg.end - lead_seconds),
                text=seg.text,
            )
            for seg in segments
        ]

    return segments
