"""Brain fixes batch 1 (triage-1.md FIXABLE-BRAIN rows), applied to the
bundled upstream brain at build time. Idempotent text patches; each prints
"patched #NNNN ..." and skips silently if its pattern is absent or already
applied. Drop a patch once upstream ships the fix."""
import sys
from pathlib import Path

site = Path(sys.argv[1]) / "freefall"


def patch(rel, old, new, label):
    p = site / rel
    try:
        s = p.read_text(encoding="utf-8")
    except OSError:
        return
    if old in s and new not in s:
        p.write_text(s.replace(old, new, 1), encoding="utf-8")
        print(f"patched {label}")


# #2971: Claude 5 thinking can eat the whole 600-token turn, returning no
# commands. Disable thinking and add headroom for claude-5-class models.
patch("providers/anthropic.py",
      '    payload = {"model": model, "max_tokens": max_tokens, "messages": convo, "stream": True}',
      '    payload = {"model": model, "max_tokens": max_tokens, "messages": convo, "stream": True}\n'
      '    if "claude-5" in model or any(f"claude-{k}-5" in model for k in ("sonnet", "opus", "haiku")):\n'
      '        # Thinking counts against max_tokens and can leave no room for\n'
      '        # command lines (#2971): turn it off and add headroom.\n'
      '        payload["thinking"] = {"type": "disabled"}\n'
      '        payload["max_tokens"] = max_tokens + 2048',
      "#2971 anthropic claude-5 thinking headroom")

# #2902: GeminiTranscription should minimize thinking and cap output.
patch("audio/stt.py",
      '"generationConfig": {"temperature": 0.0, "maxOutputTokens": 256},',
      '"generationConfig": {"temperature": 0.0, "maxOutputTokens": 256,\n'
      '                             "thinkingConfig": {"thinkingLevel": "minimal"}},',
      "#2902 gemini STT minimal thinking")

# #2901: map Gemini open_app / navigate to the native `open` command.
patch("providers/gemini_computer_use.py",
      '''    detail_parts: list[str] = []
    if action == "long_press":''',
      '''    if action == "navigate" and isinstance(data.get("url"), str) and data["url"].strip():
        return [f"open {quote_arg(data['url'].strip())}"]
    if action == "open_app" and isinstance(data.get("app_name"), str) and data["app_name"].strip():
        return [f"open {quote_arg(data['app_name'].strip())}"]
    detail_parts: list[str] = []
    if action == "long_press":''',
      "#2901 gemini open_app/navigate -> open")

# #2900: Gemini-only setup: fall back STT/decider to the Gemini key instead
# of push-to-talk off / offline decider.
patch("cli.py",
      '''    if not _vendor_has_key(cfg, cfg.decider):
        notes.append(f"safety checker {cfg.decider} has no key, using the offline 'local' checker")
        cfg.decider = "local"''',
      '''    if not _vendor_has_key(cfg, cfg.decider):
        if _key_vendor(cfg.provider) == "gemini" and _vendor_has_key(cfg, cfg.provider):
            notes.append(f"safety checker {cfg.decider} has no key, using {cfg.provider}")
            cfg.decider = cfg.provider
        else:
            notes.append(f"safety checker {cfg.decider} has no key, using the offline 'local' checker")
            cfg.decider = "local"''',
      "#2900 gemini decider fallback")
patch("cli.py",
      '''    if not _vendor_has_key(cfg, cfg.stt):
        # As the checker above: a speech-to-text without its key is never''',
      '''    if (
        not _vendor_has_key(cfg, cfg.stt)
        and _key_vendor(cfg.provider) == "gemini"
        and _vendor_has_key(cfg, cfg.provider)
    ):
        notes.append(f"speech-to-text {cfg.stt} has no key, using gemini:gemini-3.5-flash-lite")
        cfg.stt = "gemini:gemini-3.5-flash-lite"
    if not _vendor_has_key(cfg, cfg.stt):
        # As the checker above: a speech-to-text without its key is never''',
      "#2900 gemini STT fallback")

# #2899: OpenCode Go gateway requires an x-opencode-session header.
patch("providers/openai_compatible.py",
      '''    def headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self._key:
            h["authorization"] = f"Bearer {self._key}"
        return h''',
      '''    def headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self._key:
            h["authorization"] = f"Bearer {self._key}"
        if "opencode" in self.vendor or "opencode" in (self.base_url or ""):
            # OpenCode Go gateway refuses requests without a session id (#2899).
            if not getattr(self, "_opencode_session", ""):
                import uuid

                self._opencode_session = uuid.uuid4().hex
            h["x-opencode-session"] = self._opencode_session
        return h''',
      "#2899 opencode session header")

# #2895: reasoning planners (GLM etc.) can spend the whole budget thinking
# and return no content: give reasoning models headroom.
patch("providers/openai_compatible.py",
      '''    def payload(self, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
        p = build_payload(self.model, messages, images, max_tokens)''',
      '''    def payload(self, messages: list[Message], images: Sequence[Frame], max_tokens: int) -> dict:
        p = build_payload(self.model, messages, images, max_tokens)
        if any(k in self.model.lower() for k in ("glm", "reasoning", "thinking", "-r1", "qwq")):
            # Reasoning tokens count against max_tokens (#2895).
            p["max_tokens"] = max_tokens + 2048''',
      "#2895 reasoning model headroom")

# #2823: Live grounder must accept only click lines as click targets.
patch("live/resolve.py",
      '            if isinstance(p, Command) and p.verb in POINTER and "x" in p.args:',
      '            if isinstance(p, Command) and p.verb in {"click", "double"} and "x" in p.args:',
      "#2823 grounder click-only")

# #2798: close the HTTP response when the consumer abandons the stream
# (e.g. Vercel error raised inside it) instead of leaving it open.
patch("providers/_http.py",
      """            if isinstance(event, dict):
                yield event""",
      """            if isinstance(event, dict):
                try:
                    yield event
                except GeneratorExit:
                    await resp.aclose()
                    raise""",
      "#2798 sse response close on abandon")

# #2528: never hand out a pooled client owned by a closed event loop.
patch("providers/_http.py",
      "        if entry is None or entry[0] is not loop or entry[1].is_closed:",
      "        if entry is None or entry[0] is not loop or entry[0].is_closed() or entry[1].is_closed:",
      "#2528 cross-loop HTTP pool")

# #2738: destructive non-delete commands belong on the deny list.
patch("safety/gate.py",
      r'''    r"(rm\s+-[a-z]*r[a-z]*f|rm\s+-[a-z]*f[a-z]*r|\bsudo\b|\bmkfs\b|\bdd\s+if=|:\(\)\s*\{|"''',
      r'''    r"(rm\s+-[a-z]*r[a-z]*f|rm\s+-[a-z]*f[a-z]*r|\bsudo\b|\bmkfs\b|\bdd\s+if=|:\(\)\s*\{|"
    r"\bshred\b|\bwipefs\b|\bblkdiscard\b|\bluksformat\b|chmod\s+-R\s+0{3,4}\s+/|"
    r"chown\s+-R\s+\S+\s+/(\s|$)|dd\s+.*\bof=/dev/|>\s*/dev/(sd|nvme|hd)|"''',
      "#2738 deny destructive commands")

# #2717: erase X Y W H frees an anonymous kept-drawing slot.
patch("draw.py",
      '''        if verb == "erase":
            if "id" in cmd.args:
                self.kept.discard(cmd.args["id"])
            return None''',
      '''        if verb == "erase":
            if "id" in cmd.args:
                self.kept.discard(cmd.args["id"])
            elif self.kept_anonymous and ("w" in cmd.args or "x" in cmd.args):
                self.kept_anonymous -= 1  # erase X Y W H frees a slot (#2717)
            return None''',
      "#2717 erase frees kept slot")

# #2715: copy reads its own frame like inspect; exempt from stale_target.
patch("server/dispatch.py",
      'READS_ITS_FRAME = frozenset({"inspect"})',
      'READS_ITS_FRAME = frozenset({"inspect", "copy"})  # copy crops its turn frame (#2715)',
      "#2715 copy exempt from stale_target")

# #2712: loopback connect-refused means the local model server is not running.
patch("providers/base.py",
      '''        if _network(e):
            return "Check your connection or proxy, then try again."''',
      '''        if _network(e):
            text = str(e).lower()
            if any(h in text for h in ("127.0.0.1", "localhost", "::1")):
                return "Your local model server is not running. Start it (Ollama, LM Studio, vLLM), then try again."
            return "Check your connection or proxy, then try again."''',
      "#2712 local server not running message")

# #2701: ElevenLabs Scribe speech-to-text provider.
patch("config.py",
      '    "deepgram": ["DEEPGRAM_API_KEY"],',
      '    "deepgram": ["DEEPGRAM_API_KEY"],\n    "elevenlabs": ["ELEVENLABS_API_KEY"],\n    "grok": ["XAI_API_KEY"],\n    "xai": ["XAI_API_KEY"],',
      "#2701/#2365 key envs")
patch("config.py",
      '    "vercel": "https://ai-gateway.vercel.sh/v1",',
      '    "vercel": "https://ai-gateway.vercel.sh/v1",\n    "elevenlabs": "https://api.elevenlabs.io",\n    "grok": "https://api.x.ai/v1",\n    "xai": "https://api.x.ai/v1",',
      "#2701/#2365 base urls")
patch("audio/stt.py",
      'VENDOR_LABELS = {"openai": "OpenAI", "groq": "Groq", "deepseek": "DeepSeek", "gemini": "Gemini"}',
      'VENDOR_LABELS = {"openai": "OpenAI", "groq": "Groq", "deepseek": "DeepSeek", "gemini": "Gemini", "elevenlabs": "ElevenLabs"}',
      "#2701 elevenlabs label")
patch("audio/stt.py",
      '''class SpeechOff(RuntimeError):''',
      '''class ElevenLabsTranscription:
    """ElevenLabs Scribe (not OpenAI-compatible): multipart POST with
    xi-api-key to /v1/speech-to-text (#2701)."""

    def __init__(self, model: str, api_key: str | None, base_url: str, language: str = ""):
        self.model = model or "scribe_v1"
        self.name = f"elevenlabs:{self.model}"
        self._key = api_key
        self.base_url = base_url.rstrip("/")
        self.language = normalize_language(language)
        self.last_ms = 0.0

    @property
    def key_missing(self) -> bool:
        return not self._key

    async def transcribe(self, pcm: bytes, rate: int) -> str:
        if self.key_missing:
            raise MissingSTTKey(self.name)
        data = {"model_id": self.model}
        if self.language:
            data["language_code"] = self.language
        t0 = time.perf_counter()
        resp = await client(self.base_url).post(
            f"{self.base_url}/v1/speech-to-text",
            headers={"xi-api-key": self._key},
            data=data,
            files={"file": ("audio.wav", pcm_to_wav(pcm, rate), "audio/wav")},
            timeout=httpx.Timeout(30.0),
        )
        self.last_ms = (time.perf_counter() - t0) * 1000
        if resp.status_code >= 400:
            raise RuntimeError(f"STT HTTP {resp.status_code}: {_safe_error_text(resp.content, 200)}")
        return (resp.json().get("text") or "").strip()


class SpeechOff(RuntimeError):''',
      "#2701 elevenlabs scribe provider")
patch("audio/stt.py",
      '''    if vendor == "gemini":
        return GeminiTranscription(model, config.api_key("gemini"), config.base_url("gemini"), language)''',
      '''    if vendor == "gemini":
        return GeminiTranscription(model, config.api_key("gemini"), config.base_url("gemini"), language)
    if vendor == "elevenlabs":
        return ElevenLabsTranscription(model, config.api_key("elevenlabs"), config.base_url("elevenlabs"), language)''',
      "#2701 elevenlabs make_stt")

# #2684: localized Chromium address-bar accessible names.
patch("safety/gate.py",
      'ADDRESS_BAR_NAMES = frozenset({"address and search bar", "search or enter address"})',
      '''ADDRESS_BAR_NAMES = frozenset({
    "address and search bar", "search or enter address",
    # Localized Chromium names (#2684), compared lowercase.
    "adress- und suchleiste", "barre d'adresse et de recherche",
    "barra de direcciones y búsqueda", "barra de endereço e pesquisa",
    "barra degli indirizzi e di ricerca", "adres- en zoekbalk",
    "адресная строка и строка поиска", "アドレスバーと検索バー",
    "주소 및 검색창", "地址和搜索栏", "पता और खोज बार",
})''',
      "#2684 localized address bar names")

# #2630: listing tasks (read-only) must not close the local session and stop
# an active local dry run when the app answers.
patch("mcp/__init__.py",
      '''            if "value" in response:
                await self.close()
                return response["value"]''',
      '''            if "value" in response:
                if op not in ("tasks", "task_status", "observe"):
                    await self.close()
                return response["value"]''',
      "#2630 mcp listing keeps local run")

# #2620 + #2343: global notes (app "*" or "all apps") apply in every app,
# merged ahead of per-app notes.
patch("app_notes.py",
      '''        if not name or not app_key(name):
            return None
        try:
            notes = self._read()
        except AppNotesError:
            return None
        key = app_key(name)
        for app, lines in notes.items():
            if app_key(app) == key:
                return app, lines
        return None''',
      '''        try:
            notes = self._read()
        except AppNotesError:
            return None
        global_lines = []
        for app, lines in notes.items():
            if app_key(app) in ("*", "all apps", "every app"):
                global_lines.extend(lines)
        if not name or not app_key(name):
            return ("all apps", global_lines) if global_lines else None
        key = app_key(name)
        for app, lines in notes.items():
            if app_key(app) == key:
                merged = global_lines + [line for line in lines if line not in global_lines]
                return app, merged
        return ("all apps", global_lines) if global_lines else None''',
      "#2620/#2343 global notes for every app")

# #2590: Windows MSI bundled python (brain/python, no manifest) is bundled.
patch("cli.py",
      '''    if p.name == "python" and p.parent.name == "brain" and (p.parent / "manifest.json").exists():
        origin = "bundled in Freefall.app"''',
      '''    if p.name == "python" and p.parent.name == "brain" and (p.parent / "manifest.json").exists():
        origin = "bundled in Freefall.app"
    elif p.name == "python" and p.parent.name == "brain":
        origin = "bundled with Freefall"  # Windows MSI layout (#2590)''',
      "#2590 windows bundled python")

# #2527: retry after dropping thinkingConfig needs the larger budget back
# (the model may now think at its default level).
patch("providers/gemini.py",
      '''    if not str(exc).startswith("HTTP 400 from "):
        return False
    return payload["generationConfig"].pop("thinkingConfig", None) is not None''',
      '''    if not str(exc).startswith("HTTP 400 from "):
        return False
    if payload["generationConfig"].pop("thinkingConfig", None) is None:
        return False
    gen = payload["generationConfig"]
    gen["maxOutputTokens"] = min(gen.get("maxOutputTokens", 0) + THINKING_HEADROOM, MAX_OUTPUT_CAP)
    return True''',
      "#2527 gemini retry budget")

# #2524: a late transcription for the previous utterance must not replace
# the current caption: drop delta/completed for a superseded item id.
patch("live/openai.py",
      '''    async def events(self) -> AsyncIterator[LiveEvent]:
        while True:''',
      '''    async def events(self) -> AsyncIterator[LiveEvent]:
        current_item = None  # input item being transcribed now (#2524)
        while True:''',
      "#2524 caption item tracking")
patch("live/openai.py",
      '''            elif kind == "conversation.item.input_audio_transcription.delta":
                yield LiveEvent("transcript_in", text=ev.get("delta", ""))
            elif kind == "conversation.item.input_audio_transcription.completed":
                yield LiveEvent("transcript_in", text=ev.get("transcript", ""), final=True)
            elif kind == "input_audio_buffer.speech_started":''',
      '''            elif kind == "conversation.item.input_audio_transcription.delta":
                if current_item is None:
                    current_item = ev.get("item_id")
                if ev.get("item_id") in (None, current_item):
                    yield LiveEvent("transcript_in", text=ev.get("delta", ""))
            elif kind == "conversation.item.input_audio_transcription.completed":
                if ev.get("item_id") in (None, current_item):
                    yield LiveEvent("transcript_in", text=ev.get("transcript", ""), final=True)
            elif kind == "input_audio_buffer.speech_started":
                current_item = ev.get("item_id")''',
      "#2524 late transcript dropped")

# #2513: gate long silence in LiveAgent._audio (drop silent chunks after
# ~1 s of silence; first second still sent for endpointing).
patch("live/agent.py",
      '''            self.metrics.audio_s += len(pcm) / 2 / 24000
            if voiced(pcm):
                self.last_voice_t = self.s.clock.now()
            await self.backend.send_audio(pcm, 24000)''',
      '''            self.metrics.audio_s += len(pcm) / 2 / 24000
            if voiced(pcm):
                self.last_voice_t = self.s.clock.now()
                self._silent_chunks = 0
            else:
                self._silent_chunks = getattr(self, "_silent_chunks", 0) + 1
                if self._silent_chunks > 50:  # ~1 s of silence sent already
                    continue
            await self.backend.send_audio(pcm, 24000)''',
      "#2513 live silence gate")

# #2511: bench must not count a result first observed after the deadline.
patch("bench_live.py",
      '''            while time.monotonic() < deadline:
                if guard.tripped:
                    raise GuardTripped(guard.tripped)
                if r.search_done is None and (await self.read_label("result-label")) == EXPECT_SEARCH:
                    r.search_done = s.clock.now()
                if (await self.read_label("opened-label")) == EXPECT_OPEN:''',
      '''            while time.monotonic() < deadline:
                if guard.tripped:
                    raise GuardTripped(guard.tripped)
                search_label = await self.read_label("result-label")
                opened_label = await self.read_label("opened-label")
                if time.monotonic() >= deadline:
                    break  # first observed after the deadline (#2511)
                if r.search_done is None and search_label == EXPECT_SEARCH:
                    r.search_done = s.clock.now()
                if opened_label == EXPECT_OPEN:''',
      "#2511 bench deadline")

# #2453: doctor must probe a keyless openai-compatible planner too.
patch("cli.py",
      '        for vendor in ("ollama", "lmstudio", "vllm"):',
      '        for vendor in ("ollama", "lmstudio", "vllm", "openai-compatible"):',
      "#2453 doctor probes openai-compatible")
patch("cli.py",
      '''LOCAL_SERVERS = {
    "ollama": ("Ollama", "ollama serve"),''',
      '''LOCAL_SERVERS = {
    "openai-compatible": ("your OpenAI-compatible server", "start the server"),
    "ollama": ("Ollama", "ollama serve"),''',
      "#2453 doctor local server name")

# #2399: stale-element client refusals are recoverable: re-observe next turn
# instead of aborting the task.
patch("server/dispatch.py",
      '''    "background_focus":''',
      '''    "stale_element": "that element changed or disappeared. Look at the fresh screenshot and element "
    "table this turn and act on the element as it is now.",
    "element_stale": "that element changed or disappeared. Look at the fresh screenshot and element "
    "table this turn and act on the element as it is now.",
    "element_not_found": "that element is not on screen any more. Use the elements listed this turn.",
    "no_such_element": "that element is not on screen any more. Use the elements listed this turn.",
    "background_focus":''',
      "#2399 stale element recovery")

# #2365: Grok (xAI) as an OpenAI-compatible vendor.
patch("providers/__init__.py",
      '    "openai-compatible": "openai_compatible",',
      '    "openai-compatible": "openai_compatible",\n    "grok": "openai_compatible",\n    "xai": "openai_compatible",',
      "#2365 grok vendor")

# #2342: read-only event stream: in-process subscribers get every emitted
# event (captions/overlays); slow subscribers drop events, never block.
patch("server/session.py",
      '''    async def emit(self, kind, **data):
        if self.ws is not None:''',
      '''    def subscribe_events(self):
        """Read-only event stream (#2342): returns an asyncio.Queue of
        (kind, data) for every emit; unsubscribe with unsubscribe_events."""
        import asyncio as _asyncio

        queue = _asyncio.Queue(maxsize=256)
        subscribers = getattr(self, "_event_subscribers", None)
        if subscribers is None:
            subscribers = self._event_subscribers = []
        subscribers.append(queue)
        return queue

    def unsubscribe_events(self, queue) -> None:
        subscribers = getattr(self, "_event_subscribers", [])
        if queue in subscribers:
            subscribers.remove(queue)

    async def emit(self, kind, **data):
        for queue in list(getattr(self, "_event_subscribers", [])):
            try:
                queue.put_nowait((kind, data))
            except Exception:
                pass  # a slow overlay drops events; the session never waits
        if self.ws is not None:''',
      "#2342 read-only event stream")

# #2334: explicit UTF-8 on text I/O (non-UTF-8 Windows locales).
for rel in ("catalog.py", "update.py"):
    patch(rel, "path.read_text()", 'path.read_text(encoding="utf-8")',
          f"#2334 utf-8 read {rel}")
patch("cli.py",
      "subprocess.run(argv, capture_output=True, text=True, timeout=5)",
      'subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)',
      "#2334 utf-8 subprocess")

# #2333: EnergyVAD counts voiced samples in 10 ms frames so a 60 ms tone in
# a 90 ms chunk is not counted as 90 ms of speech.
patch("audio/vad.py",
      '''        # Count PCM16 samples so fractional milliseconds survive across chunks.
        if not pcm:
            return []''',
      '''        # Count PCM16 samples so fractional milliseconds survive across chunks.
        if not pcm:
            return []
        frame = max(2, self.rate // 100 * 2)  # 10 ms frames (#2333)
        if len(pcm) > frame:
            out: list[VADEvent] = []
            for i in range(0, len(pcm), frame):
                out.extend(self.feed(pcm[i : i + frame], emit_speech=emit_speech))
            return out''',
      "#2333 vad frame-accurate counting")

# #2321: --only-named-hosted should use a downloaded local speech model
# instead of silently turning push-to-talk off.
patch("safety/egress.py",
      '''    if "stt" not in cfg.named and not stt_is_local(cfg.stt, cfg):
        notes.append(
            f"{why}, so push to talk does not send your voice to "
            f"{cfg.stt}: pick a speech model on this computer ({voice_hint}), "
            "or set stt to choose a hosted one"
        )
        cfg.stt = "off"''',
      '''    if "stt" not in cfg.named and not stt_is_local(cfg.stt, cfg):
        from ..audio import local_speech

        downloaded = local_speech.downloaded()
        if downloaded:
            notes.append(f"{why}, so push to talk uses the downloaded speech model {downloaded} on this computer")
            cfg.stt = downloaded
        else:
            notes.append(
                f"{why}, so push to talk does not send your voice to "
                f"{cfg.stt}: pick a speech model on this computer ({voice_hint}), "
                "or set stt to choose a hosted one"
            )
            cfg.stt = "off"''',
      "#2321 downloaded speech model used")
