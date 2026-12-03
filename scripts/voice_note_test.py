"""Voice-engine test harness using the USER'S recorded voice notes.

Feeds each MP3 from 'VOice note test for voice engine' through AURA's own
production STT (core.voice_engines.LocalSTT, whisper-small, same class the live
daemon uses) and reports recognition accuracy vs the AURA_MANUAL_TEST_CASES.md
script. Then a TTS->ASR closed loop verifies what AURA actually says (objective
proxy for pronunciation without literal ears).

V-02 was recorded with "Hunzala Jazz" instead of "Ali" (user's choice); V-08
uses "Hey AURA" instead of "Hey Jarvis" (user's choice).

`--bench` runs Phase 1B: benchmarks whisper-small (production) vs
stage3c-urdu-turbo vs AdaptiveBilingualCPURecognizer (dual en/ur hypothesis +
context hotwords) across all V-*.mp3 recordings, reporting per-backend
word-accuracy, CPU RAM, and transcription latency.
"""
import argparse
import os
import re
import sys
import time

# Arabic/Perso-Arabic + Devanagari transcripts cannot print under cp1252 when
# the output is piped; force UTF-8 stdout/stderr for the whole harness.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

BACKEND = r"D:\AURA 1.0\backend"
VOICE_VENV = os.path.join(BACKEND, ".venv-voice", "Lib", "site-packages")
sys.path.insert(0, BACKEND)
# Prefer the interpreter's own faster_whisper/ctranslate2/numpy (system python
# 3.11 has them; the .venv-voice numpy is built for cp314 and must not shadow).
try:
    import numpy  # noqa: F401
except ImportError:
    sys.path.insert(0, VOICE_VENV)

import numpy as np  # noqa: E402

FOLDER = r"D:\AURA 1.0\VOice note test for voice engine"

EXPECTED = {
    "V-01": "Aaj mausam bohot khushgawar hai, zaroori kaam ghalat waqt par nahi karna chahiye.",
    "V-02": "Kal subah 9 baje meeting schedule kar do aur WhatsApp par Hunzala Jazz ko status check bhej do.",
    "V-03": "Main ghar mein hoon aur main gate par khara hoon, is file ko do baar check kar lo.",
    "V-04": "میرا نام حنظلہ ہے، آج کا موسم کیسا ہے؟",
    "V-05": "Mujhe 4 sentences mein batao ke local AI privacy ke liye kyun behtar hai.",
    "V-06": "Ruko AURA, bas karo!",
    "V-08": "Hey AURA",
}

_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def _words(text: str):
    return [w.casefold() for w in _WORD_RE.findall(text or "")]


def _similarity(got: str, expected: str) -> float:
    """Token overlap (F1 over word bags) after Urdu-script→casefold; report as accuracy."""
    from difflib import SequenceMatcher
    got_w = _words(got)
    exp_w = _words(expected)
    if not got_w or not exp_w:
        return 0.0
    # bag overlap F1
    from collections import Counter
    gc, ec = Counter(got_w), Counter(exp_w)
    inter = sum((gc & ec).values())
    prec = inter / len(got_w)
    rec = inter / len(exp_w)
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    # sequence similarity cap by ordering confidence
    seq = SequenceMatcher(None, got_w, exp_w).ratio()
    return round(max(f1, seq), 3)


def _pcm16(audio):
    audio = np.clip(audio, -1.0, 1.0)
    return (audio * 32767).astype("<i2").tobytes()


def _short_display(raw: str) -> str:
    from core.voice_language import display_transcript
    return display_transcript(raw or "")


def _benchmark_asr() -> dict:
    """Phase 1B: whisper-small vs stage3c-urdu-turbo vs adaptive bilingual (CPU)."""
    from pathlib import Path
    from types import SimpleNamespace
    from faster_whisper.audio import decode_audio
    from faster_whisper import WhisperModel
    from core.voice_language import roman_transcript, display_transcript
    import psutil

    MODELS_ROOT = Path(r"D:\AURA 1.0\models\voice")
    proc = psutil.Process()

    # Decode every clip once; benchmark the three STT cores on the same audio.
    clips = {}
    for name in sorted(EXPECTED):
        mp3 = os.path.join(FOLDER, name + ".mp3")
        if os.path.isfile(mp3):
            clips[name] = decode_audio(mp3)

    hotword_ctx = SimpleNamespace(candidates=[
        SimpleNamespace(kind="application", value="WhatsApp"),
        SimpleNamespace(kind="application", value="Chrome"),
        SimpleNamespace(kind="application", value="LinkedIn"),
        SimpleNamespace(kind="recipient", value="Hunzala Jazz"),
        SimpleNamespace(kind="folder", value="Downloads"),
        SimpleNamespace(kind="file", value="status"),
    ])

    backends = {
        "whisper-small": lambda: WhisperModel(
            str(MODELS_ROOT / "whisper-small"), device="cpu",
            compute_type="int8", cpu_threads=4, num_workers=1, local_files_only=True),
        "stage3c-urdu-turbo": lambda: WhisperModel(
            str(MODELS_ROOT / "stage3c-urdu-turbo"), device="cpu",
            compute_type="int8", cpu_threads=4, num_workers=1, local_files_only=True),
        "bilingual(dual+hotwords)": lambda: _adaptive_recognizer(MODELS_ROOT, hotword_ctx),
    }

    summary = {}
    line = "=" * 78
    print("\n" + line)
    print("PHASE 1B — ASR BENCHMARK (whisper-small | stage3c-urdu-turbo | bilingual dual+hotwords)")
    print(line)
    for label, factory in backends.items():
        try:
            t_load = time.perf_counter()
            engine = factory()
            load_s = time.perf_counter() - t_load
            rss_after_load_mb = proc.memory_info().rss / 1024 ** 2
        except Exception as exc:  # noqa: BLE001
            print(f"\n[{label}] LOAD FAILED: {type(exc).__name__}: {exc}")
            continue

        per = {}
        rss_peak_mb = rss_after_load_mb
        total_dt = 0.0
        for name, audio in clips.items():
            t0 = time.perf_counter()
            try:
                if label.startswith("bilingual"):
                    tr = engine.transcribe_with_context(audio, hotword_ctx, sample_rate=16000)
                    raw = getattr(tr, "raw_stt_text", None) or (tr[0] if isinstance(tr, tuple) else "")
                else:
                    segments, info = engine.transcribe(
                        audio, language=None, task="transcribe", beam_size=1,
                        vad_filter=True, condition_on_previous_text=False, temperature=0.0)
                    segs = list(segments)
                    raw = "".join(s.text for s in segs).strip()
            except Exception as exc:  # noqa: BLE001
                raw = ""
                per[name] = {"raw": "", "err": f"{type(exc).__name__}: {exc}"}
            dt = time.perf_counter() - t0
            total_dt += dt
            shown = _short_display(raw)
            exp_roman = roman_transcript(EXPECTED[name])
            sim = max(_similarity(shown, EXPECTED[name]), _similarity(shown, exp_roman)) if raw else 0.0
            per[name] = {"raw": raw, "shown": shown, "sim": sim, "stt_s": dt, "err": None}
            rss_peak_mb = max(rss_peak_mb, proc.memory_info().rss / 1024 ** 2)
            print(f"  [{label}] {name}: acc={sim:.2f} stt={dt:.2f}s | {shown!r}")

        avg_acc = (sum(v["sim"] for v in per.values()) / len(per)) if per else 0.0
        summary[label] = {
            "load_s": load_s, "rss_mb": rss_peak_mb, "avg_acc": avg_acc,
            "avg_stt_s": total_dt / len(per) if per else 0.0, "per": per,
        }
        print(f"  [{label}] LOAD={load_s:.1f}s RSS={rss_peak_mb:.0f}MB "
              f"avg_acc={avg_acc:.2f} avg_stt={total_dt / max(len(per), 1):.2f}s")
        del engine

    echo = (
        "\nRECOMMENDATION (per Phase 1B criteria): adopt stage3c-urdu-turbo / "
        "bilingual hotword path ONLY if avg_stt <= ~1.5s and RSS peak fits alongside "
        "the daemon (16 GB RAM machine). Otherwise keep whisper-small + hotword/dual "
        "candidate decoding.\n"
    )
    print(echo)
    out_path = os.path.join(os.path.dirname(FOLDER), "scratch", "asr_benchmark_results.txt")
    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write("ASR Benchmark (Phase 1B)\n")
            for label, s in summary.items():
                fh.write(f"{label}: avg_acc={s['avg_acc']:.3f} avg_stt={s['avg_stt_s']:.2f}s "
                         f"rss={s['rss_mb']:.0f}MB load={s['load_s']:.1f}s\n")
                for name, v in s["per"].items():
                    fh.write(f"  {name}: acc={v['sim']:.3f} stt={v['stt_s']:.2f}s {v['raw']!r}\n")
        print(f"Benchmark saved -> {out_path}")
    except Exception as exc:  # noqa: BLE001
        print(f"  (could not save benchmark file: {exc})")
    return summary


def _adaptive_recognizer(models_root, context):
    from core.bilingual_asr import AdaptiveBilingualCPURecognizer
    return AdaptiveBilingualCPURecognizer(
        str(models_root / "stage3c-urdu-turbo"), threads=4, beam=5,
        dual=True, use_context_hints=True)


def main(argv=None):
    opts = argv if argv is not None else sys.argv[1:]
    args = argparse.ArgumentParser(description="AURA voice-engine test harness")
    args.add_argument("--bench", action="store_true",
                      help="run the Phase 1B ASR benchmark (3 backends over V-01..V-08)")
    ns = args.parse_args(opts)

    from faster_whisper.audio import decode_audio
    from core.voice_engines import LocalSTT
    from core.voice_language import roman_transcript, display_transcript

    if ns.bench:
        _benchmark_asr()
        return

    stt = LocalSTT()  # same model the live voice engine uses (whisper-small)

    print("=" * 78)
    print("PART 1 — HEARING: user voice notes through AURA's own STT")
    print("=" * 78)
    results = {}
    for name in sorted(EXPECTED):
        mp3 = os.path.join(FOLDER, name + ".mp3")
        if not os.path.isfile(mp3):
            print(f"[{name}] MISSING {mp3}")
            continue
        audio = decode_audio(mp3)                      # float32 mono 16k (FFmpeg path)
        pcm = _pcm16(audio)
        t0 = time.perf_counter()
        try:
            tr = stt.transcribe(pcm)                   # mode=AUTO like live interactive
        except Exception as exc:                        # noqa: BLE001
            print(f"[{name}] STT ERROR {type(exc).__name__}: {exc}")
            continue
        dt = time.perf_counter() - t0
        shown = display_transcript(tr.raw)          # what the on-screen transcript renders now
        exp_roman = roman_transcript(EXPECTED[name])
        sim = max(_similarity(shown, EXPECTED[name]), _similarity(shown, exp_roman))
        results[name] = sim
        print(f"[{name}] lang={tr.language} conf={tr.confidence:.3f} "
              f"dur={tr.duration:.2f}s stt={dt:.2f}s | on-screen match={sim:.2f}")
        print(f"    heard(raw) : {tr.raw!r}")
        print(f"    shown      : {shown!r}")
        print(f"    expected   : {EXPECTED[name]!r}")

    print()
    print("=" * 78)
    print("PART 2 — SPEAKING: AURA TTS closed-loop (what AURA says, verified by ASR)")
    print("=" * 78)
    try:
        from piper_tts_cli import synthesize_speech
        out_wav = os.path.join(os.path.dirname(FOLDER), "scratch", "aura_reply_closedloop.wav")
        reply = ("Aaj mausam bohot khushgawar hai. Zaroori kaam ghalat waqt par nahi "
                 "karna chahiye. Subah 9 baje meeting schedule ho gayi hai.")
        wav = synthesize_speech(reply, "female", out_wav)
        print(f"  synthesized reply -> {out_wav} ({len(wav)} bytes)")
        audio = decode_audio(out_wav)
        tr = stt.transcribe(_pcm16(audio))
        shown = roman_transcript(tr.raw)
        sim = _similarity(shown, reply)
        print(f"  ASR heard back : {tr.raw!r}")
        print(f"  match vs reply : {sim:.2f}  (lang={tr.language}, conf={tr.confidence:.3f})")
    except Exception as exc:  # noqa: BLE001
        import traceback
        print("  TTS closed-loop failed:", type(exc).__name__, exc)
        traceback.print_exc()

    print()
    print("Summary (hearing accuracy per voice note):")
    for k, v in sorted(results.items()):
        print(f"  {k}: {v:.2f}")


if __name__ == "__main__":
    main()
