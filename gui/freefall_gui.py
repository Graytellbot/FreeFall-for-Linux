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
VERSION = "0.3.0-gui.7"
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
    ("Custom OpenAI-compatible (LM Studio, gateway…)", "openai-compatible:", "OPENAI_COMPATIBLE_API_KEY"),
    ("Custom vendor:model", "", None),
]

KEY_ENV_BY_VENDOR = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai-compatible": "OPENAI_COMPATIBLE_API_KEY",
    "lmstudio": "OPENAI_COMPATIBLE_API_KEY",
    "vllm": "OPENAI_COMPATIBLE_API_KEY",
}

MODES = [
    ("dry-run", "Dry-run", "Plans on your real screen, clicks nothing. Safest."),
    ("guide", "Guide", "Explains and points, never acts."),
    ("background", "Background", "Acts inside one app you name, pointer stays put. On Linux it acts on elements only — pointer/key steps stop the task (upstream #2867)."),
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

    def __init__(self, parent, value, label, hint, command, width=224, height=64, bg=SIDEBAR):
        super().__init__(parent, width=width, height=height, bg=bg,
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
        self.onboarded = False
        self._onboarding = None
        self._build_ui()
        self._load_settings()
        self.after(350, self._show_onboarding)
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

    NAV = [
        ("general", "General", "⌂", "#6b7280"),
        ("voice", "Voice", "◉", "#e5484d"),
        ("models", "Models", "▦", "#3b82f6"),
        ("safety", "Safety", "◆", "#f59e0b"),
        ("shortcuts", "Shortcuts", "⌘", "#6b7280"),
        ("privacy", "Privacy", "⬢", "#22a35a"),
        ("about", "About", "i", "#6b7280"),
    ]

    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", font=(BODY, 11), fieldbackground="#fffaf5",
                        background=CARD, foreground=INK, bordercolor=BORDER,
                        arrowcolor=ACCENT, padding=6)
        style.map("TCombobox", fieldbackground=[("readonly", "#fffaf5")],
                  selectbackground=[("readonly", "#fffaf5")],
                  selectforeground=[("readonly", INK)])
        style.configure("Vertical.TScrollbar", troughcolor=LOG_BG,
                        background="#3a2a1e", arrowcolor=LOG_FG, bordercolor=LOG_BG)

        root = tk.Frame(self, bg=BG)
        root.pack(fill="both", expand=True)
        self._root_frame = root

        # ---------- sidebar (macOS Settings style) ----------
        side = tk.Frame(root, bg=SIDEBAR, width=248)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        dots = tk.Canvas(side, width=76, height=20, bg=SIDEBAR, highlightthickness=0)
        dots.pack(anchor="w", padx=18, pady=(16, 10))
        for i, c in enumerate(("#ff5f57", "#febc2e", "#3a3a3c")):
            dots.create_oval(2 + i * 24, 3, 16 + i * 24, 17, fill=c, outline="")

        brand = tk.Frame(side, bg=SIDEBAR)
        brand.pack(fill="x", padx=18, pady=(2, 14))
        self._logo_img = None
        logo_path = Path(__file__).resolve().parent / "logo-mark.png"
        if logo_path.exists():
            try:
                img = tk.PhotoImage(file=str(logo_path))
                self._logo_img = img.subsample(4, 4)
                tk.Label(brand, image=self._logo_img, bg=SIDEBAR).pack(side="left")
            except Exception:
                self._logo_img = None
        brand_text = tk.Frame(brand, bg=SIDEBAR)
        brand_text.pack(side="left", padx=(8, 0))
        tk.Label(brand_text, text="Freefall", bg=SIDEBAR, fg="white",
                 font=(DISPLAY, 17, "bold")).pack(anchor="w")
        self._label(brand_text, "TALK, IT CLICKS", SIDEBAR, ACCENT2).pack(anchor="w")

        self.nav_btns = {}
        for key, label, icon, color in self.NAV:
            row = tk.Canvas(side, width=216, height=42, bg=SIDEBAR,
                            highlightthickness=0, cursor="hand2")
            row.pack(padx=16, pady=2)
            row.bind("<Button-1>", lambda _e, k=key: self._show_page(k))
            self.nav_btns[key] = (row, label, icon, color)

        # update sync button, pinned at sidebar bottom
        self.update_btn = PillButton(side, "⟳  Check for updates", self._check_updates,
                                     width=216, height=44, style="soft",
                                     font=(SEMIBOLD, 10), bg=SIDEBAR)
        self.update_btn.pack(side="bottom", padx=16, pady=(6, 8))
        self.update_status = tk.Label(side, text=f"v{VERSION}", bg=SIDEBAR,
                                      fg=SIDEBAR_MUTED, font=(MONO, 8))
        self.update_status.pack(side="bottom", pady=(14, 0))

        # ---------- pages ----------
        self.pages = {}
        self.page_area = tk.Frame(root, bg=BG)
        self.page_area.pack(side="left", fill="both", expand=True)
        for key, *_ in self.NAV:
            page = tk.Frame(self.page_area, bg=BG)
            self.pages[key] = page
        self._build_general(self.pages["general"])
        self._build_voice(self.pages["voice"])
        self._build_models(self.pages["models"])
        self._build_safety(self.pages["safety"])
        self._build_shortcuts(self.pages["shortcuts"])
        self._build_privacy(self.pages["privacy"])
        self._build_about(self.pages["about"])
        self._show_page("general")
        self.bind_all("<Control-Return>", lambda _e: self._on_run())
        self.bind_all("<Control-d>", lambda _e: self._on_demo())

    def _draw_nav(self):
        for key, (row, label, icon, color) in self.nav_btns.items():
            row.delete("all")
            if key == self.current_page:
                gradient_fill(row, 216, 42, 10, ACCENT, ACCENT2)
                fg = "white"
            else:
                fg = "#e8dccf"
            rounded_rect(row, 10, 8, 36, 34, 7, fill=color, outline="")
            self._draw_nav_icon(row, key, 23, 21)
            row.create_text(46, 22, text=label, fill=fg, font=(SEMIBOLD, 11), anchor="w")


    def _draw_nav_icon(self, c, key, cx, cy):
        """Clean white vector icons (drawn shapes, no font glyphs)."""
        w = "white"
        if key == "general":  # gear: ring + spokes + hub
            import math
            for i in range(8):
                a = i * math.pi / 4
                c.create_line(cx + 5.5 * math.cos(a), cy + 5.5 * math.sin(a),
                              cx + 8 * math.cos(a), cy + 8 * math.sin(a),
                              fill=w, width=2.4)
            c.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, outline=w, width=2)
            c.create_oval(cx - 2, cy - 2, cx + 2, cy + 2, fill=w, outline="")
        elif key == "voice":  # microphone
            rounded_rect(c, cx - 3.5, cy - 8, cx + 3.5, cy + 2, 3.5, fill=w, outline="")
            c.create_arc(cx - 6.5, cy - 4, cx + 6.5, cy + 7, start=180, extent=180,
                         style="arc", outline=w, width=2)
            c.create_line(cx, cy + 6.5, cx, cy + 9, fill=w, width=2)
        elif key == "models":  # 2x2 grid
            for dx in (-6.5, 1.5):
                for dy in (-6.5, 1.5):
                    rounded_rect(c, cx + dx, cy + dy, cx + dx + 5, cy + dy + 5, 1.5,
                                 fill=w, outline="")
        elif key == "safety":  # shield + check
            c.create_polygon(cx, cy - 8, cx + 6.5, cy - 5.5, cx + 6.5, cy + 1,
                             cx, cy + 8.5, cx - 6.5, cy + 1, cx - 6.5, cy - 5.5,
                             fill=w, outline="", smooth=True)
            c.create_line(cx - 3, cy, cx - 0.8, cy + 2.6, cx + 3.4, cy - 3,
                          fill="#f59e0b", width=2)
        elif key == "shortcuts":  # keyboard
            rounded_rect(c, cx - 8, cy - 5.5, cx + 8, cy + 5.5, 2.5,
                         outline=w, width=2, fill="")
            for dx in (-5, -1.7, 1.7, 5):
                c.create_oval(cx + dx - 1, cy - 2.6, cx + dx + 1, cy - 0.6,
                              fill=w, outline="")
            c.create_line(cx - 4, cy + 3, cx + 4, cy + 3, fill=w, width=2)
        elif key == "privacy":  # lock
            c.create_arc(cx - 4.5, cy - 8.5, cx + 4.5, cy + 1.5, start=0, extent=180,
                         style="arc", outline=w, width=2.2)
            rounded_rect(c, cx - 6, cy - 2, cx + 6, cy + 7.5, 2, fill=w, outline="")
            c.create_oval(cx - 1.4, cy + 1, cx + 1.4, cy + 3.8, fill="#22a35a", outline="")
        elif key == "about":  # info
            c.create_oval(cx - 7, cy - 7, cx + 7, cy + 7, outline=w, width=2)
            c.create_oval(cx - 1.3, cy - 4.6, cx + 1.3, cy - 2, fill=w, outline="")
            c.create_line(cx, cy - 0.5, cx, cy + 4.2, fill=w, width=2.4)

    def _show_page(self, key):
        self.current_page = key
        for k, page in self.pages.items():
            if k == key:
                page.pack(fill="both", expand=True, padx=28, pady=24)
            else:
                page.pack_forget()
        self._draw_nav()

    def _page_head(self, page, title, sub):
        head = tk.Frame(page, bg=BG)
        head.pack(fill="x")
        text = tk.Frame(head, bg=BG)
        text.pack(side="left")
        tk.Label(text, text=title, bg=BG, fg=INK,
                 font=(DISPLAY, 24, "bold")).pack(anchor="w")
        tk.Label(text, text=sub, bg=BG, fg=MUTED, font=(BODY, 10)).pack(
            anchor="w", pady=(2, 0))
        return head

    def _card(self, page, title=None):
        card = tk.Frame(page, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(14, 0))
        if title:
            self._label(card, title, CARD, ACCENT).pack(anchor="w", padx=18, pady=(14, 6))
        return card

    def _build_general(self, page):
        head = self._page_head(page, "What should Freefall do?",
                               "Type it like you'd say it. Freefall sees your screen and acts — safely.")
        pill = tk.Canvas(head, width=164, height=36, bg=BG, highlightthickness=0)
        pill.pack(side="right", pady=6)
        rounded_rect(pill, 1, 1, 163, 35, 17, fill=CARD, outline=BORDER, width=1)
        self.status_dot = pill
        self.status_text_id = pill.create_text(96, 19, text="Ready", fill=INK,
                                               font=(SEMIBOLD, 10))
        pill.create_oval(54, 13, 64, 23, fill=GREEN, outline="")

        card = self._card(page, "YOUR COMMAND")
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
        self.history_frame = tk.Frame(page, bg=BG)
        self.history_frame.pack(fill="x", pady=(10, 0))
        self.history = getattr(self, "history", [])
        self._refresh_history()

        consent_row = tk.Frame(page, bg=BG)
        consent_row.pack(fill="x", pady=(14, 0))
        self.consent_var = tk.BooleanVar(value=False)
        self.consent_box = tk.Canvas(consent_row, width=24, height=24, bg=BG,
                                     highlightthickness=0, cursor="hand2")
        self.consent_box.pack(side="left", anchor="n")
        self.consent_box.bind("<Button-1>", lambda _e: self._toggle_consent())
        self._draw_consent()
        tk.Label(consent_row,
                 text="I understand: on a real run my screen and request are sent to the model "
                      "provider in Models. The offline demo sends nothing.",
                 bg=BG, fg=INK, wraplength=720, justify="left",
                 font=(BODY, 10)).pack(side="left", padx=(8, 0))

        actions = tk.Frame(page, bg=BG)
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
        PillButton(actions, "Doctor", self._run_doctor, width=110, height=52,
                   style="ghost", fg=INK, font=(SEMIBOLD, 11)).pack(side="left", padx=10)

        log_head = tk.Frame(page, bg=BG)
        log_head.pack(fill="x", pady=(18, 6))
        self._label(log_head, "ACTIVITY", BG, ACCENT).pack(side="left")
        tk.Label(log_head, text="brain + client output, live", bg=BG, fg=FAINT,
                 font=(BODY, 9)).pack(side="left", padx=8)
        log_frame = tk.Frame(page, bg=LOG_BG, highlightbackground="#2b1d13", highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, bg=LOG_BG, fg=LOG_FG, font=(MONO, 9),
                           relief="flat", wrap="word", padx=14, pady=10, state="disabled",
                           spacing1=2, spacing3=2)
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _build_voice(self, page):
        self._page_head(page, "Voice", "Talk to Freefall — coming to the Linux GUI.")
        card = self._card(page, "VOICE INPUT")
        tk.Label(card, text="The macOS app listens for your voice. This Linux GUI is text-first "
                            "for now: type your command in General and press Run (Ctrl+Enter).\n\n"
                            "The full upstream voice-and-screen client and brain are bundled "
                            "inside this AppImage, unmodified — voice controls land here as the "
                            "Linux client grows them.",
                 bg=CARD, fg=INK, justify="left", wraplength=760,
                 font=(BODY, 11)).pack(anchor="w", padx=18, pady=(4, 16))

    def _build_models(self, page):
        self._page_head(page, "Models", "Brain, provider and your API key.")
        brain = self._card(page, "BRAIN")
        row = tk.Frame(brain, bg=CARD)
        row.pack(fill="x", padx=18, pady=(2, 4))
        tk.Label(row, text="Brain", bg=CARD, fg=INK, font=(SEMIBOLD, 12)).pack(side="left")
        self.brain_dot = tk.Canvas(row, width=14, height=14, bg=CARD, highlightthickness=0)
        self.brain_dot.pack(side="left", padx=(18, 4))
        self.brain_dot.create_oval(2, 2, 12, 12, fill=FAINT, outline="")
        self.brain_status = tk.Label(row, text="Not checked yet", bg=CARD, fg=MUTED,
                                     font=(BODY, 10))
        self.brain_status.pack(side="left")
        tk.Label(row, text=f"ws://127.0.0.1:{BRAIN_PORT}/v1/session", bg="#fffaf5",
                 fg=MUTED, font=(MONO, 9), padx=10, pady=5).pack(side="left", padx=14)
        PillButton(row, "Retry", self._check_brain, width=84, height=34,
                   style="ghost", fg=INK, font=(SEMIBOLD, 10), bg=CARD).pack(side="right")
        tk.Label(brain, text="Freefall starts its own brain when you press Run, with your "
                             "model and key. Nothing runs in the background before that.",
                 bg=CARD, fg=MUTED, justify="left", wraplength=760,
                 font=(BODY, 10)).pack(anchor="w", padx=18, pady=(4, 16))

        model = self._card(page)
        model.columnconfigure(0, weight=1)
        model.columnconfigure(1, weight=1)
        self._label(model, "PROVIDER AND MODEL", CARD, ACCENT).grid(
            row=0, column=0, sticky="w", padx=18, pady=(14, 6))
        self._label(model, "API KEY · NEVER SAVED", CARD, ACCENT).grid(
            row=0, column=1, sticky="w", padx=8, pady=(14, 6))
        self.preset_var = tk.StringVar(value=PROVIDER_PRESETS[0][0])
        preset = ttk.Combobox(model, textvariable=self.preset_var, state="readonly",
                              values=[p[0] for p in PROVIDER_PRESETS], font=(BODY, 11))
        preset.grid(row=1, column=0, sticky="ew", padx=(18, 8))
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
        self._label(model, "CUSTOM BASE URL · OPENAI-COMPATIBLE ONLY", CARD, ACCENT).grid(
            row=3, column=0, sticky="w", padx=18, pady=(2, 6))
        self.base_url_var = tk.StringVar()
        self._entry(model, self.base_url_var, bg="#fffaf5").grid(
            row=4, column=0, sticky="ew", padx=(18, 8), pady=(0, 6), ipady=6)
        tk.Label(model, text="e.g. http://localhost:1234/v1 (LM Studio). Saved; the key is not.",
                 bg=CARD, fg=MUTED, font=(BODY, 9)).grid(
                     row=4, column=1, sticky="w", padx=8, pady=(0, 6))

    def _build_safety(self, page):
        self._page_head(page, "Safety", "How much Freefall may do on its own.")
        self._label(page, "MODE", BG, ACCENT).pack(anchor="w", pady=(18, 8))
        self.mode_var = tk.StringVar(value="dry-run")
        self.mode_btns = {}
        short_hints = {"dry-run": "Plans only — clicks nothing",
                       "guide": "Explains and points",
                       "background": "Acts in one named app"}
        cards = tk.Frame(page, bg=BG)
        cards.pack(fill="x")
        for value, label, _hint in MODES:
            card = ModeCard(cards, value, label, short_hints[value], self._select_mode,
                            width=252, height=72, bg=BG)
            card.pack(side="left", padx=(0, 12))
            self.mode_btns[value] = card
        self.mode_hint = tk.Label(page, text="", bg=BG, fg=MUTED,
                                  wraplength=760, justify="left", font=(BODY, 10))
        self.mode_hint.pack(anchor="w", pady=(10, 0))

        card = self._card(page, "PRIVATE APP · BACKGROUND MODE")
        self.private_var = tk.StringVar()
        self._entry(card, self.private_var, bg="#fffaf5").pack(
            fill="x", padx=18, pady=(2, 8), ipady=7)
        tk.Label(card, text="Background mode acts only inside this app; your pointer stays put.",
                 bg=CARD, fg=MUTED, font=(BODY, 10)).pack(anchor="w", padx=18, pady=(0, 14))

        card = self._card(page, "ALWAYS TRUE")
        tk.Label(card, text="•  Dry-run is the default and never clicks.\n"
                            "•  Esc twice stops everything, immediately.\n"
                            "•  Nothing is sent before you tick consent in General.\n"
                            "•  Your API key is never saved to disk.",
                 bg=CARD, fg=INK, justify="left", font=(BODY, 11)).pack(
                     anchor="w", padx=18, pady=(4, 16))
        self._on_mode_change()

    def _build_shortcuts(self, page):
        self._page_head(page, "Shortcuts", "Keys that work anywhere in this window.")
        card = self._card(page, "KEYBOARD")
        rows = [("Ctrl + Enter", "Run the command"),
                ("Ctrl + D", "Run the offline demo"),
                ("Esc  Esc", "Stop everything (upstream kill switch)")]
        for keys, what in rows:
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", padx=18, pady=8)
            tk.Label(row, text=keys, bg="#fffaf5", fg=INK, font=(MONO, 10, "bold"),
                     padx=12, pady=6, width=16).pack(side="left")
            tk.Label(row, text=what, bg=CARD, fg=MUTED, font=(BODY, 11)).pack(
                side="left", padx=14)
        tk.Frame(card, bg=CARD, height=8).pack()

    def _build_privacy(self, page):
        self._page_head(page, "Privacy", "What leaves this computer, and when.")
        card = self._card(page, "THE SHORT VERSION")
        tk.Label(card, text="•  Offline demo: nothing leaves this computer. Fake screen, local decider.\n"
                            "•  Real run: your screen and request go to the model provider you "
                            "chose in Models — only after you tick consent.\n"
                            "•  Your API key is passed to the brain in memory only. It is never "
                            "written to disk.\n"
                            "•  Settings (mode, model choice) are saved locally in "
                            "~/.config/freefall-gui/. No account, no telemetry in this GUI.",
                 bg=CARD, fg=INK, justify="left", wraplength=760,
                 font=(BODY, 11)).pack(anchor="w", padx=18, pady=(4, 16))

    def _build_about(self, page):
        self._page_head(page, "About", "Freefall for Linux — unofficial GUI edition.")
        card = self._card(page, "VERSION")
        tk.Label(card, text=f"Freefall GUI {VERSION}  ·  upstream Freefall 0.3.0 (MIT)\n"
                            "Inner core: brain at upstream main 9c4912dd (2026-12-23), client v0.3.0.\n"
                            "Created by Graytellbot, part of Graytell AI Safety Research Lab.\n"
                            "Original Freefall: github.com/walidboulanouar/freefall — "
                            "client and brain bundled unmodified.",
                 bg=CARD, fg=INK, justify="left", font=(BODY, 11)).pack(
                     anchor="w", padx=18, pady=(4, 8))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(6, 16))
        PillButton(row, "⟳  Check for updates", self._check_updates, width=200, height=44,
                   font=(SEMIBOLD, 10), bg=CARD).pack(side="left")
        PillButton(row, "Website", lambda: self._open_url(
            "https://graytellbot.github.io/FreeFall-for-Linux/"),
            width=120, height=44, style="soft", font=(SEMIBOLD, 10), bg=CARD).pack(
                side="left", padx=10)
        PillButton(row, "GitHub", lambda: self._open_url(
            "https://github.com/Graytellbot/FreeFall-for-Linux"),
            width=120, height=44, style="ghost", fg=INK, font=(SEMIBOLD, 10),
            bg=CARD).pack(side="left")
        card = self._card(page, "GETTING STARTED")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(4, 16))
        tk.Label(row, text="New here? Replay the welcome tour.", bg=CARD, fg=MUTED,
                 font=(BODY, 11)).pack(side="left")
        PillButton(row, "Replay onboarding", lambda: self._show_onboarding(force=True),
                   width=190, height=44, style="soft", font=(SEMIBOLD, 10),
                   bg=CARD).pack(side="right")

    # ---------- onboarding ----------
    def _show_onboarding(self, force=False):
        if getattr(self, "_onboarding", None) is not None:
            return
        if not force and getattr(self, "onboarded", False):
            return
        self._ob_step = 0
        overlay = tk.Frame(self, bg=SIDEBAR)
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._onboarding = overlay
        card = tk.Frame(overlay, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center", width=640, height=520)
        self._ob_card = card
        self._ob_body = tk.Frame(card, bg=CARD)
        self._ob_body.pack(fill="both", expand=True, padx=36, pady=(30, 0))
        foot = tk.Frame(card, bg=CARD)
        foot.pack(fill="x", padx=36, pady=24)
        self._ob_skip = PillButton(foot, "Skip", self._finish_onboarding, width=90,
                                   height=44, style="ghost", fg=MUTED,
                                   font=(SEMIBOLD, 10), bg=CARD)
        self._ob_skip.pack(side="left")
        self._ob_next = PillButton(foot, "Next →", self._ob_advance, width=150, height=44,
                                   font=(SEMIBOLD, 11), bg=CARD)
        self._ob_next.pack(side="right")
        self._ob_dots = tk.Canvas(foot, width=90, height=44, bg=CARD, highlightthickness=0)
        self._ob_dots.pack(side="right", padx=16)
        self._render_ob_step()

    def _ob_steps(self):
        return [
            ("Welcome to Freefall", "TALK, IT CLICKS",
             "Freefall is an AI agent that sees your screen and acts in your apps — "
             "now with a proper GUI on Linux.\n\nType what you want, press Run, "
             "and watch it plan or act. Esc twice stops everything, always."),
            ("Pick how brave it is", "SAFETY FIRST",
             "Dry-run (the default) plans on your real screen and clicks nothing.\n\n"
             "Guide explains and points. Background acts inside one app you name, "
             "while your pointer stays put.\n\nChange it anytime in Safety."),
            ("Bring your own brain", "ANY MODEL",
             "Use OpenAI, Anthropic, Gemini, OpenRouter or a local Ollama model — "
             "pick in Models and paste your key. It is never saved.\n\n"
             "No key yet? The offline demo runs with a fake screen and sends nothing."),
            ("Nothing sent silently", "CONSENT",
             "On a real run, your screen and request go to the provider you chose — "
             "only after you tick the consent box in General.\n\n"
             "That's it. You're ready."),
        ]

    def _render_ob_step(self):
        for child in self._ob_body.winfo_children():
            child.destroy()
        steps = self._ob_steps()
        title, kicker, body = steps[self._ob_step]
        if self._logo_img is not None:
            tk.Label(self._ob_body, image=self._logo_img, bg=CARD).pack(anchor="w")
        self._label(self._ob_body, kicker, CARD, ACCENT).pack(anchor="w", pady=(14, 6))
        tk.Label(self._ob_body, text=title, bg=CARD, fg=INK,
                 font=(DISPLAY, 26, "bold")).pack(anchor="w")
        tk.Label(self._ob_body, text=body, bg=CARD, fg=MUTED, justify="left",
                 wraplength=560, font=(BODY, 12)).pack(anchor="w", pady=(12, 0))
        self._ob_dots.delete("all")
        for i in range(len(steps)):
            x = 8 + i * 20
            fill = ACCENT if i == self._ob_step else "#eadfce"
            self._ob_dots.create_oval(x, 18, x + 9, 27, fill=fill, outline="")
        last = self._ob_step == len(steps) - 1
        self._ob_next.configure(text="Start using Freefall" if last else "Next →")

    def _ob_advance(self):
        if self._ob_step >= len(self._ob_steps()) - 1:
            self._finish_onboarding()
        else:
            self._ob_step += 1
            self._render_ob_step()

    def _finish_onboarding(self):
        self.onboarded = True
        self._save_settings()
        if getattr(self, "_onboarding", None) is not None:
            self._onboarding.destroy()
            self._onboarding = None

    # ---------- updates ----------
    def _open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def _check_brain(self):
        def probe():
            sock = socket.socket()
            sock.settimeout(0.6)
            ok = sock.connect_ex(("127.0.0.1", BRAIN_PORT)) == 0
            sock.close()
            self.after(0, lambda: self._brain_result(ok))
        threading.Thread(target=probe, daemon=True).start()

    def _brain_result(self, ok):
        self.brain_dot.delete("all")
        self.brain_dot.create_oval(2, 2, 12, 12, fill=GREEN if ok else RED, outline="")
        self.brain_status.configure(
            text="Reachable" if ok else "Not reachable — starts when you press Run")

    def _set_update_status(self, text):
        self.update_status.configure(text=text)
        self._log(f"[update] {text}")

    def _check_updates(self):
        if getattr(self, "_updating", False):
            return
        self._updating = True
        self.update_btn.configure(state="disabled", text="Checking…")
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        import hashlib
        import urllib.request
        api = "https://api.github.com/repos/Graytellbot/FreeFall-for-Linux/releases/latest"
        try:
            self.after(0, lambda: self._set_update_status("Checking GitHub…"))
            req = urllib.request.Request(api, headers={"User-Agent": "Freefall-GUI",
                                                        "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                release = json.loads(resp.read().decode())
            tag = release.get("tag_name", "")
            latest = tag.lstrip("v")
            def ver_key(v):
                import re
                return tuple(int(n) for n in re.findall(r"\d+", v))
            if ver_key(latest) <= ver_key(VERSION):
                self.after(0, lambda: self._set_update_status(f"v{VERSION} · latest ✓"))
                return
            asset = next((a for a in release.get("assets", [])
                          if a.get("name") == "Freefall-GUI-x86_64.AppImage"), None)
            if asset is None:
                self.after(0, lambda: self._set_update_status("No AppImage in latest release"))
                return
            dest_dir = Path.home() / "Downloads"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "Freefall-GUI-x86_64.AppImage"
            if dest.exists():
                dest = dest_dir / f"Freefall-GUI-{latest}.AppImage"
            self.after(0, lambda: self._set_update_status(f"Downloading {tag}…"))
            digest = hashlib.sha256()
            total = asset.get("size") or 0
            done = 0
            req = urllib.request.Request(asset["browser_download_url"],
                                         headers={"User-Agent": "Freefall-GUI"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if total:
                        pct = int(done * 100 / total)
                        self.after(0, lambda p=pct: self.update_status.configure(
                            text=f"Downloading {tag} · {p}%"))
            expected = (asset.get("digest") or "").removeprefix("sha256:")
            if expected and digest.hexdigest() != expected:
                dest.unlink(missing_ok=True)
                self.after(0, lambda: self._set_update_status("Checksum mismatch — deleted"))
                return
            dest.chmod(0o755)
            self.after(0, lambda: self._update_done(tag, dest))
        except Exception as exc:
            self.after(0, lambda: self._set_update_status(f"Update failed: {exc}"))
        finally:
            self._updating = False
            self.after(0, lambda: self.update_btn.configure(
                state="normal", text="⟳  Check for updates"))

    def _update_done(self, tag, dest):
        self._set_update_status(f"{tag} downloaded ✓")
        self._log(f"[update] Saved to {dest} (SHA-256 verified). "
                  "Close this window and run the new AppImage.")
        messagebox.showinfo("Update downloaded",
                            f"Freefall {tag} is ready:\n{dest}\n\n"
                            "Close this window and run the new AppImage.")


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

    def _refresh_history(self):
        frame = getattr(self, "history_frame", None)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        hist = getattr(self, "history", [])
        if not hist:
            return
        tk.Label(frame, text="RECENT", bg=BG, fg=FAINT, font=(MONO, 8, "bold")).pack(side="left", padx=(0, 8))
        for item in hist[:4]:
            label = item if len(item) <= 34 else item[:33] + "…"
            chip = tk.Label(frame, text=label, bg="#fff1e8", fg=ACCENT_DARK,
                            font=(BODY, 9), padx=10, pady=4, cursor="hand2")
            chip.pack(side="left", padx=(0, 8))
            chip.bind("<Button-1>", lambda _e, t=item: self._fill_command(t))

    def _run_doctor(self):
        if self.upstream is None:
            messagebox.showerror("Freefall", "The bundled Freefall client was not found.")
            return
        self._show_page("general")
        self._log("Running doctor (system check)…")
        def work():
            python = str(self.upstream / "python" / "bin" / "python3")
            try:
                proc = subprocess.Popen(
                    [python, "-I", "-c",
                     'import sys; from freefall.cli import main; '
                     'sys.argv[0] = "freefall-brain"; sys.exit(main())', "doctor"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    env=self._env_for_brain(self.provider_var.get().strip() or "fake:demo"))
                self._pump(proc, "[doctor]")
                self._log(f"Doctor finished (exit {proc.wait()}).")
            except Exception as exc:
                self._log(f"Doctor error: {exc}")
        threading.Thread(target=work, daemon=True).start()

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
        self.onboarded = bool(data.get("onboarded"))
        if data.get("mode") in dict((v, 1) for v, _, _ in MODES):
            self.mode_var.set(data["mode"])
            self._on_mode_change()
        self.private_var.set(data.get("private", ""))
        self.base_url_var.set(data.get("base_url", ""))
        self.history = [h for h in data.get("history", []) if isinstance(h, str)][:8]
        self._refresh_history()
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
                "onboarded": bool(getattr(self, "onboarded", False)),
                "base_url": self.base_url_var.get().strip(),
                "history": getattr(self, "history", [])[:8],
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
        self.history = [text] + [h for h in getattr(self, "history", []) if h != text]
        self.history = self.history[:8]
        self._refresh_history()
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
        base_url = self.base_url_var.get().strip() if hasattr(self, "base_url_var") else ""
        if base_url and vendor in ("openai-compatible", "lmstudio", "vllm", "ollama"):
            env[f"FREEFALL_{vendor.upper().replace('-', '_')}_BASE_URL"] = base_url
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
        PillButton(actions, "Doctor", self._run_doctor, width=110, height=52,
                   style="ghost", fg=INK, font=(SEMIBOLD, 11)).pack(side="left", padx=10)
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
