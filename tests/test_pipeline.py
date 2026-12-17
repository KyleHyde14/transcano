from __future__ import annotations

from pathlib import Path

import pytest

import transcano.burn as burn_module
import transcano.resources as resources_module
import transcano.transcribe as transcribe_module
from transcano.events import ProcessingCancelled, ProgressEvent
from transcano.pipeline import (
    InvalidInputError,
    NoSpeechDetectedError,
    process_video,
    resolve_output_path,
    validate_input,
)
from transcano.transcribe import Segment


def _touch_video(folder: Path, name: str = "mi vídeo.mp4") -> Path:
    path = folder / name
    path.write_bytes(b"contenido")
    return path


def test_resolve_output_path_increments_without_overwriting(tmp_path):
    video = _touch_video(tmp_path)
    expected = tmp_path / "mi vídeo_subtitulado.mp4"
    assert resolve_output_path(video) == expected

    expected.write_bytes(b"1")
    assert resolve_output_path(video) == tmp_path / "mi vídeo_subtitulado_2.mp4"

    (tmp_path / "mi vídeo_subtitulado_2.mp4").write_bytes(b"2")
    assert resolve_output_path(video) == tmp_path / "mi vídeo_subtitulado_3.mp4"


def test_validate_input_checks_existence_type_and_extension(tmp_path):
    with pytest.raises(InvalidInputError, match="No existe"):
        validate_input(tmp_path / "no-existe.mp4")

    folder = tmp_path / "carpeta.mp4"
    folder.mkdir()
    with pytest.raises(InvalidInputError, match="no es un archivo"):
        validate_input(folder)

    text_file = tmp_path / "nota.txt"
    text_file.write_text("hola", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="no está soportada"):
        validate_input(text_file)

    video = tmp_path / "VÍDEO.MKV"
    video.write_bytes(b"x")
    assert validate_input(video) == video.resolve()


def test_process_video_connects_transcription_and_burn(tmp_path, monkeypatch):
    video = _touch_video(tmp_path)
    events: list[ProgressEvent] = []
    recorded: dict[str, object] = {}

    def fake_transcribe(video_path, lead_seconds=0.0, **kwargs):
        recorded["transcribe"] = (video_path, lead_seconds, kwargs)
        kwargs["progress"](
            ProgressEvent("transcribing", "Transcribiendo el audio…", 50.0)
        )
        return [
            Segment(start=0.0, end=1.0, text="Hola"),
            Segment(start=1.0, end=2.0, text="Mundo"),
        ]

    def fake_burn(video_path, segments, output_path, **kwargs):
        recorded["burn"] = (video_path, segments, output_path, kwargs)
        kwargs["progress"](
            ProgressEvent("rendering", "Quemando subtítulos en el vídeo…", 100.0)
        )
        Path(output_path).write_bytes(b"resultado")

    cache = tmp_path / "cache"
    monkeypatch.setattr(transcribe_module, "transcribe", fake_transcribe)
    monkeypatch.setattr(burn_module, "burn_subtitles", fake_burn)
    monkeypatch.setattr(resources_module, "model_cache_dir", lambda: cache)
    cancel_check = lambda: False  # noqa: E731

    result = process_video(
        video,
        offset=0.25,
        progress=events.append,
        should_cancel=cancel_check,
    )

    video_path, lead, transcribe_kwargs = recorded["transcribe"]
    assert video_path == str(video.resolve())
    assert lead == 0.25
    assert transcribe_kwargs["download_root"] == cache
    assert transcribe_kwargs["should_cancel"] is cancel_check

    _, segments, output_path, burn_kwargs = recorded["burn"]
    expected_output = (tmp_path / "mi vídeo_subtitulado.mp4").resolve()
    assert len(segments) == 2
    assert output_path == str(expected_output)
    assert burn_kwargs["should_cancel"] is transcribe_kwargs["should_cancel"]

    assert result.input_path == video.resolve()
    assert result.output_path == expected_output
    assert result.segment_count == 2
    assert result.transcribe_seconds >= 0
    assert result.burn_seconds >= 0
    assert [event.stage for event in events] == [
        "preparing",
        "transcribing",
        "rendering",
        "done",
    ]
    assert events[-1].percent == 100.0


def test_process_video_rejects_video_without_speech(tmp_path, monkeypatch):
    video = _touch_video(tmp_path)
    burn_called = False

    def fake_burn(*args, **kwargs):
        nonlocal burn_called
        burn_called = True

    monkeypatch.setattr(transcribe_module, "transcribe", lambda *a, **k: [])
    monkeypatch.setattr(burn_module, "burn_subtitles", fake_burn)
    monkeypatch.setattr(resources_module, "model_cache_dir", lambda: tmp_path)

    with pytest.raises(NoSpeechDetectedError, match="No se detectó voz"):
        process_video(video)
    assert not burn_called
    assert not (tmp_path / "mi vídeo_subtitulado.mp4").exists()


def test_process_video_cancels_before_loading_model(tmp_path):
    video = _touch_video(tmp_path)
    with pytest.raises(ProcessingCancelled):
        process_video(video, should_cancel=lambda: True)


@pytest.mark.parametrize("offset", [float("nan"), float("inf"), float("-inf")])
def test_process_video_rejects_invalid_offset(tmp_path, offset):
    video = _touch_video(tmp_path)
    with pytest.raises(InvalidInputError, match="número válido"):
        process_video(video, offset=offset)


@pytest.mark.parametrize("offset", [-10.01, 10.01, 999])
def test_process_video_rejects_offset_out_of_range(tmp_path, offset):
    video = _touch_video(tmp_path)
    with pytest.raises(InvalidInputError, match="entre -10 y 10"):
        process_video(video, offset=offset)
