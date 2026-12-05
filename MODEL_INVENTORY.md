# AURA 1.0 — Model Inventory (production vs archive/benchmark)

Track 1.3 cleanup: which checkpoints on disk are **production-active**, which
are **archive/benchmark-only**, and why. Keep future wiring honest - never wire
an unbenchmarked model into a production path.

## Brain & Inference (GGUF, `models/`)

| File | Status | Purpose / Wiring |
|---|---|---|
| `Qwen3.5-4B-UD-Q4_K_XL.gguf` | **PRODUCTION** | Sole resident GPU brain, Profile 2 in `START_BRAIN_SERVER.ps1` (`:8080`, `-c 8192`). Do not swap/offload. |
| `mmproj-Qwen3.5-4B-Q8_0.gguf` | **PRODUCTION** | VLM multimodal projector (vision `modalities.vision=true`), linked via `--mmproj`. |
| `Qwen3.5-4B-DFlash-Q8_0.gguf` | optional | Speculator only; dropped in VLM mode. Never wire as the main brain. |
| `Qwen3.5-9B-MTP-SWE-Agent-UD-IQ4_XS.gguf` | **opt-in deep tier** | `:8081` CPU-only via `core/deep_tier.py`, gated by `AURA_DEEP_TIER=1` AND free RAM `>= 4.5 GB`; never active during normal voice/desktop. |
| `Qwen3.5-9B-DFlash-Q4_K_M.gguf` | archive | Not wired to any production path; benchmark research artifact. |

## Voice (STT + TTS, `models/voice/`)

| Asset | Status | Reason (Phase 1B benchmark) |
|---|---|---|
| `whisper-small` | **PRODUCTION STT** | Best accuracy/latency/RAM tradeoff on CPU (avg ~7.7 s/5 s clip, ~414 MB). Per the Phase 1B decision rule we keep it; big models fail the `<= 1.5 s` interactive bound. |
| `stage3c-urdu-turbo` (whisper-large-v3-turbo) | benchmark-only | avg ~18.9 s/5 s clip on CPU, ~1.0 GB — **rejected** (not interactive). |
| `bilingual trailing` (`core/bilingual_asr.AdaptiveBilingualCPURecognizer`) | benchmark-only | best accuracy (V-04 0.89) but 7 s @ 1 GB — still above the 1.5 s bound; keep the code/benchmark, don't adopt in LocalSTT yet. |
| `stage3c-turbo` | archive | Unbenchmarked general large-turbo (1.5 GB); not wired. |
| `whisper-medium` | archive | Not wired; large CPU/RAM cost. |
| `piper-female/ur_PK-aegis_female-medium` | **PRODUCTION TTS (Roman Urdu, female)** | Now the Phase 1C native Urdu voice (Kokoro Hindi hack removed). |
| `piper-male/ur_PK-fasih-medium` | **PRODUCTION TTS (Roman Urdu, male)** | Same; selected by persona. |
| `kokoro/kokoro-v1.0.onnx` + `voices-v1.0.bin` | **PRODUCTION TTS (pure English only)** | `af_bella` / `am_michael`; no longer used for Roman Urdu. |
| `experimental-smart-turn/smart-turn-v3.0.onnx` | **PRODUCTION (guarded)** | Phase 2D.1 turn-hold: wired into `LaptopInput` endpoint boundary via `core/semantic_turn.SemanticTurnWindow`; consulted only when it loads (shape-compatible 16 kHz window), with a deterministic bounded filler heuristic fallback (`<= 1.8 s` hold). Turning it truly live still needs a physical-audio listen test (HW-limited). |
| wake-word models (openWakeWord) | **PRODUCTION** | Wake-word detection path in `core/wake_word.py`. |

## Decision rules (keep these)
- **Do not** replace `Qwen3.5-4B` or the Piper/Kokoro voices before re-running the Phase 1 benchmarks.
- **Adopt** a heavier ASR only if its CPU latency is `<= 1.5 s` for 3–5 s commands AND RAM fits alongside the daemon on 16 GB.
- **Do not** introduce a second resident GPU model or auto GPU swapping (6 GB VRAM discipline).
