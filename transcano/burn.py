"""Quema subtítulos renderizando el texto con Pillow y componiendo con moviepy."""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from proglog import ProgressBarLogger

from .events import (
    CancelCheck,
    ProgressCallback,
    ProgressEvent,
    raise_if_cancelled,
    report,
)
from .resources import find_ffmpeg, find_font
from .transcribe import Segment

MAX_TEXT_WIDTH_RATIO = 0.85
BOTTOM_MARGIN_RATIO = 0.05
MAX_TEXT_HEIGHT_RATIO = 0.60


def _find_font() -> str:
    """Devuelve la ruta de una fuente TTF negrita disponible."""
    return find_font()


def _load_moviepy():
    """Configura el FFmpeg incluido antes de importar MoviePy."""
    executable = find_ffmpeg()
    os.environ["FFMPEG_BINARY"] = executable

    import moviepy.config as moviepy_config

    moviepy_config.FFMPEG_BINARY = executable

    from moviepy import CompositeVideoClip, ImageClip, VideoFileClip

    return CompositeVideoClip, ImageClip, VideoFileClip


class _BurnLogger(ProgressBarLogger):
    """Conecta el progreso de MoviePy con la interfaz de Transcano."""

    def __init__(
        self,
        progress: ProgressCallback | None,
        should_cancel: CancelCheck | None,
    ) -> None:
        super().__init__(min_time_interval=0.1)
        self._progress = progress
        self._should_cancel = should_cancel

    def callback(self, **kw) -> None:
        raise_if_cancelled(self._should_cancel)
        super().callback(**kw)

    def bars_callback(self, bar, attr, value, old_value=None) -> None:
        raise_if_cancelled(self._should_cancel)
        if bar != "frame_index" or attr != "index":
            return

        total = self.bars.get(bar, {}).get("total")
        if not total:
            return
        percent = min(100.0, max(0.0, value / total * 100.0))
        report(
            self._progress,
            ProgressEvent(
                stage="rendering",
                message="Quemando subtítulos en el vídeo…",
                percent=percent,
            ),
        )


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> str:
    """Parte el texto en líneas para que no supere max_width píxeles."""
    lines: list[str] = []
    current = ""

    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)
            current = ""

        if draw.textlength(word, font=font) <= max_width:
            current = word
            continue

        # Una palabra o URL más larga que la línea se trocea por caracteres.
        chunk = ""
        for char in word:
            candidate = chunk + char
            if chunk and draw.textlength(candidate, font=font) > max_width:
                lines.append(chunk)
                chunk = char
            else:
                chunk = candidate
        current = chunk

    if current:
        lines.append(current)

    return "\n".join(lines)


def _render_text_image(
    text: str,
    font_path: str,
    font_size: int,
    video_width: int,
    stroke_width: int,
) -> np.ndarray:
    """Renderiza el texto (blanco con borde negro) como imagen RGBA."""
    font = ImageFont.truetype(font_path, font_size)

    # Imagen temporal solo para medir.
    probe = Image.new("RGBA", (1, 1))
    probe_draw = ImageDraw.Draw(probe)

    max_width = int(video_width * MAX_TEXT_WIDTH_RATIO)
    wrapped = _wrap_text(probe_draw, text, font, max_width)

    bbox = probe_draw.multiline_textbbox(
        (0, 0), wrapped, font=font, stroke_width=stroke_width
    )
    text_width = max(1, bbox[2] - bbox[0])
    text_height = max(1, bbox[3] - bbox[1])

    padding = stroke_width * 2 + 4
    image = Image.new(
        "RGBA",
        (text_width + 2 * padding, text_height + 2 * padding),
        (0, 0, 0, 0),
    )
    draw = ImageDraw.Draw(image)

    draw.multiline_text(
        (padding - bbox[0], padding - bbox[1]),
        wrapped,
        font=font,
        fill=(255, 255, 255, 255),
        stroke_width=stroke_width,
        stroke_fill=(0, 0, 0, 255),
        align="center",
    )

    return np.array(image)


def _fit_text_image(
    text: str,
    font_path: str,
    base_size: int,
    video_width: int,
    video_height: int,
) -> np.ndarray:
    """Renderiza el texto, reduciendo la fuente si el bloque no cabe en alto."""
    max_height = video_height * MAX_TEXT_HEIGHT_RATIO
    min_size = max(24, base_size // 2)
    size = base_size

    while True:
        stroke_width = max(3, round(size / 9))
        array = _render_text_image(text, font_path, size, video_width, stroke_width)
        if array.shape[0] <= max_height or size <= min_size:
            return array
        size = max(min_size, int(size * 0.92))


def _close_quietly(clip) -> None:
    try:
        clip.close()
    except Exception:  # noqa: BLE001 - cerrando recursos tras un error
        pass


def burn_subtitles(
    video_path: str,
    segments: list[Segment],
    output_path: str,
    *,
    progress: ProgressCallback | None = None,
    should_cancel: CancelCheck | None = None,
) -> None:
    """Compone los subtítulos sobre el vídeo y lo exporta a output_path.

    La exportación se realiza en un archivo temporal y solo se mueve al destino
    cuando termina correctamente. Así nunca queda un vídeo a medias con el nombre
    final y se eliminan los restos si hay un error o se cancela el proceso.
    """
    raise_if_cancelled(should_cancel)
    font_path = _find_font()
    CompositeVideoClip, ImageClip, VideoFileClip = _load_moviepy()

    output = Path(output_path)
    temp_output = output.with_name(
        f".{output.stem}-{uuid.uuid4().hex[:8]}.tmp.mp4"
    )
    subtitle_clips = []
    composite = None

    report(
        progress,
        ProgressEvent(
            stage="rendering", message="Quemando subtítulos en el vídeo…"
        ),
    )

    try:
        with VideoFileClip(video_path) as video:
            original_width, original_height = video.size
            # H.264 con yuv420p necesita dimensiones pares para ser compatible
            # con reproductores de Windows y móviles. Si el original es impar,
            # se recorta como máximo un píxel por el borde derecho/inferior.
            width = original_width - (original_width % 2)
            height = original_height - (original_height % 2)
            if width < 2 or height < 2:
                raise ValueError("El vídeo es demasiado pequeño para exportarlo.")
            # El doble de tamaño que antes (ancho // 14 en lugar de ancho // 28).
            font_size = max(28, width // 14)
            bottom_margin = int(height * BOTTOM_MARGIN_RATIO)

            for seg in segments:
                raise_if_cancelled(should_cancel)
                array = _fit_text_image(
                    seg.text, font_path, font_size, width, height
                )
                clip_height = array.shape[0]
                y = max(0, height - clip_height - bottom_margin)

                clip = (
                    ImageClip(array)
                    .with_start(seg.start)
                    .with_duration(max(0.1, seg.end - seg.start))
                    .with_position(("center", y))
                )
                subtitle_clips.append(clip)

            raise_if_cancelled(should_cancel)
            composite = CompositeVideoClip(
                [video, *subtitle_clips], size=(width, height)
            )
            logger = _BurnLogger(progress, should_cancel)
            try:
                with tempfile.TemporaryDirectory(
                    prefix="transcano-", ignore_cleanup_errors=True
                ) as temp_dir:
                    composite.write_videofile(
                        str(temp_output),
                        codec="libx264",
                        audio_codec="aac",
                        temp_audiofile_path=temp_dir,
                        logger=logger,
                    )
            finally:
                _close_quietly(composite)
                composite = None

        raise_if_cancelled(should_cancel)
        os.replace(temp_output, output)
    except BaseException:
        # En Windows un antivirus puede retener el archivo unos instantes; no
        # se debe tapar el error original con otro PermissionError al limpiarlo.
        try:
            temp_output.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    finally:
        if composite is not None:
            _close_quietly(composite)
        for clip in subtitle_clips:
            _close_quietly(clip)
