"""Interfaz gráfica de Transcano con Tkinter."""

from __future__ import annotations

import math
import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from .events import ProcessingCancelled, ProgressEvent
from .pipeline import (
    DEFAULT_OFFSET,
    MAX_OFFSET,
    MIN_OFFSET,
    PipelineError,
    ProcessResult,
    process_video,
    resolve_output_path,
    validate_input,
)
from .resources import asset_path, data_dir

# Paleta oscura: negro violáceo, blanco cálido y morado como único acento.
BG = "#0D0D11"
SURFACE = "#17151D"
SURFACE_ALT = "#1E1B27"
SURFACE_HOVER = "#262132"
BORDER = "#2A2436"
BORDER_STRONG = "#3A324A"
TEXT = "#F7F5FB"
TEXT_SECONDARY = "#AAA4B5"
TEXT_MUTED = "#777185"
ACCENT = "#8B5CF6"
ACCENT_HOVER = "#A78BFA"
ACCENT_PRESSED = "#7C3AED"
ACCENT_SOFT = "#201A30"
SUCCESS = "#34D399"
ERROR = "#FB7185"
TRACK = "#282235"
LOG_BG = "#111017"

VIDEO_FILE_TYPES = [
    ("Vídeos", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"),
    ("Todos los archivos", "*.*"),
]


# ----------------------------------------------------------------------
# Funciones auxiliares
# ----------------------------------------------------------------------
def parse_offset(value: str) -> float:
    """Convierte el texto del campo de sincronización en un número válido."""
    text = value.strip().replace(",", ".")
    if not text:
        raise ValueError("Escribe un número de segundos para el adelanto.")
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(
            "El adelanto debe ser un número, por ejemplo 0.15."
        ) from exc
    if not math.isfinite(number):
        raise ValueError("El adelanto debe ser un número finito.")
    if not MIN_OFFSET <= number <= MAX_OFFSET:
        raise ValueError(
            f"El adelanto debe estar entre {MIN_OFFSET:g} y {MAX_OFFSET:g} segundos."
        )
    return number


def friendly_error(exc: BaseException) -> str:
    """Convierte una excepción en un mensaje comprensible para el usuario."""
    message = str(exc).strip() or exc.__class__.__name__

    if isinstance(exc, PermissionError):
        return (
            f"No se pudo escribir en la carpeta de destino.\n\n{message}\n\n"
            "Comprueba que tienes permisos de escritura en esa carpeta."
        )

    lowered = message.lower()
    network_markers = (
        "connection",
        "connect",
        "timed out",
        "timeout",
        "network",
        "offline",
        "ssl",
        "certificate",
        "name or service",
        "temporary failure",
        "max retries",
        "couldn't connect",
        "huggingface",
        "hf_hub",
        "snapshot_download",
        "http error",
        "http 5",
    )
    if any(marker in lowered for marker in network_markers):
        return (
            f"{message}\n\n"
            "No se pudo completar la descarga del modelo. Comprueba tu conexión "
            "a Internet e inténtalo de nuevo; si ya se descargó antes, no "
            "debería ser necesario descargarlo otra vez."
        )

    return message


def shorten_middle(text: str, max_chars: int) -> str:
    """Acorta una ruta larga conservando el principio y el final."""
    if len(text) <= max_chars:
        return text
    keep = max(4, max_chars - 1)
    left = (keep + 1) // 2
    right = keep - left
    return f"{text[:left]}…{text[-right:]}"


def _pick_font(root: tk.Tk) -> str:
    available = set(tkfont.families(root))
    for family in (
        "Segoe UI Variable Text",
        "Segoe UI",
        "SF Pro Text",
        "Inter",
        "Ubuntu",
        "Cantarell",
        "DejaVu Sans",
        "Helvetica",
        "Arial",
    ):
        if family in available:
            return family

    # En entornos mínimos (por ejemplo, un servidor X sin fuentes instaladas)
    # Tk solo expone "fixed"; usar su nombre real evita que se ignoren los
    # tamaños de fuente solicitados.
    default_family = tkfont.nametofont("TkDefaultFont", root=root).actual("family")
    if default_family in available:
        return default_family
    if available:
        return sorted(available)[0]
    return default_family


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    fill: str,
    *,
    tags: tuple[str, ...] = (),
) -> int:
    """Dibuja un rectángulo redondeado usando un polígono suavizado."""
    width = x2 - x1
    height = y2 - y1
    if width <= 0 or height <= 0:
        return 0
    r = max(0.0, min(radius, width / 2, height / 2))
    if r <= 0.5:
        return canvas.create_rectangle(
            x1, y1, x2, y2, fill=fill, outline="", tags=tags
        )
    points = [
        x1 + r,
        y1,
        x2 - r,
        y1,
        x2,
        y1,
        x2,
        y1 + r,
        x2,
        y2 - r,
        x2,
        y2,
        x2 - r,
        y2,
        x1 + r,
        y2,
        x1,
        y2,
        x1,
        y2 - r,
        x1,
        y1 + r,
        x1,
        y1,
    ]
    return canvas.create_polygon(
        points,
        smooth=True,
        splinesteps=24,
        fill=fill,
        outline="",
        tags=tags,
    )


def _enable_dark_titlebar(window: tk.Misc) -> None:
    """Solicita a Windows 10/11 una barra de título oscura (si es posible)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        window.update_idletasks()
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        enabled = ctypes.c_int(1)
        for attribute in (20, 19):  # Win10 2004+ / versiones anteriores
            if (
                dwmapi.DwmSetWindowAttribute(
                    hwnd,
                    attribute,
                    ctypes.byref(enabled),
                    ctypes.sizeof(enabled),
                )
                == 0
            ):
                break
        # Win11 permite además teñir la barra de título (COLORREF es BGR).
        caption = ctypes.c_int(0x00110D0D)
        caption_text = ctypes.c_int(0x00FBF5F7)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption)
        )
        dwmapi.DwmSetWindowAttribute(
            hwnd, 36, ctypes.byref(caption_text), ctypes.sizeof(caption_text)
        )
    except Exception:  # noqa: BLE001 - es un adorno opcional del sistema
        pass


# ----------------------------------------------------------------------
# Controles personalizados
# ----------------------------------------------------------------------
class PillButton(tk.Canvas):
    """Botón plano con esquinas redondeadas, hover y foco de teclado."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command,
        *,
        variant: str = "primary",
        surface: str = BG,
        width: int | None = None,
        height: int = 44,
        radius: int = 12,
        font: tuple | None = None,
        padding: int = 18,
        expand: bool = False,
    ) -> None:
        self._text = text
        self._command = command
        self._variant = variant
        self._surface = surface
        self._height = height
        self._radius = radius
        self._padding = padding
        self._expand = expand
        self._fixed_width = width
        self._enabled = True
        self._hovered = False
        self._pressed = False
        self._focused = False

        self._font = tkfont.Font(
            root=parent, font=font or ("TkDefaultFont", 10, "bold")
        )
        requested_width = self._requested_width()

        super().__init__(
            parent,
            width=requested_width,
            height=height,
            bg=surface,
            highlightthickness=0,
            bd=0,
            takefocus=1,
            cursor="hand2",
        )

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._on_key)
        self.bind("<space>", self._on_key)

    def _requested_width(self) -> int:
        if self._expand:
            return 1
        if self._fixed_width is not None:
            return self._fixed_width
        return self._font.measure(self._text) + 2 * self._padding

    def _colors(self) -> dict[str, str | None]:
        if self._variant == "primary":
            return {
                "bg": ACCENT,
                "hover": ACCENT_HOVER,
                "pressed": ACCENT_PRESSED,
                "fg": "#FFFFFF",
                "disabled_bg": "#332650",
                "disabled_fg": "#9488AC",
                "border": None,
            }
        if self._variant == "secondary":
            return {
                "bg": SURFACE_ALT,
                "hover": SURFACE_HOVER,
                "pressed": "#1C1926",
                "fg": TEXT,
                "disabled_bg": SURFACE_ALT,
                "disabled_fg": TEXT_MUTED,
                "border": BORDER_STRONG,
            }
        hover = ACCENT_SOFT if self._surface == SURFACE else SURFACE_ALT
        return {
            "bg": self._surface,
            "hover": hover,
            "pressed": "#1B1725",
            "fg": TEXT_SECONDARY,
            "disabled_bg": self._surface,
            "disabled_fg": "#554F62",
            "border": None,
        }

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 2:
            w = int(float(self.cget("width")))
        if h <= 1:
            h = self._height
        if w <= 2:
            return

        self.delete("all")
        colors = self._colors()
        if not self._enabled:
            fill = colors["disabled_bg"]
            foreground = colors["disabled_fg"]
        elif self._pressed and self._hovered:
            fill = colors["pressed"]
            foreground = colors["fg"]
        elif self._hovered:
            fill = colors["hover"]
            foreground = colors["fg"]
        else:
            fill = colors["bg"]
            foreground = colors["fg"]

        radius = min(self._radius, (h - 1) / 2)
        inset = 0.0
        if self._focused and self._enabled:
            _draw_rounded_rect(self, 0, 0, w - 1, h - 1, radius, ACCENT_HOVER)
            inset = 2.0
        elif colors["border"]:
            _draw_rounded_rect(
                self, 0, 0, w - 1, h - 1, radius, str(colors["border"])
            )
            inset = 1.0

        _draw_rounded_rect(
            self,
            inset,
            inset,
            w - 1 - inset,
            h - 1 - inset,
            max(0.0, radius - inset),
            str(fill),
        )
        self.create_text(
            w / 2,
            h / 2,
            text=self._text,
            fill=str(foreground),
            font=self._font,
        )

    def _on_enter(self, _event: tk.Event) -> None:
        if self._enabled:
            self._hovered = True
            self._draw()

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self.focus_set()
        self._pressed = True
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        if not self._enabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        if was_pressed and inside:
            self.invoke()
        else:
            self._draw()

    def _on_focus_in(self, _event: tk.Event) -> None:
        self._focused = True
        self._draw()

    def _on_focus_out(self, _event: tk.Event) -> None:
        self._focused = False
        self._draw()

    def _on_key(self, _event: tk.Event) -> str:
        self.invoke()
        return "break"

    def invoke(self) -> None:
        if self._enabled and callable(self._command):
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        if not self._enabled:
            self._hovered = False
            self._pressed = False
        self.configure(
            takefocus=1 if self._enabled else 0,
            cursor="hand2" if self._enabled else "arrow",
        )
        self._draw()

    def set_text(self, text: str) -> None:
        if text == self._text:
            return
        self._text = text
        if not self._expand:
            self.configure(width=self._requested_width())
        self._draw()


class _ProgressBar(tk.Canvas):
    """Barra de progreso fina con modo determinado e indeterminado."""

    def __init__(self, parent: tk.Misc, *, surface: str, height: int = 8) -> None:
        super().__init__(
            parent,
            height=height,
            bg=surface,
            highlightthickness=0,
            bd=0,
        )
        self._value = 0.0
        self._mode = "determinate"
        self._phase = 0.0
        self._job: str | None = None
        self.bind("<Configure>", lambda _e: self._draw())

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 2:
            return
        self.delete("all")
        radius = max(1.0, (h - 1) / 2)
        _draw_rounded_rect(self, 0, 0, w - 1, h - 1, radius, TRACK)

        if self._mode == "indeterminate":
            segment = max(h * 4.0, w * 0.28)
            travel = max(1.0, w - segment)
            x = travel * self._phase
            _draw_rounded_rect(
                self, x, 0, x + segment, h - 1, radius, ACCENT_HOVER
            )
            return

        if self._value <= 0:
            return
        fill_width = max(float(h), (w - 1) * min(self._value, 100.0) / 100.0)
        fill_width = min(fill_width, w - 1)
        _draw_rounded_rect(
            self, 0, 0, fill_width, h - 1, radius, ACCENT
        )

    def _stop_animation(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None

    def _tick(self) -> None:
        self._job = None
        if not self.winfo_exists() or self._mode != "indeterminate":
            return
        self._phase = (self._phase + 0.012) % 1.0
        self._draw()
        self._job = self.after(16, self._tick)

    def set_progress(self, value: float) -> None:
        self._stop_animation()
        self._mode = "determinate"
        self._value = max(0.0, min(100.0, value))
        self._draw()

    def start_indeterminate(self) -> None:
        if self._mode == "indeterminate" and self._job is not None:
            return
        self._stop_animation()
        self._mode = "indeterminate"
        self._phase = 0.0
        self._draw()
        self._job = self.after(16, self._tick)

    def stop_indeterminate(self) -> None:
        if self._mode == "indeterminate":
            self._stop_animation()
            self._mode = "determinate"
            self._draw()

    def reset(self) -> None:
        self._stop_animation()
        self._mode = "determinate"
        self._value = 0.0
        self._draw()

    def destroy(self) -> None:
        self._stop_animation()
        super().destroy()


class _SelectorGlyph(tk.Canvas):
    """Icono del selector de vídeo: cambia de color al elegir un archivo."""

    def __init__(self, parent: tk.Misc, *, surface: str) -> None:
        super().__init__(
            parent,
            width=46,
            height=46,
            bg=surface,
            highlightthickness=0,
            bd=0,
        )
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        self.delete("all")
        background = ACCENT if active else ACCENT_SOFT
        foreground = "#FFFFFF" if active else "#C4B5FD"
        _draw_rounded_rect(self, 0, 0, 45, 45, 13, background)
        self.create_polygon(
            19, 14, 33, 23, 19, 32, fill=foreground, outline=""
        )


class _Dialog(tk.Toplevel):
    """Diálogo modal oscuro, coherente con el resto de la aplicación."""

    def __init__(
        self,
        parent: tk.Tk,
        title: str,
        message: str,
        *,
        kind: str,
        buttons: list[tuple[str, object, str]],
        cancel_result: object,
        fonts: dict[str, tuple],
    ) -> None:
        super().__init__(parent)
        self.withdraw()
        self.result = cancel_result
        self.title(title)
        self.configure(bg=SURFACE)
        self.resizable(False, False)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", lambda: self._choose(cancel_result))

        if kind == "success":
            icon_bg, icon_fg = "#122A22", SUCCESS
        elif kind == "error":
            icon_bg, icon_fg = "#2D1720", ERROR
        else:
            icon_bg, icon_fg = ACCENT_SOFT, ACCENT_HOVER

        outer = tk.Frame(self, bg=SURFACE, padx=24, pady=22)
        outer.pack(fill="both", expand=True)

        top = tk.Frame(outer, bg=SURFACE)
        top.pack(fill="x")

        icon = tk.Canvas(
            top, width=42, height=42, bg=SURFACE, highlightthickness=0, bd=0
        )
        icon.pack(side="left", anchor="n")
        _draw_rounded_rect(icon, 0, 0, 41, 41, 12, icon_bg)
        if kind == "success":
            icon.create_line(
                12,
                21,
                18,
                27,
                30,
                15,
                fill=icon_fg,
                width=3,
                capstyle="round",
                joinstyle="round",
            )
        elif kind == "error":
            icon.create_line(
                21, 11, 21, 24, fill=icon_fg, width=3, capstyle="round"
            )
            icon.create_oval(19, 28, 23, 32, fill=icon_fg, outline="")
        else:
            icon.create_oval(19, 10, 23, 14, fill=icon_fg, outline="")
            icon.create_line(
                21, 18, 21, 31, fill=icon_fg, width=3, capstyle="round"
            )

        text_frame = tk.Frame(top, bg=SURFACE)
        text_frame.pack(side="left", fill="x", expand=True, padx=(14, 0))
        tk.Label(
            text_frame,
            text=title,
            bg=SURFACE,
            fg=TEXT,
            font=fonts["dialog_title"],
            anchor="w",
            justify="left",
            wraplength=460,
        ).pack(anchor="w")
        tk.Label(
            text_frame,
            text=message,
            bg=SURFACE,
            fg=TEXT_SECONDARY,
            font=fonts["body"],
            anchor="w",
            justify="left",
            wraplength=460,
        ).pack(anchor="w", pady=(6, 0))

        button_row = tk.Frame(outer, bg=SURFACE)
        button_row.pack(fill="x", pady=(20, 0))
        button_box = tk.Frame(button_row, bg=SURFACE)
        button_box.pack(side="right")

        self._default_button: PillButton | None = None
        for index, (label, result, variant) in enumerate(buttons):
            button = PillButton(
                button_box,
                label,
                command=lambda value=result: self._choose(value),
                variant=variant,
                surface=SURFACE,
                height=38,
                radius=10,
                padding=16,
                font=fonts["button_small"],
            )
            button.pack(side="left", padx=(8 if index else 0, 0))
            if variant == "primary" and self._default_button is None:
                self._default_button = button

        self.bind("<Escape>", lambda _e: self._choose(cancel_result))
        self.bind("<Return>", self._invoke_default)

        self.minsize(420, 0)
        self.update_idletasks()
        self._center_over(parent)
        self.deiconify()
        _enable_dark_titlebar(self)
        self.lift()
        self.grab_set()
        if self._default_button is not None:
            self._default_button.focus_set()

    def _center_over(self, parent: tk.Tk) -> None:
        self.update_idletasks()
        width = max(self.winfo_reqwidth(), 420)
        height = self.winfo_reqheight()
        parent.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
        x = max(0, min(x, self.winfo_screenwidth() - width))
        y = max(0, min(y, self.winfo_screenheight() - height))
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _invoke_default(self, _event: tk.Event) -> str:
        if self._default_button is not None:
            self._default_button.invoke()
        return "break"

    def _choose(self, result: object) -> None:
        self.result = result
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


# ----------------------------------------------------------------------
# Ventana principal
# ----------------------------------------------------------------------
class TranscanoApp:
    """Ventana principal de Transcano."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Transcano · Subtitular vídeo")
        self.root.configure(bg=BG)

        self.video_path: Path | None = None
        self._running = False
        self._closing = False
        self._destroyed = False
        self._log_visible = False
        self._cancel_event = threading.Event()
        self._events: queue.Queue[tuple[str, object]] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._last_stage: str | None = None
        self._icon_image: tk.PhotoImage | None = None

        family = _pick_font(root)
        self.fonts = {
            "brand": (family, 10, "bold"),
            "tag": (family, 8, "bold"),
            "title": (family, 30, "bold"),
            "subtitle": (family, 11),
            "section": (family, 11, "bold"),
            "body": (family, 10),
            "small": (family, 9),
            "button": (family, 10, "bold"),
            "button_small": (family, 9, "bold"),
            "stepper": (family, 13, "bold"),
            "status": (family, 11, "bold"),
            "percent": (family, 12, "bold"),
            "dialog_title": (family, 13, "bold"),
            "log": (family, 9),
            "input": (family, 11, "bold"),
        }

        self._configure_styles()
        self._build_ui()
        self._load_icon()
        self._center_window()
        self._update_video_display()
        self._set_status("Listo para empezar.", "neutral")

        self.content.bind("<Configure>", lambda _e: self._adjust_entry_wrap())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Return>", self._on_return)
        self.root.report_callback_exception = self._report_callback_exception
        self.root.update_idletasks()
        _enable_dark_titlebar(self.root)
        self.root.after(80, self._poll_events)

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------
    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure(
            "Dark.Vertical.TScrollbar",
            troughcolor=LOG_BG,
            background=SURFACE_HOVER,
            bordercolor=LOG_BG,
            darkcolor=SURFACE_HOVER,
            lightcolor=SURFACE_HOVER,
            arrowcolor=TEXT_MUTED,
            relief="flat",
            arrowsize=10,
            width=10,
        )
        style.map(
            "Dark.Vertical.TScrollbar",
            background=[("active", BORDER_STRONG), ("pressed", ACCENT_PRESSED)],
        )

    def _build_ui(self) -> None:
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(0, weight=1)

        content = tk.Frame(self.root, bg=BG)
        content.grid(row=0, column=0, sticky="nsew", padx=56, pady=(20, 14))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(7, weight=1)
        self.content = content

        self._build_brand_and_heading(content)
        self._build_file_section(content)
        self._build_sync_section(content)
        self._build_actions(content)
        self._build_status_card(content)

        tk.Label(
            content,
            text=(
                "El modelo medium se descarga una sola vez (~1,5 GB). "
                "Tus vídeos se procesan en este equipo y no se suben a Internet."
            ),
            bg=BG,
            fg=TEXT_MUTED,
            font=self.fonts["small"],
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=8, column=0, sticky="ew", pady=(10, 0))

    def _build_brand_and_heading(self, parent: tk.Frame) -> None:
        brand_row = tk.Frame(parent, bg=BG)
        brand_row.grid(row=0, column=0, sticky="ew")

        brand_left = tk.Frame(brand_row, bg=BG)
        brand_left.pack(side="left")

        mark = tk.Canvas(
            brand_left, width=20, height=20, bg=BG, highlightthickness=0, bd=0
        )
        mark.pack(side="left")
        _draw_rounded_rect(mark, 0, 0, 19, 19, 5, ACCENT)
        mark.create_polygon(7, 5, 14, 10, 7, 15, fill="#FFFFFF", outline="")

        tk.Label(
            brand_left,
            text="TRANSCANO",
            bg=BG,
            fg=ACCENT_HOVER,
            font=self.fonts["brand"],
        ).pack(side="left", padx=(8, 0))

        tk.Label(
            brand_row,
            text="LOCAL  ·  MODELO MEDIUM",
            bg=BG,
            fg=TEXT_MUTED,
            font=self.fonts["tag"],
        ).pack(side="right", pady=(2, 0))

        heading = tk.Frame(parent, bg=BG)
        heading.grid(row=1, column=0, sticky="w", pady=(20, 0))

        title_row = tk.Frame(heading, bg=BG)
        title_row.pack(anchor="w")
        tk.Label(
            title_row,
            text="Subtitula tu vídeo",
            bg=BG,
            fg=TEXT,
            font=self.fonts["title"],
        ).pack(side="left")
        tk.Label(
            title_row,
            text=".",
            bg=BG,
            fg=ACCENT_HOVER,
            font=self.fonts["title"],
        ).pack(side="left")

        tk.Label(
            heading,
            text="Transcripción en español y subtítulos integrados, sin salir de tu equipo.",
            bg=BG,
            fg=TEXT_SECONDARY,
            font=self.fonts["subtitle"],
            anchor="w",
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

    def _build_file_section(self, parent: tk.Frame) -> None:
        selector = tk.Frame(
            parent,
            bg=SURFACE,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        selector.grid(row=2, column=0, sticky="ew", pady=(20, 0))
        self.selector_frame = selector

        inner = tk.Frame(selector, bg=SURFACE)
        inner.pack(fill="x", padx=16, pady=14)

        self.glyph = _SelectorGlyph(inner, surface=SURFACE)
        self.glyph.pack(side="left", anchor="center")

        text_frame = tk.Frame(inner, bg=SURFACE)
        text_frame.pack(side="left", fill="x", expand=True, padx=(14, 12))

        self.file_title_var = tk.StringVar(value="Elige un vídeo")
        self.file_detail_var = tk.StringVar(
            value="MP4, MKV, MOV, AVI, WEBM o M4V"
        )

        self.file_title_label = tk.Label(
            text_frame,
            textvariable=self.file_title_var,
            bg=SURFACE,
            fg=TEXT,
            font=self.fonts["section"],
            anchor="w",
            justify="left",
        )
        self.file_title_label.pack(anchor="w")

        self.file_detail_label = tk.Label(
            text_frame,
            textvariable=self.file_detail_var,
            bg=SURFACE,
            fg=TEXT_MUTED,
            font=self.fonts["small"],
            anchor="w",
            justify="left",
        )
        self.file_detail_label.pack(anchor="w", pady=(3, 0))

        def _resize_text(event: tk.Event) -> None:
            wrap = max(140, event.width)
            self.file_title_label.configure(wraplength=wrap)
            self.file_detail_label.configure(wraplength=wrap)

        text_frame.bind("<Configure>", _resize_text)

        self.browse_button = PillButton(
            inner,
            "Seleccionar vídeo",
            self._browse_video,
            variant="secondary",
            surface=SURFACE,
            height=40,
            radius=11,
            padding=16,
            font=self.fonts["button_small"],
        )
        self.browse_button.pack(side="right", anchor="center")

        self.output_var = tk.StringVar(
            value="Salida · se creará un MP4 nuevo junto al vídeo original."
        )
        self.output_label = tk.Label(
            parent,
            textvariable=self.output_var,
            bg=BG,
            fg=TEXT_MUTED,
            font=self.fonts["small"],
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.output_label.grid(row=3, column=0, sticky="ew", padx=4, pady=(8, 0))

    def _build_sync_section(self, parent: tk.Frame) -> None:
        sync = tk.Frame(parent, bg=BG)
        sync.grid(row=4, column=0, sticky="ew", pady=(18, 0))
        sync.grid_columnconfigure(0, weight=1)

        labels = tk.Frame(sync, bg=BG)
        labels.grid(row=0, column=0, sticky="w")
        tk.Label(
            labels,
            text="Sincronización",
            bg=BG,
            fg=TEXT,
            font=self.fonts["section"],
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            labels,
            text="Adelanto en segundos · Positivo lo adelanta · 0 lo desactiva",
            bg=BG,
            fg=TEXT_MUTED,
            font=self.fonts["small"],
            anchor="w",
        ).pack(anchor="w", pady=(3, 0))

        controls = tk.Frame(sync, bg=BG)
        controls.grid(row=0, column=1, sticky="e", padx=(16, 0))

        self.minus_button = PillButton(
            controls,
            "-",
            lambda: self._adjust_offset(-0.05),
            variant="secondary",
            surface=BG,
            width=36,
            height=36,
            radius=10,
            padding=0,
            font=self.fonts["stepper"],
        )
        self.minus_button.pack(side="left")

        self.offset_field = tk.Frame(
            controls,
            bg=SURFACE_ALT,
            width=78,
            height=36,
            highlightthickness=1,
            highlightbackground=BORDER_STRONG,
            highlightcolor=BORDER_STRONG,
        )
        self.offset_field.pack(side="left", padx=8)
        self.offset_field.pack_propagate(False)

        self.offset_var = tk.StringVar(value=f"{DEFAULT_OFFSET:.2f}")
        self.offset_entry = tk.Entry(
            self.offset_field,
            textvariable=self.offset_var,
            bg=SURFACE_ALT,
            fg=TEXT,
            disabledbackground=SURFACE_ALT,
            disabledforeground=TEXT_MUTED,
            insertbackground=ACCENT_HOVER,
            selectbackground=ACCENT_PRESSED,
            selectforeground="#FFFFFF",
            relief="flat",
            bd=0,
            highlightthickness=0,
            justify="center",
            font=self.fonts["input"],
        )
        self.offset_entry.pack(fill="both", expand=True, padx=8, pady=5)
        self.offset_entry.bind("<FocusIn>", self._on_offset_focus_in)
        self.offset_entry.bind("<FocusOut>", self._on_offset_focus_out)

        self.plus_button = PillButton(
            controls,
            "+",
            lambda: self._adjust_offset(0.05),
            variant="secondary",
            surface=BG,
            width=36,
            height=36,
            radius=10,
            padding=0,
            font=self.fonts["stepper"],
        )
        self.plus_button.pack(side="left")

    def _build_actions(self, parent: tk.Frame) -> None:
        actions = tk.Frame(parent, bg=BG)
        actions.grid(row=5, column=0, sticky="ew", pady=(16, 0))
        actions.grid_columnconfigure(0, weight=1)

        self.action_button = PillButton(
            actions,
            "Generar vídeo subtitulado",
            self._start,
            variant="primary",
            surface=BG,
            height=46,
            radius=14,
            padding=18,
            font=self.fonts["button"],
            expand=True,
        )
        self.action_button.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.cancel_button = PillButton(
            actions,
            "Cancelar",
            self._request_cancel,
            variant="ghost",
            surface=BG,
            width=108,
            height=46,
            radius=14,
            padding=12,
            font=self.fonts["button"],
        )
        self.cancel_button.grid(row=0, column=1, sticky="e")
        self.cancel_button.set_enabled(False)

    def _build_status_card(self, parent: tk.Frame) -> None:
        card = tk.Frame(
            parent,
            bg=SURFACE,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        card.grid(row=6, column=0, sticky="ew", pady=(16, 0))
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=18, pady=11)
        inner.grid_columnconfigure(0, weight=1)

        top = tk.Frame(inner, bg=SURFACE)
        top.grid(row=0, column=0, sticky="ew")

        self._status_dot = tk.Canvas(
            top, width=9, height=9, bg=SURFACE, highlightthickness=0, bd=0
        )
        self._status_dot.pack(side="left")
        self._status_dot_id = self._status_dot.create_oval(
            1, 1, 8, 8, fill=TEXT_MUTED, outline=""
        )

        self.status_var = tk.StringVar(value="Listo para empezar.")
        self.status_label = tk.Label(
            top,
            textvariable=self.status_var,
            bg=SURFACE,
            fg=TEXT,
            font=self.fonts["status"],
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.status_label.pack(side="left", padx=(9, 12))

        self.percent_var = tk.StringVar(value="")
        tk.Label(
            top,
            textvariable=self.percent_var,
            bg=SURFACE,
            fg=ACCENT_HOVER,
            font=self.fonts["percent"],
            anchor="e",
        ).pack(side="right")

        self.progress_bar = _ProgressBar(inner, surface=SURFACE, height=8)
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        toggle_row = tk.Frame(inner, bg=SURFACE)
        toggle_row.grid(row=2, column=0, sticky="ew", pady=(7, 0))
        self.log_toggle = PillButton(
            toggle_row,
            "Ver detalles  +",
            self._toggle_log,
            variant="ghost",
            surface=SURFACE,
            height=26,
            radius=8,
            padding=10,
            font=self.fonts["button_small"],
        )
        self.log_toggle.pack(side="right")

        self.log_frame = tk.Frame(
            inner,
            bg=LOG_BG,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        self.log_frame.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        self.log_frame.grid_columnconfigure(0, weight=1)
        self.log_frame.grid_rowconfigure(0, weight=1)

        self.log_text = tk.Text(
            self.log_frame,
            height=4,
            wrap="word",
            state="disabled",
            bg=LOG_BG,
            fg=TEXT_SECONDARY,
            font=self.fonts["log"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=12,
            pady=9,
            insertbackground=ACCENT,
            selectbackground="#3B2C63",
            selectforeground=TEXT,
            spacing1=1,
            spacing3=2,
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(
            self.log_frame,
            orient="vertical",
            command=self.log_text.yview,
            style="Dark.Vertical.TScrollbar",
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_frame.grid_remove()

    def _load_icon(self) -> None:
        png_path = asset_path("transcano.png")
        if png_path.is_file():
            try:
                self._icon_image = tk.PhotoImage(file=str(png_path))
                self.root.iconphoto(True, self._icon_image)
            except tk.TclError:
                self._icon_image = None

        ico_path = asset_path("transcano.ico")
        if sys.platform == "win32" and ico_path.is_file():
            try:
                self.root.iconbitmap(default=str(ico_path))
            except tk.TclError:
                pass

    def _center_window(self) -> None:
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        width = min(920, max(720, screen_width - 60))
        height = min(730, max(620, screen_height - 90))
        self.root.minsize(min(720, width), min(620, height))
        self.root.update_idletasks()
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2 - 20)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # ------------------------------------------------------------------
    # Selección de vídeo y sincronización
    # ------------------------------------------------------------------
    def _browse_video(self) -> None:
        if self._running:
            return
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="Selecciona un vídeo",
            filetypes=VIDEO_FILE_TYPES,
        )
        if not selected:
            return
        self._set_video(Path(selected))

    def _set_video(self, path: Path) -> None:
        try:
            resolved = path.expanduser().resolve()
        except OSError:
            resolved = path
        self.video_path = resolved
        self._update_video_display()
        if not self._running:
            self._set_status("Vídeo preparado para subtitular.", "accent")
            self.root.after_idle(lambda: self._adjust_entry_wrap())

    def _adjust_entry_wrap(self) -> None:
        """Mantiene el texto de salida dentro del ancho disponible."""
        if self._destroyed:
            return
        width = max(260, self.content.winfo_width() - 8)
        self.output_label.configure(wraplength=width)

    def _update_video_display(self) -> None:
        if self.video_path is None:
            self.file_title_var.set("Elige un vídeo")
            self.file_detail_var.set("MP4, MKV, MOV, AVI, WEBM o M4V")
            self.browse_button.set_text("Seleccionar vídeo")
            self.glyph.set_active(False)
            self.output_var.set(
                "Salida · se creará un MP4 nuevo junto al vídeo original."
            )
            return

        path = self.video_path
        self.glyph.set_active(True)
        self.file_title_var.set(shorten_middle(path.name, 48))
        self.file_detail_var.set(shorten_middle(str(path.parent), 66))
        self.browse_button.set_text("Cambiar vídeo")
        try:
            output = resolve_output_path(path)
            self.output_var.set(
                f"Salida · {shorten_middle(output.name, 56)} "
                "(junto al vídeo original)"
            )
        except OSError:
            self.output_var.set(
                "Salida · se creará un MP4 nuevo junto al vídeo original."
            )

    def _on_offset_focus_in(self, _event: tk.Event) -> None:
        if not self._running:
            self.offset_field.configure(
                highlightbackground=ACCENT, highlightcolor=ACCENT
            )

    def _on_offset_focus_out(self, _event: tk.Event) -> None:
        self.offset_field.configure(
            highlightbackground=BORDER_STRONG, highlightcolor=BORDER_STRONG
        )

    def _adjust_offset(self, delta: float) -> None:
        if self._running:
            return
        try:
            current = parse_offset(self.offset_var.get())
        except ValueError:
            current = DEFAULT_OFFSET
        value = max(MIN_OFFSET, min(MAX_OFFSET, round(current + delta, 2)))
        if abs(value) < 0.005:
            value = 0.0
        self.offset_var.set(f"{value:.2f}")

    def _on_return(self, _event: tk.Event) -> None:
        if not self._running:
            self._start()

    # ------------------------------------------------------------------
    # Procesamiento
    # ------------------------------------------------------------------
    def _start(self) -> None:
        if self._running or self._closing:
            return

        if self.video_path is None:
            self._show_dialog(
                "Falta seleccionar un vídeo",
                "Elige un archivo de vídeo antes de empezar.",
                kind="info",
            )
            return

        try:
            offset = parse_offset(self.offset_var.get())
        except ValueError as exc:
            self._show_dialog(
                "Revisa la sincronización",
                str(exc),
                kind="info",
            )
            self.offset_entry.focus_set()
            return

        try:
            input_path = validate_input(self.video_path)
        except PipelineError as exc:
            self._show_dialog("Vídeo no válido", str(exc), kind="info")
            return

        self.video_path = input_path
        self._update_video_display()

        self._running = True
        self._closing = False
        self._cancel_event.clear()
        self._last_stage = None
        self.progress_bar.reset()
        self.percent_var.set("")
        self._set_log_visible(False)
        self._clear_log()
        self._append_log(f"Vídeo: {input_path}")
        self._append_log(f"Ajuste de sincronización: {offset:+.2f} s")
        self._set_status(f"Preparando «{input_path.name}»…", "accent")

        self._set_controls_running(True)
        self._worker = threading.Thread(
            target=self._run_job,
            args=(input_path, offset),
            name="transcano-worker",
            daemon=True,
        )
        self._worker.start()

    def _run_job(self, input_path: Path, offset: float) -> None:
        """Se ejecuta en un hilo secundario; solo comunica eventos por la cola."""
        try:
            result = process_video(
                input_path,
                offset=offset,
                progress=lambda event: self._events.put(("progress", event)),
                should_cancel=self._cancel_event.is_set,
            )
        except ProcessingCancelled:
            self._events.put(("cancelled", None))
        except Exception as exc:  # noqa: BLE001
            details = traceback.format_exc()
            self._events.put(("error", (friendly_error(exc), details)))
        else:
            self._events.put(("success", result))

    def _request_cancel(self) -> None:
        if not self._running or self._cancel_event.is_set():
            return
        self._cancel_event.set()
        self.cancel_button.set_enabled(False)
        self._set_status(
            "Cancelando… se detendrá al terminar la operación actual.",
            "accent",
        )
        self._append_log("Cancelación solicitada.")

    def _set_controls_running(self, running: bool) -> None:
        self.action_button.set_enabled(not running)
        self.browse_button.set_enabled(not running)
        self.cancel_button.set_enabled(running)
        self.minus_button.set_enabled(not running)
        self.plus_button.set_enabled(not running)
        self.offset_entry.configure(state="disabled" if running else "normal")
        if running:
            self.offset_field.configure(
                highlightbackground=BORDER, highlightcolor=BORDER
            )
            try:
                self.root.focus_set()
            except tk.TclError:
                pass
        else:
            self.offset_field.configure(
                highlightbackground=BORDER_STRONG,
                highlightcolor=BORDER_STRONG,
            )

    def _set_status(self, text: str, kind: str) -> None:
        self.status_var.set(text)
        colors = {
            "neutral": TEXT_MUTED,
            "accent": ACCENT_HOVER,
            "success": SUCCESS,
            "error": ERROR,
        }
        if not self._destroyed:
            self._status_dot.itemconfigure(
                self._status_dot_id, fill=colors.get(kind, TEXT_MUTED)
            )

    def _apply_progress(self, event: ProgressEvent) -> None:
        if not self._running:
            return

        if event.stage != self._last_stage:
            self._append_log(event.message)
            self._last_stage = event.stage

        self._set_status(event.message, "accent")
        if event.percent is None:
            self.percent_var.set("")
            self.progress_bar.start_indeterminate()
        else:
            self.progress_bar.set_progress(event.percent)
            self.percent_var.set(f"{event.percent:.0f}%")

    def _poll_events(self) -> None:
        while not self._destroyed:
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break

            if kind == "progress":
                self._apply_progress(payload)  # type: ignore[arg-type]
            elif kind == "success":
                self._on_success(payload)  # type: ignore[arg-type]
            elif kind == "cancelled":
                self._on_cancelled()
            elif kind == "error":
                message, details = payload  # type: ignore[misc]
                self._on_error(message, details)

        if not self._destroyed:
            self.root.after(80, self._poll_events)

    def _finish_job(self) -> None:
        if self._destroyed:
            return
        self._running = False
        self._worker = None
        self._cancel_event.clear()
        self.progress_bar.stop_indeterminate()
        self._set_controls_running(False)

    def _on_success(self, result: ProcessResult) -> None:
        if self._destroyed:
            return
        self._finish_job()
        self._last_stage = None
        self.progress_bar.set_progress(100.0)
        self.percent_var.set("100%")
        self._set_status("Vídeo subtitulado listo.", "success")
        self._append_log(f"Vídeo guardado en: {result.output_path}")

        if self._closing:
            self._destroy()
            return

        open_folder = self._show_dialog(
            "Vídeo listo",
            "El vídeo subtitulado se ha guardado correctamente en:\n\n"
            f"{result.output_path}",
            kind="success",
            buttons=[
                ("Cerrar", False, "secondary"),
                ("Abrir carpeta", True, "primary"),
            ],
        )
        if open_folder:
            self._open_folder(result.output_path.parent)

    def _on_cancelled(self) -> None:
        if self._destroyed:
            return
        self._finish_job()
        self._last_stage = None
        self.progress_bar.reset()
        self.percent_var.set("")
        self._set_status("Proceso cancelado.", "neutral")
        self._append_log("Proceso cancelado por el usuario.")
        if self._closing:
            self._destroy()

    def _on_error(self, message: str, details: str) -> None:
        if self._destroyed:
            return
        self._finish_job()
        self._last_stage = None
        self.progress_bar.reset()
        self.percent_var.set("")
        self._set_status("No se pudo completar el proceso.", "error")
        first_line = message.splitlines()[0] if message else "Error desconocido"
        self._append_log(f"Error: {first_line}")
        details_path = self._save_error_log(details)

        if self._closing:
            self._destroy()
            return

        self._set_log_visible(True)
        extra = ""
        if details_path is not None:
            extra = (
                "\n\nSe guardaron los detalles técnicos en:\n"
                f"{details_path}"
            )
        self._show_dialog(
            "No se pudo procesar el vídeo",
            f"{message}{extra}",
            kind="error",
        )

    def _open_folder(self, folder: Path) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(
                    ["xdg-open", str(folder)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except OSError as exc:
            self._show_dialog(
                "No se pudo abrir la carpeta",
                str(exc),
                kind="error",
            )

    # ------------------------------------------------------------------
    # Diálogos y registro de actividad
    # ------------------------------------------------------------------
    def _show_dialog(
        self,
        title: str,
        message: str,
        *,
        kind: str = "info",
        buttons: list[tuple[str, object, str]] | None = None,
        cancel_result: object = False,
    ) -> object:
        dialog = _Dialog(
            self.root,
            title,
            message,
            kind=kind,
            buttons=buttons or [("Entendido", True, "primary")],
            cancel_result=cancel_result,
            fonts=self.fonts,
        )
        self.root.wait_window(dialog)
        return dialog.result

    def _save_error_log(self, details: str) -> Path | None:
        try:
            folder = data_dir()
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "ultimo-error.log"
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            path.write_text(
                f"[{timestamp}] Transcano {sys.platform}\n\n{details}",
                encoding="utf-8",
            )
            return path
        except OSError:
            return None

    def _toggle_log(self) -> None:
        self._set_log_visible(not self._log_visible)

    def _set_log_visible(self, visible: bool) -> None:
        if self._destroyed:
            return
        self._log_visible = visible
        if visible:
            self.log_frame.grid()
            self.log_toggle.set_text("Ocultar detalles  -")
            self.log_text.see("end")
        else:
            self.log_frame.grid_remove()
            self.log_toggle.set_text("Ver detalles  +")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _append_log(self, message: str) -> None:
        if self._destroyed:
            return
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        if self.log_text.get("1.0", "end-1c"):
            self.log_text.insert("end", "\n")
        self.log_text.insert("end", f"{timestamp}  {message}")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------
    def _on_close(self) -> None:
        if self._closing:
            # La descarga o carga del modelo puede tardar minutos y no se puede
            # interrumpir desde fuera de faster-whisper. Un segundo intento de
            # cierre permite salir sin esperar indefinidamente.
            force_close = self._show_dialog(
                "Cerrar Transcano",
                "El proceso todavía se está cancelando.\n\n"
                "¿Quieres cerrar de todos modos? La operación en curso se "
                "interrumpirá y podría quedar algún archivo temporal oculto.",
                kind="info",
                buttons=[
                    ("Seguir esperando", False, "secondary"),
                    ("Cerrar de todos modos", True, "primary"),
                ],
            )
            if force_close:
                self._destroy()
            return

        if self._running:
            self._closing = True
            self._request_cancel()
            self._set_status("Cancelando antes de cerrar…", "accent")
            self._append_log("Cerrando: se cancelará el proceso en curso.")
            return

        self._destroy()

    def _destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        try:
            self.progress_bar.destroy()
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _report_callback_exception(self, exc_type, exc_value, exc_tb) -> None:
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        path = self._save_error_log(details)
        if self._destroyed:
            return
        message = friendly_error(exc_value)
        if path is not None:
            message += f"\n\nSe guardaron los detalles técnicos en:\n{path}"
        try:
            self._show_dialog("Algo salió mal", message, kind="error")
        except tk.TclError:
            pass


def main() -> int:
    """Punto de entrada de la aplicación de escritorio."""
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        # Sin pantalla no se puede mostrar la interfaz; devolver error al proceso.
        if sys.stderr is not None:
            print(f"No se pudo iniciar la interfaz gráfica: {exc}", file=sys.stderr)
        return 1

    try:
        TranscanoApp(root)
    except Exception as exc:  # noqa: BLE001 - mostrar el fallo también sin consola
        try:
            root.withdraw()
            messagebox.showerror(
                "Transcano",
                f"No se pudo iniciar la aplicación:\n\n{exc}",
            )
        except tk.TclError:
            pass
        try:
            root.destroy()
        except tk.TclError:
            pass
        return 1

    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
