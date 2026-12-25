<p align="center">
  <img src="https://raw.githubusercontent.com/walidboulanouar/freefall/main/assets/freefall-logo-light.png" alt="Freefall" width="360">
</p>

<h1 align="center">FreeFall for Linux — Open-Source AI Computer-Use Agent with GUI (AppImage)</h1>

<p align="center"><strong>Unofficial GUI edition — not affiliated with or endorsed by the upstream Freefall project.</strong> For official builds, download from <a href="https://github.com/walidboulanouar/freefall/releases">upstream releases</a> and check SHA256SUMS.</p>

<p align="center"><strong>Talk, it clicks.</strong> A free, open-source AI agent for Linux that sees your screen and clicks, types, and scrolls in your apps — now with a futuristic orange-and-white GUI, like the Mac app, not just a command line.</p>

<p align="center">
  <img alt="Platform: Linux x86_64" src="https://img.shields.io/badge/platform-Linux%20x86__64-ec5a2c">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-ec5a2c">
  <img alt="Format: AppImage" src="https://img.shields.io/badge/format-AppImage-ec5a2c">
  <img alt="Models: OpenAI, Anthropic, Gemini, OpenRouter, Ollama" src="https://img.shields.io/badge/models-any%20model-ec5a2c">
</p>

<p align="center">
  <a href="https://muse.ai/s/freefall-for-linux-ka6xhyuxqyxdpxa/4uB7Qd2QzmQSqaSSZ-_jjId7TCgwpyvXzC1yM0tOZFQ"><strong>🌐 Website &amp; AppImage download</strong></a>
  ·
  <a href="https://github.com/walidboulanouar/freefall"><strong>Original Freefall</strong></a>
</p>

---

## What is this?

[Freefall](https://github.com/walidboulanouar/freefall) is a voice-and-screen AI agent: you talk (or type), it sees your screen, and it clicks, types, and scrolls in your apps — with any model. The original project ships a beautiful menu-bar GUI on macOS, while Linux is command-line only.

**FreeFall for Linux** fixes that. It bundles the **upstream Freefall v0.3.1 Linux client** and the **upstream Python brain (main 75d63e7e) with documented patches** (privacy stripping, safety and issue fixes in `patches/`) in a friendly, futuristic orange-and-white GUI and packages everything as a single Linux **AppImage**. No install, no dependencies to hunt down — download, make executable, run.

## Features

- 🧡 **Futuristic orange-and-white GUI** using the original Freefall logo, brand orange (`#ec5a2c`), and bold logo-style typography
- 🖱️ **Three modes**
  - **Dry-run** (default) — plans on your real screen, clicks nothing. Safest.
  - **Guide** — explains and points, never acts.
  - **Background** — acts inside one app you name; your pointer stays put.
- 🤖 **Any model** — OpenAI, Anthropic, Google Gemini, OpenRouter, DeepSeek, or a local model with Ollama. Bring your own API key.
- 🔌 **Offline demo** — a fake screen with a local decider. No key, sends nothing.
- 🔐 **Consent first** — nothing leaves your computer until you tick the box saying your screen and request may go to the provider you chose.
- 🔑 **API key is never saved** — it is passed to the brain through its environment only.
- ⏹️ **Esc twice stops everything**, plus a Stop button in the window.
- 💻 **Full upstream CLI included** — `brain` and `client` subcommands still work exactly as upstream.

## Download & run

Get the AppImage from the [latest GitHub Release](https://github.com/Graytellbot/FreeFall-for-Linux/releases/latest) — [direct download](https://github.com/Graytellbot/FreeFall-for-Linux/releases/latest/download/Freefall-GUI-x86_64.AppImage) — or from the [website](https://muse.ai/s/freefall-for-linux-ka6xhyuxqyxdpxa/4uB7Qd2QzmQSqaSSZ-_jjId7TCgwpyvXzC1yM0tOZFQ), then:

```bash
chmod +x Freefall-GUI-x86_64.AppImage
./Freefall-GUI-x86_64.AppImage
```

The GUI opens. No FUSE on your system? Use:

```bash
./Freefall-GUI-x86_64.AppImage --appimage-extract-and-run
```

CLI entry points (upstream, unmodified):

```bash
./Freefall-GUI-x86_64.AppImage brain    # upstream brain only
./Freefall-GUI-x86_64.AppImage client   # upstream Linux client only
./Freefall-GUI-x86_64.AppImage --help   # upstream client help
./Freefall-GUI-x86_64.AppImage --version
```

### Requirement

The upstream Linux client needs PipeWire's library (`libpipewire-0.3.so.0`) on the host — it must match your system, so it is not bundled. On Ubuntu/Debian:

```bash
sudo apt install libpipewire-0.3-0t64   # older releases: libpipewire-0.3-0
```

The GUI shows this hint if the library is missing. Linux x86_64 only for now.

## How it works

```
Freefall-GUI-x86_64.AppImage
├── AppRun                     GUI by default; brain/client/help pass through to upstream
├── gui/freefall_gui.py        the orange-and-white GUI (Python/Tk, no extra deps)
└── usr/share/freefall-upstream/
    ├── usr/bin/freefall-linux upstream Rust client (unmodified)
    └── python/                upstream Python brain on standalone CPython (patched, see patches/)
```

The GUI starts the upstream brain on `127.0.0.1:8765` with your chosen provider, then runs the upstream client with your command, mode, and — only after you tick consent — `--yes`.

## Build the AppImage yourself

```bash
git clone https://github.com/Graytellbot/freefall-for-linux.git
cd freefall-for-linux
./build-appimage.sh
```

The script downloads the official upstream Freefall v0.3.1 Linux AppImage, verifies its SHA-256, overlays the pinned upstream brain plus the patches in `patches/`, and bundles it with this GUI, and produces `Freefall-GUI-x86_64.AppImage` with a `.sha256` file beside it. (The logo mark ships as base64 text in `gui/logo-mark.png.b64` and is decoded by the script; the same goes for the images in `assets/`.)

## Repository layout

| Path | What it is |
|---|---|
| `gui/freefall_gui.py` | The GUI application |
| `gui/logo-mark.png.b64` | Freefall droplet logo mark (base64) |
| `build-appimage.sh` | Reproducible AppImage build |
| `website/index.html` | The download website |
| `assets/` | Logo and GUI screenshot (base64) |
| `LICENSE` | MIT License (upstream) |
| `NOTICE.md` | Credits and attribution |

## Credits

- **Original Freefall** — all credit for the agent, the Linux client, the brain, the logo, and the name goes to the original project and its contributors: **[walidboulanouar/freefall](https://github.com/walidboulanouar/freefall)** (MIT License). This is an unofficial GUI edition and is not affiliated with or endorsed by the upstream project.
- **FreeFall for Linux GUI edition** — created by **Graytellbot**, part of **Graytell AI Safety Research Lab**.

## License

MIT — see [LICENSE](LICENSE). The upstream Freefall client is included unmodified and the brain with the patches in `patches/`, under the same license; see [NOTICE.md](NOTICE.md).

## Inner core

The bundled Freefall brain is updated to upstream main commit `9c4912dd`
(2026-12-23) — newer than the v0.3.0 release — including the latest safety
gate and typed-text privacy work. The Rust Linux client is the upstream
v0.3.0 release binary. Verified end-to-end with the offline demo
(brain listening, dry-run plan, client exit 0).

## 140 issue fixes (gui.8)

Audited all 425 open upstream issues; 140 fixable in this bundle were
implemented and tested (107 brain + 33 GUI): new provider presets,
diagnostics bundle, spend meter, request queue, routines, fallback
provider, speak replies, capture preflight, safety-gate hardening,
parser fixes, instant commands in 5 more languages, and much more.
Full list: [CHANGES-140.md](CHANGES-140.md).

## Fixes and features (gui.7)

- Upstream #2968 fixed in the bundled brain: `answer 3 emails are unread`
  is accepted (leading number is text unless a place follows).
- Upstream #2893 fixed: doctor no longer says "this Mac" on Linux.
- Custom OpenAI-compatible providers with your own base URL (LM Studio,
  gateways) in Models — upstream #2874.
- Doctor button (system check), recent-command history, and a warning
  that Linux background mode acts on elements only (upstream #2867).

## What's in the GUI

macOS-Settings-style sidebar — General, Voice, Models, Safety, Shortcuts,
Privacy, About — a first-run onboarding tour, and a **Check for updates**
button that downloads the latest AppImage from GitHub Releases and verifies
its SHA-256 before saving it to your Downloads folder.

## Design

Space Grotesk display type, Inter body text and JetBrains Mono labels/log —
all bundled inside the AppImage (SIL OFL), so the GUI looks identical on
every Linux machine. Dark charcoal sidebar, warm off-white workspace, and
the orange gradient reserved for the active mode and the Run button.

## Keywords

Linux AI agent · computer-use agent · voice control for Linux · AI desktop
assistant · screen-aware AI · open-source AI agent · AppImage · GUI for
Freefall · talk to your computer · AI automation for Linux · OpenAI ·
Anthropic Claude · Google Gemini · OpenRouter · Ollama local models ·
Wayland · X11 · PipeWire

## FAQ

**Is FreeFall for Linux free?** Yes — free and open source under the MIT
License, like the original Freefall.

**Which Linux distros work?** Any x86_64 Linux with PipeWire's library
(Ubuntu, Debian, Fedora, Arch, and friends). It ships as an AppImage, so
there is nothing to install.

**Which AI models can I use?** OpenAI, Anthropic, Google Gemini,
OpenRouter, DeepSeek, or a local model via Ollama. Bring your own API key;
it is never saved.

**Is it safe?** Dry-run is the default and clicks nothing, nothing is sent
to a model provider before you tick consent, and Esc twice stops
everything.
