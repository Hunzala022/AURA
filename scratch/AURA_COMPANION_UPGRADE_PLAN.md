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

**P2 — read_ui_tree: numbered UIA controls + rects + ids** (audit-F)
* Current: 60 nodes / depth-2, no rects, no ids. Upgrade to id + name + ControlType + exact physical rect, bounded to ~200 nodes, smart pruning. Makes "click the thing I describe" a lookup, not a guess. Sub-millisecond-to-ms; no LLM needed to locate.

**P3 — type_in_window: clipboard-paste typing (Unicode-safe)**
* Save current clipboard → set text (UnicodeText) → Ctrl+V → poll UIA 900 ms to confirm landed → restore user clipboard. Fixes Chrome/terminals/WinUI where ValuePattern.SetValue silently fails. Roman-Urdu safe.

**P4 — click_at_coordinates: SendInput actuator**
* Windows SendInput, normalized 0–65535 absolute, virtual-desktop aware, DPI-correct. Turns AURA into a true screen-operator on ANY app (dialogs, unlabeled buttons, desktop apps, games). ~5–20 ms per click.

**P5 — Reflex router (skip LLM for common verbs)**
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

**P10 — Verify & ship**
- Full test suite (176 → green), live end-to-end demo (open whatsapp + send, memory recall on 2nd run), commit + push to GitHub.
