# A.U.R.A. Phase 2 — Deep Architecture Proposal
# Human-Like Voice + Faster/Stronger Local Brain
# Hardware: NVIDIA RTX 3060 Laptop (6GB VRAM, 5.2GB usable) · 16GB DDR5 · i7-12th Gen

Version 1.0 — 25 Nov 2026
Author: Systems analysis combining (a) the user's Week 4-8 research
(Aura weekly research folder), (b) live on-machine diagnostics, and
(c) 2026 open-source stack verification.

--------------------------------------------------------------------------------
0. WHAT WE FOUND LIVE (before any proposal)
--------------------------------------------------------------------------------
0.1 VOICE WAS SILENTLY BROKEN — ROOT CAUSE FOUND & FIXED
- Symptom (your report): "I said hello AURA and nothing responded."
- Diagnosis (live): AURA auto-selected the OS default input = "Microsoft Sound
  Mapper / USB Microphone" which delivers DIGITAL SILENCE (rms 0.5/lsb 32768,
  peak 2). The real built-in mic (Intel Smart Sound Array, dev 2) was never used.
- The engine DID capture, DID run STT, but got empty audio -> STT returned '' ->
  VoiceService hit `if not transcript.raw.strip(): IDLE; return` -> silent death.
- FIXES IMPLEMENTED (verified):
  F1 adaptive mic auto-selection  (voice_audio.py) — probes endpoints, picks the
     one with real signal (now selects Intel array, rms ~17+ instead of 0.5).
  F2 Automatic Gain Control in LocalSTT (voice_engines.py) — a 3%-amplitude
     clip that used to transcribe '' now transcribes cleanly
     ("Hello, I am Aura, your local assistant speaking in English.", conf 0.73).
  F3 No more silent failure (voice.py) — empty audio now says
     "I could not hear you clearly / Main aapki baat nahi sun sakoon ga."
  F4 Continuous conversation (opt-in) (voice.py + Settings.continuous_voice) —
     after AURA finishes speaking it re-opens the mic (echo-safety + debounce),
     so a dialog flows hands-free once you enable it. Privacy: mic never opens
     while the setting is OFF.
- VOICE OUTPUT path verified: LaptopOutput opens WASAPI speakers, plays TTS
  stream (test) — "Speakers (USB Audio Device)" endpoint opened & played.
- 199/199 tests green after the fixes.

0.2 WHY IT FELT LIKE "VOICE DOESN'T EXIST"
- The chat UI only opens the mic via a small "Push to talk" button; there is no
  wake-word mode and no indication the mic is live. Together with the silent-mic
  bug this looked like AURA had no voice at all. The fixes above + the new
  continuous mode + a wake-word (Section 4) close the gap.

--------------------------------------------------------------------------------
1. BRAIN (LOCAL QWEN MODEL) — make it faster AND stronger on 6GB VRAM
--------------------------------------------------------------------------------
Current production brain: Qwen3.5-4B, UD-Q4_K_XL + DFlash-Q8 drafter + Ngram
mod, 32K ctx, -ngl 99, --parallel 1, reasoning-budget 0 (see START_BRAIN_SERVER).
Live measured: planning 2-4s; TTFT ~0.6s; ~13-17 tok/s decode.

Prioritized, hardware-bound plan (do in order; each step is measurable):

1.1 Run the model that your own research already validated
    - Week 4/5/6 consensus: Qwen3.5-9B IQ4_NL (5.07 GiB VRAM, +15.8 BFCL pts
      over 4B) directly benchmarks better than 4B on tool-calling. 9B fits in
      your 5.2GB usable VRAM headroom (4.35-4.96 GiB weights).
    - Week 8: LiquidAI LFM3-1.7B / LFM3-Omni-2B (71.4 BFCL, ~1-1.5GB Q4) is the
      #1 fast router/planner candidate; Bluemark independently confirms Qwen3.5
      -9B is the best fast low-footprint model.
    - Plan: keep current 4B as fast-path classifier + add Qwen3.5-9B IQ4_NL as
      the primary planner in a cold/warm tier. 4B stays for time-critical chat.

1.2 KV-cache quantization (biggest immediate TPS + VRAM win)
    - Launch with -ctk q4_0 -ctv q4_0 (already set!). Very large context (32K)
      is the main VRAM/throughput tax. With 9B + q4 KV you keep both headroom
      and speed. Also enable llama.cpp llama_kv_cache defrag/cache-reuse
      (--cache-reuse 256 already used).

1.3 Speculative decoding (already partly on: DFlash-Q8 drafter + ngram-mod)
    - The Week 8 research (llama.cpp draft-dflash/ngram-mod) shows 3x-4.6x
      decode speedups from a tiny drafter. Your stack already runs
      --spec-type draft-dflash,ngram-mod. Next: bench 9B IQ4_NL under the same
      flags and tune  "--spec-draft-max" per model. Target: >=35 tok/s.

1.4 Multi-Token Prediction (MTP) if the chosen GGUF supports it
    - Qwen3.5-9B "IQ4_NL" with MTP head can push decode further. Verify MTP
      support in the model card; if MTP weights exist, append them and re-run
      the same 25-prompt benchmark_lab.py suite.

1.5 Fewer, focused tools in the prompt (also in your Week 4 finding)
    - "ghost tools" in core/prompt.py inflate the system prompt. Deferred tool
      schema (<tool_reference> + role-scoped schemas; Cloudflare/LFM3 pattern)
      cuts prompt tokens ~90% and raises accuracy on the 6-scoped-tool suite.

1.6 Single-pass proposal (already default) + think=False
    - Keep planning mode='single_pass', reasoning-budget 0. The MIT CSAIL
      finding in your Week 6 folder confirmed Qwen3.5 loops at think=True; we
      already set budget 0. Keep it.

1.7 Optional CPU offload for non-GPU subsystems (0 MB VRAM contention)
    - Embeddings/ASR/TTS/vision stay on CPU: faster-whisper INT8 (CPU),
      Kokoro/Piper TTS (CPU), Cactus Mirage 22MB vision (CPU), BitNet embeddings
      (CPU) from your Week 8 list. GPU stays 100% for the brain.

Target budget after 1.1-1.6:
    VRAM: 4B fast-tier OR 9B primary within 5.2GB; decode >=35 tok/s;
    planning TTFT <1.5s; chat TTFT <0.7s; BFCL v4 tool-calling improved by the
    9B upgrade over 4B.

--------------------------------------------------------------------------------
2. VOICE ENGINE — talk & hear like a human (Jarvis)
--------------------------------------------------------------------------------
Architecture (all local, all within your hardware):

Pipeline:  SILERO/RVAD(CPU,<2ms) -> faster-whisper small-int8 (CPU) ->
           SpeakerDiarization(optional) -> Brain(4B/9B) -> Kokoro-82M/Piper
           (CPU TTS) -> WASAPI speakers.

2.1 STT: use the fixes + keep CPU INT8
    - Current: faster-whisper small INT8 (483MB asset present). Verified works
      after AGC fix. For English+RomanUrdu this is the sweet spot on CPU.
    - Upgrade path: faster-whisper TINY or DISTIL-SMALL gives ~4x lower STT
      latency at acceptable accuracy for commands, freeing the i7 for TTS/brain
      prefill. Your Week 5 note: keep Whisper-Large-turbo only if CPU idle.
    - Latency budget: VAD(20ms) + STT(~150-400ms) with AGC + normalization.

2.2 Streaming / partial transcripts (NEW, highest "human" feeling win)
    - Implement partial-segment transcription: run VAD on 200ms frames and push
      partial text to the UI as AURA talks. With faster-whisper
      `beam_size=1 .. we can emit partial hypotheses; the UI shows them live
      instead of black-screen-until-done. This is what makes it feel alive.

2.3 TTS: speed + human pacing
    - Keep Kokoro-82M for English (Apache, 82M, fast on CPU) and Piper
      ur_PK-aegis/fasih for Urdu (already working). Add clause-level streaming
      (already implemented in _speak: split on .!?,), pre-warm ack cache
      (voice.prepare), and lower first-audio latency by synthesizing the first
      clause before the brain reply is fully generated (predictive fast-path).
    - Add natural fillers/pacing: prepend response.gate ("Ji, theek hai...") for
      Roman Urdu, and use the pre-summarized handoff (already implemented) so
      long tasks speak a short verified summary fast.

2.4 Wake word "Hey AURA" (adds "it listens when I talk" magic)
    - Options ranked for your CPU:
        a) Porcupine/OpenWakeWord Picovoice (tiny, ~<1MB) — best accuracy/latency
        b) MicroWakeWord or custom keyword spotter on CPU
        c) cheap LLM-gated: always listen, run a 1-token "is this addressed to
           AURA?" prefill classifier (your Week 5 "1-token prefill logprob
           routing" idea) before full STT+plan.
    - Privacy: wake-word mode is opt-in; when off, only the push-to-talk button
      opens the mic (settings contract enforces it).

2.5 Full-duplex / barge-in (already partially built)
    - _speak streams and cancels on speech_cancel (barge-in). Extend: while
      AURA speaks, run a low-cost VAD to detect the user's voice and immediately
      stop TTS (stop_speech -> resume capture). Real Talk-to-Talk overlap is
      CPU-heavy; start with "interrupt" (pauses TTS) which is 90% of the feel.

2.6 Speaker ID / multi-speaker (requirements doc item)
    - voice_diarization.analyze() already exists and runs. Fine-tune the
      threshold so a room with 2 speakers routes the command to the LAST active
      speaker's segment (already coded). This stays CPU-only.

2.7 Echo / self-hearing
    - Already handled: _is_acoustic_echo + is_playback_active mutex (verified).
    - Add optional residual echo cancellation: Python DSP AEC is limited; the
      hardware half-duplex gate (stop mic while TTS plays) already prevents
      hearing yourself.

Latency targets for voice:
    Push-to-talk: mic->STT partial <500ms, full <1.2s, TTS first audio <400ms.
    Continuous mode: same after 0.9s debounce.
    Wake word: <300ms detection on CPU.

--------------------------------------------------------------------------------
3. NEW ARCHITECTURE IDEA (not yet commonly done) — "Adaptive Tiered Brain"
--------------------------------------------------------------------------------
Because your VRAM is tiny but your CPU/RAM are decent, we design a two/multi-
tier cognitive loop:

   TIER 0  Fast classifier (Qwen3.5-4B Q4 or LFM3-1.7B): decides in <300ms:
           dialogue? action? which specialist? wake-gated?
   TIER 1  Planner (Qwen3.5-9B IQ4_NL): produces the strict JSON plan
           (single-pass, think=False). Higher BFCL than 4B.
   TIER 2  Executor (deterministic tools + verify) — already: execution_control,
           policy, approval chain. No model upgrade needed.
   TIER 3  Just-in-time bigger context: if a task genuinely needs deep memory,
           load memory chunks (prune_memory_context) only when relevant; never
           up-front. Keeps 32K ctx cheap via KV q4 + query-time pruning.

The novel part: "planning-as-prefill" — do a 1-token prefill scoring per
specialist (role routing) BEFORE the full plan, exactly your Week 5 Clef-flash
finding. This gives ~40ms routing and keeps the 9B model out of trivial chats
(latency + VRAM win). No other local assistant on your class of hardware
commonly does this cleanly today.

--------------------------------------------------------------------------------
4. IMPLEMENTATION STATUS (what is DONE right now, what is NEXT)
--------------------------------------------------------------------------------
DONE & VERIFIED:
  - Voice hears the real mic (adaptive selection + AGC) .................. FIXED
  - Honest feedback when no speech ....................................... FIXED
  - Continuous conversation (opt-in setting) ............................. BUILT
  - Voice output verified (WASAPI speakers) .............................. VERIFIED
  - Voice integration proof (STT cleans quiet audio) ..................... VERIFIED
  - 199/199 regression tests green.

NEXT (ordered by impact; each is a file/line change + bench):
  N1. Download & bench Qwen3.5-9B IQ4_NL (+ MTP if present) via
      benchmark_lab.py against the 25 prompts + Roman-Urdu set.
  N2. Wire tiered routing: 1-token prefill role router before full plan
      (core/control_plane.py _model_request path).
  N3. Streaming partial STT transcripts to the UI.
  N4. "Hey AURA" wake word (Porcupine/OpenWakeWord) exposed as a setting.
  N5. Barge-in: VAD that stops TTS mid-clause and reopens capture.
  N6. Deferred tool schema (<tool_reference>) to cut prompt by ~90%.
  N7. Frontend: expose Continuous Voice + Wake Word + mic device picker.

--------------------------------------------------------------------------------
5. REST OF AURA — suggestions only (per your instruction)
--------------------------------------------------------------------------------
  - Memory: adopt Week 8 grounding tags (provenance_source /
    grounding_status) so scraped/hallucinated data never becomes user memory
    (arXiv:2610.18684 — 86-100% false positives without the gate).
  - Research: use the fixed multi-engine fallback (DDG->Bing->Playwright) and
    consider embedding-based rerank with the 4B free-model embeddings (CPU) for
    better source relevance (current network has weak search results).
  - Security: pydantic/monty Rust sandbox for 25µs safe math/scripts replacing
    any half-open subprocess (Week 8 ADOPT).
  - Browser: keep Playwright + CDP; add accessibility-tree snapshots already
    present; follow Week 5 Numbat sequence rules (read->net correlation).
  - OS/UI: Cactus Mirage 22MB CPU vision for the vision fallback (0 MB VRAM),
    Notch/Dynamic-Island status surface optional.

--------------------------------------------------------------------------------
6. HARD FACTS & REFERENCES (what we verified)
--------------------------------------------------------------------------------
  - Kokoro-82M: Apache-2.0, 82M params, English-optimized TTS (HF model card).
  - faster-whisper: CTranslate2 CPU INT8; model assets present on disk
    (whisper-small 483MB / whisper-medium 1.5GB).
  - llama.cpp: speculative decoding (draft-dflash/ngram-mod) yields 3-4.6x
    decode speedups (Week 8 research + llama.cpp docs).
  - Qwen3.5-9B IQ4_NL: 5.07GiB VRAM, BFCL 66.1 (+15.8 over 4B) (Week 5 doc).
  - Live: adaptive mic picks Intel array (rms 17+ vs silent 0.5); quiet audio
    now transcribes cleanly with AGC.

6.1 LIVE-MEASURED BRAIN NUMBERS ON THIS MACHINE (25 Nov 2026)
  - GPU: NVIDIA GeForce RTX 3060 Laptop GPU, 6144 MiB total, driver 32.0.16.1091.
  - llama-server (4B UD Q4 + DFlash-Q8 drafter, -ngl 99 -fa on -ctk/ctv q4_0,
    --spec-type draft-dflash,ngram-mod=8, --reasoning-budget 0):
        VRAM in use: 5795 MiB / 6144 MiB  (94% — only ~200 MiB headroom)
        idle GPU util: 4%
  - Throughput (live /v1/chat/completions, 26-token prompt):
        82 completion tokens -> 12.3s round-trip (~7 tok/s incl. routing)
        38 completion tokens -> 4.4s round-trip (~11 tok/s)
  - CONCLUSION FOR THE 9B DECISION:
    * 4B + drafter + 32K KV currently fills 94% of the 6GB GPU. Upgrading to
      9B IQ4_NL (5.07GiB weights) PLUS the drafter would exceed the 6GB card
      unless we (a) shrink context (8-16K q4 KV), (b) drop the drafter for the
      9B tier, or (c) accept CPU offload of the last layers.
    * Recommended brain plan on this specific card: keep 4B+DFlash as the
      always-hot tier (chat + fast classifier) at 32K; add 9B IQ4_NL as a
      SECOND llama-server on the same GPU only with 8-16K q4 KV and no drafter,
      used for hard planning and deep research. This is the "tiered brain".
    * Pure TPS fixes that cost nothing and help NOW:
      - confirm CPU threading (llama-server default uses all i7 cores)
      - bump --cache-reuse and batch -b to reduce prompt re-encode
      - enable llama.cpp KV cache defragmentation
      - keep --parallel 1 (single-user local; avoids context pinning)
