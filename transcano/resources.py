"""Localización de recursos portables y carpetas de datos de la aplicación."""

from __future__ import annotations

import os
import sys
from pathlib import Path

BUNDLED_FONT_NAME = "NotoSans-Bold.ttf"


def _resource_root() -> Path:
    """Raíz desde la que se resuelven los assets en desarrollo y con PyInstaller."""
    meipass = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def asset_path(name: str) -> Path:
    """Devuelve la ruta de un archivo dentro de ``transcano/assets``."""
    return _resource_root() / "transcano" / "assets" / name


def _system_font_candidates() -> list[Path]:
    if sys.platform == "win32":
        fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        return [
            fonts_dir / "arialbd.ttf",
            fonts_dir / "segoeuib.ttf",
            fonts_dir / "calibrib.ttf",
        ]

    if sys.platform == "darwin":
        return [
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            Path("/Library/Fonts/Arial Bold.ttf"),
        ]

    return [
        Path("/usr/share/fonts/noto/NotoSans-Bold.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/gnu-free/FreeSansBold.ttf"),
    ]


def find_font() -> str:
    """Devuelve una fuente TTF negrita, prefiriendo la incluida en la aplicación."""
    bundled = asset_path(BUNDLED_FONT_NAME)
    if bundled.is_file():
        return str(bundled)

    for candidate in _system_font_candidates():
        if candidate.is_file():
            return str(candidate)

    if sys.platform not in {"win32", "darwin"}:
        fonts_root = Path("/usr/share/fonts")
        if fonts_root.is_dir():
            for candidate in fonts_root.rglob("*Bold*.ttf"):
                return str(candidate)

    raise FileNotFoundError(
        "No se encontró una fuente TTF negrita para dibujar los subtítulos."
    )


def find_ffmpeg() -> str:
    """Devuelve el ejecutable de FFmpeg incluido con ``imageio-ffmpeg``."""
    override = os.environ.get("TRANCANO_FFMPEG")
    if override:
        path = Path(override).expanduser()
        if path.is_file():
            return str(path)
        raise FileNotFoundError(
            f"TRANCANO_FFMPEG apunta a un archivo que no existe: {path}"
        )

    try:
        import imageio_ffmpeg
    except ImportError as exc:  # pragma: no cover - depende de la instalación
        raise RuntimeError(
            "No se encontró FFmpeg. Reinstala la aplicación para incluirlo."
        ) from exc

    try:
        executable = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001 - el error original puede ser muy variado
        raise RuntimeError(
            "No se pudo localizar el ejecutable de FFmpeg incluido con la aplicación."
        ) from exc

    if not executable or not Path(executable).is_file():
        raise FileNotFoundError("El ejecutable de FFmpeg incluido no es válido.")
    return executable


def data_dir() -> Path:
    """Carpeta de datos de usuario (caché del modelo y registros de errores)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "Transcano"


def model_cache_dir() -> Path:
    """Carpeta donde faster-whisper guarda los modelos descargados."""
    path = data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
