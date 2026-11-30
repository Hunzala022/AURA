"""
A.U.R.A. Neural TTS In-Process & CLI Adapter
Synthesizes natural Pakistani Roman Urdu / Native Urdu via Piper ONNX
and English via Kokoro ONNX.
"""
import json
import os
import re
import sys
import wave
import numpy as np
from pathlib import Path

# Add backend directory to path
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from core.spoken_roman_urdu import roman_to_urdu_script, detect_conversational_language
except ImportError:
    # Minimal fallback lexicon if import fails
    def roman_to_urdu_script(t): return t
    def detect_conversational_language(t): return 'en'


def get_voice_models_dir() -> Path:
    candidates = [
        ROOT / "models" / "voice",
        ROOT.parent / "models" / "voice",
        Path(r"D:\AURA 1.0\models\voice"),
    ]
    for p in candidates:
        if p.exists() and (p / "piper-female").exists():
            return p
    return candidates[0]


class _DtypeSafeSession:
    """kokoro_onnx 0.4.x feeds int32 input_ids, but the kokoro-v1.0 ONNX export
    requires int64. Wraps the ORT session and casts the token input so English
    synthesis does not crash with 'Unexpected input data type'."""
    def __init__(self, sess):
        self._sess = sess

    def run(self, names, inputs, *args, **kwargs):
        feed = dict(inputs)
        if "input_ids" in feed and getattr(feed["input_ids"], "dtype", None) in (np.int32, np.int64):
            # kokoro ONNX export requires int64 tokens.
            feed["input_ids"] = feed["input_ids"].astype(np.int64)
        if "speed" in feed and getattr(feed["speed"], "dtype", None) == np.int32:
            # Model expects float speed; kokoro_onnx 0.4.x feeds int32.
            feed["speed"] = feed["speed"].astype(np.float32)
        return self._sess.run(names, feed, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._sess, name)


def synthesize_speech(text: str, voice_type: str = "female", out_wav: str | None = None) -> bytes:
    """Synthesize text to 16-bit mono PCM WAV bytes."""
    import onnxruntime as ort
    from piper import PiperVoice
    from piper.config import PiperConfig

    text = str(text).strip()
    if not text:
        raise ValueError("Empty text for TTS synthesis")

    models_dir = get_voice_models_dir()
    lang = detect_conversational_language(text)

    # 1. Urdu / Roman Urdu synthesis via Piper
    is_urdu = (lang in ('ur', 'roman_ur')) or re.search(r'[\u0600-\u06ff]', text) or any(
        w in text.lower().split() for w in ('hai', 'karo', 'karein', 'main', 'mein', 'aap', 'kaam', 'shukriya', 'theek')
    )

    if is_urdu:
        phonetic_urdu = roman_to_urdu_script(text)
        if voice_type.lower() == 'male':
            model_path = models_dir / "piper-male" / "ur_PK-fasih-medium.onnx"
        else:
            model_path = models_dir / "piper-female" / "ur_PK-aegis_female-medium.onnx"

        config_path = Path(str(model_path) + ".json")
        if not model_path.exists():
            raise FileNotFoundError(f"Piper ONNX model not found: {model_path}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(str(model_path), sess_options=options, providers=['CPUExecutionProvider'])
        config = PiperConfig.from_dict(json.loads(config_path.read_text(encoding='utf-8')))
        try:
            voice = PiperVoice(session=session, config=config, use_tashkeel=False)
        except TypeError:
            voice = PiperVoice(session=session, config=config)

        chunks = list(voice.synthesize(phonetic_urdu))
        if not chunks:
            raise RuntimeError("Piper synthesis returned empty audio")

        sample_rate = chunks[0].sample_rate
        raw_pcm = b''.join(c.audio_int16_bytes for c in chunks)
    else:
        # 2. English synthesis via Kokoro ONNX if available, else Piper
        kokoro_model = models_dir / "kokoro" / "kokoro-v1.0.onnx"
        kokoro_voices = models_dir / "kokoro" / "voices-v1.0.bin"
        if kokoro_model.exists() and kokoro_voices.exists():
            from kokoro_onnx import Kokoro
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            session = ort.InferenceSession(str(kokoro_model), sess_options=options, providers=['CPUExecutionProvider'])
            kokoro = Kokoro(str(kokoro_model), str(kokoro_voices))
            kokoro.sess = _DtypeSafeSession(session)
            kokoro_voice = "am_michael" if voice_type.lower() == 'male' else "af_nicole"
            audio_arr, sample_rate = kokoro.create(text, voice=kokoro_voice, speed=1.0, lang='en-us')
            raw_pcm = (np.clip(audio_arr, -1, 1) * 32767).astype('<i2').tobytes()
        else:
            # Fallback to Piper
            phonetic_urdu = roman_to_urdu_script(text)
            model_path = models_dir / "piper-female" / "ur_PK-aegis_female-medium.onnx"
            config_path = Path(str(model_path) + ".json")
            session = ort.InferenceSession(str(model_path), providers=['CPUExecutionProvider'])
            config = PiperConfig.from_dict(json.loads(config_path.read_text(encoding='utf-8')))
            try:
                voice = PiperVoice(session=session, config=config, use_tashkeel=False)
            except TypeError:
                voice = PiperVoice(session=session, config=config)
            chunks = list(voice.synthesize(phonetic_urdu))
            sample_rate = chunks[0].sample_rate
            raw_pcm = b''.join(c.audio_int16_bytes for c in chunks)

    # Encode to WAV bytes
    import io
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sample_rate)
        f.writeframes(raw_pcm)

    wav_bytes = buf.getvalue()
    if out_wav:
        Path(out_wav).write_bytes(wav_bytes)

    return wav_bytes


def main():
    if len(sys.argv) < 4:
        print("Usage: piper_tts_cli.py <text> <voice_type: female|male> <out_wav_path>")
        sys.exit(1)
    text = sys.argv[1]
    voice_type = sys.argv[2]
    out_wav = sys.argv[3]
    try:
        synthesize_speech(text, voice_type, out_wav)
        sys.exit(0)
    except Exception as e:
        print(f"TTS Error: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
