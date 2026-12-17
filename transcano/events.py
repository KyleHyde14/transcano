"""Tipos compartidos para notificar el progreso y cancelar el procesamiento."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

Stage = Literal["preparing", "model", "transcribing", "rendering", "done"]


@dataclass(frozen=True, slots=True)
class ProgressEvent:
    """Estado del procesamiento que consumen la CLI y la interfaz gráfica."""

    stage: Stage
    message: str
    percent: float | None = None


ProgressCallback = Callable[[ProgressEvent], None]
CancelCheck = Callable[[], bool]


class ProcessingCancelled(Exception):
    """Se lanza cuando el usuario solicita cancelar el procesamiento."""


def report(progress: ProgressCallback | None, event: ProgressEvent) -> None:
    if progress is not None:
        progress(event)


def raise_if_cancelled(should_cancel: CancelCheck | None) -> None:
    if should_cancel is not None and should_cancel():
        raise ProcessingCancelled("Proceso cancelado por el usuario.")
