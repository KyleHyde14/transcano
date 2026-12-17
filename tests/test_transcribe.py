from __future__ import annotations

from types import SimpleNamespace

import pytest

import transcano.transcribe as transcribe_module
from transcano.events import ProcessingCancelled, ProgressEvent
from transcano.transcribe import MODEL_SIZE, Segment, format_timestamp, transcribe


class FakeWhisperModel:
    instances: list["FakeWhisperModel"] = []
    raw_segments: list[SimpleNamespace] = []
    duration: float = 10.0

    def __init__(self, model_size, **kwargs):
        self.model_size = model_size
        self.kwargs = kwargs
        self.transcribe_kwargs = None
        FakeWhisperModel.instances.append(self)

    def transcribe(self, video_path, **kwargs):
        self.video_path = video_path
        self.transcribe_kwargs = kwargs
        info = SimpleNamespace(duration=FakeWhisperModel.duration)

        def iterator():
            yield from FakeWhisperModel.raw_segments

        return iterator(), info


@pytest.fixture
def fake_whisper(monkeypatch):
    FakeWhisperModel.instances = []
    FakeWhisperModel.raw_segments = [
        SimpleNamespace(start=0.0, end=2.0, text="  Hola  "),
        SimpleNamespace(start=2.0, end=4.0, text="   "),
        SimpleNamespace(start=4.0, end=6.0, text="Mundo"),
    ]
    FakeWhisperModel.duration = 10.0
    monkeypatch.setattr(transcribe_module, "WhisperModel", FakeWhisperModel)
    return FakeWhisperModel


def test_format_timestamp():
    assert format_timestamp(0) == "00:00:00,000"
    assert format_timestamp(1.2346) == "00:00:01,235"
    assert format_timestamp(3661.5) == "01:01:01,500"


def test_transcribe_uses_medium_and_emits_progress(fake_whisper, tmp_path):
    events: list[ProgressEvent] = []
    segments = transcribe(
        "video.mp4",
        progress=events.append,
        download_root=tmp_path,
    )

    model = fake_whisper.instances[0]
    assert MODEL_SIZE == "medium"
    assert model.model_size == "medium"
    assert model.kwargs["device"] == "cpu"
    assert model.kwargs["compute_type"] == "int8"
    assert model.kwargs["download_root"] == str(tmp_path)
    assert model.transcribe_kwargs == {"vad_filter": True, "language": "es"}
    assert [segment.text for segment in segments] == ["Hola", "Mundo"]
    assert events[0].stage == "model"
    assert events[0].percent is None
    transcribing = [event for event in events if event.stage == "transcribing"]
    assert transcribing[0].percent is None
    assert [round(event.percent or 0) for event in transcribing[1:]] == [20, 60, 100]
    assert events[-1].percent == 100


def test_transcribe_applies_lead_without_negative_start(fake_whisper):
    segments = transcribe("video.mp4", lead_seconds=0.15)
    assert segments == [
        Segment(start=0.0, end=1.85, text="Hola"),
        Segment(start=3.85, end=5.85, text="Mundo"),
    ]


def test_transcribe_handles_unknown_duration(fake_whisper):
    fake_whisper.duration = 0.0
    events: list[ProgressEvent] = []
    transcribe("video.mp4", progress=events.append)
    assert all(event.percent is None for event in events)


def test_transcribe_cancel_before_starting(fake_whisper):
    with pytest.raises(ProcessingCancelled):
        transcribe("video.mp4", should_cancel=lambda: True)
    assert fake_whisper.instances == []


def test_transcribe_cancel_between_segments(fake_whisper):
    cancelled = False

    def progress(event: ProgressEvent) -> None:
        nonlocal cancelled
        if event.stage == "transcribing" and event.percent is not None:
            cancelled = True

    with pytest.raises(ProcessingCancelled):
        transcribe(
            "video.mp4",
            progress=progress,
            should_cancel=lambda: cancelled,
        )
