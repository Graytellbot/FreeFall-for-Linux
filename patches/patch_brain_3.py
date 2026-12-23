"""Local brain fixes, batch 3 (triage-3 + FIXABLE-BRAIN rows of triage-4).

Applied to the bundled upstream brain at build time; drop a patch once
upstream ships it. Idempotent: a patch whose marker is already present, or
whose anchor is absent, is skipped.
"""
import sys
from pathlib import Path

site = Path(sys.argv[1]) / "freefall"


def patch(rel: str, old: str, new: str, issue: int, label: str) -> None:
    path = site / rel
    if not path.exists():
        print(f"skipped #{issue} {label}: {rel} absent")
        return
    s = path.read_text()
    if new in s:
        return
    if "_EXTRA_SHORTCUTS" in s and "_EXTRA_SHORTCUTS: dict" in new:
        return  # instant tables already added; entries live inside them
    if old not in s:
        print(f"skipped #{issue} {label}: anchor absent in {rel}")
        return
    path.write_text(s.replace(old, new, 1))
    print(f"patched #{issue} {label}")


def create(rel: str, content: str, issue: int, label: str) -> None:
    path = site / rel
    if path.exists() and path.read_text() == content:
        return
    if path.exists():
        print(f"skipped #{issue} {label}: {rel} already exists")
        return
    path.write_text(content)
    print(f"patched #{issue} {label}")


# #1594: a Linux brain treated itself as macOS unless the client named a platform
patch("platforms.py",
      '''def local_platform() -> str:
    """The brain's own OS: Windows when it runs there, else macOS."""
    return "windows" if sys.platform == "win32" else "macos"''',
      '''def local_platform() -> str:
    """The brain's own OS (public #1594: Linux is not macOS)."""
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return "macos"''',
      1594, "local_platform knows Linux")
patch("brain/prompt.py",
      '''        unit = "px" if local_platform() == "windows" else "pt"  # the brain's own capture on Windows''',
      '''        unit = "pt" if local_platform() == "macos" else "px"  # points are a macOS unit (#1594)''',
      1594, "display unit off macOS is px")

# #1637: a failed planner stream dropped the turn's command count
patch("brain/loop.py",
      '''                if self._model_failed:
                    result.failed_model = str(getattr(self.provider, "name", "") or "the model")[:80]
                break''',
      '''                if self._model_failed:
                    result.failed_model = str(getattr(self.provider, "name", "") or "the model")[:80]
                result.commands += self._turn_commands  # lines that ran before the stream failed (#1637)
                break''',
      1637, "count commands from a failed turn")

# #1726: Background turn with no element table silently fell back to pixels
patch("brain/loop.py",
      '''        table = self.table
        request_t = self.clock.now()''',
      '''        table = self.table
        if self.cfg.background and not table:
            # ax.elements is coupled to Private mode; say so instead of
            # silently planning pixel clicks in Background (#1726).
            note = ("Background mode has no accessibility element table this turn "
                    "(elements=0): plan from the screenshot only, prefer keyboard "
                    "shortcuts, and do not assume element ids exist.")
            if note not in self.feedback:
                self.feedback.append(note)
            self.print("background: no element table this turn (elements=0)")
        request_t = self.clock.now()''',
      1726, "warn on Background turn without elements")

# #1661: action-linked evidence selector over the frame ring
patch("brain/loop.py",
      '''    async def _turn(self, turn: int) -> tuple[int, bool]:
        """Run one planner turn. Returns (#commands, stopped_early)."""
        frames = self.ring.latest(self.cfg.frames_per_turn)''',
      '''    async def _turn(self, turn: int) -> tuple[int, bool]:
        """Run one planner turn. Returns (#commands, stopped_early)."""
        frames = select_evidence_frames(self.ring, self.cfg.frames_per_turn)''',
      1661, "evidence-selected frames per turn")
patch("brain/loop.py",
      '''class Printer:''',
      '''def select_evidence_frames(ring, n: int) -> list:
    """Action-linked evidence (#1661): the newest frame plus the most-changed
    earlier frames in the ring (the ones an action visibly affected), in
    chronological order, instead of simply the last n."""
    if n <= 1:
        return ring.latest(1)
    pool = ring.latest(max(n, 8))
    if len(pool) <= n:
        return pool
    newest, earlier = pool[-1], pool[:-1]
    ranked = sorted(earlier, key=lambda f: (bool(getattr(f, "changed", False)),
                                            float(getattr(f, "diff", 0.0) or 0.0),
                                            f.seq), reverse=True)
    chosen = sorted(ranked[: n - 1] + [newest], key=lambda f: f.seq)
    return chosen


class Printer:''',
      1661, "select_evidence_frames helper")

# #136: context compaction for long tasks
patch("brain/loop.py",
      '''        cursor_px = self._cursor_px(frame)''',
      '''        if len(self.confirmed) > 40:
            # Compaction (#136): fold old confirmed lines into one summary
            # line so a long task stays inside the context window.
            old, self.confirmed = self.confirmed[:-20], self.confirmed[-20:]
            verbs = {}
            for line in old:
                v = line.split(" ", 1)[0]
                verbs[v] = verbs.get(v, 0) + 1
            summary = ", ".join(f"{v} x{c}" for v, c in sorted(verbs.items()))
            self.confirmed.insert(0, f"({len(old)} earlier commands compacted: {summary})")
        cursor_px = self._cursor_px(frame)''',
      136, "compact confirmed history past 40 lines")

# #125: numbered marks on the frame (opt-in FREEFALL_NUMBERED_MARKS=1)
patch("elements.py",
      '''class ElementStore:''',
      '''def marked_frame(frame, table):
    """A copy of `frame` with numbered badges at element centres (#125), so
    the model can pick a target by the number it sees. JPEG in, JPEG out;
    the original frame (and its coordinates) is untouched."""
    import io as _io

    from PIL import Image, ImageDraw

    from .types import Frame as _Frame

    img = Image.open(_io.BytesIO(frame.jpeg)).convert("RGB")
    draw = ImageDraw.Draw(img)
    for n, el in list(table.elements.items())[:MAX_ELEMENTS]:
        cx, cy = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
        label = str(n)
        r = 9 + 3 * len(label)
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(236, 90, 44), outline=(255, 255, 255), width=2)
        draw.text((cx, cy), label, fill=(255, 255, 255), anchor="mm")
    buf = _io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return _Frame(jpeg=buf.getvalue(), width=frame.width, height=frame.height,
                  t=frame.t, seq=frame.seq, display=frame.display,
                  changed=frame.changed, diff=frame.diff, label=frame.label,
                  meta=dict(frame.meta))


class ElementStore:''',
      125, "numbered-marks frame renderer")
patch("brain/loop.py",
      '''        images = list(frames) + self.extra_images''',
      '''        images = list(frames) + self.extra_images
        if table and __import__("os").environ.get("FREEFALL_NUMBERED_MARKS") == "1":
            try:
                from ..elements import marked_frame

                images[-len(self.extra_images) - 1] = marked_frame(frame, table)
            except Exception:
                pass  # marks are a hint; never fail a turn for them''',
      125, "opt-in numbered marks on planner frame")

# #127: rank and trim the element list by the request
patch("elements.py",
      '''    def lines(self, space: str = "pixels", limit: int = MAX_ELEMENTS) -> list[str]:''',
      '''    def ranked(self, request: str = "", limit: int = MAX_ELEMENTS) -> list:
        """Elements ranked by request relevance (#127): name/value word
        overlap first, then enabled, then layer (open menu/dialog), keeping
        the client's order inside a rank. Trimmed to `limit`."""
        words = {w for w in "".join(c if c.isalnum() else " " for c in (request or "").lower()).split()
                 if len(w) > 2}

        def score(item):
            _n, el = item
            text = " ".join(str(el.get(k, "")) for k in TEXT_KEYS).lower()
            hits = sum(1 for w in words if w in text)
            return (-hits, el.get("enabled") is False, el.get("layer") not in LAYERS)

        return sorted(self.elements.items(), key=score)[:limit]

    def lines(self, space: str = "pixels", limit: int = MAX_ELEMENTS, request: str = "") -> list[str]:''',
      127, "rank elements by request")
patch("elements.py",
      '''        out = []
        for n, el in list(self.elements.items())[:limit]:''',
      '''        out = []
        for n, el in self.ranked(request, limit):''',
      127, "lines() uses ranked order")
patch("brain/loop.py",
      '''            elements=table.lines(self.space) if table else None,''',
      '''            elements=table.lines(self.space, request=self.task) if table else None,''',
      127, "planner table ranked by task")


# #1634: Realtime response.create while a response is still active
patch("live/openai.py",
      '''        self._last_audio = 0''',
      '''        self._last_audio = 0
        self._response_active = False
        self._response_pending = False''',
      1634, "track active Realtime response")
patch("live/openai.py",
      '''        await self._send(self.session_update(system, tools))''',
      '''        self._response_active = self._response_pending = False
        await self._send(self.session_update(system, tools))''',
      1634, "reset response state on connect")
patch("live/openai.py",
      '''    async def send_text(self, text: str) -> None:''',
      '''    async def _request_response(self) -> None:
        """response.create, deferred while a response is active (#1634):
        the server refuses a second create mid-response."""
        if self._response_active:
            self._response_pending = True
            return
        self._response_active = True
        await self._send({"type": "response.create"})

    async def send_text(self, text: str) -> None:''',
      1634, "deferred response.create")
patch("live/openai.py",
      '''                "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]},
            }
        )
        await self._send({"type": "response.create"})''',
      '''                "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]},
            }
        )
        await self._request_response()''',
      1634, "send_text defers response.create")
patch("live/openai.py",
      '''                "item": {"type": "function_call_output", "call_id": call_id, "output": json.dumps(result)},
            }
        )
        await self._send({"type": "response.create"})''',
      '''                "item": {"type": "function_call_output", "call_id": call_id, "output": json.dumps(result)},
            }
        )
        await self._request_response()''',
      1634, "send_tool_result defers response.create")
patch("live/openai.py",
      '''            kind = ev.get("type", "")''',
      '''            kind = ev.get("type", "")
            if kind == "response.created":
                self._response_active = True
            elif kind == "response.done":
                self._response_active = False
                if self._response_pending:
                    self._response_pending = False
                    await self._request_response()''',
      1634, "response.created/done tracking")

# #1611: bench_live sent audio early and padded a short final packet
patch("bench_live.py",
      '''        for i, c in enumerate(chunks):
            if stop.is_set() and i * step >= len(pcm):
                return
            seq += 1
            s.media(HEADER.pack(2, s.clock.now(), seq) + c)
            delay = t0 + (i + 1) * CHUNK_S - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)''',
      '''        # Pace by capture time (#1611): a packet goes out only once the
        # audio in it would have been captured, and a short final packet
        # waits only its own proportional duration, not a full chunk.
        at = t0
        sent = 0
        for c in chunks:
            if stop.is_set() and sent >= len(pcm):
                return
            delay = at - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            seq += 1
            s.media(HEADER.pack(2, s.clock.now(), seq) + c)
            sent += len(c)
            at += CHUNK_S * (len(c) / step if step else 1.0)''',
      1611, "real-time paced bench audio")

# #1510: MCP observe had no element table
patch("server/session.py",
      '''                await self.fresh()
                f = self.ring.newest()
                return dict(
                    jpeg=f.b64(),
                    seq=f.seq,
                    label=self.status,
                    mode=self.mode,
                    tasks=await self.call("tasks"),
                )''',
      '''                await self.fresh()
                f = self.ring.newest()
                table = self.elements.for_frame(f.width, f.height) if self.elements else None
                return dict(
                    jpeg=f.b64(),
                    seq=f.seq,
                    label=self.status,
                    mode=self.mode,
                    tasks=await self.call("tasks"),
                    # #1510: the element table next to the frame, so an MCP
                    # client can act by #N instead of guessing pixels.
                    elements=table.lines() if table else [],
                    elements_truncated=bool(table and table.truncated),
                )''',
      1510, "observe returns element table")

# #1235: bench/doctor ping FAILed reasoning models (20-token budget)
patch("cli.py",
      '''        async for chunk in p.stream([Message("user", "Reply with the single word: ok")], max_tokens=20):''',
      '''        # Reasoning models spend tokens thinking before any visible text;
        # a 20-token ping left content empty and reported FAIL (#1235).
        async for chunk in p.stream([Message("user", "Reply with the single word: ok")], max_tokens=512):''',
      1235, "ping budget fits reasoning models")
patch("cli.py",
      '''            return False, "FAIL no text returned within the 20-token ping limit"''',
      '''            return False, "FAIL no text returned within the 512-token ping limit"''',
      1235, "ping failure message matches budget")

# #1113: doctor --ping skipped the configured Vercel model
patch("cli.py",
      '''    selected, _ = split_spec(cfg.provider)
    return [
        cfg.provider if VENDORS.get(selected) == VENDORS[vendor] else default
        for vendor, default in DEFAULT_PING_MODELS.items()
        if cfg.api_key(vendor)
    ]''',
      '''    selected, _ = split_spec(cfg.provider)
    specs = [
        cfg.provider if VENDORS.get(selected) == VENDORS[vendor] else default
        for vendor, default in DEFAULT_PING_MODELS.items()
        if cfg.api_key(vendor)
    ]
    # Vercel has no default ping model (the spec must name one), so ping the
    # configured model when the provider is vercel:<model> (#1113).
    if selected == "vercel" and cfg.provider not in specs and cfg.api_key("vercel"):
        specs.append(cfg.provider)
    return specs''',
      1113, "ping includes configured Vercel model")

# #1000: doctor "All good" when a local model list had no usable ids
patch("cli.py",
      '''    data = payload["data"]
    if data is None:
        return f"reachable at {url} (0 models)"
    if not isinstance(data, list):
        return f"unexpected response ({url})"
    return f"reachable at {url} ({len(data)} models)"''',
      '''    data = payload["data"]
    if data is None:
        return f"reachable at {url} (0 models)"
    if not isinstance(data, list):
        return f"unexpected response ({url})"
    # Only entries with a usable id count (#1000): a list of blanks is not
    # a working local model server.
    usable = [e for e in data if isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"].strip()]
    if data and not usable:
        return f"reachable at {url} but no usable model ids ({len(data)} listed)"
    return f"reachable at {url} ({len(usable)} models)"''',
      1000, "count only usable local model ids")

# #980: pooled HTTP clients kept using a proxy after settings changed
patch("providers/_http.py",
      '''import asyncio
import json''',
      '''import asyncio
import json
import os''',
      980, "proxy-aware client pool (import os)")
patch("providers/_http.py",
      '''def client(base_url: str = "") -> httpx.AsyncClient:
    """One pooled client per base URL and event loop so TLS sessions are reused."""
    loop = asyncio.get_running_loop()
    entry = _clients.get(base_url)''',
      '''def _proxy_fingerprint() -> str:
    """The proxy environment httpx would read right now (#980)."""
    return "|".join(os.environ.get(k, "") for k in
                    ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
                     "http_proxy", "https_proxy", "all_proxy", "no_proxy"))


def client(base_url: str = "") -> httpx.AsyncClient:
    """One pooled client per base URL and event loop so TLS sessions are reused.
    The pool key carries the proxy environment, so a settings change that
    moves or drops the proxy rebuilds the client instead of reusing a pool
    bound to the old proxy (#980)."""
    loop = asyncio.get_running_loop()
    pool_key = base_url + "|proxy=" + _proxy_fingerprint()
    entry = _clients.get(pool_key)''',
      980, "pool key includes proxy environment")

# #928: a refused line stopped the task with only "command failed or denied"
patch("server/dispatch.py",
      '''            else:
                self.killswitch.trigger(timing.extra.get("stop_reason") or "command failed or denied")''',
      '''            else:
                # Name the refused line and why (#928), in the stop reason
                # the user sees and in the log.
                why = timing.extra.get("stop_reason") or error or timing.extra.get("verdict") or "denied"
                self.print(f"  STOPPED {cmd.raw} refused: {why}")
                self._log("refused_line_stop", line=cmd.raw, reason=str(why)[:200])
                self.killswitch.trigger(f"command failed or denied: {cmd.raw} ({why})")''',
      928, "stop reason names refused line")

# #1052: a second command on the line was silently dropped
patch("commands.py",
      '''    if verb in {"move", "double"}:
        xy = _nums(tokens, 2)''',
      '''    if verb in {"move", "double"}:
        if len(tokens) > 2:  # a second command must not vanish (#1052)
            return bad(f"{verb} takes X Y only; put the next command on its own line")
        xy = _nums(tokens, 2)''',
      1052, "move/double reject trailing tokens")
patch("commands.py",
      '''    if verb == "drag":
        v = _nums(tokens, 4)''',
      '''    if verb == "drag":
        if len(tokens) > 4:
            return bad("drag takes X1 Y1 X2 Y2 only; put the next command on its own line")
        v = _nums(tokens, 4)''',
      1052, "drag rejects trailing tokens")
patch("commands.py",
      '''    if verb == "scroll":
        v = _nums(tokens, 4)''',
      '''    if verb == "scroll":
        if len(tokens) > 4:
            return bad("scroll takes X Y DX DY only; put the next command on its own line")
        v = _nums(tokens, 4)''',
      1052, "scroll rejects trailing tokens")
patch("commands.py",
      '''    if verb == "wait":
        v = _nums(tokens, 1)''',
      '''    if verb == "wait":
        if len(tokens) > 1:
            return bad("wait takes MS only; put the next command on its own line")
        v = _nums(tokens, 1)''',
      1052, "wait rejects trailing tokens")

# #865: open "Google Chrome"wait 1000 read as one app name
patch("commands.py",
      '''        if _unterminated_quote(rest):
            return bad("unterminated quoted string")
        text = _unquote(rest)''',
      '''        if _unterminated_quote(rest):
            return bad("unterminated quoted string")
        if verb == "open" and rest[:1] in "\\"'":
            # `open "Google Chrome"wait 1000` is two commands glued together,
            # not an app name (#865): refuse, naming the split.
            tail = rest[1:]
            end = tail.find(rest[0])
            if end >= 0 and tail[end + 1:].strip():
                return bad('open takes one quoted name; put the next command '
                           f'({tail[end + 1:].strip()!r}) on its own line')
        text = _unquote(rest)''',
      865, "open rejects concatenated command")


# Instant commands in more languages (#1150 pt-BR, #1063 Bangla, #1004
# Hindi/Hinglish, #952 Urdu, #929 Simplified Chinese): exact phrases only,
# same safety path as English. Tables first, then one entry block per issue.
patch("instant.py",
      '''_SHORTCUT = re.compile("^(?:" + "|".join(f"(?P<{name}>{rx})" for name, rx in _SHORTCUT_PHRASES.items()) + ")$", re.I)''',
      '''_SHORTCUT = re.compile("^(?:" + "|".join(f"(?P<{name}>{rx})" for name, rx in _SHORTCUT_PHRASES.items()) + ")$", re.I)
# Exact shortcut phrases in other languages: phrase -> _SHORTCUT_PHRASES key.
_EXTRA_SHORTCUTS: dict[str, str] = {
}
# Exact scroll/click/tab/zoom phrases: phrase -> (kind, value).
_EXTRA_ACTIONS: dict[str, tuple] = {
}''',
      1150, "extra-language instant tables")
patch("instant.py",
      '''        m = _SHORTCUT.match(unicodedata.normalize("NFC", low).lstrip("¡¿").strip())
        if m and m.lastgroup:''',
      '''        m = _SHORTCUT.match(unicodedata.normalize("NFC", low).lstrip("¡¿").strip())
        if not m:
            extra = _EXTRA_SHORTCUTS.get(unicodedata.normalize("NFC", low).strip())
            if extra:
                if extra in BROWSER_ONLY and not is_browser(app):
                    return None
                return Intent("press", keys=_shortcut_keys(extra, platform))
        if m and m.lastgroup:''',
      1150, "extra-language shortcut hook")
patch("instant.py",
      '''    m = _REPEAT.match(low)''',
      '''    extra_action = _EXTRA_ACTIONS.get(low)
    if extra_action:
        kind, value = extra_action
        if kind == "scroll":
            return Intent("scroll", dy=value * NOTCH_PX)
        if kind == "click":
            return Intent("click", button=value[0], count=value[1])
        if kind == "tab":
            return Intent("press", keys=("control", "tab") if value == "next" else ("control", "shift", "tab"))
        if kind == "zoom":
            shortcut = "cmd" if resolve_platform(platform) == "macos" else "control"
            return Intent("press", keys=(shortcut, "=") if value == "in" else (shortcut, "-"))

    m = _REPEAT.match(low)''',
      1150, "extra-language action hook")


def _lang(issue: int, label: str, shortcuts: dict, actions: dict) -> None:
    path = site / "instant.py"
    if not path.exists():
        print(f"skipped #{issue} {label}: instant.py absent")
        return
    s = path.read_text()
    marker = f"# {label} (#{issue})"
    if marker in s:
        return
    s_lines = "".join(f"    {k!r}: {v!r},\n" for k, v in shortcuts.items())
    a_lines = "".join(f"    {k!r}: {v!r},\n" for k, v in actions.items())
    a1 = "_EXTRA_SHORTCUTS: dict[str, str] = {\n"
    a2 = "_EXTRA_ACTIONS: dict[str, tuple] = {\n"
    if a1 not in s or a2 not in s:
        print(f"skipped #{issue} {label}: instant tables absent")
        return
    s = s.replace(a1, a1 + f"    {marker}\n" + s_lines, 1)
    s = s.replace(a2, a2 + f"    {marker}\n" + a_lines, 1)
    path.write_text(s)
    print(f"patched #{issue} {label} instant phrases")


_lang(1150, "pt-BR",
      {"voltar": "back", "avançar": "forward", "recarregar": "reload",
       "recarregar a página": "reload", "atualizar a página": "reload",
       "nova guia": "new_tab", "nova aba": "new_tab", "desfazer": "undo",
       "buscar nesta página": "find", "procurar na página": "find"},
      {"rolar para baixo": ("scroll", 3), "rolar para cima": ("scroll", -3),
       "descer a página": ("scroll", 3), "subir a página": ("scroll", -3),
       "clique": ("click", ("left", 1)), "clicar": ("click", ("left", 1)),
       "clique duplo": ("click", ("left", 2)),
       "clique com o botão direito": ("click", ("right", 1)),
       "próxima guia": ("tab", "next"), "guia anterior": ("tab", "prev"),
       "aumentar o zoom": ("zoom", "in"), "diminuir o zoom": ("zoom", "out")})
_lang(1063, "Bangla",
      {"পিছনে যাও": "back", "সামনে যাও": "forward", "রিলোড করো": "reload",
       "নতুন ট্যাব": "new_tab", "আনডু করো": "undo", "এই পেজে খুঁজো": "find",
       "pichone jao": "back", "samne jao": "forward", "reload koro": "reload",
       "notun tab": "new_tab", "undo koro": "undo", "ei page e khujo": "find"},
      {"নিচে স্ক্রল করো": ("scroll", 3), "উপরে স্ক্রল করো": ("scroll", -3),
       "ক্লিক করো": ("click", ("left", 1)), "ডাবল ক্লিক করো": ("click", ("left", 2)),
       "niche scroll koro": ("scroll", 3), "upore scroll koro": ("scroll", -3),
       "click koro": ("click", ("left", 1)), "double click koro": ("click", ("left", 2)),
       "porer tab": ("tab", "next"), "ager tab": ("tab", "prev")})
_lang(1004, "Hindi/Hinglish",
      {"पीछे जाओ": "back", "आगे जाओ": "forward", "रीलोड करो": "reload",
       "नया टैब": "new_tab", "अनडू करो": "undo", "इस पेज पर खोजो": "find",
       "peeche jao": "back", "aage jao": "forward", "reload karo": "reload",
       "naya tab": "new_tab", "undo karo": "undo", "is page par khojo": "find"},
      {"नीचे स्क्रॉल करो": ("scroll", 3), "ऊपर स्क्रॉल करो": ("scroll", -3),
       "क्लिक करो": ("click", ("left", 1)), "डबल क्लिक करो": ("click", ("left", 2)),
       "neeche scroll karo": ("scroll", 3), "upar scroll karo": ("scroll", -3),
       "click karo": ("click", ("left", 1)), "double click karo": ("click", ("left", 2)),
       "agla tab": ("tab", "next"), "pichla tab": ("tab", "prev"),
       "zoom badhao": ("zoom", "in"), "zoom ghatao": ("zoom", "out")})
_lang(952, "Urdu",
      {"واپس جاؤ": "back", "آگے جاؤ": "forward", "دوبارہ لوڈ کرو": "reload",
       "نیا ٹیب": "new_tab", "واپس لو": "undo", "اس صفحے پر تلاش کرو": "find",
       "wapas jao": "back", "agay jao": "forward", "dobara load karo": "reload",
       "naya tab kholo": "new_tab", "undo kar do": "undo"},
      {"نیچے اسکرول کرو": ("scroll", 3), "اوپر اسکرول کرو": ("scroll", -3),
       "کلک کرو": ("click", ("left", 1)), "ڈبل کلک کرو": ("click", ("left", 2)),
       "neeche scroll kar do": ("scroll", 3), "upar scroll kar do": ("scroll", -3),
       "click kar do": ("click", ("left", 1)), "agla tab kholo": ("tab", "next")})
_lang(929, "Simplified Chinese",
      {"返回": "back", "前进": "forward", "刷新": "reload", "刷新页面": "reload",
       "新标签页": "new_tab", "打开新标签页": "new_tab", "撤销": "undo",
       "在此页面查找": "find", "查找": "find"},
      {"向下滚动": ("scroll", 3), "向上滚动": ("scroll", -3),
       "往下滚": ("scroll", 3), "往上滚": ("scroll", -3),
       "点击": ("click", ("left", 1)), "双击": ("click", ("left", 2)),
       "右键点击": ("click", ("right", 1)),
       "下一个标签页": ("tab", "next"), "上一个标签页": ("tab", "prev"),
       "放大": ("zoom", "in"), "缩小": ("zoom", "out")})


# #1017: continuous Mandarin split before its negation (VAD hangover)
patch("audio/vad.py",
      '''    hangover_ms: int = 500  # silence needed to close''',
      '''    hangover_ms: int = 500  # silence needed to close
    language: str = ""  # stt_language; continuous speech gets a longer pause allowance (#1017)''',
      1017, "VAD language field")
patch("audio/vad.py",
      '''        if (
            self._silent_samples * 1000 >= self.hangover_ms * self.rate''',
      '''        # Mandarin (and other continuous, low-pause speech) can pause
        # mid-command before a negation; give it a longer hangover (#1017).
        hangover = self.hangover_ms * 2 if self.language.lower().startswith(("zh", "cmn", "yue")) else self.hangover_ms
        if (
            self._silent_samples * 1000 >= hangover * self.rate''',
      1017, "longer VAD hangover for Mandarin")
patch("audio/voice.py",
      '''    partial_every_s: float = 1.0''',
      '''    partial_every_s: float = 1.0
    language: str = ""  # stt_language, for the VAD hangover (#1017)''',
      1017, "voice pipeline language field")
patch("audio/voice.py",
      '''                    vad = EnergyVAD(rate=rate)''',
      '''                    vad = EnergyVAD(rate=rate, language=self.language)''',
      1017, "voice passes language to VAD")
patch("cli.py",
      '''        early=early_enabled(cfg),
    )''',
      '''        early=early_enabled(cfg),
        language=cfg.stt_language,
    )''',
      1017, "cli wires stt_language into voice")

# #837: MCP bridge call could hang forever on an unresponsive brain
patch("mcp/__init__.py",
      '''            try:
                writer.write(json.dumps(request).encode() + b"\\n")
                await writer.drain()
                response = json.loads(await reader.readline())''',
      '''            try:
                writer.write(json.dumps(request).encode() + b"\\n")
                # A brain that accepts but never answers must not hang the
                # MCP client forever (#837). run_task/act can legitimately
                # take minutes; observation and status cannot.
                deadline = 600 if op in ("run_task", "act") else 30
                async with asyncio.timeout(deadline):
                    await writer.drain()
                    response = json.loads(await reader.readline())''',
      837, "MCP bridge deadline")

# #774: resume an interrupted routine without repeating acknowledged steps
patch("server/routines.py",
      '''    session = brain.executor.s
    brain.task = routine.request
    if not await brain.ring.wait_first():
        return RunResult("error", error="No screen frame for this routine")
    for index, step in enumerate(routine.steps, 1):''',
      '''    session = brain.executor.s
    brain.task = routine.request
    if not await brain.ring.wait_first():
        return RunResult("error", error="No screen frame for this routine")
    # Resume (#774): steps acknowledged in an earlier interrupted replay of
    # this same routine are not repeated. Progress lives on the session,
    # keyed by request + step count; cleared when the routine finishes.
    progress = getattr(session, "_routine_progress", None)
    if progress is None:
        progress = session._routine_progress = {}
    key = (routine.request, len(routine.steps))
    done_steps = progress.get(key, 0)
    for index, step in enumerate(routine.steps, 1):
        if index <= done_steps:
            continue''',
      774, "routine resume skips acknowledged steps")
patch("server/routines.py",
      '''        if index < len(routine.steps) and not brain.cfg.dry_run:''',
      '''        progress[key] = index  # acknowledged: a resume starts after this (#774)
        if index < len(routine.steps) and not brain.cfg.dry_run:''',
      774, "routine progress recorded per step")
patch("server/routines.py",
      '''    result = RunResult("done", "Routine finished", commands=len(routine.steps), timings=brain.timings)''',
      '''    progress.pop(key, None)
    result = RunResult("done", "Routine finished", commands=len(routine.steps), timings=brain.timings)''',
      774, "routine progress cleared on finish")

# #146: custom words for speech-to-text
patch("config.py",
      '''    stt_language: str = ""''',
      '''    stt_language: str = ""
    # Names/products/jargon the recognizer should prefer (#146), sent as the
    # transcription prompt (OpenAI-compatible) / named in Gemini's prompt.
    stt_custom_words: list[str] = field(default_factory=list)''',
      146, "stt_custom_words config")
patch("audio/stt.py",
      '''class OpenAITranscription:
    def __init__(self, model: str, api_key: str | None, base_url: str, vendor: str = "openai", language: str = ""):''',
      '''class OpenAITranscription:
    def __init__(self, model: str, api_key: str | None, base_url: str, vendor: str = "openai", language: str = "",
                 custom_words=()):''',
      146, "OpenAI STT custom words")
patch("audio/stt.py",
      '''        self.language = normalize_language(language)
        self.last_ms = 0.0
        self.last_request: dict[str, str] = {}  # form fields of the last call (tests, logs); never the key''',
      '''        self.language = normalize_language(language)
        self.custom_words = [w for w in custom_words if isinstance(w, str) and w.strip()][:100]
        self.last_ms = 0.0
        self.last_request: dict[str, str] = {}  # form fields of the last call (tests, logs); never the key''',
      146, "store custom words")
patch("audio/stt.py",
      '''        data = {"model": self.model, "response_format": "json"}
        if self.language:
            data["language"] = self.language
        return data''',
      '''        data = {"model": self.model, "response_format": "json"}
        if self.language:
            data["language"] = self.language
        if self.custom_words:
            data["prompt"] = "Names and terms that may be spoken: " + ", ".join(self.custom_words)
        return data''',
      146, "custom words as transcription prompt")
patch("audio/stt.py",
      '''    def __init__(self, model: str, api_key: str | None, base_url: str, language: str = ""):
        self.model = (model or "gemini-3.5-flash-lite").removeprefix("models/")''',
      '''    def __init__(self, model: str, api_key: str | None, base_url: str, language: str = "", custom_words=()):
        self.custom_words = [w for w in custom_words if isinstance(w, str) and w.strip()][:100]
        self.model = (model or "gemini-3.5-flash-lite").removeprefix("models/")''',
      146, "Gemini STT custom words")
patch("audio/stt.py",
      '''    @property
    def prompt(self) -> str:
        if not self.language:
            return self._PROMPT
        return f"The speaker uses {language_name(self.language)}. " + self._PROMPT''',
      '''    @property
    def prompt(self) -> str:
        text = self._PROMPT
        if self.custom_words:
            text += " Names and terms that may be spoken: " + ", ".join(self.custom_words) + "."
        if not self.language:
            return text
        return f"The speaker uses {language_name(self.language)}. " + text''',
      146, "Gemini prompt names custom words")
patch("audio/stt.py",
      '''    vendor, model = split_spec(spec)
    language = getattr(config, "stt_language", "")''',
      '''    vendor, model = split_spec(spec)
    language = getattr(config, "stt_language", "")
    custom_words = getattr(config, "stt_custom_words", []) or []''',
      146, "make_stt reads custom words")
patch("audio/stt.py",
      '''        return OpenAITranscription(model, config.api_key(vendor), config.base_url(vendor), vendor, language)''',
      '''        return OpenAITranscription(model, config.api_key(vendor), config.base_url(vendor), vendor, language,
                                   custom_words=custom_words)''',
      146, "make_stt passes custom words (OpenAI)")
patch("audio/stt.py",
      '''        return GeminiTranscription(model, config.api_key("gemini"), config.base_url("gemini"), language)''',
      '''        return GeminiTranscription(model, config.api_key("gemini"), config.base_url("gemini"), language,
                                   custom_words=custom_words)''',
      146, "make_stt passes custom words (Gemini)")

# #1609: optional outbound webhook tool in Live mode (opt-in by env URL)
patch("live/agent.py",
      '''    ToolSpec(
        "task",''',
      '''    ToolSpec(
        "webhook",
        "Notify an external system the user configured (FREEFALL_LIVE_WEBHOOK_URL). "
        "Sends one short event text; refuses when no webhook is configured.",
        {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    ),
    ToolSpec(
        "task",''',
      1609, "Live webhook tool spec")
patch("live/agent.py",
      '''            "task": self.tool_task,
            "draw": self.tool_draw,''',
      '''            "task": self.tool_task,
            "draw": self.tool_draw,
            "webhook": self.tool_webhook,''',
      1609, "Live webhook handler wired")
patch("live/agent.py",
      '''    async def tool_find(self, target: str = "") -> dict:''',
      '''    async def tool_webhook(self, text: str = "") -> dict:
        """POST {event, text} to the user-configured webhook (#1609).
        Opt-in only: no FREEFALL_LIVE_WEBHOOK_URL, no call. https, or http
        to loopback, so the event text is not sent in cleartext off-box."""
        import os
        from urllib.parse import urlsplit

        import httpx

        url = os.environ.get("FREEFALL_LIVE_WEBHOOK_URL", "").strip()
        if not url:
            return {"ok": False, "error": "no webhook configured (FREEFALL_LIVE_WEBHOOK_URL)"}
        parts = urlsplit(url)
        loopback = parts.hostname in ("127.0.0.1", "::1", "localhost")
        if parts.scheme != "https" and not (parts.scheme == "http" and loopback):
            return {"ok": False, "error": "webhook URL must be https (or http to loopback)"}
        if not text.strip():
            return {"ok": False, "error": "webhook needs text"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json={"event": "freefall.live", "text": text[:1000]})
        return {"ok": resp.status_code < 400, "status": resp.status_code}

    async def tool_find(self, target: str = "") -> dict:''',
      1609, "Live webhook tool implementation")

# #1461: http: loopback decider backend
create("decide/http_decider.py", '''"""A typed-decision model over loopback HTTP (`http:` decider, #1461).

Spec: `http:http://127.0.0.1:PORT/path` (loopback only, so questions and
screen state never leave this computer). The server receives
{"questions": [{name, kind, instructions, options, levels}], "text": ...,
"state": {...}} and answers {"answers": [{name, kind, probability | choice |
score}]}. A malformed or incomplete answer set raises MalformedDecision
(fails closed, like the other backends); an unreachable server is an
ordinary decider failure. Text only: frames are never sent.
"""

from __future__ import annotations

import ipaddress
from time import perf_counter
from urllib.parse import urlsplit

from ..providers._http import client
from .base import Answer, MalformedDecision
from .structured import validate


class HttpDecider:
    text_only = True

    def __init__(self, url: str):
        parts = urlsplit(url)
        host = parts.hostname or ""
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = host == "localhost"
        if parts.scheme not in ("http", "https") or not loopback:
            raise ValueError("http: decider URL must be http(s) to a loopback address")
        self.url = url
        self.name = "http:loopback"

    async def decide(self, questions, *, text="", images=(), state=None):
        if not questions:
            return []
        validate(questions)
        if images and not text and not state:
            raise ValueError("http: decider reads text only and got only a screenshot")
        start = perf_counter()
        body = {
            "questions": [
                {"name": q.name, "kind": q.kind, "instructions": q.instructions,
                 "options": q.options, "levels": q.levels}
                for q in questions
            ],
            "text": text,
            "state": state or {},
        }
        response = await client(self.url).post(self.url, json=body, timeout=10)
        if response.status_code >= 400:
            raise MalformedDecision(f"http decider answered HTTP {response.status_code}")
        try:
            rows = response.json()["answers"]
            by_name = {r["name"]: r for r in rows}
            out = []
            for q in questions:
                r = by_name[q.name]
                if q.kind == "predicate":
                    p = float(r["probability"])
                    if not 0.0 <= p <= 1.0:
                        raise ValueError("probability out of range")
                    out.append(Answer(q.name, q.kind, probability=p))
                elif q.kind == "choice":
                    if r["choice"] not in (q.options or []):
                        raise ValueError("choice not an option")
                    out.append(Answer(q.name, q.kind, choice=r["choice"]))
                else:
                    s = float(r["score"])
                    if not 0.0 <= s <= (q.levels or 5) - 1:
                        raise ValueError("score out of range")
                    out.append(Answer(q.name, q.kind, score=s))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise MalformedDecision("http decider sent no usable answers") from None
        ms = (perf_counter() - start) * 1000
        for a in out:
            a.latency_ms, a.backend = ms, self.name
        return out


def create(rest, config):
    url = (rest or "").strip()
    if not url:
        raise ValueError("http: decider needs a loopback URL, e.g. http:http://127.0.0.1:8767/decide")
    return HttpDecider(url)
''', 1461, "http: loopback decider module")
patch("decide/__init__.py",
      '''    "nemotron": "nemotron",
}''',
      '''    "nemotron": "nemotron",
    "http": "http_decider",
}''',
      1461, "register http: decider")

# #132: ask when unsure (risk score just under the threshold)
patch("safety/gate.py",
      '''            elif score >= self.threshold:
                v = Verdict("confirm", f"risk {score:.2f} >= {self.threshold}", score, ms, backend)''',
      '''            elif score >= self.threshold:
                v = Verdict("confirm", f"risk {score:.2f} >= {self.threshold}", score, ms, backend)
            elif score >= self.threshold - 0.15:
                # Ask when unsure (#132): a score just under the threshold is
                # within decider noise of asking; point it at the user
                # instead of clicking on a coin flip.
                v = Verdict("confirm", f"unsure: risk {score:.2f} is close to {self.threshold}", score, ms, backend)''',
      132, "uncertainty band asks")

# #131: confirmation names the target app (check target before send)
patch("server/dispatch.py",
      '''        what = f"{cmd.raw} ({target})" if target else describe_command(cmd)''',
      '''        what = f"{cmd.raw} ({target})" if target else describe_command(cmd)
        if getattr(s, "target_app", None):
            # Check the target before a send/submit (#131): name the app
            # this will land in, next to the action being confirmed.
            what += f" [in {s.target_app}]"''',
      131, "confirmation names target app")

# #73: Live behind a SOCKS proxy failed with a buried error
patch("config.py",
      '''def ws_proxy(url: str) -> bool | None:''',
      '''def socks_proxy_configured() -> str:
    """The SOCKS proxy in the environment, if any (#73). websockets needs
    the optional python-socks package for these; without it the connect
    error is cryptic, so callers can name the real problem."""
    for key in ("ALL_PROXY", "all_proxy", "HTTPS_PROXY", "https_proxy"):
        value = os.environ.get(key, "")
        if value.lower().startswith(("socks5://", "socks5h://", "socks4://")):
            return value
    return ""


def ws_proxy(url: str) -> bool | None:''',
      73, "detect SOCKS proxy environment")
patch("providers/gemini_live.py",
      '''from ..config import ws_proxy''',
      '''from ..config import socks_proxy_configured, ws_proxy''',
      73, "gemini_live imports socks check")
patch("providers/gemini_live.py",
      '''        self._ws_cm = connect(
            url,
            ssl=ssl_ctx,
            additional_headers={"x-goog-api-key": self._key},
            proxy=ws_proxy(url),
        )
        self._ws = await self._ws_cm.__aenter__()''',
      '''        if socks_proxy_configured():
            try:
                import python_socks  # noqa: F401
            except ImportError:
                raise ProviderError(
                    "a SOCKS proxy is configured but python-socks is not installed; "
                    "install python-socks or unset ALL_PROXY/HTTPS_PROXY for Live mode"
                ) from None
        self._ws_cm = connect(
            url,
            ssl=ssl_ctx,
            additional_headers={"x-goog-api-key": self._key},
            proxy=ws_proxy(url),
        )
        self._ws = await self._ws_cm.__aenter__()''',
      73, "name missing python-socks for SOCKS Live")
