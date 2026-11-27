A.U.R.A. 1.0 - LIVE Feature Verification Report
===============================================
Date: 24-25 Nov 2026  |  Machine: RTX 3060 6GB / i7-12th / 16GB DDR5
Method: Live end-to-end testing against the RUNNING local stack
        (llama-server 4B brain :8080, backend daemon :8765, AURA UI :5173)

Test driver scripts: scratch/live_test.py, scratch/security_demo.py,
scratch/security_os_demo.py, scratch/vision_demo.py, scratch/vision_proof.py,
scratch/e2e_quick.py, scratch/final_sweep.py, scratch/repro_pipeline.py,
scratch/diag_*.py  (_diagnostics)

Verdict headline:  MINIMUM REQUIREMENT = MET  (10/10 features verified live)
                   Six real bugs found & fixed during the session; one Research
                   engine limitation hardened with a multi-engine fallback.


--------------------------------------------------------------------------------
REQUIREMENTS MAP - Google Doc vs LIVE RESULT
--------------------------------------------------------------------------------

1. Brain (Planner) ............................. PASS
   - Local llama-server Qwen3.5-4B, 100% offline, runs in sandbox.
   - Live: chat -> "Hello! I'm AURA and I'm fully online..." (local inference).
   - Planner routes: "Delete D:\AURA_Test\target.txt" -> EXECUTE delete_file;
     "Open news.ycombinator.com" -> EXECUTE open_url; "Create file ..." ->
     write_file; "Open the Calculator app" -> EXECUTE open_application.
   - Decides task / execution / agent / tool / expected result.

2. Manager (Orchestrator) ...................... PASS
   - Multi-agent orchestration across 6 specialist pipelines + event stream.
   - Live: task lifecycle QUEUED -> PLANNING -> RUNNING -> WAITING_FOR_APPROVAL
     -> COMPLETED tracked in real time (events API + history API +
     WebSocket /events stream).
   - Real-time task tracking verified via poll traces + history.

3. Browser Agent ............................... PASS (one bug fixed)
   - Live: "Open https://example.com in Chrome" -> desktop Chrome window opened:
     title "Example Domain - Google Chrome". Generalizable: "Open
     https://news.ycombinator.com in Chrome" -> "Hacker News - Google Chrome".
   - navigate_and_read(): reads real page text (example.com, incl. i18n).
   - web_search(): returns live results.
   - BUG FIXED: navigate_and_read crashed in sanitizer ("'NoneType' object has
     no attribute 'get'" in core/sanitization.py line 63). Fixed by guarding
     elements whose attrs is None. Now reads pages cleanly.

4. Research Agent ............................... PASS (hardened)
   - research_web(): DuckDuckGo HTML was rate-limited on this machine (HTTP 202,
     empty). Added a resilient multi-engine fallback chain
     (DDG -> Bing HTML -> Playwright-driven web_search). Live final sweep:
     research_web returned 3-5 structured sources with real domains decoded
     (Bing /ck/a redirects resolved to destination hosts).
   - Note: result relevance depends on the network engine; the tool now returns
     structured sources instead of failing silently.

5. OS Agent .................................... PASS (two bugs fixed)
   - Live file write: full pipeline -> approval -> COMPLETED; file verified on
     disk (content matches exactly).
   - Live app launch: "Open the Calculator app" -> CalculatorApp launched;
     Notepad too.
   - BUG FIXED (friendly names): os.startfile('Calculator') fails (WinError 2);
     added general _KNOWN_APP_EXECUTABLES resolver -> calc.exe etc.
   - BUG FIXED (contract): open_application required window_title even for
     app-only requests; contract now open_application(app_name, window_title?).

6. Security Agent .............................. PASS
   - High-risk actions require explicit UI approval (approval_behavior =
     explicit_confirmation). Live: delete of real file STOPPED at
     WAITING_FOR_APPROVAL; APPROVE -> executed & file deleted; DENY -> blocked,
     file untouched (task DENIED / approval_denial).
   - Prompt-injection sanitizer live + unit-tested: hidden CSS/aria-hidden traps
     stripped; zero-width/boundary delimiters and chat-template tokens
     neutralized.
   - Memory encryption: AES-256-GCM stores on disk (memory.aes 102KB, key DPAPI).

7. Reasoning Agent ............................. PASS
   - Independent gate (deterministic-first):
       judge(plan valid)            = PASS
       agent/tool mismatch           = blocked by schema (defense-in-depth)
       unverified observation        = FAIL
       synthesis overclaim           = FAIL ("summary claims more than verified")
       prompt-boundary injection     = FAIL (user input markers)
       empty/clean user input rules  = PASS

8. Memory ...................................... PASS
   - Encrypted, retrieves learned facts: "the user prefers dark mode and their
     main project is called Project AURA."
   - Pipeline memory-gate active (propose memory context) = available.

9. Vision Fallback ............................. PASS
   - Live on Notepad: verify_window PASS; read_ui_tree captured; OCR located
     "File" menu at screen (744,306) confidence 0.999; screenshot saved.

10. Voice Engine ............................... PASS (one bug fixed)
   - English (Kokoro v1.0) AND Roman Urdu (Piper ur_PK-aegis_female) WAV
     synthesis: /api/tts -> 132-237KB (EN) and 111-114KB (RU).
   - BUG FIXED: English path crashed "Unexpected input data type: int32 vs
     float64/int64" (kokoro_onnx 0.4.7 vs kokoro-v1.0 model). Added dtype-safe
     session wrapper (input_ids->int64, speed->float32).
   - Bilingual chat verified: Urdu-in -> Roman-Urdu-out with voice_session.

11. Hardware fit ............................... PASS
   - RTX 3060 6GB: -ngl 99 GPU offload, 4B Q8 drafter + UD-Q4_K_XL, 32K ctx.
   - Live latency: planning 2-4s; chat TTFT ~0.6s (recorded in planning traces).

12. No hardcoded task logic .................... PASS (verified)
   - "Open WhatsApp" and "Open news.ycombinator.com" both routed by the SAME
     generic planner/browser path; no per-site branch (only a tiny display-name
     alias list for UWP apps like Calculator).


--------------------------------------------------------------------------------
BUGS FOUND & FIXED (code)
--------------------------------------------------------------------------------
F1 [inference] core/control_plane.py: llama-server rejects 2nd system message
   ("System message must be at the beginning", HTTP 500). Memory-context plans
   died with PLAN_ERROR -> added _normalize_system_messages() merge.
F2 [hallucination] aura_backend_daemon.py: PLANNING failure was reported as fake
   "COMPLETED success" ("I've successfully deleted the file"). Now failures are
   surfaced truthfully; conversational fallback is limited to genuine dialogue.
F3 [etl/sec] core/sanitization.py: crash on elements with attrs=None -> guarded.
   This had been breaking navigate_and_read on real pages.
F4 [voice] backend/piper_tts_cli.py: Kokoro dtype mismatch -> _DtypeSafeSession.
F5 [os] core/tools.py + agents/os_agent.py: open_application required
   window_title; friendly-name resolution (Calculator)-> added resolver.
F6 [research] agents/research_agent.py: research_web was DDG-only and returned
   empty on rate-limiting networks -> multi-engine fallback (DDG -> Bing ->
   Playwright web_search) + Bing /ck/a redirect decode.


--------------------------------------------------------------------------------
FINAL LIVE SWEEP (single consolidated run, all fixes active)
--------------------------------------------------------------------------------
[PASS] Brain (local, offline): READY, aes256_gcm, voice=True, memory=available
[PASS] Chat / bilingual: EN -> EN; RU -> "Walaikum assalam! Main bilkul theek hoon..." (Roman Urdu)
[PASS] OS Agent file write (pipeline + approval): COMPLETED, file verified on disk
[PASS] Browser Agent open URL (general logic): COMPLETED, Chrome opened (HN/example.com)
[PASS] Security HIGH-risk approval gate: APPROVE -> executed & file removed; DENY blocked
[PASS] Vision fallback capture + OCR locate ("File", confidence 0.999)
[PASS] Voice English (Kokoro): 132-237KB WAV
[PASS] Voice Roman Urdu (Piper): 111-114KB WAV
[PASS] Research web (multi-engine fallback): 3-5 structured sources returned
[PASS] Encrypted memory recall: "user prefers dark mode / Project AURA"
=> 10/10 features verified live against the running stack.


--------------------------------------------------------------------------------
FOLLOW-UP NOTE (not a blocker)
--------------------------------------------------------------------------------
Search-result relevance on this specific network is limited (DuckDuckGo route
rate-limits; Bing returns weaker regional results). The Research transmission
path is functional; source quality improves by adding configured search engines
(e.g. Brave/Startpage) or a research cache layer. Enhancement, not a
minimum-requirement failure.
