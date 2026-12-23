"""Local brain fixes, batch 2 (triage-2): idempotent text patches applied
to the bundled upstream brain at build time. Each references its upstream
issue; drop a patch once upstream ships it. Skips absent/applied anchors."""
import sys
from pathlib import Path

site = Path(sys.argv[1]) / "freefall"


def patch(rel, issue, old, new):
    path = site / rel
    if not path.exists():
        return
    s = path.read_text()
    if new in s:
        return  # already applied (new may contain old as a substring)
    if old in s:
        path.write_text(s.replace(old, new, 1))
        print(f"patched #{issue}")


# #2301: CR in a planner line rewrites the confirmation prompt
patch("commands.py", 2301, '''    def feed(self, chunk: str) -> list[Parsed]:
        self.buffer += chunk
        out: list[Parsed] = []
        while "\\n" in self.buffer:
            line, self.buffer = self.buffer.split("\\n", 1)
            out.extend(self._line(line))
        return out''',
'''    def feed(self, chunk: str) -> list[Parsed]:
        self.buffer += chunk
        parts = re.split(r"[\\n\\r\\x03\\x0b\\x0c\\x1c\\x1d\\x1e\\x85\\u2028\\u2029]", self.buffer)
        if len(parts) == 1:
            return []
        *lines, self.buffer = parts
        out: list[Parsed] = []
        for line in lines:
            out.extend(self._line(line))
        return out''')

# #2298: change gate misses control-sized changes (local peak term)
patch("capture/gate.py", 2298, "        changed = score >= self.threshold",
'''        peak = 0
        if self.last_thumb is not None:
            diff = ImageChops.difference(self.last_thumb, th).resize((48, 30), Image.Resampling.BOX)
            peak = diff.getextrema()[1]
        changed = score >= self.threshold or peak >= 16''')

# #2291: an approved line must never be re-blocked by finalize
patch("safety/gate.py", 2291, '''    async def finalize(self, cmd: Command, v: Verdict) -> Verdict:
        """Ask the user for confirmation in command order."""
        v = self.ordered_verdict(cmd, v)''',
'''    async def finalize(self, cmd: Command, v: Verdict) -> Verdict:
        """Ask the user for confirmation in command order."""
        if v.confirmed:
            v.action = "allow"  # the user already said yes to this line; never re-block it
        else:
            v = self.ordered_verdict(cmd, v)''')

# #2290: confirmation floor also covers credential/sensitive fields
patch("safety/gate.py", 2290, '''        if under and risky(under):
            return f"target is {under}"
        for el in SafetyGate._elements(cmd, targets):
            names = element_names(el)
            if any(risky(n) for n in names):''',
'''        def _floor_name(n: str) -> bool:
            return risky(n) or any(SENSITIVE_FIELD.search(r) for r in readings(split_name(n)))

        if under and _floor_name(under):
            return f"target is {under}"
        for el in SafetyGate._elements(cmd, targets):
            names = element_names(el)
            if any(_floor_name(n) for n in names):''')

# #2286: disclose the host a custom base URL actually sends data to
patch("safety/egress.py", 2286,
'SELF_HOSTED = frozenset({"openai-compatible", "ollama", "lmstudio", "vllm", "nemotron"})',
'''SELF_HOSTED = frozenset({"openai-compatible", "ollama", "lmstudio", "vllm", "nemotron"})


def base_url_hosts(cfg: Config) -> dict[str, str]:
    """Host each configured spec actually sends data to, for session.created
    disclosure: a custom base URL must not hide behind a vendor name."""
    hosts: dict[str, str] = {}
    for kind, spec in (
        ("provider", cfg.provider),
        ("decider", cfg.decider),
        ("stt", cfg.stt),
        ("live_provider", cfg.live_provider),
    ):
        try:
            host = urlsplit(cfg.base_url(split_spec(spec)[0])).hostname
        except Exception:
            host = None
        if host:
            hosts[kind] = host
    return hosts''')
patch("server/session.py", 2286, "            provider=self.cfg.provider,",
"            provider=self.cfg.provider,\n            provider_hosts=egress.base_url_hosts(self.cfg),")

# #2275: scrub owner token from /proc/<pid>/environ before popping it
patch("server/__init__.py", 2275, '''def take_owner_token() -> str | None:
    token = os.environ.pop(OWNER_TOKEN_ENV, None)
    return token if token and len(token) >= 32 else None''',
'''def take_owner_token() -> str | None:
    if sys.platform.startswith("linux"):
        try:  # scrub the initial-stack copy /proc/<pid>/environ exposes
            import ctypes

            ptrs = ctypes.cast(
                ctypes.POINTER(ctypes.c_char_p).in_dll(ctypes.CDLL(None), "environ"),
                ctypes.POINTER(ctypes.c_void_p),
            )
            i = 0
            while ptrs[i]:
                entry = ctypes.string_at(ptrs[i])
                if entry.startswith((OWNER_TOKEN_ENV + "=").encode()):
                    ctypes.memset(ptrs[i], 0, len(entry))
                i += 1
        except Exception:
            pass
    token = os.environ.pop(OWNER_TOKEN_ENV, None)
    return token if token and len(token) >= 32 else None''')

# #2273: Shift+Delete confirmed by session platform, not brain platform
patch("safety/gate.py", 2273, "        return {_unside(k) for k in keys}",
'''        keys = {_unside(k) for k in keys}
        if self.platform != "macos" and "delete" in keys:
            keys = (keys - {"delete"}) | {"forwarddelete"}  # Delete is forward-delete off macOS
        return keys''')

# #2269: a Linux run is gated/planned as Linux, not macOS
patch("platforms.py", 2269, '''def local_platform() -> str:
    """The brain's own OS: Windows when it runs there, else macOS."""
    return "windows" if sys.platform == "win32" else "macos"''',
'''def local_platform() -> str:
    """The brain's own OS: Windows or Linux when it runs there, else macOS."""
    if sys.platform == "win32":
        return "windows"
    return "linux" if sys.platform.startswith("linux") else "macos"''')

# #2268: run_task(mode=...) must not change the session mode permanently
patch("server/session.py", 2268,
"        self.job = asyncio.create_task(self.plan(b, t, routine))",
'''        async def _plan_restore():
            try:
                await self.plan(b, t, routine)
            finally:
                if not user and mode is not None:
                    self.mode = previous

        self.job = asyncio.create_task(_plan_restore())''')
patch("server/session.py", 2268, '''    def start_instant(self, text, intent, mode=None, decider=None, user=False):
        """Run an instant command as a task of its own (src/freefall/instant.py)."""
        self.mode = mode or self.mode''',
'''    def start_instant(self, text, intent, mode=None, decider=None, user=False):
        """Run an instant command as a task of its own (src/freefall/instant.py)."""
        previous = self.mode
        self.mode = mode or self.mode''')
patch("server/session.py", 2268,
"        self.job = asyncio.create_task(self.run_instant(t, intent, decider))",
'''        async def _instant_restore():
            try:
                await self.run_instant(t, intent, decider)
            finally:
                if not user and mode is not None:
                    self.mode = previous

        self.job = asyncio.create_task(_instant_restore())''')

# #2252: camelCase names hide risk/sensitive words on the fast path
patch("decide/local.py", 2252, '    n = normalize(text).replace("_", " ")',
'''    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    n = normalize(spaced).replace("_", " ")''')
patch("safety/gate.py", 2252,
"    return not any(SENSITIVE_FIELD.search(r) for r in readings(text))",
"    return not any(SENSITIVE_FIELD.search(r) for r in readings(text) + readings(split_name(text)))")

# #2251: Gemini magnitude_in_pixels is already pixels, not 0-999
patch("providers/gemini_computer_use.py", 2251, '''        raw_mag = data.get("magnitude_in_pixels", data.get("magnitude", DEFAULT_SCROLL_MAGNITUDE))
        try:
            if direction == "down":
                dx, dy = 0, denormalize_magnitude(raw_mag, height)
            elif direction == "up":
                dx, dy = 0, -denormalize_magnitude(raw_mag, height)
            elif direction == "right":
                dx, dy = denormalize_magnitude(raw_mag, width), 0
            elif direction == "left":
                dx, dy = -denormalize_magnitude(raw_mag, width), 0''',
'''        in_pixels = "magnitude_in_pixels" in data
        raw_mag = data.get("magnitude_in_pixels", data.get("magnitude", DEFAULT_SCROLL_MAGNITUDE))

        def mag(axis: int) -> int:
            if not in_pixels:  # legacy `magnitude` is on the 0-999 grid
                return denormalize_magnitude(raw_mag, axis)
            if isinstance(raw_mag, bool) or not isinstance(raw_mag, (int, float)) or not math.isfinite(raw_mag):
                raise ValueError(f"invalid scroll magnitude: {raw_mag!r}")
            return max(1, min(axis, round(abs(float(raw_mag)))))

        try:
            if direction == "down":
                dx, dy = 0, mag(height)
            elif direction == "up":
                dx, dy = 0, -mag(height)
            elif direction == "right":
                dx, dy = mag(width), 0
            elif direction == "left":
                dx, dy = -mag(width), 0''')

# #2194: already fixed upstream in this source (getuid guarded) - no patch.

# #2131/#1834: input while answering a terminal confirmation is not takeover
patch("brain/loop.py", 2131,
"        if reason == ANSWER_KEY and self._answers_prompt(keycode, time.monotonic() if at is None else at):",
'        if reason.startswith("user") and self._answers_prompt(keycode, time.monotonic() if at is None else at):')

# #2125: Azure OpenAI vendor (deployment = model, api-key header)
patch("providers/__init__.py", 2125, '    "chatgpt": "chatgpt",',
'    "azure": "openai_compatible",\n    "chatgpt": "chatgpt",')
patch("config.py", 2125, '    "openai-compatible": ["OPENAI_COMPATIBLE_API_KEY"],',
'    "openai-compatible": ["OPENAI_COMPATIBLE_API_KEY"],\n    "azure": ["AZURE_OPENAI_API_KEY"],')
patch("providers/openai_compatible.py", 2125, '''        if self._key:
            h["authorization"] = f"Bearer {self._key}"''',
'''        if self._key and self.vendor == "azure":
            h["api-key"] = self._key
        elif self._key:
            h["authorization"] = f"Bearer {self._key}"''')
patch("audio/stt.py", 2125, '    if vendor in {"openai", "groq", "openai-compatible"}:',
'    if vendor in {"openai", "groq", "openai-compatible", "azure"}:')
patch("audio/stt.py", 2125,
'            headers={"authorization": f"Bearer {self._key}"} if self._key else {},',
'            headers=({"api-key": self._key} if self.vendor == "azure" else {"authorization": f"Bearer {self._key}"}) if self._key else {},')

# #2124: a broken npm Codex shim must not shadow a working install
patch("providers/chatgpt.py", 2124,
'''    dirs += sorted(glob(str(home / ".nvm/versions/node/*/bin")), reverse=True)
    return dirs''',
'''    dirs += sorted(glob(str(home / ".nvm/versions/node/*/bin")), reverse=True)
    dirs += ["/Applications/ChatGPT.app/Contents/Resources", "/Applications/Codex.app/Contents/Resources"]
    return dirs''')
patch("providers/chatgpt.py", 2124, "    seen: set[str] = set()",
"    seen: set[str] = set()\n    candidates: list[str] = []")
patch("providers/chatgpt.py", 2124, '''        found = trusted_executable(os.path.join(folder, "codex"))
        if found:
            return found
    return None''',
'''        found = trusted_executable(os.path.join(folder, "codex"))
        if found and os.path.realpath(found) not in seen:
            seen.add(os.path.realpath(found))
            candidates.append(found)
    for found in candidates[:6]:  # skip a broken shim (exit 1) for a working install
        r = _run([found, "--version"], timeout=5)
        if r is not None and r.returncode == 0:
            return found
    return candidates[0] if candidates else None''')

# #2113: Linux background prompt = element commands only
patch("brain/prompt.py", 2113, '''    "the front), and keys go to it all the same: never open it again to bring it forward."
)''',
'''    "the front), and keys go to it all the same: never open it again to bring it forward."
)

LINUX_BACKGROUND_HINT = (
    "Mode: background on Linux. The client only accepts element commands: press #N, type #N \\"text\\" and "
    "focus #N, plus open \\"Name\\", say and done. Never write click, move, drag, scroll, press KEY or plain "
    "type \\"text\\": the Linux client refuses pointer and key lines in this mode. If the element you need "
    "is not listed, say so with say and stop."
)''')
patch("server/session.py", 2113, "from ..brain.prompt import BACKGROUND_HINT",
"from ..brain.prompt import BACKGROUND_HINT, LINUX_BACKGROUND_HINT")
patch("server/session.py", 2113, '''        if planning and not self.local and self.mode == "background" and resolve_platform(self.platform) == "macos":
            b.hints.append(BACKGROUND_HINT)''',
'''        if planning and not self.local and self.mode == "background":
            b.hints.append(LINUX_BACKGROUND_HINT if resolve_platform(self.platform) == "linux" else BACKGROUND_HINT)''')

# #2082: never accept a frame as post-input on arrival time alone
patch("capture/ring.py", 2082, '''            now = loop.time()
            end = seen.setdefault(id(f), now) + META_GRACE_S
            if now >= end:
                return True
            # wait_for wakes on a push only: wake it again when the grace ends,
            # or a client that sends no metadata waits out the whole timeout.
            if id(f) not in timers:
                timers[id(f)] = loop.call_at(end, wake, id(f))
            return False''',
'''            # Metadata may still arrive and prove this frame was captured
            # before the input; never accept it on arrival time alone.
            return False''')
patch("brain/loop.py", 2082, '''            cap = f.meta.get("captured")
            if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap >= client_t:
                return True''',
'''            cap = f.meta.get("captured")
            if isinstance(cap, (int, float)) and not isinstance(cap, bool):
                if cap >= client_t:
                    return True
            elif f.meta.get("meta_received"):
                return True  # client sends metadata but no captured time''')

# #2051: app-bundle path hint for open_not_found
patch("server/dispatch.py", 2051, '''    "open_not_found": "no app or folder has that name on this computer. Use the exact app name, or do the job "
    "in an app that is already open.",''',
'''    "open_not_found": "no app or folder has that name on this computer. Use the exact app name, or do the job "
    "in an app that is already open. If you wrote an app bundle path such as "
    '"/System/Applications/TextEdit.app", write only the app name: open "TextEdit".',''')
patch("server/session.py", 2051,
'        "open_not_found": "no app or folder by that name",',
'''        "open_not_found": 'no app or folder by that name; for an app bundle path, use just the app name (open "TextEdit")',''')

# #2049: a TLS error is a retryable blip (bad certificate is not)
patch("providers/base.py", 2049, '''    import httpx

    return isinstance(e, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError))''',
'''    import ssl

    import httpx

    if isinstance(e, ssl.SSLError) and not isinstance(e, ssl.SSLCertVerificationError):
        return True  # a TLS blip retries; a bad certificate will not fix itself
    return isinstance(e, (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError))''')

# #2048: plain type keeps address-bar focus for a following Return
patch("brain/loop.py", 2048, '''        if moves_focus(cmd):
            self._client_stale = True
            if v in ("el_type", "type") and leaves_field_at(a["text"]) >= 0:''',
'''        if moves_focus(cmd):
            # Plain typing stays in the focused field: keep the client's
            # focus report so a following Return still knows e.g. the
            # address bar. Tab/Escape/control or a line break may leave it.
            if not (v == "type" and leaves_field_at(a["text"]) < 0 and not has_line_break(a["text"])):
                self._client_stale = True
            if v in ("el_type", "type") and leaves_field_at(a["text"]) >= 0:''')

# #2034: element table reused after complete -> truncated change
patch("elements.py", 2034, '''            ):
                t.frame_seq = max(t.frame_seq, seq)''',
'''            ):
                if "truncated" in data and (data.get("truncated") is True) != t.truncated:
                    # The list changed shape; the reused table no longer
                    # describes it. Drop it until a full table arrives.
                    self.latest = None
                    self.received += 1
                    self._changed.set()
                    self._replaced.set()
                    return
                t.frame_seq = max(t.frame_seq, seq)''')

# #2033: early completion must not discard a parsed answer/question
patch("brain/loop.py", 2033, "                queue.put_nowait((p, t, assessment, plan))",
'''                self._turn_verbs.add(p.verb)  # parsed, even if dispatch is held for early-done
                queue.put_nowait((p, t, assessment, plan))''')
patch("brain/loop.py", 2033,
"                if p is not None and p >= self.cfg.early_done_threshold:",
'''                if (
                    p is not None
                    and p >= self.cfg.early_done_threshold
                    and not self._turn_verbs & {"say", "answer", "el_answer", "done"}
                ):''')

# #2000: voice exits close the run log and task store
patch("cli.py", 2000, '''        if voice_task:
            voice_task.cancel()
        await aclose_all()''',
'''        if voice_task:
            voice_task.cancel()
        await aclose_all()
        tele.close()
        tasks.close()''')

# #1982: Linux background instant pointer/key commands route to planner
patch("instant.py", 1982, '''def match(
    text: str,
    *,
    last_scroll: tuple[float, int, int] | None = None,
    now: float | None = None,
    platform: str | None = None,
    app: str | None = None,
) -> Intent | None:''',
'''def match(text, *, last_scroll=None, now=None, platform=None, app=None, mode=None):
    intent = _match(text, last_scroll=last_scroll, now=now, platform=platform, app=app)
    if (
        intent is not None
        and mode == "background"
        and resolve_platform(platform) == "linux"
        and intent.kind in ("press", "click", "scroll", "repeat", "type")
    ):
        return None  # Linux Background refuses pointer/key lines; let the planner use element commands
    return intent


def _match(
    text: str,
    *,
    last_scroll: tuple[float, int, int] | None = None,
    now: float | None = None,
    platform: str | None = None,
    app: str | None = None,
) -> Intent | None:''')
patch("server/session.py", 1982,
"                text, last_scroll=self.last_scroll, now=self.clock.now(), platform=self.platform, app=app",
"                text, last_scroll=self.last_scroll, now=self.clock.now(), platform=self.platform, app=app, mode=mode or self.mode")

# #1981: accurate refused-turn reporting; a wait resets the streak
patch("brain/loop.py", 1981, '''        if not acts:
            # A refused line is never recorded as an action, so a planner that
            # keeps writing one (`press win+r` in Background mode) used to burn
            # every turn and end as max_turns with nothing sent (public #1226).
            if self._refused_turn and not self.cfg.guide:
                self._refused_streak += 1
                if self._refused_streak >= REFUSED_TURNS_LIMIT:
                    result.status = "stuck"
                    result.error = f"{REFUSED_STUCK} in {self._refused_streak} turns in a row, so nothing ran"
                    return True
            return False  # a turn without actions (say, wait) neither repeats nor resets''',
'''        if not acts:
            if "wait" in self._turn_verbs:  # a wait breaks the refusal streak
                self._refused_streak = 0
                return False
            # A refused line is never recorded as an action, so a planner that
            # keeps writing one (`press win+r` in Background mode) used to burn
            # every turn and end as max_turns with nothing sent (public #1226).
            if self._refused_turn and not self.cfg.guide:
                self._refused_streak += 1
                if self._refused_streak >= REFUSED_TURNS_LIMIT:
                    result.status = "stuck"
                    ran = self._ran_action or self._drew
                    result.error = f"{REFUSED_STUCK} in {self._refused_streak} turns in a row" + (
                        ", after earlier actions ran" if ran else ", so nothing ran"
                    )
                    result.stuck_reason = (
                        "every planned line was refused for several turns; earlier actions in this task did run"
                        if ran
                        else "every planned line was refused for several turns, so nothing ran"
                    )
                    return True
            return False  # a turn without actions (say) neither repeats nor resets''')
patch("server/session.py", 1981, '''        text = (
            "Stopped: every planned line was refused for several turns, so nothing ran "
            "(for example a system shortcut, which Background and Private mode never send)"
        )''',
'''        text = "Stopped: " + (
            getattr(result, "stuck_reason", "")
            or "every planned line was refused for several turns, so nothing ran "
            "(for example a system shortcut, which Background and Private mode never send)"
        )''')

# #1955: no blocking file I/O / subprocess inside async functions
patch("server/__init__.py", 1955, "    path = socket_path(port)",
"    path = await asyncio.to_thread(socket_path, port)")
patch("server/__init__.py", 1955, '''    async def __aexit__(self, *exc):
        self.path.unlink(missing_ok=True)''',
'''    async def __aexit__(self, *exc):
        await asyncio.to_thread(self.path.unlink, missing_ok=True)''')
patch("server/__init__.py", 1955, '''    tmp = None
    try:
        fd, name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        tmp = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"port": server.sockets[0].getsockname()[1], "token": token}))
        os.replace(tmp, path)
    except BaseException:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        server.close()
        await server.wait_closed()
        raise
    return _WindowsControl(server, path)''',
'''    def _write() -> None:
        fd, name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"port": server.sockets[0].getsockname()[1], "token": token}))
            os.replace(tmp, path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise

    try:
        await asyncio.to_thread(_write)
    except BaseException:
        server.close()
        await server.wait_closed()
        raise
    return _WindowsControl(server, path)''')
patch("bench_live.py", 1955, '''        subprocess.run(["pkill", "-x", "FixtureApp"], check=False)
        await asyncio.sleep(0.5)
        subprocess.run(["open", "-g", "-n", str(self.fixture)], check=True)''',
'''        await asyncio.to_thread(subprocess.run, ["pkill", "-x", "FixtureApp"], check=False)
        await asyncio.sleep(0.5)
        await asyncio.to_thread(subprocess.run, ["open", "-g", "-n", str(self.fixture)], check=True)''')
patch("bench_live.py", 1955,
'        if "no capturable window" in log_path.read_text(encoding="utf-8", errors="replace"):',
'        if "no capturable window" in await asyncio.to_thread(log_path.read_text, encoding="utf-8", errors="replace"):')
patch("bench_live.py", 1955,
'            (self.out_dir / f"frame-{tag}-{i}.jpg").write_bytes(s.ring.newest().jpeg)  # what the model will see',
'            await asyncio.to_thread((self.out_dir / f"frame-{tag}-{i}.jpg").write_bytes, s.ring.newest().jpeg)')
patch("bench_live.py", 1955, '''                (self.out_dir / f"trace-{tag}-{i}.json").write_text(
                    json.dumps(scrub_obj(agent.trace), indent=1, default=lambda o: scrub(str(o))), encoding="utf-8"
                )''',
'''                await asyncio.to_thread(
                    (self.out_dir / f"trace-{tag}-{i}.json").write_text,
                    json.dumps(scrub_obj(agent.trace), indent=1, default=lambda o: scrub(str(o))),
                    encoding="utf-8",
                )''')
patch("bench_live.py", 1955,
'                (self.out_dir / f"guard-{tag}-{i}.json").write_text(json.dumps(guard.log), encoding="utf-8")',
'                await asyncio.to_thread((self.out_dir / f"guard-{tag}-{i}.json").write_text, json.dumps(guard.log), encoding="utf-8")')
patch("bench_live.py", 1955, '''    wav = Path(args.wav) if args.wav else make_wav(REQUEST, out_dir / "request.wav")
    pcm, rate = read_wav(wav)''',
'''    wav = Path(args.wav) if args.wav else await asyncio.to_thread(make_wav, REQUEST, out_dir / "request.wav")
    pcm, rate = await asyncio.to_thread(read_wav, wav)''')
patch("bench_live.py", 1955, '''        subprocess.run(["pkill", "-x", "FixtureApp"], check=False)
        bench.server.close()''',
'''        await asyncio.to_thread(subprocess.run, ["pkill", "-x", "FixtureApp"], check=False)
        bench.server.close()''')
patch("bench_live.py", 1955, '''    out.write_text(
        json.dumps(scrub_obj({"summary": summary(results), "runs": [asdict(r) for r in results]}), indent=1),
        encoding="utf-8",
    )''',
'''    await asyncio.to_thread(
        out.write_text,
        json.dumps(scrub_obj({"summary": summary(results), "runs": [asdict(r) for r in results]}), indent=1),
        encoding="utf-8",
    )''')
patch("bench_live.py", 1955, "        shutil.copy(out, args.json)",
"        await asyncio.to_thread(shutil.copy, out, args.json)")

# #1949: proposal to centralize frame-freshness state - skipped, see changes-2.md.

# #1931: SIGTERM/SIGINT run normal shutdown instead of killing the brain
patch("server/__init__.py", 1931, "import secrets", "import secrets\nimport signal")
patch("server/__init__.py", 1931, '''    async with listen(hub.websocket, host, port, max_size=8 << 20, origins=[None], logger=ws_logger()):
        if sys.platform == "win32":
            control = await _start_windows_control(hub, path)
        else:
            control = await asyncio.start_unix_server(hub.control, path)
        async with control:
            try:
                await asyncio.Future()
            finally:
                # Before the control server closes: it would wait for them.
                await hub.cancel_control()''',
'''    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError):  # Windows: no signal handlers on the loop
            pass
    async with listen(hub.websocket, host, port, max_size=8 << 20, origins=[None], logger=ws_logger()):
        if sys.platform == "win32":
            control = await _start_windows_control(hub, path)
        else:
            control = await asyncio.start_unix_server(hub.control, path)
        async with control:
            try:
                await stop.wait()
            finally:
                for sig in (signal.SIGTERM, signal.SIGINT):
                    try:
                        loop.remove_signal_handler(sig)
                    except (NotImplementedError, RuntimeError):
                        pass
                # Before the control server closes: it would wait for them.
                await hub.cancel_control()
                if hub.sessions:
                    try:
                        async with asyncio.timeout(5):
                            await asyncio.gather(
                                *(s.close() for s in list(hub.sessions)), return_exceptions=True
                            )
                    except TimeoutError:
                        pass''')

# #1889: dry-run steps/summary must not claim clicks happened
patch("brain/loop.py", 1889, '''        status = "ok" if res.error is None else f"error: {res.error}"
        if self.cfg.dry_run and res.events:
            status = "ok, simulated"''',
'''        status = "ok" if res.error is None else f"error: {res.error}"
        if self.cfg.dry_run and res.error is None:
            status = "planned, not run (dry-run)"''')
patch("brain/loop.py", 1889, "        result.turns = turn",
'''        if self.cfg.dry_run and result.summary and not result.summary.startswith("Dry-run"):
            result.summary = f"Dry-run (nothing was clicked, typed or sent): {result.summary}"
        result.turns = turn''')

# #1838: doctor probe: short connect, generous read for large Ollama libs
patch("cli.py", 1838, '''        httpx.AsyncClient(timeout=0.5, trust_env=False, transport=transport) as local_c,
        httpx.AsyncClient(timeout=0.5, transport=transport) as remote_c,''',
'''        httpx.AsyncClient(
            timeout=httpx.Timeout(connect=0.5, read=5.0, write=0.5, pool=0.5), trust_env=False, transport=transport
        ) as local_c,
        httpx.AsyncClient(
            timeout=httpx.Timeout(connect=0.5, read=5.0, write=0.5, pool=0.5), transport=transport
        ) as remote_c,''')

# #1834: Windows front-window tracking so confirm refocus works there
patch("act/focus.py", 1834, '''def make_front_app() -> FrontApp | None:
    return MacFrontApp() if sys.platform == "darwin" else None''',
'''class WindowsFrontApp:
    """Front window via Win32. The identifier is the HWND (as int), not a
    pid: `bring_to_front` only compares it and passes it back to
    `activate`. `bundle_id`/`app_name` are unknown, so `_ask_to_adopt`
    fails closed instead of adopting an unnamed app."""

    def _user32(self):
        import ctypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
        user32.SetForegroundWindow.restype = ctypes.c_bool
        return user32

    def front_pid(self) -> int | None:
        try:
            return int(self._user32().GetForegroundWindow() or 0) or None
        except Exception:
            return None

    def activate(self, pid: int) -> bool:
        try:
            return bool(self._user32().SetForegroundWindow(pid))
        except Exception:
            return False

    def open_app(self, pid: int) -> bool:
        return False

    def bundle_id(self, pid: int) -> str | None:
        return None

    def app_name(self, pid: int) -> str | None:
        return None


def make_front_app() -> FrontApp | None:
    if sys.platform == "darwin":
        return MacFrontApp()
    if sys.platform == "win32":
        return WindowsFrontApp()
    return None''')

# #1808: replay falls back to the error field when summary is empty
patch("cli.py", 1808,
'''            emit(f"[{ev['t']:7.3f}] {ev['status']}: {ev.get('summary', '')}")''',
'''            emit(f"[{ev['t']:7.3f}] {ev['status']}: {ev.get('summary') or ev.get('error') or ''}")''')

# #1807: Gemini Live inputTranscription chunks accumulate to the utterance
patch("live/gemini.py", 1807, '''    async def events(self) -> AsyncIterator[LiveEvent]:
        s = self.session''',
'''    async def events(self) -> AsyncIterator[LiveEvent]:
        s = self.session
        user_tx = ""  # inputTranscription chunks of the current utterance''')
patch("live/gemini.py", 1807, '''                tx = sc.get("inputTranscription")
                if isinstance(tx, dict) and tx.get("text"):
                    yield LiveEvent("transcript_in", text=tx["text"], final=bool(tx.get("finished")))''',
'''                tx = sc.get("inputTranscription")
                if isinstance(tx, dict) and (tx.get("text") or tx.get("finished")):
                    user_tx += tx.get("text") or ""
                    if tx.get("finished"):
                        if user_tx:  # final carries the whole utterance, like other backends
                            yield LiveEvent("transcript_in", text=user_tx, final=True)
                        user_tx = ""
                    elif tx.get("text"):
                        yield LiveEvent("transcript_in", text=tx["text"])''')

# #1806: text-only gemma3 sizes are never a screen-task default
patch("first_model.py", 1806, '''    for name in names:
        if any(h in name.lower() for h in VISION_HINTS):
            return name''',
'''    for name in names:
        low = name.lower()
        if low.startswith("gemma3:") and any(s in low for s in (":1b", ":270m")):
            continue  # text-only sizes: no screen input, never a screen-task default
        if any(h in low for h in VISION_HINTS):
            return name''')

# #1799: interactions reconnection + step.start tool args
patch("live/interactions.py", 1799, '''            for ev in batch:
                for out in self._map(ev, sources):''',
'''            for ev in batch:
                if ev.get("event_type") == "interaction.requires_reconnection":
                    self.interaction_id = ev.get("interaction_id") or ev.get("id") or self.interaction_id
                    if not await self._reconnect():
                        yield LiveEvent("error", text="Gemini Live reconnection failed")
                        yield LiveEvent("closed")
                        return
                    continue
                for out in self._map(ev, sources):''')
patch("live/interactions.py", 1799, '''        if kind == "step.start":
            step = ev.get("step") or {}
            if step.get("type") == "function_call":
                return [
                    LiveEvent(
                        "tool_call",
                        call_id=str(step.get("id", "")),
                        name=step.get("name", ""),
                        args=step.get("arguments") or {},
                    )
                ]
            return []''',
'''        if kind == "step.start":
            step = ev.get("step") or {}
            if step.get("type") == "function_call":
                args = step.get("arguments") or step.get("args") or {}
                if isinstance(args, str):  # like function_call: arguments may be JSON text
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {"_raw": args}
                return [
                    LiveEvent(
                        "tool_call",
                        call_id=str(step.get("call_id") or step.get("id") or ""),
                        name=step.get("name", ""),
                        args=args if isinstance(args, dict) else {"_raw": args},
                    )
                ]
            return []''')

# #1797: Defender gate catches quoted/sc-server/display-name forms
patch("safety/gate.py", 1797, r'''WINDOWS_ASK_TEXT = re.compile(
    r"\b(?:set|add)-mppreference\b"
    r"|\breg(?:\.exe)?\s++add\b[^;&|\r\n]*windows\s*+defender"
    r"|\b(?:set|new)-itemproperty\b[^;&|\r\n]*windows\s*+defender"
    r"|\bmsft_mppreference\b"
    r"|\bsc(?:\.exe)?\s++(?:stop|config|delete)\s++windefend\b"
    r"|\b(?:stop|set|suspend)-service\b[^;&|\r\n]*\bwindefend\b"
    r"|\bnet(?:\.exe)?\s++stop\s++windefend\b",
    re.I,
)''',
r'''WINDOWS_ASK_TEXT = re.compile(
    r"\b(?:set|add)-mppreference\b"
    r"|\breg(?:\.exe)?\s++add\b[^;&|\r\n]*windows\s*+defender"
    r"|\b(?:set|new)-itemproperty\b[^;&|\r\n]*windows\s*+defender"
    r"|\bmsft_mppreference\b"
    # Quoted exe path ("C:\...\sc.exe"), sc server target (sc \\HOST stop ...),
    # quoted service name, and the display name (Windows Defender ... Service).
    r"|\bsc(?:\.exe)?[\"']?\s++(?:\\\\[^\s\"']+\s++)?(?:stop|config|delete)\s++[\"']?(?:windefend\b|windows\s++defender\b)"
    r"|\b(?:stop|set|suspend)-service\b[^;&|\r\n]*(?:\bwindefend\b|windows\s++defender\b)"
    r"|\bnet(?:\.exe)?[\"']?\s++stop\s++[\"']?(?:windefend\b|windows\s++defender\b)",
    re.I,
)''')

# #1796: release_all reports failed releases and keeps them held
patch("act/executor.py", 1796, '''        back = self.pressed_at if self.held.button else None
        self.pressed_at = None
        evs = release_all(self.held)
        if back is not None:
            x, y = back
            evs = [OSEvent("mouse_drag", x, y, button=evs[0].button)] + [
                OSEvent("mouse_up", x, y, button=e.button) if e.kind == "mouse_up" else e for e in evs
            ]
            self.pointer = back
        for ev in evs:
            try:
                self.backend.post(ev)
            except Exception:
                pass
        return evs''',
'''        back = self.pressed_at if self.held.button else None
        evs = release_all(deepcopy(self.held))
        if back is not None:
            x, y = back
            evs = [OSEvent("mouse_drag", x, y, button=evs[0].button)] + [
                OSEvent("mouse_up", x, y, button=e.button) if e.kind == "mouse_up" else e for e in evs
            ]
        posted, failed = [], []
        for ev in evs:
            try:
                self.backend.post(ev)
            except Exception as exc:  # report it, keep it held, try the rest
                failed.append(f"{ev.describe()}: {type(exc).__name__}: {exc}")
                continue
            posted.append(ev)
            if ev.kind == "mouse_up":
                self.held.button = None
                self.pressed_at = None
                if back is not None:
                    self.pointer = back
            elif ev.kind == "key_up" and ev.key in self.held.keys:
                self.held.keys.remove(ev.key)
        self.release_errors = failed
        return posted''')

# #1791: write_wav validates before truncating an existing recording
patch("audio/sources.py", 1791, '''def write_wav(path: str | Path, pcm: bytes, rate: int) -> None:
    if rate <= 0:
        raise ValueError("WAV sample rate must be positive")
    if len(pcm) % 2:
        raise ValueError("PCM16 audio must contain whole samples")''',
'''def write_wav(path: str | Path, pcm: bytes, rate: int) -> None:
    if not isinstance(rate, int) or isinstance(rate, bool) or rate <= 0:
        raise ValueError("WAV sample rate must be positive")
    if rate > 0xFFFFFFFF // 2:  # byte rate (rate * 2, mono PCM16) is a uint32
        raise ValueError("WAV sample rate too large: byte rate would overflow")
    if len(pcm) % 2:
        raise ValueError("PCM16 audio must contain whole samples")
    if len(pcm) > 0xFFFFFFFF - 36:  # RIFF chunk size is a uint32
        raise ValueError("PCM16 audio too large for a WAV file")''')

# #1789: one retry budget per turn across blip + parse-error paths
patch("brain/loop.py", 1789,
"                if unreadable and not reread and self._turn_commands == 0 and not self.killswitch.stopped:",
"                if unreadable and not reread and not blip_retried and self._turn_commands == 0 and not self.killswitch.stopped:")
patch("brain/loop.py", 1789,
"                if wait is not None and not blip_retried and self._turn_commands == 0 and not self.killswitch.stopped:",
"                if wait is not None and not blip_retried and not reread and self._turn_commands == 0 and not self.killswitch.stopped:")

# #1778: gemini-decision/gemini-duplex disclose as Google, not unknown
patch("server/session.py", 1778, "            decider=self.cfg.decider,",
'''            decider=("gemini" + self.cfg.decider[len("gemini-decision"):] if self.cfg.decider == "gemini-decision" or self.cfg.decider.startswith("gemini-decision:") else self.cfg.decider),''')
patch("server/session.py", 1778,
'        await self.emit("live.state", on=True, provider=backend.name, fps=backend.max_fps, audio_rate=24000)',
'''        await self.emit("live.state", on=True, provider=("gemini" + backend.name[len("gemini-duplex"):] if backend.name == "gemini-duplex" or backend.name.startswith("gemini-duplex:") else backend.name), fps=backend.max_fps, audio_rate=24000)''')

# #1768: curly quotes inside typed text stay curly
patch("commands.py", 1768, '''def _clean(line: str) -> str:
    s = line.translate(_SMART).strip()''',
'''def _clean(line: str) -> str:
    out, quote, escaped = [], None, False
    for ch in line:
        if quote is not None:
            if escaped:
                escaped = False
            elif ch == "\\\\" and quote in "\\"'":
                escaped = True
            elif ch == quote or (quote == "“" and ch == "”") or (quote == "‘" and ch == "’"):
                out.append('"' if quote in "“”" else "'" if quote in "‘’" else quote)
                quote = None
                continue
            out.append(ch)
        elif ch in "\\"'":
            quote = ch
            out.append(ch)
        elif ch in "“„":
            quote = "“"
            out.append('"')
        elif ch == "‘":
            quote = "‘"
            out.append("'")
        elif ch in "”’":
            out.append('"' if ch == "”" else "'")
        else:
            out.append(ch)
    s = "".join(out).strip()''')

# #1765: Windows path backslashes are separators, not \n / \t escapes
patch("commands.py", 1765, '''        s = s[1:-1]
        out, i = [], 0
        while i < len(s):
            ch = s[i]
            if ch == "\\\\" and i + 1 < len(s):''',
r'''        s = s[1:-1]
        literal = set()
        for m in re.finditer(r"(?:[A-Za-z]:|\\[\w .()\-+$~#,;=@\[\]{}]+|\.{1,2})(?:\\[\w .()\-+$~#,;=@\[\]{}]+)+", s):
            literal.update(i for i in range(m.start(), m.end()) if s[i] == "\\" and s[i-1:i] != "\\")
        out, i = [], 0
        while i < len(s):
            ch = s[i]
            if ch == "\\" and i in literal and i + 1 < len(s) and s[i+1] in "nt":
                out.append("\\")
                i += 1
                continue
            if ch == "\\" and i + 1 < len(s):''')

# #1763: a second command on one line is rejected, not dropped/typed
patch("commands.py", 1763,
'''    if verb == "focus" or (verb in {"press", "click", "type", "point"} and rest.startswith("#")):''',
r'''    _outside = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', rest)
    _verbs = "|".join(sorted(VERBS | set(VERB_ALIASES), key=len, reverse=True))
    if re.search(rf'(?:[\d"\']\s+|;\s*)(?:{_verbs})\b', _outside) or (
        verb in {"press", "hold", "release"}
        and len(rest.split()) > (2 if rest.lower().startswith("mouse") else 1)
        and "+" not in rest
    ):
        return bad("one command per line: put the second command on its own line")
    if verb == "focus" or (verb in {"press", "click", "type", "point"} and rest.startswith("#")):''')

# #1760: tasks.sqlite 0600 in a 0700 folder, also when they already exist
patch("tasks/__init__.py", 1760, "import sqlite3\nimport time",
"import os\nimport sqlite3\nimport time")
patch("tasks/__init__.py", 1760, '''        if not in_memory:
            # Private like the brain's control socket, which shares this folder.
            Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)''',
'''        if not in_memory:
            # Private like the brain's control socket, which shares this folder.
            parent = Path(path).parent
            parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                if parent.name not in ("", ".", ".."):
                    parent.chmod(0o700)
                fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
                os.close(fd)
                Path(path).chmod(0o600)
            except OSError:
                pass  # e.g. Windows ACLs; opening the store must not fail here''')

# #1758: a mistyped boolean env value errors instead of silently off
patch("config.py", 1758, '''    if isinstance(current, bool):
        return raw.lower() in {"1", "true", "yes", "on"}''',
'''    if isinstance(current, bool):
        value = raw.strip().lower()
        if value in {"1", "true", "yes", "on"}:
            return True
        if value in {"0", "false", "no", "off"}:
            return False
        raise ConfigError(f"{env or 'value'} must be true or false, got {raw!r}")''')

# #1734: models/ prefix stripped before Gemini Live fallback lookup
patch("live/__init__.py", 1734, '''def fallbacks(spec: str | None) -> tuple[str, ...]:
    """Specs to try, in order, after `spec` fails to connect."""
    vendor, model = split_spec(spec or DEFAULT_LIVE)
    return FALLBACKS.get((LIVE_VENDORS.get(vendor, ""), model), ())''',
'''def fallbacks(spec: str | None) -> tuple[str, ...]:
    """Specs to try, in order, after `spec` fails to connect."""
    vendor, model = split_spec(spec or DEFAULT_LIVE)
    model = model.removeprefix("models/")  # gemini-live:models/gemini-live-1
    return FALLBACKS.get((LIVE_VENDORS.get(vendor, ""), model), ())''')

# #1729: 7680-wide frames fit under the pixel cap, error says the size
patch("server/session.py", 1729, '''                if im.width * im.height > 16000000:
                    raise ValueError("frame too large")''',
'''                if im.width * im.height > 7680 * 4320:
                    raise ValueError(f"frame too large: {im.width}x{im.height} exceeds {7680 * 4320} pixels")''')

# #1727: claude: and anthropic: are the same service for app override
patch("config.py", 1727, '''    if vendor in ROUTING_VENDORS:
        company, sep, _ = rest.partition("/")
        return (vendor, company.strip().lower() if sep else rest.strip().lower())
    return (vendor,)''',
'''    aliases = {"claude": "anthropic"}
    if vendor in ROUTING_VENDORS:
        company, sep, _ = rest.partition("/")
        company = (company if sep else rest).strip().lower()
        return (vendor, aliases.get(company, company))
    return (aliases.get(vendor, vendor),)''')
