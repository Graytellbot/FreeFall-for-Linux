#!/usr/bin/env python3
"""Freefall for Linux — a futuristic GUI around the upstream Freefall client.

Upstream Freefall (MIT, https://github.com/walidboulanouar/freefall) ships a
menu-bar GUI on macOS and a command-line client on Linux. This GUI keeps the
full upstream Linux client and Python brain untouched and puts a friendly
window in front of them: type what you want, pick a mode, press Run.

Design: Space Grotesk display + Inter body + JetBrains Mono labels/log,
bundled in fonts/ and registered with fontconfig at startup so the app looks
identical on every machine (no fallback-font surprises). Orange gradient is
reserved for the primary action and the active mode; everything else is warm
off-white, white cards and charcoal.

Safety defaults mirror upstream: Dry-run is the default mode, nothing is
sent before you tick the consent box, and your API key is passed to the
brain through its environment only — it is never written to disk.
"""

import json
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

APP_NAME = "Freefall"
VERSION = "0.3.0-gui.3"
BRAIN_PORT = 8765

BG = "#faf6f1"
CARD = "#ffffff"
INK = "#1c1713"
MUTED = "#8a7a6d"
FAINT = "#b8a696"
ACCENT = "#f2541b"
ACCENT2 = "#ff8a3d"
ACCENT_DARK = "#d9430f"
ACCENT_SOFT = "#ffeee2"
BORDER = "#f0e2d4"
SIDEBAR = "#191310"
SIDEBAR_CARD = "#241b15"
SIDEBAR_MUTED = "#a68f7d"
GREEN = "#22a35a"
AMBER = "#f59e0b"
RED = "#e5484d"
LOG_BG = "#17110d"
LOG_FG = "#ffd9bd"

DISPLAY = "Space Grotesk"
BODY = "Inter"
SEMIBOLD = "Inter SemiBold"
MONO = "JetBrains Mono"

PROVIDER_PRESETS = [
    ("Offline demo (no key, fake screen)", "fake:demo", None),
    ("OpenRouter — Claude Haiku", "openrouter:anthropic/claude-haiku-5.5", "OPENROUTER_API_KEY"),
    ("Google Gemini Flash-Lite", "gemini:gemini-3.1-flash-lite", "GEMINI_API_KEY"),
    ("OpenAI (type your model after openai:)", "openai:", "OPENAI_API_KEY"),
    ("Anthropic (type your model after anthropic:)", "anthropic:", "ANTHROPIC_API_KEY"),
    ("Ollama on this computer (type your model)", "ollama:", None),
    ("Custom vendor:model", "", None),
]

KEY_ENV_BY_VENDOR = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}

MODES = [
    ("dry-run", "Dry-run", "Plans on your real screen, clicks nothing. Safest."),
    ("guide", "Guide", "Explains and points, never acts."),
    ("background", "Background", "Acts inside one app you name, pointer stays put."),
]

SUGGESTIONS = [
    "Open Files and show my Downloads",
    "Summarize what is on my screen",
    "Find and open the Settings app",
]


def register_bundled_fonts():
    """Register fonts/ with fontconfig so Tk sees them on any machine."""
    fonts_dir = Path(__file__).resolve().parent / "fonts"
    if not fonts_dir.is_dir():
        return
    try:
        import ctypes
        fc = ctypes.CDLL("libfontconfig.so.1")
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        for font_file in sorted(fonts_dir.glob("*.ttf")):
            fc.FcConfigAppFontAddFile(None, str(font_file).encode())
    except Exception:
        pass


def find_upstream() -> Path | None:
    candidates = []
    env = os.environ.get("FREEFALL_UPSTREAM")
    if env:
        candidates.append(Path(env))
    here = Path(__file__).resolve()
    candidates += [
        here.parent.parent / "freefall-upstream",
        here.parent / "freefall-upstream",
        here.parent.parent / "upstream-extract" / "squashfs-root",
        Path.cwd() / "upstream-extract" / "squashfs-root",
    ]
    for cand in candidates:
        if (cand / "usr" / "bin" / "freefall-linux").exists() and (cand / "python" / "bin" / "python3").exists():
            return cand
    return None


def settings_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "freefall-gui" / "settings.json"


def _lerp_color(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)


def gradient_fill(canvas, w, h, r, c1, c2, corner_bg=None):
    import math
    steps = max(48, int(w))
    for i in range(steps):
        x = 1 + (w - 2) * i / steps
        if x < r:
            inset = r - math.sqrt(max(0.0, r * r - (r - x) ** 2))
        elif x > w - r:
            inset = r - math.sqrt(max(0.0, r * r - (x - (w - r)) ** 2))
        else:
            inset = 0
        canvas.create_line(x, 1 + inset, x, h - 1 - inset,
                           fill=_lerp_color(c1, c2, i / steps), width=(w / steps) + 1)


class PillButton(tk.Canvas):
    def __init__(self, parent, text, command, width=150, height=48, style="gradient",
                 font=(SEMIBOLD, 12), bg=BG, fg="white"):
        super().__init__(parent, width=width, height=height, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self._text, self._command = text, command
        self._bw, self._bh = width, height
        self._style, self._font, self._fg = style, font, fg
        self._state = "normal"
        self._hover = False
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._draw()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def _click(self, _event):
        if self._state == "normal" and self._command:
            self._command()

    def configure(self, **kw):
        if "state" in kw:
            self._state = kw.pop("state")
            super().configure(cursor="hand2" if self._state == "normal" else "arrow")
        if "text" in kw:
            self._text = kw.pop("text")
        if kw:
            super().configure(**kw)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h, r = self._bw, self._bh, self._bh // 2
        disabled = self._state != "normal"
        if self._style == "gradient":
            c1, c2 = (("#e8d9cb", "#e8d9cb") if disabled else
                      ((ACCENT_DARK, ACCENT) if self._hover else (ACCENT, ACCENT2)))
            gradient_fill(self, w, h, r, c1, c2, self.cget("bg"))
            fg = FAINT if disabled else "white"
        elif self._style == "soft":
            fill = "#f3e7da" if disabled else ("#ffe0c7" if self._hover else ACCENT_SOFT)
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline="")
            fg = FAINT if disabled else ACCENT_DARK
        else:
            fill = "#fff6ee" if self._hover else "#ffffff"
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill,
                         outline=BORDER if not disabled else "#eadfce", width=1)
            fg = FAINT if disabled else self._fg
        self.create_text(w / 2, h / 2 + 1, text=self._text, fill=fg, font=self._font)


class ModeCard(tk.Canvas):
    ICONS = {"dry-run": "◐", "guide": "◎", "background": "▦"}

    def __init__(self, parent, value, label, hint, command, width=224, height=64):
        super().__init__(parent, width=width, height=height, bg=SIDEBAR,
                         highlightthickness=0, cursor="hand2")
        self._value, self._label, self._hint = value, label, hint
        self._command, self._bw, self._bh = command, width, height
        self.selected = False
        self._hover = False
        self.bind("<Button-1>", lambda _e: command(value))
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._draw()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def set_selected(self, on):
        self.selected = on
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        if self.selected:
            gradient_fill(self, w, h, 16, ACCENT, ACCENT2, SIDEBAR)
            title_fg, hint_fg, icon_fg = "white", "#ffe3d0", "white"
        else:
            fill = "#2b2019" if self._hover else SIDEBAR_CARD
            rounded_rect(self, 1, 1, w - 1, h - 1, 16, fill=fill, outline="#33261c", width=1)
            title_fg, hint_fg, icon_fg = "#f5eadf", SIDEBAR_MUTED, ACCENT2
        self.create_text(22, h / 2, text=self.ICONS.get(self._value, "•"),
                         fill=icon_fg, font=(BODY, 15))
        self.create_text(42, 22, text=self._label, fill=title_fg,
                         font=(SEMIBOLD, 12), anchor="w")
        self.create_text(42, 43, text=self._hint, fill=hint_fg,
                         font=(BODY, 8), anchor="w", width=w - 54)


class FreefallGUI(tk.Tk):
    def __init__(self):
        register_bundled_fonts()
        super().__init__()
        self.title("Freefall")
        self.geometry("1180x800")
        self.minsize(940, 640)
        self.configure(bg=BG)
        self.upstream = find_upstream()
        self.brain_proc = None
        self.client_proc = None
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.running = False
        self._build_ui()
        self._load_settings()
        self.after(100, self._drain_log)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self.upstream is None:
            self._log("Could not find the bundled Freefall client/brain. "
                      "Set FREEFALL_UPSTREAM to the upstream AppImage contents.")
            self._set_status("Client not found", RED)
        else:
            self._log(f"Freefall {VERSION} ready.")
            self._log("Tip: start with the offline demo, then add your model key for real runs.")
            self._set_status("Ready", GREEN)

    def _label(self, parent, text, bg, fg=MUTED, font=(MONO, 8, "bold")):
        return tk.Label(parent, text=text, bg=bg, fg=fg, font=font)

    def _entry(self, parent, var, bg=CARD, fg=INK, show=None):
        e = tk.Entry(parent, textvariable=var, font=(BODY, 11), relief="flat",
                     bg=bg, fg=fg, insertbackground=ACCENT,
                     highlightbackground=BORDER, highlightcolor=ACCENT2,
                     highlightthickness=1)
        if show:
            e.configure(show=show)
        return e

    def _build_ui(self):
        root = tk.Frame(self, bg=BG)
        root.pack(fill="both", expand=True)

        side = tk.Frame(root, bg=SIDEBAR, width=264)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=20, pady=(22, 4))
        self._logo_img = None
        logo_path = Path(__file__).resolve().parent / "logo-mark.png"
        if logo_path.exists():
            try:
                img = tk.PhotoImage(file=str(logo_path))
                self._logo_img = img.subsample(3, 3)
                tk.Label(brand, image=self._logo_img, bg=SIDEBAR).pack(side="left")
            except Exception:
                self._logo_img = None
        brand_text = tk.Frame(brand, bg=SIDEBAR)
        brand_text.pack(side="left", padx=(10, 0))
        tk.Label(brand_text, text="Freefall", bg=SIDEBAR, fg="white",
                 font=(DISPLAY, 21, "bold")).pack(anchor="w")
        self._label(brand_text, "TALK, IT CLICKS", SIDEBAR, ACCENT2).pack(anchor="w")

        self._label(side, "MODE", SIDEBAR, SIDEBAR_MUTED).pack(anchor="w", padx=20, pady=(24, 8))
        self.mode_var = tk.StringVar(value="dry-run")
        self.mode_btns = {}
        short_hints = {"dry-run": "Plans only — clicks nothing",
                       "guide": "Explains and points",
                       "background": "Acts in one named app"}
        for value, label, _hint in MODES:
            card = ModeCard(side, value, label, short_hints[value], self._select_mode)
            card.pack(padx=20, pady=4)
            self.mode_btns[value] = card
        self.mode_hint = tk.Label(side, text="", bg=SIDEBAR, fg=SIDEBAR_MUTED,
                                  wraplength=220, justify="left", font=(BODY, 9))
        self.mode_hint.pack(anchor="w", padx=20, pady=(8, 0))

        self._label(side, "PRIVATE APP · BACKGROUND", SIDEBAR, SIDEBAR_MUTED).pack(
            anchor="w", padx=20, pady=(22, 6))
        self.private_var = tk.StringVar()
        tk.Entry(side, textvariable=self.private_var, font=(BODY, 11),
                 relief="flat", bg=SIDEBAR_CARD, fg="#f5eadf",
                 insertbackground=ACCENT2, highlightbackground="#33261c",
                 highlightcolor=ACCENT2, highlightthickness=1).pack(
                     fill="x", padx=20, ipady=7)

        tk.Label(side, text="Esc twice stops everything\nDry-run never clicks\nYour key is never saved",
                 bg=SIDEBAR, fg=SIDEBAR_MUTED, justify="left",
                 font=(BODY, 9)).pack(anchor="w", padx=20, pady=(24, 0))
        tk.Label(side, text=f"v{VERSION} · MIT open-source\nwalidboulanouar/freefall\nUnofficial Linux GUI edition\nby Graytellbot",
                 bg=SIDEBAR, fg="#6f5b4c", justify="left",
                 font=(BODY, 8)).pack(side="bottom", anchor="w", padx=20, pady=18)

        main = tk.Frame(root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=28, pady=24)

        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        head_text = tk.Frame(head, bg=BG)
        head_text.pack(side="left")
        tk.Label(head_text, text="What should Freefall do?", bg=BG, fg=INK,
                 font=(DISPLAY, 24, "bold")).pack(anchor="w")
        tk.Label(head_text, text="Type it like you'd say it. Freefall sees your screen and acts — safely.",
                 bg=BG, fg=MUTED, font=(BODY, 10)).pack(anchor="w", pady=(2, 0))
        pill = tk.Canvas(head, width=164, height=36, bg=BG, highlightthickness=0)
        pill.pack(side="right", pady=6)
        rounded_rect(pill, 1, 1, 163, 35, 17, fill=CARD, outline=BORDER, width=1)
        self.status_dot = pill
        self.status_text_id = pill.create_text(96, 19, text="Ready", fill=INK,
                                               font=(SEMIBOLD, 10))
        pill.create_oval(54, 13, 64, 23, fill=GREEN, outline="")

        card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(18, 0))
        self._label(card, "YOUR COMMAND", CARD, ACCENT).pack(anchor="w", padx=18, pady=(14, 6))
        self.command = tk.Text(card, height=3, font=(BODY, 13), relief="flat",
                               bg="#fffaf5", fg=INK, wrap="word", padx=14, pady=10,
                               highlightbackground=BORDER, highlightthickness=1,
                               insertbackground=ACCENT, spacing1=2, spacing3=2)
        self.command.pack(fill="x", padx=18)
        self.command.insert("1.0", "hi")
        chips = tk.Frame(card, bg=CARD)
        chips.pack(fill="x", padx=18, pady=(10, 14))
        for text in SUGGESTIONS:
            PillButton(chips, text, lambda t=text: self._fill_command(t),
                       width=max(150, 7 * len(text)), height=30, style="soft",
                       font=(BODY, 9), bg=CARD).pack(side="left", padx=(0, 8))

        model = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        model.pack(fill="x", pady=(14, 0))
        model.columnconfigure(0, weight=1)
        model.columnconfigure(1, weight=1)
        self._label(model, "MODEL", CARD, ACCENT).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 6))
        self._label(model, "API KEY · NEVER SAVED", CARD, ACCENT).grid(row=0, column=1, sticky="w", padx=8, pady=(14, 6))
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", font=(BODY, 11), fieldbackground="#fffaf5",
                        background=CARD, foreground=INK, bordercolor=BORDER,
                        arrowcolor=ACCENT, padding=6)
        self.preset_var = tk.StringVar(value=PROVIDER_PRESETS[0][0])
        preset = ttk.Combobox(model, textvariable=self.preset_var, state="readonly",
                              values=[p[0] for p in PROVIDER_PRESETS], font=(BODY, 11))
        preset.grid(row=1, column=0, sticky="ew", padx=(18, 8))
        style.map("TCombobox", fieldbackground=[("readonly", "#fffaf5")],
                  selectbackground=[("readonly", "#fffaf5")],
                  selectforeground=[("readonly", INK)])
        style.configure("Vertical.TScrollbar", troughcolor=LOG_BG,
                        background="#3a2a1e", arrowcolor=LOG_FG, bordercolor=LOG_BG)
        preset.bind("<<ComboboxSelected>>", self._on_preset_change)
        self.key_var = tk.StringVar()
        self._entry(model, self.key_var, bg="#fffaf5", show="•").grid(
            row=1, column=1, sticky="ew", padx=(8, 18), ipady=6)
        self.provider_var = tk.StringVar(value="fake:demo")
        self._entry(model, self.provider_var, bg="#fffaf5").grid(
            row=2, column=0, sticky="ew", padx=(18, 8), pady=(8, 14), ipady=6)
        self.key_hint = tk.Label(model, text="Not needed for the offline demo.",
                                 bg=CARD, fg=MUTED, font=(BODY, 9))
        self.key_hint.grid(row=2, column=1, sticky="w", padx=8, pady=(8, 14))

        consent_row = tk.Frame(main, bg=BG)
        consent_row.pack(fill="x", pady=(14, 0))
        self.consent_var = tk.BooleanVar(value=False)
        self.consent_box = tk.Canvas(consent_row, width=24, height=24, bg=BG,
                                     highlightthickness=0, cursor="hand2")
        self.consent_box.pack(side="left", anchor="n")
        self.consent_box.bind("<Button-1>", lambda _e: self._toggle_consent())
        self._draw_consent()
        tk.Label(consent_row,
                 text="I understand: on a real run my screen and request are sent to the model "
                      "provider above. The offline demo sends nothing.",
                 bg=BG, fg=INK, wraplength=720, justify="left",
                 font=(BODY, 10)).pack(side="left", padx=(8, 0))

        actions = tk.Frame(main, bg=BG)
        actions.pack(fill="x", pady=(16, 0))
        self.run_btn = PillButton(actions, "▶   Run", self._on_run, width=168, height=52,
                                  font=(SEMIBOLD, 13))
        self.run_btn.pack(side="left")
        self.demo_btn = PillButton(actions, "Offline demo", self._on_demo, width=150, height=52,
                                   style="soft", font=(SEMIBOLD, 11))
        self.demo_btn.pack(side="left", padx=10)
        self.stop_btn = PillButton(actions, "■  Stop", self._on_stop, width=110, height=52,
                                   style="ghost", fg=RED, font=(SEMIBOLD, 11))
        self.stop_btn.pack(side="left")
        self.stop_btn.configure(state="disabled")

        log_head = tk.Frame(main, bg=BG)
        log_head.pack(fill="x", pady=(18, 6))
        self._label(log_head, "ACTIVITY", BG, ACCENT).pack(side="left")
        tk.Label(log_head, text="brain + client output, live", bg=BG, fg=FAINT,
                 font=(BODY, 9)).pack(side="left", padx=8)
        log_frame = tk.Frame(main, bg=LOG_BG, highlightbackground="#2b1d13", highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, bg=LOG_BG, fg=LOG_FG, font=(MONO, 9),
                           relief="flat", wrap="word", padx=14, pady=10, state="disabled",
                           spacing1=2, spacing3=2)
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._on_mode_change()

    def _fill_command(self, text):
        self.command.delete("1.0", "end")
        self.command.insert("1.0", text)
        self.command.focus_set()

    def _toggle_consent(self):
        self.consent_var.set(not self.consent_var.get())
        self._draw_consent()

    def _draw_consent(self):
        c = self.consent_box
        c.delete("all")
        if self.consent_var.get():
            rounded_rect(c, 2, 2, 22, 22, 7, fill=ACCENT, outline="")
            c.create_text(12, 13, text="✓", fill="white", font=(BODY, 11, "bold"))
        else:
            rounded_rect(c, 2, 2, 22, 22, 7, fill=CARD, outline="#d9c3ae", width=1)

    def _select_mode(self, value):
        self.mode_var.set(value)
        self._on_mode_change()

    def _set_status(self, text, color):
        pill = self.status_dot
        pill.itemconfigure(self.status_text_id, text=text)
        for item in pill.find_all():
            if pill.type(item) == "oval":
                pill.itemconfigure(item, fill=color)

    def _log(self, line):
        self.log_queue.put(str(line).rstrip("\n"))

    def _drain_log(self):
        try:
            while True:
                line = self.log_queue.get_nowait()
                self.log.configure(state="normal")
                self.log.insert("end", line + "\n")
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def _on_mode_change(self):
        hint = dict((v, h) for v, _, h in MODES)[self.mode_var.get()]
        self.mode_hint.configure(text=hint)
        for value, card in getattr(self, "mode_btns", {}).items():
            card.set_selected(value == self.mode_var.get())

    def _on_preset_change(self, _event=None):
        for label, spec, key_env in PROVIDER_PRESETS:
            if label == self.preset_var.get():
                if spec:
                    self.provider_var.set(spec)
                self.key_hint.configure(
                    text=f"Saved nowhere; passed as {key_env}." if key_env
                    else "Not needed for this choice.")
                break

    def _load_settings(self):
        try:
            data = json.loads(settings_path().read_text())
        except Exception:
            return
        if data.get("mode") in dict((v, 1) for v, _, _ in MODES):
            self.mode_var.set(data["mode"])
            self._on_mode_change()
        self.private_var.set(data.get("private", ""))
        if data.get("provider"):
            self.provider_var.set(data["provider"])
        if data.get("preset") in [p[0] for p in PROVIDER_PRESETS]:
            self.preset_var.set(data["preset"])
            self._on_preset_change()
            if data.get("provider"):
                self.provider_var.set(data["provider"])

    def _save_settings(self):
        try:
            path = settings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                "mode": self.mode_var.get(),
                "private": self.private_var.get(),
                "provider": self.provider_var.get(),
                "preset": self.preset_var.get(),
            }, indent=2))
        except Exception:
            pass

    def _on_demo(self):
        self.preset_var.set(PROVIDER_PRESETS[0][0])
        self.provider_var.set("fake:demo")
        self.mode_var.set("dry-run")
        self._on_mode_change()
        if not self.command.get("1.0", "end").strip():
            self.command.insert("1.0", "hi")
        self._start(demo=True)

    def _on_run(self):
        provider = self.provider_var.get().strip()
        demo = provider.startswith("fake:")
        if not demo and not self.consent_var.get():
            messagebox.showinfo(
                "One tick first",
                "Tick the consent box so Freefall may send your screen and request "
                "to the model provider you chose. Or run the offline demo, which sends nothing.")
            return
        self._start(demo=demo)

    def _start(self, demo: bool):
        if self.running:
            return
        if self.upstream is None:
            messagebox.showerror("Freefall", "The bundled Freefall client was not found.")
            return
        text = self.command.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("Freefall", "Type what you want Freefall to do first.")
            return
        provider = self.provider_var.get().strip() or "fake:demo"
        if provider.endswith(":"):
            messagebox.showinfo("Freefall", "Finish the model name after the colon, "
                                            "for example openai:your-model.")
            return
        mode = self.mode_var.get()
        private = self.private_var.get().strip()
        if mode == "background" and not private:
            messagebox.showinfo("Freefall", "Background mode acts inside one app — "
                                            "name it in “Private app” on the left.")
            return
        self._save_settings()
        self.running = True
        self.run_btn.configure(state="disabled")
        self.demo_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._set_status("Working…", AMBER)
        threading.Thread(target=self._run_worker, args=(demo, text, provider, mode, private),
                         daemon=True).start()

    def _env_for_brain(self, provider: str) -> dict:
        env = dict(os.environ)
        env["PYTHONNOUSERSITE"] = "1"
        key = self.key_var.get().strip()
        vendor = provider.split(":", 1)[0].lower()
        key_env = KEY_ENV_BY_VENDOR.get(vendor)
        if key and key_env:
            env[key_env] = key
        return env

    def _pump(self, proc, prefix):
        try:
            for line in proc.stdout:
                self._log(f"{prefix} {line.rstrip()}")
        except Exception:
            pass

    def _wait_listening(self, timeout=20.0) -> bool:
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.brain_proc and self.brain_proc.poll() is not None:
                return False
            sock = socket.socket()
            sock.settimeout(0.3)
            try:
                if sock.connect_ex(("127.0.0.1", BRAIN_PORT)) == 0:
                    return True
            finally:
                sock.close()
            time.sleep(0.15)
        return False

    def _run_worker(self, demo, text, provider, mode, private):
        upstream = self.upstream
        python = str(upstream / "python" / "bin" / "python3")
        client = str(upstream / "usr" / "bin" / "freefall-linux")
        try:
            self._log(f"Starting brain (provider={provider})…")
            brain_cmd = [python, "-I", "-c",
                         'import sys; from freefall.cli import main; '
                         'sys.argv[0] = "freefall-brain"; sys.exit(main())',
                         "serve", "--host", "127.0.0.1", "--port", str(BRAIN_PORT),
                         "--provider", provider, "--only-named-hosted"]
            if demo:
                brain_cmd += ["--decider", "local"]
            self.brain_proc = subprocess.Popen(
                brain_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, env=self._env_for_brain(provider), start_new_session=True)
            threading.Thread(target=self._pump, args=(self.brain_proc, "[brain]"), daemon=True).start()
            if not self._wait_listening():
                self._log("The brain did not start. Check the model name and key above.")
                return
            self._log("Brain listening on 127.0.0.1:8765.")
            client_cmd = [client, "--mode", mode, "--text", text]
            if demo:
                client_cmd.append("--fake")
            else:
                client_cmd.append("--yes")
            if private:
                client_cmd += ["--private", private]
            self._log("Running: " + " ".join(client_cmd[1:]))
            self.client_proc = subprocess.Popen(
                client_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, start_new_session=True)
            self._pump(self.client_proc, "[client]")
            code = self.client_proc.wait()
            self._log(f"Client finished (exit {code}).")
            if code != 0:
                self._log("If that mentions libpipewire, install PipeWire's library, "
                          "e.g. on Ubuntu/Debian: sudo apt install libpipewire-0.3-0t64")
        except Exception as exc:
            self._log(f"Error: {exc}")
        finally:
            self._stop_processes()
            self.after(0, self._run_finished)

    def _stop_processes(self):
        for proc in (self.client_proc, self.brain_proc):
            if proc and proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except Exception:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
        self.client_proc = None
        self.brain_proc = None

    def _run_finished(self):
        self.running = False
        self.run_btn.configure(state="normal")
        self.demo_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        self._set_status("Ready", GREEN)

    def _on_stop(self):
        self._log("Stopping…")
        self._stop_processes()

    def _on_close(self):
        self._save_settings()
        self._stop_processes()
        self.destroy()


def main() -> int:
    if "--version" in sys.argv:
        print(f"Freefall GUI {VERSION} (upstream Freefall 0.3.0, MIT)")
        return 0
    app = FreefallGUI()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
