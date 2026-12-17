# -*- mode: python ; coding: utf-8 -*-
"""Configuración de PyInstaller para Transcano.exe (un solo archivo)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

project_root = Path(SPECPATH).resolve()

datas = [
    (str(project_root / "transcano" / "assets"), "transcano/assets"),
]
binaries = []
hiddenimports = []

# faster-whisper y sus dependencias nativas cargan recursos y módulos de forma
# dinámica. collect_all evita que PyInstaller omita DLLs, tokenizers o ficheros
# de configuración necesarios en tiempo de ejecución.
packages = (
    "faster_whisper",
    "ctranslate2",
    "av",
    "onnxruntime",
    "tokenizers",
    "huggingface_hub",
    "moviepy",
    "imageio",
    "imageio_ffmpeg",
    "proglog",
    "hf_xet",
)

for package in packages:
    try:
        package_datas, package_binaries, package_hiddenimports = collect_all(package)
    except Exception as exc:  # noqa: BLE001
        print(f"Aviso: no se pudieron recopilar recursos de {package}: {exc}")
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

# Algunas bibliotecas consultan su versión con importlib.metadata.
metadata_packages = (
    "faster-whisper",
    "ctranslate2",
    "av",
    "moviepy",
    "imageio",
    "imageio-ffmpeg",
    "pillow",
    "proglog",
    "huggingface-hub",
    "onnxruntime",
    "numpy",
    "tokenizers",
    "hf-xet",
)
for distribution in metadata_packages:
    try:
        datas += copy_metadata(distribution)
    except Exception as exc:  # noqa: BLE001
        print(f"Aviso: no se pudo incluir metadatos de {distribution}: {exc}")

icon_path = project_root / "transcano" / "assets" / "transcano.ico"

a = Analysis(
    [str(project_root / "transcano_gui.py")],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "_pytest", "pyinstaller"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Transcano",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.is_file() else None,
)
