from __future__ import annotations

import transcano_gui
from transcano.selfcheck import run_selfcheck


def test_selfcheck_validates_bundled_resources():
    checks = run_selfcheck()
    assert any("Transcano" in check for check in checks)
    assert any(check.startswith("Fuente:") for check in checks)
    assert any(check.startswith("FFmpeg:") for check in checks)
    assert any("MoviePy" in check for check in checks)


def test_entrypoint_self_test_returns_zero(capsys):
    assert transcano_gui.main(["--self-test"]) == 0
    assert "Autocomprobación correcta." in capsys.readouterr().out
