# FreeFall for Linux v0.3.0-gui.8 — 140 issue fixes

Audited all 425 open upstream issues (walidboulanouar/freefall). 145 were fixable in our Linux bundle (112 brain + 33 GUI); 140 implemented and tested, 5 skipped with reasons below. The rest are upstream-only (Rust/macOS/Windows), docs, duplicates, or already fixed — see ISSUES-REPORT.md.


---

# GUI changes — v0.3.0-gui.8 (all FIXABLE-GUI rows: 33)

File edited only: `gui/freefall_gui.py`. Design kept (dark sidebar, orange,
Space Grotesk/Inter/JetBrains Mono), dry-run default, consent tick, key never saved.
Also fixed a latent crash: `_run_finished` referenced undefined `actions`.

Test evidence (shared): `python3 -m py_compile` OK; headless Xvfb run with
`FREEFALL_UPSTREAM=AppDir/usr/share/freefall-upstream` and isolated
`XDG_CONFIG_HOME`; logic asserts passed (deep-link parse, queue add, spend add,
say-line capture, local-provider env has no hosted key); screenshots
`website/gui-v8-general.png`, `gui-v8-models.png` (+ voice/safety) visually
checked — no overlap/overflow at 1180×800 after fixing the routine row widths.

| Issue | Title | Exact UI change (before → after) |
|---|---|---|
| #2910 | More models/providers for Live voice | Voice: text-only card → LIVE VOICE + SPEECH card with live-provider selector (gemini-live / openai-realtime / qwen-live / off), saved |
| #2903 | Expose gemini-computer-use in Models | Presets 8 → 13, incl. "Gemini Computer Use" (`gemini-computer-use:`, GEMINI_API_KEY) |
| #2578 | Cloud STT: push-to-talk off, nothing says so | Voice: STT selector (on-device/cloud) + red warning "push-to-talk is OFF until you add a key" shown before use when cloud + no key |
| #2551 | F8/F9 hotkeys instead of stdin confirmation | Confirm/approve lines from client → in-app dialog, Approve (F8) / Deny (F9); Deny stops processes. Listed in Shortcuts |
| #2500 | Screen reader accessibility | Pill/mode controls keyboard-focusable (Tab + Enter/Space, orange focus ring); About: Text −/+ scales command+log; Shortcuts documents it. Partial: Tk has no full AT-SPI labelling |
| #2350 | No way back from "Stopped" | Stop → peach banner "Stopped — press Run to resume" + status pill "Stopped" (screenshot) |
| #2323 | Opt-in confirm when risk decider unavailable | Safety → EXTRA GUARDS checkbox; local-provider real runs then ask confirmation first |
| #2234 | Terminals foreground-only in background mode | Safety checkbox (default on): background mode refused for terminal private apps, banner + log explain |
| #2106 | Simplified Chinese localization | About language picker en/zh-CN/it; STRINGS table drives sidebar nav + status. Partial: page body strings still English |
| #1994 | Italian localization | Same picker/table, Italian nav + status. Partial as above |
| #1896 | Written routines by name | General ROUTINE row: name + Save routine, picker + Run routine; persisted in settings |
| #1220 | Local AI can still send screenshots to OpenAI | `_env_for_brain`: local vendors (fake/ollama/lmstudio/vllm) get all hosted key envs stripped; worker forces `--decider local` for them |
| #1048 | Port 8765 clash (Docker Desktop) | Pre-flight port check before Run: banner "Port 8765 already in use… close it (Docker Desktop also uses 8765)", no second brain started |
| #848 | Wayland capture fails "no frame from compositor" | Capture preflight logs session/Wayland/PipeWire + portal-picker and install/X11 fix steps before the run |
| #793 | First capture no frame exits 0, says nothing | Exit 0 with no session/frame/say lines → banner "No frame was captured" + portal/PipeWire hints in Activity |
| #759 | Cannot pick DeepSeek | "DeepSeek" preset added (`deepseek:`, DEEPSEEK_API_KEY) |
| #420 | Add 0G Private Computer | "0G Private Computer" preset: openai-compatible + base URL https://router-api.0g.ai/v1 auto-filled |
| #169 | Add LLMTR | "LLMTR" preset: openai-compatible + https://llmtr.com/v1 auto-filled |
| #161 | Speak `say` replies on Linux | Voice toggle "Speak replies aloud"; `[client] say:` lines spoken via spd-say/espeak-ng if present, else log hint |
| #160 | Tutor walkthrough one step at a time | Safety Tutor toggle; step lines collected, "Tutor next" button shows one step in banner with remaining count |
| #156 | freefall:// links prefill request | Args parsed: `freefall://run?command=...` and `--command TEXT` prefill (never auto-run); About "Install freefall:// handler" writes ~/.local/share/applications/freefall-gui.desktop with MimeType |
| #153 | One-click diagnostics bundle, secrets removed | "Diagnostics" buttons (General + About) → zip in ~/Downloads: info.json (version/session/desktop/provider/mode/port), redacted activity log, redacted settings |
| #152 | Spend meter + daily budget cap | Models FALLBACK + SPEND card: spend-today meter parsed from brain cost lines, daily cap field; cap reached blocks Run with banner. Persisted per-day |
| #150 | Never-touch apps | Safety comma-list; run refused (banner+log) if private app or command matches. Partial: frame blackout needs upstream client |
| #149 | Spoken replies: first sentence, cut off | TTS speaks first sentence immediately; Stop and new Run kill speech (spd-say -C) |
| #144 | Run receipt | "Receipt" button exports HTML receipt (command/mode/provider/private/started/finished/replies + redacted activity) to ~/Downloads |
| #142 | Queue several requests | "+ Queue" button + "N queued" label; queue runs sequentially after each finish |
| #140 | Run saved routine on schedule | Minutes field + Schedule: in-app timer plus exported systemd user .service/.timer (ExecStart placeholder noted in log) |
| #137 | Fall back to second model on failure/429 | Models fallback-provider field; brain-start failure or 429/rate-limit/provider-error output retries once with fallback |
| #133 | "Undo that" | "Undo that" button: Ctrl+Z via xdotool/ydotool if present, else fills an undo command for review |
| #129 | Copy screen content as table/list/JSON | "Copy as JSON" copies {command, replies, steps} to clipboard. Partial: element-table export needs client output format |
| #128 | Selected text as context | General "SELECTED-TEXT CONTEXT (OPTIONAL)" field appended to the sent command as context |
| #122 | Ask about part of screen (region) | "Ask region": gnome-screenshot -a / scrot -s / grim+slurp → ~/Pictures/freefall-region.png, command prefilled; install hint if no tool. Partial: markup annotation not included |

Skipped: none of the 33. Partials (honest limits, need upstream/client or
full string extraction): #2500 AT-SPI labels, #2106/#1994 body strings,
#150 frame blackout, #129 element table, #122 markup, #140 systemd ExecStart
must be pointed at the installed AppImage.


---

# Changes 1 — brain fixes from triage-1.md (FIXABLE-BRAIN rows)

Patch script: `patches/patch_brain_1.py` (argv[1] = site-packages dir;
idempotent; prints `patched #NNNN ...`; silent skip if pattern absent).

Implemented: 30 of 33. Skipped: 3 (below, with reasons).

| # | Title | Exact change | Test evidence |
|---|---|---|---|
| 2971 | Claude 5 thinking eats 600-token budget | providers/anthropic.py build_payload: claude-5-class models get `thinking: {type: disabled}` and max_tokens +2048 | behavior check: sonnet-5 payload thinking disabled, 2648; sonnet-4 unchanged |
| 2902 | GeminiTranscription thinking/budget | audio/stt.py generationConfig adds `thinkingConfig: {thinkingLevel: minimal}` (maxOutputTokens 256 already present) | patch applied; compile OK |
| 2901 | Gemini open_app/navigate unsupported | providers/gemini_computer_use.py action_to_lines maps both to native `open "…"` lines | check: open_app Firefox → `open "Firefox"`, navigate → `open "https://…"` |
| 2900 | Gemini-only setup disables PTT/decider | cli.py serve_notes: decider falls back to the Gemini planner spec, STT to `gemini:gemini-3.5-flash-lite`, when planner is Gemini with key | patch applied; compile OK |
| 2899 | OpenCode Go needs x-opencode-session | providers/openai_compatible.py headers(): stable per-instance session id header when vendor/base URL contains "opencode" | check: header present and stable across calls |
| 2895 | Reasoning planner returns no content | payload(): glm/reasoning/thinking/-r1/qwq models get max_tokens +2048 | check: glm payload 2648 |
| 2823 | Live scroll coords treated as click targets | live/resolve.py ProviderGrounder.locate accepts only click/double verbs (was all POINTER incl. scroll/inspect/move) | patch applied; compile OK |
| 2798 | Vercel stream error leaves HTTP response open | providers/_http.py sse_json: GeneratorExit at yield closes response via `resp.aclose()` | patch applied; compile OK |
| 2738 | Destructive non-delete not denied | safety/gate.py DENY_TEXT adds shred, wipefs, blkdiscard, luksformat, `chmod -R 000 /`, `chown -R … /`, `dd of=/dev/…`, `> /dev/sd…` | check: 4 destructive commands match DENY_TEXT |
| 2717 | erase X Y W H never frees kept slots | draw.py DrawBudget.check: erase without id decrements kept_anonymous | check: slot freed 1→0 |
| 2715 | copy refused as stale_target | server/dispatch.py READS_ITS_FRAME = {inspect, copy} | check: "copy" in READS_ITS_FRAME |
| 2712 | Local server down shows proxy message | providers/base.py next_step: loopback connect error → "Your local model server is not running…" | check with httpx.ConnectError 127.0.0.1 |
| 2701 | ElevenLabs Scribe STT | audio/stt.py ElevenLabsTranscription (multipart, xi-api-key, /v1/speech-to-text, scribe_v1 default) + make_stt branch + config key env/base URL | check: make_stt returns ElevenLabsTranscription, key recognized |
| 2684 | Non-English Chromium address bar | safety/gate.py ADDRESS_BAR_NAMES adds 10 localized names (de/fr/es/pt/it/nl/ru/ja/ko/zh/hi) | check: German name recognized; "Email address" still not |
| 2630 | MCP listing tasks stops local dry run | mcp/__init__.py Bridge.call: read-only ops (tasks/task_status/observe) no longer close the local session when the app answers | patch applied; compile OK |
| 2620 | Global user instructions (AGENTS.md-like) | app_notes.py: notes under app `*`/`all apps`/`every app` merge into every app's notes (display part is upstream-only) | check: Mail gets global+own; Firefox gets global |
| 2590 | Windows MSI python "not bundled" | cli.py interpreter_line: brain/python without manifest → "bundled with Freefall" | source-level check (Windows path semantics not testable on Linux) |
| 2528 | Cross-loop HTTP pool reuse | providers/_http.py client(): also replace pooled client whose owning loop is closed | patch applied; compile OK |
| 2527 | Gemini retry keeps smaller budget | providers/gemini.py _drop_thinking_for_retry restores +2048 headroom (capped) | check: 600→2648, thinkingConfig dropped |
| 2524 | Late transcription overwrites caption | live/openai.py tracks current input item_id; delta/completed for superseded items dropped | patch applied; compile OK |
| 2513 | Gate silent audio in LiveAgent._audio | live/agent.py: after ~50 silent chunks (~1 s, still sent for endpointing) further silent chunks are dropped until voice returns. Note: uses existing voiced() energy check rather than full EnergyVAD state machine, to avoid breaking turn endpointing | patch applied; compile OK |
| 2511 | bench live counts post-deadline result | bench_live.py: labels read first, deadline re-checked before counting | patch applied; compile OK |
| 2453 | doctor false "No model reachable" | cli.py _local_servers also probes openai-compatible; LOCAL_SERVERS names it | patch applied; compile OK |
| 2399 | Brain aborts on stale element errors | server/dispatch.py RECOVERY_HINTS adds stale_element/element_stale/element_not_found/no_such_element → re-observe next turn | check: recoverable("stale_element: …","background") truthy |
| 2365 | Grok provider | providers/__init__.py grok/xai → openai_compatible; config base https://api.x.ai/v1, XAI_API_KEY. API-key access; subscription OAuth not implemented | check: VENDORS/spec_problem/base_url |
| 2343 | Notes for every app | same mechanism as #2620 (global notes merged in for_app) | check above |
| 2342 | Read-only event stream | server/session.py Session.subscribe_events()/unsubscribe_events(): asyncio.Queue fan-out of every emit; slow subscribers drop, never block. In-process only — a network endpoint needs an auth design upstream | check: emit delivered to subscriber queue |
| 2334 | Text I/O without encoding= | catalog.py/update.py read_text(encoding="utf-8"); cli.py subprocess text with encoding/errors="replace" | patch applied; compile OK |
| 2333 | EnergyVAD chunk-boundary counting | audio/vad.py feed() splits input into 10 ms frames before counting | check: 60 ms tone + 30 ms silence does not open; 120 ms tone opens |
| 2321 | Downloaded speech model only silent fallback | safety/egress.py keep_unnamed_local: uses local_speech.downloaded() model instead of stt="off" when one is downloaded | patch applied; compile OK |

## Skipped (3)

- **#2912** (Brain._finalize/_refocus block live execution when focused
  element unknown): the refocus logic is a safety guard against typing into
  the wrong app (terminal vs target). The triage description doesn't pin
  down a safe relaxation, and weakening it from a text patch risks sending
  keystrokes to the wrong window. Needs upstream repro details.
- **#2539** (typing a space denied in focused Safari web field over MCP):
  the denial is the focused-element-unknown floor — a space presses a
  focused button if focus isn't actually in the field. Allowing it without
  verified focus weakens the safety gate. Skipped on safety grounds.
- **#2389** (Live mode via on-device voice bridge for text/vision models):
  a new STT+planner+TTS live backend is a large feature, not a patch.
  Too large for this batch.

## Test summary

- Copied `downloads/freefall-main-src/src` to `/tmp/testsite1`, ran
  `patch_brain_1.py /tmp/testsite1`: 37 patch lines printed (some issues
  need 2 patches). Second run printed nothing (idempotent).
- `python3 -m compileall` on the whole patched tree: OK.
- Behavior checks with the bundled upstream python
  (PYTHONPATH=/tmp/testsite1): 14 check groups covering 18 issues, all pass
  (#2971, #2901, #2899, #2895, #2738, #2684, #2717, #2715, #2712, #2701,
  #2365, #2620, #2343, #2590 source-level, #2527, #2333, #2399, #2342).


---

# Changes 2 — brain fixes from triage-2 (48 FIXABLE-BRAIN rows)

Patch: `patches/patch_brain_2.py` (81 sub-patches, idempotent: 2nd run applies 0).
Test: fresh copy of `downloads/freefall-main-src/src` at `/tmp/testsite2/freefall`,
`compileall` OK (31 files changed), behavior suite 26/26 PASS (bundled Python).

| # | Title | Exact change | Test evidence |
|---|---|---|---|
| 2301 | CR in planner line rewrites confirmation prompt | commands.py LineParser.feed splits on all LINE_BREAKS; hidden 2nd command becomes own gated line | behavior PASS: raws ['click 1 2','press return'] |
| 2298 | Change gate never reports control-sized change | capture/gate.py local-peak term (48x30 block diff peak>=16) beside mean threshold | behavior PASS: 24x24 square changed=True |
| 2291 | Return blocked by gate after approval | safety/gate.py finalize: confirmed verdict -> allow, never re-blocked | compile; anchor applied |
| 2290 | Confirmation floor misses credentials | safety/gate.py floor() also SENSITIVE_FIELD via readings(split_name) | behavior PASS: Email field floor non-empty |
| 2286 | Remote self-hosted endpoint hidden from disclosure | safety/egress.py base_url_hosts(); session.created provider_hosts | behavior PASS: evil.example disclosed |
| 2275 | Owner token readable in /proc environ | server/__init__.py scrub C environ entry in place before pop (Linux) | compile; anchor applied |
| 2273 | Shift+Delete confirmed only on Windows brain | safety/gate.py delete->forwarddelete by session platform | behavior PASS win confirm / macos None |
| 2269 | Linux run gated/planned as macOS | platforms.py local_platform() returns linux | behavior PASS |
| 2268 | run_task(mode=) changes session mode permanently | server/session.py restore previous mode after plan/instant (non-user) | compile; anchor applied |
| 2252 | camelCase hides risk/sensitive words | decide/local.py risky splits camelCase; gate fast_name_ok split_name readings | behavior PASS deleteButton/sendMessage/apiKey |
| 2251 | Gemini magnitude_in_pixels rescaled as 0-999 | providers/gemini_computer_use.py pixels used as-is, clamped; legacy magnitude denormalized | compile; anchor applied |
| 2194 | chatgpt provider os.getuid on Windows | SKIPPED: already guarded in this source (hasattr getuid); fail-closed ownership is deliberate | verified in source |
| 2131 | Terminal confirmation answer undoes step | brain/loop.py any user input while answering prompt is not takeover (also #1834 focus) | compile; anchor applied |
| 2125 | Azure OpenAI deployments | azure vendor via openai_compatible, api-key header, AZURE_OPENAI_API_KEY, STT azure | behavior PASS api-key header |
| 2124 | Broken npm Codex shadows working install | providers/chatgpt.py probe candidates --version, skip broken, add ChatGPT/Codex.app dirs | compile; anchor applied |
| 2113 | Linux Background prompt asks refused clicks/keys | brain/prompt.py LINUX_BACKGROUND_HINT element-only; session picks by platform | compile; anchor applied |
| 2082 | Instant scroll done on pre-input frame | capture/ring.py no accept on arrival; loop.py captured-time check fail-closed | compile; anchor applied |
| 2051 | open bundle path misleading hint | dispatch.py+session.py open_not_found says use app name only | compile; anchor applied |
| 2049 | TLS error ends task, no retry | providers/base.py ssl.SSLError retryable, cert-verify not | behavior PASS |
| 2048 | Return after type always asks | brain/loop.py plain type keeps client focus report | compile; anchor applied |
| 2034 | Element table reused complete->truncated | elements.py truncated-flag change drops reused table | compile; anchor applied |
| 2033 | Early completion discards answer/question | brain/loop.py record parsed verbs; early-done blocked if say/answer/done parsed | compile; anchor applied |
| 2000 | CLI voice exits leave log/store open | cli.py finally tele.close()+tasks.close() | compile; anchor applied |
| 1982 | Linux Background instant pointer/key refused | instant.py match(mode=) routes to planner on Linux background; session passes mode | behavior PASS |
| 1981 | Background 'nothing ran' after acked action | brain/loop.py wait resets streak, accurate error/stuck_reason; session copy uses it | compile; anchor applied |
| 1955 | Blocking I/O in async functions | server/__init__.py+bench_live.py asyncio.to_thread for IO/subprocess (12 sub-patches) | compile; anchors applied |
| 1949 | Centralize frame freshness/capture-hold | SKIPPED: proposal/refactor, state already Session-owned, no failing behavior; unsafe as string patch | n/a |
| 1931 | SIGTERM kills brain before cleanup | server/__init__.py serve() SIGTERM/SIGINT -> stop event, cancel control, close sessions (5s cap) | compile; anchor applied |
| 1889 | Dry run says Clicked though nothing clicked | brain/loop.py status 'planned, not run (dry-run)', summary Dry-run banner | compile; anchor applied |
| 1838 | Doctor 0.5s probe false Ollama not running | cli.py httpx Timeout connect=0.5 read=5.0 | compile; anchor applied |
| 1834 | Terminal confirm focus (Windows) | act/focus.py WindowsFrontApp (HWND) so refocus/fail-closed works; plus #2131 | compile; anchor applied |
| 1808 | replay prints blank error | cli.py summary or error fallback | compile; anchor applied |
| 1807 | Gemini Live caption drops start | live/gemini.py accumulate inputTranscription chunks, final=whole utterance | compile; anchor applied |
| 1806 | First launch picks gemma3:1b | first_model.py skip gemma3:1b/270m text-only | behavior PASS |
| 1799 | Interactions ignores requires_reconnection | live/interactions.py reconnect handling + step.start JSON args/call_id | compile; anchor applied |
| 1797 | Defender gate misses quoted/sc/display names | safety/gate.py WINDOWS_ASK_TEXT quoted exe/service, sc server, display name | behavior PASS + no false positive |
| 1796 | release_all report failed releases | act/executor.py plan on copy, clear only posted, release_errors, return posted | compile; anchor applied |
| 1791 | write_wav truncates on byte-rate overflow | audio/sources.py validate rate/byte-rate/RIFF size before open | behavior PASS file unchanged |
| 1789 | Planner retries same turn twice (parse 500) | brain/loop.py shared retry budget blip<->reread | compile; anchor applied |
| 1778 | gemini-decision/duplex unknown in disclosure | server/session.py disclose as gemini: (Google) | compile; anchor applied |
| 1768 | Curly quotes in typed text straightened | commands.py _clean quote-aware; curly inside quotes preserved | behavior PASS |
| 1765 | Windows path \n \t become Return/Tab | commands.py _unquote path backslashes literal | behavior PASS path+escape |
| 1763 | Second command same line dropped/typed | commands.py reject trailing second verb (quoted verbs exempt) | behavior PASS |
| 1760 | tasks.sqlite world-readable | tasks/__init__.py chmod 0700 dir/0600 file incl. existing | behavior PASS modes |
| 1758 | Mistyped boolean env silently off | config.py _coerce strip, true/false sets, ConfigError otherwise | behavior PASS |
| 1734 | Gemini Live fallback skipped with models/ | live/__init__.py strip models/ prefix | behavior PASS |
| 1729 | --max-width 7680 no frame 7680x2160 | server/session.py cap 7680x4320, error names size | compile; anchor applied |
| 1727 | claude: vs anthropic: model override | config.py _service alias claude=anthropic | behavior PASS |

Fixed: 46 · Skipped: 2 (#2194 already fixed, #1949 proposal)


---

# Changes 3 — brain fixes from triage-3 + FIXABLE-BRAIN rows of triage-4

Patch script: `patches/patch_brain_3.py` (argv[1] = site-packages dir,
idempotent, prints `patched #NNNN`, skips absent/applied anchors).
Applied to a copy of `downloads/freefall-main-src/src`; second run printed
nothing (fully idempotent); `compileall` clean; 29/29 behavior checks pass
(bundled Python 3.12) plus import checks for every changed module.

All 31 FIXABLE-BRAIN rows implemented; none skipped.

| # | Title (short) | Exact change | Test evidence |
|---|---|---|---|
| 1726 | Background element tree silently coupled to Private | `brain/loop.py` `_turn`: Background turn with no table appends planner feedback (elements=0, plan from screenshot, prefer shortcuts) + prints warning | compile + import; code path inspected |
| 1661 | Action-linked Evidence Selector | `brain/loop.py`: `select_evidence_frames()` — newest + most-changed earlier ring frames, chronological; `_turn` uses it | PASS: ring seqs 1-9, changed 2/7 → selected [2,7,9] |
| 1637 | Brain drops turn command count on stream failure | `brain/loop.py` run(): except path adds `self._turn_commands` to `result.commands` before break | compile + import |
| 1634 | Realtime unconditional response.create | `live/openai.py`: `_response_active/_pending`, `_request_response()` defers while active; `response.created/done` tracked; send_text/send_tool_result use it | PASS: active → only item.create sent, pending set |
| 1611 | bench live audio pacing | `bench_live.py` `stream_audio`: packet sent only at its capture time; short final packet waits proportional duration | compile + import |
| 1609 | Optional outbound webhook tool in Live | `live/agent.py`: `webhook` ToolSpec + handler; opt-in `FREEFALL_LIVE_WEBHOOK_URL`, https or loopback http only, POST `{event,text}` | PASS: tool present in TOOLS; import ok |
| 1594 | Linux brain treats itself as macOS | `platforms.py` `local_platform()` returns `linux` on Linux; `brain/prompt.py` display unit px off macOS | PASS: `local_platform()=="linux"` |
| 1510 | MCP observe has no element table | `server/session.py` observe returns `elements` lines + `elements_truncated` for the frame | compile + import |
| 1461 | http: loopback decider | New `decide/http_decider.py` (loopback-only URL, typed Q/A JSON, MalformedDecision on bad answers, text-only) + registered `http` in `decide/__init__.py` | PASS: non-loopback refused; loopback decider constructs |
| 1235 | bench ping FAILs reasoning models | `cli.py` `_ping` budget 20 → 512 tokens; failure message updated | compile + import |
| 1150 | Instant pt-BR phrases | `instant.py` extra-language tables/hooks + pt-BR scroll/click/tab/zoom/back/forward/reload/new-tab/undo/find (browser-only respected) | PASS: "rolar para baixo" scrolls; "voltar" alt+left in Chrome, refused in Files |
| 1113 | doctor --ping skips Vercel model | `cli.py` `_ping_specs` appends configured `vercel:<model>` when key present | PASS: spec list contains configured Vercel model |
| 1063 | Instant Bangla/Roman Bangla | Same tables: Bangla script + Roman phrases | PASS: "নিচে স্ক্রল করো" scrolls |
| 1052 | Second command silently dropped | `commands.py`: move/double/drag/scroll/wait reject trailing tokens with "own line" reason | PASS: `move 10 20 click 30 40`, `wait 100 click 1 2` Rejected; normal move ok |
| 1017 | Mandarin split before negation | `audio/vad.py` `language` field, 2x hangover for zh/cmn/yue; `audio/voice.py` field + `cli.py` wires `stt_language` | PASS: 600ms silence ends en utterance, not zh |
| 1004 | Instant Hindi/Hinglish | Devanagari + Hinglish phrases | PASS: "neeche scroll karo" scrolls |
| 1000 | doctor All good with no usable model ids | `cli.py` `_local_server_status` counts only nonblank string ids; all-blank → "no usable model ids" | PASS: blank list flagged; 1 usable counted |
| 980 | Proxy change ignored by pooled clients | `providers/_http.py` pool key includes proxy-env fingerprint; changed proxy → new client | PASS: client identity changes after HTTPS_PROXY set (bug found+fixed during test: key must not mutate base_url) |
| 952 | Instant Urdu/Roman Urdu | Urdu script + Roman phrases | PASS: "نیچے اسکرول کرو" scrolls |
| 929 | Instant Simplified Chinese | Chinese phrases incl. 双击/右键点击 | PASS: "向下滚动" scrolls; "双击" count=2 |
| 928 | Refused line stop says only "command failed or denied" | `server/dispatch.py`: stop reason + print + log include refused line and why | compile + import |
| 865 | `open "Google Chrome"wait 1000` one app name | `commands.py` open: quoted name with trailing text rejected, naming the split | PASS: concatenated Rejected; normal open ok |
| 837 | MCP bridge hangs on unresponsive brain | `mcp/__init__.py` `Bridge.call`: `asyncio.timeout` 30s (600s run_task/act) around drain+readline | compile + import |
| 774 | Resume routines without repeating acked steps | `server/routines.py`: per-session progress keyed by request+step count, recorded per acknowledged step, skipped on resume, cleared on finish | compile + import |
| 146 | Custom STT words | `config.py` `stt_custom_words`; OpenAI transcription `prompt` field, Gemini prompt names them; `make_stt` wires both | PASS: form prompt + Gemini prompt contain custom words |
| 136 | Context compaction | `brain/loop.py`: confirmed list >40 folds oldest into one verb-count summary line, keeps last 20 | compile + import |
| 132 | Ask when unsure | `safety/gate.py`: risk within 0.15 under threshold → confirm "unsure: risk … close to …" | PASS: score 0.50 vs 0.6 → confirm unsure |
| 131 | Check target before send | `server/dispatch.py` `ask()`: confirmation summary appends `[in <target_app>]` | compile + import |
| 127 | Rank/trim element list by request | `elements.py` `ElementTable.ranked(request)` (word overlap, enabled, layer); `lines(request=...)`; loop passes task | PASS: "Send message" ranked above "Cancel" for send task |
| 125 | Numbered marks on frame | `elements.py` `marked_frame()` PIL badges at element centres; loop opt-in `FREEFALL_NUMBERED_MARKS=1`, failure-safe | PASS: marked JPEG differs, same dimensions |
| 73 | Live SOCKS proxy buried error | `config.py` `socks_proxy_configured()`; `providers/gemini_live.py` raises clear ProviderError naming missing python-socks | PASS: socks5 env detected |

## Skipped

None of the 31 FIXABLE-BRAIN rows skipped. Notes on scope limits kept
deliberate: #1609 webhook is env-opt-in only (no URL, no call); #125 marks
are env-opt-in; #774 progress is session-scoped (client owns routine files);
#131 adds target naming to confirmations (post-send evidence remains the
existing verify turn).
