from __future__ import annotations

import pytest

from transcano.gui import friendly_error, parse_offset


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0.15", 0.15),
        ("0,15", 0.15),
        (" 0 ", 0.0),
        ("-0.2", -0.2),
        ("2", 2.0),
    ],
)
def test_parse_offset_accepts_valid_values(text, expected):
    assert parse_offset(text) == pytest.approx(expected)


@pytest.mark.parametrize(
    "text", ["", "   ", "abc", "NaN", "inf", "-inf", "10.01", "-10.01"]
)
def test_parse_offset_rejects_invalid_values(text):
    with pytest.raises(ValueError):
        parse_offset(text)


def test_parse_offset_accepts_range_limits():
    assert parse_offset("-10") == -10.0
    assert parse_offset("10") == 10.0


def test_friendly_error_adds_network_hint():
    message = friendly_error(OSError("Connection timed out while downloading"))
    assert "Comprueba tu conexión a Internet" in message
    assert "Connection timed out" in message


def test_friendly_error_explains_permission_problem():
    message = friendly_error(PermissionError("Access is denied"))
    assert "permisos de escritura" in message


def test_friendly_error_keeps_plain_message():
    assert friendly_error(ValueError("Falta algo")) == "Falta algo"


def test_friendly_error_does_not_treat_any_http_text_as_network_failure():
    assert friendly_error(ValueError("Falta el campo http personalizado")) == (
        "Falta el campo http personalizado"
    )
