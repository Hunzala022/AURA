"""Voice-engine test harness using the USER'S recorded voice notes.

Feeds each MP3 from 'VOice note test for voice engine' through AURA's own
production STT (core.voice_engines.LocalSTT, whisper-small, same class the live
daemon uses) and reports recognition accuracy vs the AURA_MANUAL_TEST_CASES.md
script. Then a TTS->ASR closed loop verifies what AURA actually says (objective
proxy for pronunciation without literal ears).

V-02 was recorded with "Hunzala Jazz" instead of "Ali" (user's choice); V-08
uses "Hey AURA" instead of "Hey Jarvis" (user's choice).
"""
import os
import re
import sys
import time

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


def main():
    from faster_whisper.audio import decode_audio
    from core.voice_engines import LocalSTT
    from core.voice_language import roman_transcript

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
        shown = roman_transcript(tr.raw)               # what the on-screen transcript renders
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
