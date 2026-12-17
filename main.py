#!/usr/bin/env python3
"""Transcano — quema subtítulos en un vídeo.

Uso:
    uv run python main.py <ruta_del_video> [--offset SEGUNDOS]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from transcano.events import ProcessingCancelled, ProgressEvent
from transcano.pipeline import (
    DEFAULT_OFFSET,
    VIDEO_EXTENSIONS,
    PipelineError,
    process_video,
    resolve_output_path,
    validate_input,
)


class _CliProgress:
    """Dibuja el progreso en una terminal sin depender de la interfaz gráfica."""

    def __init__(self) -> None:
        self._stage: str | None = None
        self._line_open = False

    def _finish_line(self) -> None:
        if self._line_open:
            print()
            self._line_open = False

    def __call__(self, event: ProgressEvent) -> None:
        if event.percent is None:
            self._finish_line()
            print(event.message, flush=True)
            self._stage = event.stage
            return

        if event.stage != self._stage:
            self._finish_line()
            self._stage = event.stage
        print(
            f"\r  {event.message} {event.percent:5.1f}%",
            end="",
            flush=True,
        )
        self._line_open = True
        if event.percent >= 100.0:
            self._finish_line()

    def finish(self) -> None:
        self._finish_line()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Quema subtítulos en un vídeo (faster-whisper + moviepy)."
    )
    parser.add_argument("video", help="ruta del vídeo de entrada")
    parser.add_argument(
        "--offset",
        type=float,
        default=DEFAULT_OFFSET,
        metavar="SEGUNDOS",
        help=(
            "adelanta los subtítulos N segundos para corregir el retraso "
            f"(por defecto {DEFAULT_OFFSET}). Usa 0 para desactivarlo."
        ),
    )
    return parser.parse_args(argv)


def _configure_console() -> None:
    """Evita UnicodeEncodeError en consolas Windows que no usan UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="replace")
        except (OSError, ValueError):
            pass


def main(argv: list[str]) -> int:
    _configure_console()
    args = parse_args(argv)
    input_path = Path(args.video).expanduser().resolve()

    try:
        input_path = validate_input(input_path)
    except PipelineError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.offset != 0:
        offset_label = f"{args.offset:+.2f}s (adelanto de subtítulos)"
    else:
        offset_label = "0 (desactivado)"

    print(f"Entrada:  {input_path}")
    print(f"Salida:   {resolve_output_path(input_path)}")
    print(f"Offset:   {offset_label}")
    print()

    progress = _CliProgress()
    try:
        result = process_video(
            input_path,
            offset=args.offset,
            progress=progress,
        )
    except KeyboardInterrupt:
        progress.finish()
        print("\nCancelado por el usuario.", file=sys.stderr)
        return 130
    except ProcessingCancelled:
        progress.finish()
        print("\nCancelado por el usuario.", file=sys.stderr)
        return 130
    except PipelineError as exc:
        progress.finish()
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        progress.finish()
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Transcripción completada en {result.transcribe_seconds:.1f}s "
        f"({result.segment_count} segmentos)."
    )
    print(f"Quemado completado en {result.burn_seconds:.1f}s.")
    print()
    print(f"Listo: {result.output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
