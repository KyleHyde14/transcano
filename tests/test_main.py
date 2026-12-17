from __future__ import annotations

import io

import main as cli
from transcano.events import ProcessingCancelled, ProgressEvent
from transcano.pipeline import ProcessResult


def test_parse_args_defaults_and_offset():
    args = cli.parse_args(["video.mp4"])
    assert args.video == "video.mp4"
    assert args.offset == 0.15

    args = cli.parse_args(["video.mp4", "--offset", "0"])
    assert args.offset == 0.0


def test_cli_prints_result(tmp_path, monkeypatch, capsys):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"x")
    output = tmp_path / "video_subtitulado.mp4"

    def fake_process(video_path, *, offset, progress):
        progress(ProgressEvent("transcribing", "Transcribiendo el audio…", 50.0))
        progress(ProgressEvent("rendering", "Quemando subtítulos en el vídeo…", 100.0))
        progress(ProgressEvent("done", "Vídeo subtitulado listo.", 100.0))
        return ProcessResult(
            input_path=video_path,
            output_path=output,
            segment_count=3,
            transcribe_seconds=1.26,
            burn_seconds=2.5,
        )

    monkeypatch.setattr(cli, "process_video", fake_process)
    assert cli.main([str(video)]) == 0
    captured = capsys.readouterr()
    assert "Transcripción completada en 1.3s (3 segmentos)." in captured.out
    assert "Quemado completado en 2.5s." in captured.out
    assert f"Listo: {output}" in captured.out


def test_cli_survives_non_utf8_windows_console(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"x")
    output = tmp_path / "video_subtitulado.mp4"

    def fake_process(video_path, *, offset, progress):
        progress(ProgressEvent("transcribing", "Transcribiendo el audio…", 100.0))
        progress(ProgressEvent("done", "Vídeo subtitulado listo.", 100.0))
        return ProcessResult(
            input_path=video_path,
            output_path=output,
            segment_count=1,
            transcribe_seconds=0.5,
            burn_seconds=0.5,
        )

    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="cp1252", errors="strict")
    monkeypatch.setattr(cli, "process_video", fake_process)
    monkeypatch.setattr(cli.sys, "stdout", stream)
    monkeypatch.setattr(cli.sys, "stderr", stream)

    assert cli.main([str(video)]) == 0
    stream.flush()
    printed = buffer.getvalue().decode("cp1252")
    assert f"Listo: {output}" in printed
    assert "Transcripción completada" in printed


def test_cli_returns_error_for_missing_file(tmp_path, capsys):
    assert cli.main([str(tmp_path / "no-existe.mp4")]) == 1
    captured = capsys.readouterr()
    assert "No existe el archivo" in captured.err


def test_cli_returns_130_when_cancelled(tmp_path, monkeypatch, capsys):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"x")

    def fake_process(*args, **kwargs):
        raise ProcessingCancelled()

    monkeypatch.setattr(cli, "process_video", fake_process)
    assert cli.main([str(video)]) == 130
    captured = capsys.readouterr()
    assert "Cancelado por el usuario." in captured.err
