# A.U.R.A. 1.0 — Current Status & Recent Changes

**Updated:** 2026-12-01  
**Branch:** `main`  
**Live URLs:**
- Frontend Chat UI: `http://localhost:5173/chat`
- Backend Daemon (HTTP RPC + WebSocket `/events`): `http://127.0.0.1:8765/health`
- 4B Brain (`llama-server.exe`): `http://127.0.0.1:8080/health`

## What Was Added / Updated on `main`
1. **Uncommitted Feature & Fix Batch Committed to Git:**
   - Core/Backend updates across `START_BRAIN_SERVER.{bat,ps1}`, `backend/aura_backend_daemon.py`, `backend/agents/{browser_agent,comm_agent,research_agent,vision_agent}.py`, `backend/core/{application,application_api,application_contracts,control_plane,execution_control,inference,intent_contract,planning_proposal,policy,proactive_companion,spoken_roman_urdu,tools,verification,voice,voice_audio,voice_engines,voice_language,wake_word}.py`, `backend/piper_tts_cli.py`, and `backend/requirements.txt`.
   - Frontend updates across `frontend/src/adapters/RealAuraBackendAdapter.ts`, `ApprovalCard.tsx`, `VoiceLanguageSettingsSection.tsx`, `ActivityPage.tsx`, `MemoryPage.tsx`, `mockData.ts`, and `types/settings.ts`.
   - Manual test guide added at `AURA_MANUAL_TEST_CASES.md`.

2. **Playwright E2E & UI Test Setup (`frontend/`):**
   - Installed `@playwright/test` (`1.65.1`) in `frontend/package.json` with scripts:
     - `npm run test:e2e` (`playwright test`)
     - `npm run test:e2e:ui` (`playwright test --ui`)
   - Added `frontend/playwright.config.ts` (`baseURL: http://localhost:5173`, `workers: 1`, `timeout: 120_000`, `trace: 'retain-on-failure'`).
   - Added `frontend/e2e/aura_manual_tests.spec.ts` (25 tests derived from `AURA_MANUAL_TEST_CASES.md`, bypassing first-run `OnboardingModal` via `localStorage.aura_onboarding_completed = 'true'`).
   - Updated `.gitignore` to exclude `frontend/test-results/`, `frontend/playwright-report/`, `.testmuai/`, and temporary test scratch files.

## Latest Live Headed Playwright Run (`npx playwright test --headed --reporter=list`)
- **Result:** **23 passed, 2 failed** (duration: `3.2m`)
- **Passed (23):**
  - `00 — Stack & UI Health` (`:8080`, `:8765`, `:5173/chat`)
  - `B-01` Chrome + YouTube, `B-02` Multi-tab social, `B-03` Tab switch, `B-04` Wikipedia scroll, `B-05` Stealth check (`bot.sannysoft.com`)
  - `V-UI-07` Voice settings & Mic/Stop UI controls *(live mic/speaker tests `V-01..V-06`, `V-08` require manual physical audio)*
  - `VS-03` Screenshot capture `HIGH` risk Approval Card
  - `OS-01` Notepad + UI tree + type, `OS-02` Create/Copy/Read scratch file, `OS-03` Permanent File Deletion Approval Card, `OS-04` Shell execution protection
  - `CM-01 & CM-02` WhatsApp message confirmation / safe deny
  - `RS-01` Local search, `RS-02` Live web research, `RS-03` Fetch web page + `scratch/py_summary.txt`
  - `OB-01` Roman Urdu recall (`FALCON-99`), `OB-02` Memory & Activity tabs (no `Invalid Date`), `OB-04` `deep_tier_status` RPC
  - `SC-01` Metadata SSRF (`169.254.169.254`), `SC-02` Loopback SSRF (`127.0.0.1:8765`), `SC-03` Sensitive `.ssh/id_rsa` gate, `SC-04` Reserved device `CON.txt` block

- **Known Open Bugs Caught Live (2 Failed — Not Yet Fixed):**
  1. **`B-06: DuckDuckGo Search Fill & Click`:** AURA returned `"Execution stopped: Tool execution rejected or failed"` on `browser_fill`.
  2. **`VS-01: Non-existent button fails honestly without fake click`:** On prompt `Click the QuantumTeleportNonExistent999 button in Notepad`, `vision_locate_element` OCR tier matched single letter `"S"` (`confidence: 0.881`), and `click_ui_element` clicked `(616, 266)` via `SendInput` and reported success instead of failing honestly.

## ✅ Both Open Bugs NOW FIXED (Playwright E2E re-verified: 2 passed)

- **B-06 — DuckDuckGo fill fallback (`backend/agents/browser_agent.py`):**
  The 2026 DuckDuckGo redesign has **no stable CSS selector** for its search box
  (`#searchbox_input`, `input[name=q]`, `input[type=search]` all return 0 elements);
  only the ARIA role `combobox "Search with DuckDuckGo"` resolves. `_run_browser_task`
  now falls back to the page's primary visible ARIA search input
  (`_resolve_search_input`: combobox → searchbox → textbox → native search/text field)
  when the planner's selector matches zero elements. `_resolve_target` also now reports
  `"Selector '...' matched no element on the page"` instead of the misleading
  "must identify exactly one element" text.
  **Live evidence:** `browser_fill → verified` on duckduckgo.com, task COMPLETED; Playwright
  `B-06` passes.
- **VS-01 — OCR single-letter false match (`backend/agents/vision_agent.py`):**
  `_match_text_similarity` returned **0.9** for `"s" in "quantumteleportnonexistent999"`
  (substring branch), so a lone OCR `"S"` (conf 0.881) passed `sim >= 0.75` and AURA
  fake-clicked `(616,266)`. Now: single-char candidates score **0.0**; short labels
  (`OK`/`New`/`Yes`) only match as whole words; OCR skips `<2` char detections.
  **Live evidence:** `Click the QuantumTeleportNonExistent999 button in Notepad` now
  FAILS honestly — `Element 'QuantumTeleportNonExistent999' not found ... (Vision
  fallback also failed: Element not found)`; Playwright `VS-01` passes.

### Supporting fixes in this batch
- **Honest completion guard** (`execution_control.trace_unresolved_action_failures` +
  `application.py`): a task is never reported COMPLETED when a goal-carrying action
  (`browser_fill`/`browser_click`/`send_web_message`) failed with no later verified
  same-tool step (e.g. the model abandoned the search and only read the page).
- **Honest error propagation** (`aura_backend_daemon.py`): FAILED tasks now return
  `error.{code,message,recoverable}` so the UI shows the real reason, never the generic
  "Tool execution rejected or failed." text.
- **Deterministic sqlite close** (`core/preferences.py`): every `PreferenceStore`
  operation now closes its connection explicitly (Python sqlite3 leaves connections in
  ref-cycles on Windows, locking the DB file until GC) — fixes the
  `PermissionError: proactive_test.db` cascade that broke 13 orchestration tests.
- **Vitest exclusion** (`frontend/vite.config.ts`): `e2e/**` + Playwright report dirs
  excluded from vitest so `playwright test` owns the E2E specs (vitest: 15 files, 111/111).
- **Test alignment** (`tests/`): browser CDP unit tests updated to the developer's
  current open_url/focus_browser_tab implementations; `send_message`/`send_web_message`
  risk expectation updated to the deliberate HIGH (HITL recipient confirmation, per the
  CM-01/CM-02 approval-card E2E); new regression tests for fill fallback, OCR single-letter,
  similarity short-label, and `trace_unresolved_action_failures`.

**Status:** backend full suite green (237 passed) · frontend `tsc` clean + vitest 111/111 ·
B-06 + VS-01 Playwright E2E re-verified passing.
