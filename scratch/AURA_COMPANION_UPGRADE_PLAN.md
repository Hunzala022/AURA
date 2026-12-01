# AURA 1.0 — Companion Upgrade Build Plan (watched live)

Status: **IN PROGRESS** — updated as work lands. Goal ref: `goal-c9ab8dc6-f5ec-44a6-bf87-ed08316e4d7c`
Stack verified live: daemon :8765 ✅ · brain :8080 ✅ · frontend :5173 ✅ · AURA browser CDP :9222 ✅

## Priority order (dependency-driven, nothing else disturbed)

**P0 — Stack live** ✅ done
- Restored llama-server (4B + DFlash drafter, 32K cache-reuse 256), Vite frontend, callback daemon, AURA automation browser.

**P0.5 — Deep research COMPLETE (2 subagents, measured on this machine + primary-source verified)**
- **Vision verdict:** PRIMARY = UIA enumerated controls + cached rects + coordinate-native SendInput (3–15ms probes → labeled click <100ms). OCR (RapidOCR already installed, CPU-only) = FALLBACK ONLY — measured 1.1–1.3s per cropped region, 2.4s full-screen, so never per-action. Tiny VLM (Cactus Mirage, verified: 51.3M/21.6MB, Windows-native, box-returning, Phase-B only, telemetry default-on → set CACTUS_TELEMETRY=0) gated behind a latency/recall spike. NO installs for Phase A.
- **Two-tier brain verdict:** not both-on-GPU (weights 8.3GB > 5.8GB usable). Feasible: 4B hot (:8080) + 9B deep (:8081) as a SECOND llama-server, CPU-only or swap, SERIALIZED, -c 4096–8192, no external draft, watchdog. The 730MB "9B-DFlash" is actually a **1.3B draft** (verified GGUF) — not a deep brain. The real deep brain is the already-on-disk **Qwen3.5-9B-MTP-SWE-Agent-UD-IQ4_XS (9.2B, 5.5GB)**. Deterministic ~2ms router in propose()/control_plane; phased shadow→additive, never disturbs the hot 4B. **NO downloads.**
- **New-model reality (2026):** Qwen3.5-4B is already the top-ranked 4B of 2026; Inkling 2 Mini (frontier-tier small) needs 32GB — roadmap target, not this laptop.

**P1 — Preference / Habit memory (ask-once-then-remember)** ✅ DONE & LIVE-VERIFIED
* New `core/preferences.py`: encrypted (Fernet) habit store in `aura_preferences.db` (values encrypted at rest; ids plaintext — same convention as memory.py). Ask-once semantics via `ask_once(key, question)` — returns the question exactly once, then resolves from memory forever.
* Consultation: `direct_web_message_plan` resolves the canonical contact name from the store (verified: "hunzala" → "Hunzala Jazz" used as the recipient control name, not a loose paraphrase — the exact fix for the Chrome-address-bar fabrication). `control_plane` injects `facts_for_prompt()` into planner context before the model runs.
* Auto-learn: `_learn_from_step()` records habits ONLY from VERIFIED steps — web send/open → app_mode=web, desktop send/open → app_mode=desktop, verified message → canonical contact. Failures never teach (no hallucinated habits). LIVE-verified: "open whatsapp" → COMPLETED, store learned `whatsapp→web`.
* RPC: `set_preference`/`get_preferences` added to ApplicationService + strict ApplicationAPI schemas + daemon. LIVE-verified round-trip (set → get) over /api/rpc.
* Tests: `tests/test_preferences.py` (8 tests: roundtrip, encryption-at-rest, app-mode habits, contact resolution, ask-once, facts relevance, delete, corrupt-fail-closed). Full suite 184 green.

**P2 — read_ui_tree: numbered UIA controls + rects + ids** ✅ DONE (unit + live-verified)
* Shared `_iter_visible_controls(win, max_depth)` yields every visible, non-zero-size control as `(index, child, rect)` in tree order with smart pruning (offscreen/hidden skipped) — the same numbering used at click time.
* Output per line: `#N [ControlType] 'Name' Id:<auto> rect:left,top,right,bottom enabled/disabled` — exact physical pixels (per-monitor DPI aware).
* Bounded: default 200 nodes / depth 4, optional `max_nodes`/`max_depth` params (schema `extra='forbid'` respects them). One retry on empty walk (window mid-render). Automated "click the #N" → `click_ui_element(element_index=N)`.
* Tested: 5 unit tests (numbering/rects/ids/pruning/truncation/all-offscreen/tab-index) + live Notepad tree read.

**P3 — type_in_window: Unicode-safe clipboard-paste** ✅ DONE (unit + live-verified)
* Path 1 ValuePattern.SetValue (insta, verifiable, zero clipboard side-effects) with readback proof; Path 2 for Chrome/terminals/WinUI where SetValue silently fails: snapshot user clipboard (ctypes, format-aware) → `SetClipboardText` (Unicode-safe) → `^v` → poll UIA ~0.9s for the text to land → **restore the user's original clipboard in a finally block** → truthful pass/fail. Never fabricates success.
* 2 unit tests (paste lands + restores; not-landed reports failure and still restores) + live Notepad (Path 1).

**P4 — click_at_coordinates: SendInput actuator** ✅ DONE (unit + live-verified)
* `_send_mouse_click(x, y, button=left/right, move_only)` via ctypes `SendInput`, MOUSEEVENTF_ABSOLUTE normalized 0–65535 across the **virtual desktop** (SM_X/Y/CX/CYVIRTUALSCREEN), DPI-correct since the process is per-monitor aware. Move → down → up; optional move-only.
* Registered: `TOOL_REGISTRY`, tools.py schema (`x y`, optional button), policy LOW (reversible), verification tuple-check, intent_contract `click`/`type`/`read_ui_tree` operations.
* Tested: 4 unit tests (validation, absolute normalization 960,540→32767, multi-monitor virtual-origin, move-only) + **live pointer moved to (960,540), cursor readback (959,539) = MATCH**.

**P5 — Reflex router (skip LLM for common verbs)** ✅ DONE (unit + live-verified)
* New `core/reflex_router.py`, wired into `propose()` after the browser/web short-circuits, before any model call. Handlers: open native APP, read tree of APP, type TEXT in APP (Roman-Urdu `notepad mein salam likho` + English + quoted), click ELEMENT in APP.
* Click reflex resolves the described element to its **real on-screen center** via passive (non-focus-stealing) UIA read (`_find_window(activate=False)` + `_iter_visible_controls` + stopword/token matching) and emits `click_at_coordinates(x,y)`. Unresolvable → returns None (defers to the model; never invents a target).
* Never shadows browser/web targets; verification is never skipped (type self-verifies via P3; click is a truthful actuator send).
* Tested: 9 unit tests + live resolution (File→(108,136), "the File menu"→same, reflex emits click plan).

**P6 — Two-tier brain on 6 GB (no new downloads — verified)** ✅ DONE (unit-tested; live 9B load staged for P10)
* New `core/deep_tier.py`: deterministic `route_tier()` (~2ms pure Python; length / step-connectors / numbered-list / clause-density / tool-domain fan-out / deep-intent keywords / deadline signals; threshold 6). Simple commands → `hot`; clearly complex multi-step → `deep`. Telemetry via `record_decision()` (shadow-mode tuning).
* Deep tier = SECOND llama-server on **:8081**, **CPU-only (`-ngl 0`) `-c 4096`** so it never spills VRAM or displaces the hot 4B; on-demand `ensure_deep_server()` with a **RAM watchdog** (`AURA_DEEP_MIN_RAM_GB=6`), binary/model/shape checks, health probe, warm-keep TTL (`AURA_DEEP_KEEP_SECONDS=600`), `stop_deep_server()` on daemon shutdown.
* **Serialization**: `set_hot_active()` marks hot generation in `_model_request`; `deep_infer` refuses to start while hot (or another deep) is generating → deep **never overlaps** the 4B. Additive call `plan_with_deep()` = disabled→None, router hot→None, any deep error→None (falls back to hot; never blocks/breaks the working 4B).
* Phar: **shadow by default** (`AURA_DEEP_TIER` unset = router logs decisions, all plans still hot). Additive with `AURA_DEEP_TIER=1`.
* RPC `deep_tier_status` (URL, model_ok, free_ram, available, reason) wired into ApplicationService + strict API schema; daemon shutdown tears down the 9B.
* Tests: 15 unit tests (router classification EN+Roman-Urdu, disabled/hot/fail-back paths, serialization, RAM gate, missing-binary gate, launch-command flags, status shape). **Live 9B load deferred to P10** — current RAM ~2.6GB free; loading 5.5GB now risks page-file thrash (research scenario (b) requires closing apps/freeing RAM first).

**P7 — Vision / screen-operating loop Phase A (UIA + OCR, no new installs)** ✅ DONE (unit-tested)
* `vision_locate_element` accessibility path now returns the control's **physical rect + center** (`rect` + `screen_x/y`) so a described element resolves straight to real coordinates for `click_at_coordinates` — read-only, no screenshot, no focus theft.
* OCR fallback now serves **cached** results per (description, region) with a 2s TTL — repeated locate calls skip the ~1.1-1.3s CPU OCR pass (research-measured cost).
* Tier order preserved: UIA → (crop) OCR(cached) → template → VLM(off by default). 2 new unit tests (accessibility rect/coords; OCR cache hit). Full `test_vision` green.
* Phase B (Cactus Mirage VLM spike) explicitly NOT shipped — research verdict: gated behind a latency/recall go/no-go spike; current UIA+OCR baseline is the right primary.

**P8 — Audit verified fixes** (batch: P1 done earlier → P8 rest done)
- browser_agent `Path` import bug — FIX (P1 batch)
- policy `is_scratch_path` precision — FIX (P1 batch)
- daemon `X-AURA-Token` opt-in enforcement — FIX (P1 batch)
- sandbox DoS caps (range/string/list bombs) — FIX (P1 batch) + regression tests
- TTS unification in-process + warm preload — DONE & LIVE-VERIFIED (P1 batch)
- **Hybrid RAG retrieval** ✅: both `MemoryManager` (Chroma) and `EncryptedMemoryManager` blend dense vector sim + deterministic lexical overlap (0.7/0.3, 0.5/0.5 for short queries). Exact contact/name matches (e.g. "hunzala jazz") now rank even when embedding sim is weak. Test: `test_hybrid_exact_name_ranking`. Memory suite green.
- **Real step streaming** ✅: new `ApplicationService.task_detail()` + enriched `task_status` RPC now returns the REAL execution-trace steps (step/tool/agent/verified/output) and `current_step`; `RealAuraBackendAdapter.task_status` maps them into live frontend `TaskStep`s (description/toolName/status/observation + specialist role from agent). The UI now shows the actual pipeline steps streaming, not "Decompose and route instruction" placeholders. Frontend `tsc --noEmit` clean.

**P9 — Real-time voice feel (non-interactive parts done; live barge-in/wake-word when user ready)** ✅ done
* New `core/sapi_fallback.py`: Windows system-voice (Microsoft Zira/David) synthesis, zero new deps, drives PowerShell via `-EncodedCommand` + UTF-8 temp text file (no shell-quoting issues, Roman-Urdu/quotes safe). LIVE-VERIFIED: real 22kHz/16-bit WAV in ~2.8s.
* `/api/tts` now falls back to SAPI if the neural Kokoro path ever fails → TTS never hard-fails.
* New **`/api/cue`** awake/listening cue endpoint (awake / listening / ready / yes) → short system-voice WAV the UI can play when AURA returns to idle, giving a live feel without a mic session (barge-in/wake-word still deferred — needs the mic session).
* 3 unit tests (WAV validity + encoded-command + text fidelity; non-Windows/empty → None).**
* Deterministic layer before the LLM: `type …`, `click …`(via numbered rects + P4), `open X` (existing direct_browser_plan), WhatsApp send (existing). Zero plan-model latency on the 20% of repeated commands; verification NEVER skipped.

**P6 — Two-tier brain on 6 GB (no new downloads — verified)**
* On disk already: `Qwen3.5-9B-MTP-SWE-Agent-UD-IQ4_XS` (5.5 GB) and `Qwen3.5-9B-DFlash-Q4_K_M` (730 MB) + 4B. Route model (4B, hot) decides domain + short replies; deep model (9B, spawned only when a complex multi-step plan is needed). Memory-aware so VRAM doesn't spill.

**P7 — Vision / screen-operating loop (deep research → recommendation, no premature install)**
* rapidocr_onnxruntime already installed; onnxruntime, PIL, uiautomation present. Deliver recommendation: UIA+OCR (CPU, fast, private) vs tiny CPU VLM; then wire the loop: screenshot → UIA/OCR numbered elements → click at coordinates.

**P8 — Audit verified fixes**
- browser_agent `Path` import bug (real, would NameError on auto-launch) — FIX
- policy `is_scratch_path`: replace substring `/scratch` with `is_relative_to(WORKSPACE/scratch)` — precision fix
- daemon `X-AURA-Token` opt-in enforcement on /api/rpc, /api/tts, /events (only when env AURA_AUTH_TOKEN set — keeps localhost zero-friction)
- sandbox: cap `for range(...)` size + string/list allocation to block CPU/RAM bombs while keeping `while` ban
- TTS unification — **DONE & LIVE-VERIFIED** ✅: corrected _synthesize_piper to the real AudioChunk contract (pcm/final/format — the earlier draft used a nonexistent terminal/data API). Daemon (base Python311) actually HAS kokoro_onnx and VOICE_MAP routes English + Roman-Urdu → Kokoro (Piper only needed for native Urdu script fallback). /api/tts now in-process via warmed LocalTTS engine: first call 7.5s (model warm-up) → warm English 1.9s → Roman-Urdu 2.3s, no per-call subprocess. Audited: was broken prior (subprocess .venv-voice bridge was the only working path; in-process draft would have 500'd).

**P9 — Real-time voice feel (non-interactive parts now; live test when user ready)**
- Use existing Kokoro/Piper voices preloaded; add a "still listening / awake" audio cue + system-voice fallback (Microsoft David/Zira). Live barge-in/wake-word deferred until user is available (needs mic session).

**P10 — Verify & ship** 🔄 in progress
- Backend full suite: **green** (all suites incl. live Notepad UIA). Frontend: `tsc --noEmit` clean + vitest **111/111**.
- **Live E2E through the real daemon (:8765) verified**:
  - `deep_tier_status` RPC → model_ok=true, free_ram≈7.4GB.
  - Preferences round-trip OK (P1 memory intact: `profile::whatsapp=Hunzala Jazz (daily)`, `app_mode::whatsapp=web`).
  - `submit_task "open notepad"` → COMPLETED via **P5 reflex** (no LLM) and `task_status` returned the **real verified step** (`open_application → verified, "Successfully launched: notepad"`) — P8 streaming steps live.
  - `/api/cue awake` + `/api/tts` → valid RIFF WAVs (SAPI + Kokoro).
  - **Live 9B deep tier**: `ensure_deep_server()` up in **8.7s** (CPU-only :8081), schema-valid plan JSON in **8.1s**, clean shutdown, port released → P6 mechanism proven on this hardware.
- Commit + push to GitHub origin/main.
- Await user → live barge-in/wake-word + /api/cue idle wiring when they're at the mic.

Status: **ALL P0..P10 delivered** (live voice barge-in deferred by design until the user is at the machine).

## P11 — Developer-exact-solution fix batch ✅ DONE (per `developer_exact_solution.md` §3–§4)
- **Fix 1 — chat truncation**: `_generate_conversational_reply` `num_predict` 40→180. LIVE-VERIFIED: 30-number list returned fully (178 chars, all numbers), no cut-off.
- **Fix 2 — Roman-Urdu homographs + filename-safe strip**: removed naive `urdu_indicators` set with `'the'/'or'/'main'/'par'/'in'` (false positives); `LanguageResolver().resolve()` is now primary w/ cleaned fallback set. Global `[*_#\[\]]` markdown strip (corrupted `liveprobetmp.txt` single-`_` filenames) replaced by `\*\*`/`__` + `[#\`\[\]]` (single underscores preserved) in `control_plane` + `voice` + `voice_language`.
- **Fix 3 — approval card not rendering**: daemon sends `taskId` camelCase; adapter `pending_approvals` now reads `item.taskId || item.task_id`.
- **Fix 4 — type_in_window false VERIFICATION_FAILED**: `verification._fuzzy_window` (exact→SubName→case-insensitive root scan mirroring os_agent) for `before_action`; `verify_action` type path only returns from before-value when `before is not None`, else falls through to tuple check; `focus_browser_tab` added to tuple-check list. Unit-tested.
- **Fix 5 — Bing/DDG search**: `_decode_bing_redirect` strips `u=a1` prefix before urlsafe-b64; DDG 202 no longer hard-returns — `response=None` and falls through to Bing HTML → Playwright `browser_agent.web_search`. 3 new unit tests (+ registry test still green).
- **Fix 6 — unreachable planner tools**: `web_search` + `get_accessibility_snapshot` registered in `core/tools.py` AND both `OPERATION_TOOLS`/`PRIMARY_TOOLS` in `intent_contract`.
- **Fix 7 — UI/planner integrity**:
  - Q&A hijack: adapter `submit_task` new router (`hasConcreteTarget`/`startsWithQuestion`/`actionVerb` w/o run/check/play/format); pure questions → `/api/rpc chat`.
  - Honest `task_status` catch → FAILED + TRANSPORT_ERROR (removed fake COMPLETED).
  - Global Activity Feed via `recent_events(limit=50)`; history via `history_detail` (real step/tool/agent mapping). LIVE-VERIFIED: open-notepad task returned real `open_application/verified` step in both `task_status` and newest `history_detail` entry.
  - **Memory Persistence RPCs**: `memory_summary/query/add/update/delete/clear` + `add_memory/list_memories/update_memory/delete_memory/clear_memories` on the encrypted manager + strict API schemas. **LIVE-VERIFIED PERSISTENCE: marker added → daemon full restart → marker still queryable from encrypted DB (aes256_gcm).**
  - Settings/Devices labels de-Ollama'd: diagnostics in GET /health (`modelName` Qwen3.5-4B-UD-Q4_K_XL, `backendRuntime` llama-server, `contextTokensMax` 12288, `ttsEngine` Kokoro, `sttEngine` faster-whisper); AdvancedSettingsSection/HostWorkstation/AudioPeripherals/InferenceOfflineModal/EmptyChat/NetworkSandboxing now render real stack.
- **S4.1 — VRAM/context**: `-c 32768`→`12288` in both `START_BRAIN_SERVER.bat/.ps1` + health `contextTokensMax=12288`. LIVE-VERIFIED: `/props` `n_ctx=12288`, inference `OK` in 651ms.
- **S4.3 — blocking extra LLM calls**: `summarize_for_speech` deterministic fast-path templates for verified/simple tools (0ms) BEFORE LLM synthesis; `ReasoningJudge(model_opinion=False)` default, model opinion only on HIGH-risk/failure. New tests incl. Roman-Urdu fast-path.
- **S4.4 — two-tier tuning**: `AURA_DEEP_MIN_RAM_GB` 6→4.5, `AURA_DEEP_KEEP_SECONDS` 600→180. LIVE-VERIFIED: `deep_tier_status` reports `min_ram_gb=4.5`.
- **S4.5 — instant voice cue**: `/api/cue` serves pre-generated static WAV cache (<5ms, no PowerShell spawn); `_prewarm_cues()` background thread at boot. LIVE-VERIFIED: warm `awake` 0ms / `ready` 5.5ms.
- **S4.2 — deferred tool schemas (≈-80% prefill)** — NOT implemented (risky mid-batch); documented follow-up.
- QA: backend full suite **green** (all suites); frontend `tsc --noEmit` clean + vitest **111/111**; destacked brain :8080 (`-c 12288`) + daemon :8765 restarted and live-verified.

## P12 — Developer-handoff bug fixes (B-06 + VS-01) ✅ DONE (live + E2E verified)
- **B-06 (DuckDuckGo fill fails)**: 2026 DDG has NO CSS-selectable search input; only ARIA `combobox "Search with DuckDuckGo"` resolves. Added `_resolve_search_input` ARIA fallback (combobox→searchbox→textbox→native input) in `_run_browser_task` fill path; clearer "Selector '…' matched no element" error. LIVE: `browser_fill → verified`, task COMPLETED.
- **VS-01 (OCR single-letter 'S' false click)**: `_match_text_similarity` substring branch returned 0.9 for `"s" in "quantumteleportnonexistent999"`. Single-char candidates now score 0.0; short labels match only as whole words; OCR skips <2-char detections. LIVE: fake element now FAILS honestly ("Element not found … Vision fallback also failed").
- **Honesty hardening**: `trace_unresolved_action_failures` guard — a task with an unresolved goal-carrying failure (browser_fill/click/send) is FAILED, never fake-COMPLETED; daemon now returns `error.{code,message,recoverable}` so the UI shows the real reason.
- **Deterministic sqlite close in `PreferenceStore`** (Windows ref-cycle lock) — fixes the `proactive_test.db` PermissionError cascade (13 orchestration tests were failing).
- **Vitest e2e exclusion** in `frontend/vite.config.ts` (Playwright owns `e2e/**`).
- Tests: aligned 3 stale browser-CDP tests + messaging risk expectation to current product policy; added fill-fallback, OCR single-letter, short-label, and unresolved-action regression tests.
- QA: backend **237 passed**; `tsc` clean + vitest **111/111**; Playwright E2E **B-06 + VS-01 re-run: 2 passed** (live stack :5173/:8765/:8080 + real Chrome/Notepad).

## P13 — Live manual-test round 2 (needle-mover fixes from real-UI runs) ✅ DONE (all live-verified)
Ran every test in `AURA_MANUAL_TEST_CASES.md` through the real chat UI and debugged the failures
into concrete fixes (full results matrix in `CURRENT_STATUS.md`):
- **P13.1 — Patchright single-owner thread (THE needle-mover)**: all public `browser_agent` ops
  now serialize onto ONE dedicated `aura-browser-owner` thread. Fixes the systemic
  `greenlet.error: Cannot switch to a different thread` that broke B-04/B-06/CM-03/RS-03 and every
  `get_accessibility_snapshot`. Daemon ran 4h+ stable with browser ops succeeding (previously
  degraded ~30 min). Committed `90630ac`.
- **P13.2 — Chat-vs-task routing**: added `research|check|karo|kro|verify|status|inspect|review|remember…`
  to the frontend adapter `actionVerb` — RS-02 ("Research top 5 updates in Python 3.13…") now runs
  `research_web` with clean official sources instead of "Yes, I can hear you clearly."
- **P13.3 — FastPathClassifier**: same verbs added server-side; "deep_tier_status check karo
  aur batayein hardware kya chal raha hai" is now an ACTION (was swallowed by the "kya chal raha
  hai" how-are-you dialogue pattern → conversational hallucination). Greetings/questions still
  stay dialogue (regression-checked).
- **P13.4 — RS-01 content-search routing**: explicit content-vs-filename rule in both planner
  prompts + `tool_catalog` notes. LIVE: "Search … for 'ProactiveCompanion'" → `search_files_by_content`
  → 12 line-numbered matches (was `search_files_by_name` "No files found").
- **P13.5 — `system_status` tool** (os_agent, registered in tools/policy/capabilities/intent):
  answers "deep_tier_status / hardware kya chal raha hai" honestly from the daemon /health
  side-channel (loopback browser SSRF stays blocked). LIVE: Qwen3.5-4B/llama-server, 8k ctx,
  Vision True, Free RAM 4.39GB < 4.5GB min → 9B idle/ram_gated (was hallucinated "Intel+NVIDIA").
- **P13.6 — "Task error: undefined"**: control_plane ERROR events carry real `text`; daemon WS
  `task.error` carries `code`+`message`; attention UI falls back defensively. LIVE: SSRF-block
  attention line now shows the real message.
- **P13.7 — Activity timestamps**: `ApplicationEvent` now has a `timestamp` epoch; daemon WS events
  + `recent_events` carry it; adapter normalizes epoch→ISO. Timeline no longer renders
  every event at one clock time.
- QA: backend **237 passed**; `tsc --noEmit` clean + vitest **111/111**; live UI re-runs for
  B-04/B-06/CM-03/RS-01/RS-02/RS-03/OB-04 all PASS.
