#!/usr/bin/env python3
"""Punto de entrada de Transcano para Windows y escritorio."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv

    # Permite comprobar el ejecutable empaquetado sin abrir una ventana.
    if "--self-test" in args:
        try:
            from transcano.selfcheck import run_selfcheck

            checks = run_selfcheck()
        except Exception as exc:  # noqa: BLE001
            if sys.stderr is not None:
                print(f"Autocomprobación fallida: {exc}", file=sys.stderr)
            return 1
        if sys.stdout is not None:
            for check in checks:
                print(f"OK  {check}")
            print("Autocomprobación correcta.")
        return 0

    # Construye y destruye la ventana real para validar Tcl/Tk en el ejecutable.
    if "--self-test-gui" in args:
        try:
            import tkinter as tk

            from transcano.gui import TranscanoApp

            root = tk.Tk()
            TranscanoApp(root)
            root.update_idletasks()
            root.update()
            root.destroy()
        except Exception as exc:  # noqa: BLE001
            if sys.stderr is not None:
                print(f"Autocomprobación de la interfaz fallida: {exc}", file=sys.stderr)
            return 1
        return 0

    from transcano.gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
