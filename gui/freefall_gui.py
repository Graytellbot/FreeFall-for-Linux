#!/usr/bin/env python3
"""Freefall for Linux — a macOS-style GUI around the upstream Freefall client.

Upstream Freefall (MIT, https://github.com/walidboulanouar/freefall) ships a
menu-bar GUI on macOS and a command-line client on Linux. This GUI keeps the
full upstream Linux client and Python brain untouched and puts a friendly
window in front of them: type what you want, pick a mode, press Run.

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
VERSION = "0.3.0-gui.2"
BRAIN_PORT = 8765

# Futuristic orange/white palette, matched to the upstream Freefall logo
# (orange droplet, accent #ec5a2c) and its bold geometric wordmark.
BG = "#ffffff"
SIDEBAR = "#fff3ec"
CARD = "#ffffff"
PANEL = "#fff8f3"
INK = "#16171b"
MUTED = "#7a6a61"
ACCENT = "#ec5a2c"
ACCENT_DARK = "#d94a1f"
ACCENT_SOFT = "#ffe3d3"
GREEN = "#1faa59"
AMBER = "#f59e0b"
RED = "#e5484d"
BORDER = "#ffd9c4"
LOG_BG = "#1a120d"
LOG_FG = "#ffe9dc"
FONT = "Inter"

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


def find_upstream() -> Path | None:
    """Locate the bundled upstream Freefall tree (client + brain)."""
    candidates = []
    env = os.environ.get("FREEFALL_UPSTREAM")
    if env:
        candidates.append(Path(env))
    here = Path(__file__).resolve()
    candidates += [
        here.parent.parent / "freefall-upstream",          # AppImage layout
        here.parent / "freefall-upstream",
        here.parent.parent / "upstream-extract" / "squashfs-root",  # dev layout
        Path.cwd() / "upstream-extract" / "squashfs-root",
    ]
    for cand in candidates:
        if (cand / "usr" / "bin" / "freefall-linux").exists() and (cand / "python" / "bin" / "python3").exists():
            return cand
    return None


def settings_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "freefall-gui" / "settings.json"


class FreefallGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Freefall")
        self.geometry("1080x760")
        self.minsize(860, 600)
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
            self._log(f"Freefall {VERSION} ready. Upstream client: {self.upstream}")
            self._log("Tip: start with the offline demo, then add your model key for real runs.")
            self._set_status("Ready", GREEN)

    # ---------- UI ----------
    def _build_ui(self):
        # Header: logo mark + wordmark + status pill
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=22, pady=(16, 6))
        self._logo_img = None
        logo_path = Path(__file__).resolve().parent / "logo-mark.png"
        if logo_path.exists():
            try:
                img = tk.PhotoImage(file=str(logo_path))
                self._logo_img = img.subsample(4, 4)  # ~40px
                tk.Label(header, image=self._logo_img, bg=BG).pack(side="left")
            except Exception:
                self._logo_img = None
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", padx=(10, 0))
        tk.Label(title_box, text="Freefall", bg=BG, fg=INK,
                 font=(FONT, 26, "bold")).pack(anchor="w")
        tk.Label(title_box, text="TALK, IT CLICKS  ·  LINUX GUI EDITION", bg=BG, fg=ACCENT,
                 font=(FONT, 9, "bold")).pack(anchor="w")
        pill = tk.Frame(header, bg=ACCENT_SOFT, highlightbackground=BORDER, highlightthickness=1)
        pill.pack(side="right", pady=8)
        self.status_dot = tk.Canvas(pill, width=12, height=12, bg=ACCENT_SOFT, highlightthickness=0)
        self.status_dot.pack(side="left", padx=(10, 4), pady=6)
        self.status_text = tk.Label(pill, text="Ready", bg=ACCENT_SOFT, fg=INK,
                                    font=(FONT, 11, "bold"))
        self.status_text.pack(side="left", padx=(0, 12), pady=6)
        tk.Frame(self, bg=ACCENT, height=3).pack(fill="x", padx=22, pady=(4, 0))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=14)

        # Left rail: modes as futuristic segmented buttons
        side = tk.Frame(body, bg=SIDEBAR, width=238, highlightbackground=BORDER, highlightthickness=1)
        side.pack(side="left", fill="y", padx=(0, 14))
        side.pack_propagate(False)
        tk.Label(side, text="MODE", bg=SIDEBAR, fg=ACCENT,
                 font=(FONT, 10, "bold")).pack(anchor="w", padx=16, pady=(16, 8))
        self.mode_var = tk.StringVar(value="dry-run")
        self.mode_btns = {}
        for value, label, hint in MODES:
            b = tk.Button(side, text=label, command=lambda v=value: self._select_mode(v),
                          relief="flat", font=(FONT, 13, "bold"), cursor="hand2",
                          padx=12, pady=9, anchor="w")
            b.pack(fill="x", padx=14, pady=3)
            self.mode_btns[value] = b
        self.mode_hint = tk.Label(side, text="", bg=SIDEBAR, fg=MUTED, wraplength=205,
                                  justify="left", font=(FONT, 10))
        self.mode_hint.pack(anchor="w", padx=16, pady=(8, 0))

        tk.Label(side, text="PRIVATE APP (BACKGROUND)", bg=SIDEBAR, fg=ACCENT,
                 font=(FONT, 9, "bold")).pack(anchor="w", padx=16, pady=(20, 4))
        self.private_var = tk.StringVar()
        tk.Entry(side, textvariable=self.private_var, font=(FONT, 11),
                 relief="flat", bg=CARD, fg=INK,
                 highlightbackground=BORDER, highlightthickness=1).pack(fill="x", padx=14, ipady=6)

        tk.Label(side, text="◆  Esc twice stops everything\n◆  Dry-run never clicks\n◆  Key is never saved",
                 bg=SIDEBAR, fg=MUTED, justify="left",
                 font=(FONT, 10)).pack(anchor="w", padx=16, pady=(22, 0))
        tk.Label(side, text="Open-source (MIT)\nwalidboulanouar/freefall\nUnofficial Linux GUI edition",
                 bg=SIDEBAR, fg=MUTED, justify="left",
                 font=(FONT, 9)).pack(side="bottom", anchor="w", padx=16, pady=14)

        # Main column
        main = tk.Frame(body, bg=BG)
        main.pack(side="left", fill="both", expand=True)

        card = tk.Frame(main, bg=PANEL, highlightbackground=ACCENT, highlightthickness=2)
        card.pack(fill="x")
        tk.Label(card, text="What should Freefall do?", bg=PANEL, fg=INK,
                 font=(FONT, 18, "bold")).pack(anchor="w", padx=18, pady=(14, 2))
        tk.Label(card, text="Type it like you'd say it.  “Open the Files app and show my Downloads.”",
                 bg=PANEL, fg=MUTED, font=(FONT, 11)).pack(anchor="w", padx=18)
        self.command = tk.Text(card, height=3, font=(FONT, 14), relief="flat",
                               bg=CARD, fg=INK, wrap="word", padx=12, pady=10,
                               highlightbackground=BORDER, highlightthickness=1,
                               insertbackground=ACCENT)
        self.command.pack(fill="x", padx=18, pady=14)
        self.command.insert("1.0", "hi")

        model_card = tk.Frame(main, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        model_card.pack(fill="x", pady=(12, 0))
        tk.Label(model_card, text="MODEL", bg=CARD, fg=ACCENT,
                 font=(FONT, 10, "bold")).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 2))
        self.preset_var = tk.StringVar(value=PROVIDER_PRESETS[0][0])
        preset = ttk.Combobox(model_card, textvariable=self.preset_var, state="readonly",
                              values=[p[0] for p in PROVIDER_PRESETS], font=(FONT, 11), width=42)
        preset.grid(row=1, column=0, sticky="w", padx=16, pady=2)
        preset.bind("<<ComboboxSelected>>", self._on_preset_change)
        self.provider_var = tk.StringVar(value="fake:demo")
        tk.Entry(model_card, textvariable=self.provider_var, font=(FONT, 11),
                 relief="flat", bg=PANEL, fg=INK, width=44,
                 highlightbackground=BORDER, highlightthickness=1).grid(
                     row=2, column=0, sticky="w", padx=16, pady=(4, 12), ipady=6)

        tk.Label(model_card, text="API KEY (NEVER SAVED)", bg=CARD, fg=ACCENT,
                 font=(FONT, 10, "bold")).grid(row=0, column=1, sticky="w", padx=8, pady=(12, 2))
        self.key_var = tk.StringVar()
        tk.Entry(model_card, textvariable=self.key_var, show="•", font=(FONT, 11),
                 relief="flat", bg=PANEL, fg=INK, width=34,
                 highlightbackground=BORDER, highlightthickness=1).grid(
                     row=1, column=1, sticky="w", padx=8, pady=2, ipady=6)
        self.key_hint = tk.Label(model_card, text="Not needed for the offline demo.",
                                 bg=CARD, fg=MUTED, font=(FONT, 10))
        self.key_hint.grid(row=2, column=1, sticky="w", padx=8, pady=(4, 12))

        self.consent_var = tk.BooleanVar(value=False)
        tk.Checkbutton(main, text="I understand: on a real run my screen and request are sent to the model "
                                  "provider above. The offline demo sends nothing.",
                       variable=self.consent_var, bg=BG, fg=INK, activebackground=BG,
                       selectcolor=ACCENT_SOFT, wraplength=660, justify="left",
                       font=(FONT, 11)).pack(anchor="w", pady=(12, 8))

        actions = tk.Frame(main, bg=BG)
        actions.pack(fill="x")
        self.run_btn = tk.Button(actions, text="▶  RUN", command=self._on_run,
                                 bg=ACCENT, fg="white", activebackground=ACCENT_DARK,
                                 activeforeground="white", relief="flat",
                                 font=(FONT, 14, "bold"), padx=30, pady=10, cursor="hand2")
        self.run_btn.pack(side="left")
        self.demo_btn = tk.Button(actions, text="Offline demo", command=self._on_demo,
                                  bg=ACCENT_SOFT, fg=ACCENT_DARK, relief="flat",
                                  font=(FONT, 12, "bold"), padx=18, pady=10, cursor="hand2")
        self.demo_btn.pack(side="left", padx=10)
        self.stop_btn = tk.Button(actions, text="■  Stop", command=self._on_stop, state="disabled",
                                  bg=CARD, fg=RED, relief="flat", font=(FONT, 12, "bold"),
                                  padx=18, pady=10, cursor="hand2",
                                  highlightbackground=BORDER, highlightthickness=1)
        self.stop_btn.pack(side="left")

        tk.Label(main, text="ACTIVITY", bg=BG, fg=ACCENT,
                 font=(FONT, 10, "bold")).pack(anchor="w", pady=(16, 4))
        log_frame = tk.Frame(main, bg=LOG_BG, highlightbackground=ACCENT, highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log = tk.Text(log_frame, bg=LOG_BG, fg=LOG_FG, font=("DejaVu Sans Mono", 10),
                           relief="flat", wrap="word", padx=12, pady=10, state="disabled")
        scroll = ttk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._on_mode_change()

    def _select_mode(self, value):
        self.mode_var.set(value)
        self._on_mode_change()

    # ---------- helpers ----------
    def _set_status(self, text, color):
        self.status_text.configure(text=text)
        self.status_dot.delete("all")
        self.status_dot.create_oval(1, 1, 11, 11, fill=color, outline="")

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
        for value, btn in getattr(self, "mode_btns", {}).items():
            if value == self.mode_var.get():
                btn.configure(bg=ACCENT, fg="white", activebackground=ACCENT_DARK,
                              activeforeground="white")
            else:
                btn.configure(bg=CARD, fg=INK, activebackground=ACCENT_SOFT,
                              activeforeground=INK)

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
            pass  # settings are a convenience, never a blocker

    # ---------- running ----------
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
                client_cmd.append("--yes")  # consent ticked in the GUI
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
        except Exception as exc:  # keep the window alive, say what happened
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
