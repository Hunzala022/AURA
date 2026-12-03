"""Optional CPU engines. Only explicit local verified asset paths are accepted."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import threading
import time

from core.application_contracts import LanguageMode, VoicePersona
from core.provider_contracts import AudioChunk, AudioFormat

ROOT = Path(__file__).resolve().parents[2]
# Phase 1C: native Pakistani Urdu Piper voices are the primary path for Roman
# Urdu (no more Kokoro-Hindi hf_beta/hm_omega workaround): one consistent Urdu
# voice for the whole utterance avoids the jarring mid-sentence timbre switch.
# Kokoro (af_bella/am_michael) stays strictly for pure English mode.
VOICE_MAP = {
    ('english', 'female'): ('kokoro', 'af_bella'),
    ('english', 'male'): ('kokoro', 'am_michael'),
    ('roman_urdu', 'female'): ('piper-female', 'ur_PK-aegis_female-medium'),
    ('roman_urdu', 'male'): ('piper-male', 'ur_PK-fasih-medium'),
    ('piper_ur', 'female'): ('piper-female', 'ur_PK-aegis_female-medium'),
    ('piper_ur', 'male'): ('piper-male', 'ur_PK-fasih-medium'),
}

_CLAUSE_CONJUNCTIONS = {
    'aur', 'lekin', 'magar', 'ke', 'phir', 'kyunki', 'to',
    'and', 'but', 'or', 'so', 'because', 'then', 'while',
}
_SPEAKABLE_RE = re.compile(r'[A-Za-z0-9\u0900-\u097f\u0600-\u06ff]')


def _has_speakable(text: str) -> bool:
    return bool(_SPEAKABLE_RE.search(text or ''))


def split_tts_clauses(text: str, max_words: int = 8) -> list[str]:
    """Split text into fast-streaming clauses (capping the opening clause for low latency)."""
    cleaned = (text or '').strip()
    if not cleaned or not _has_speakable(cleaned):
        return []
    raw_clauses = re.split(r'(?<=[.!?۔,;:\n])\s+', cleaned)
    clauses: list[str] = []
    for cl in raw_clauses:
        cl = cl.strip()
        if not cl or not _has_speakable(cl):
            continue
        if clauses and len(cl) <= 2:
            clauses[-1] = f'{clauses[-1]} {cl}'
        else:
            clauses.append(cl)
    if not clauses:
        return []

    # Split an overly long opening clause on an early conjunction so audio starts quickly
    first_words = clauses[0].split()
    if len(first_words) > max_words:
        split_idx = None
        for idx in range(3, min(len(first_words) - 1, max_words + 1)):
            if first_words[idx].lower().strip(',.;:') in _CLAUSE_CONJUNCTIONS:
                split_idx = idx
                break
        if split_idx is not None:
            head = ' '.join(first_words[:split_idx]).strip()
            tail = ' '.join(first_words[split_idx:]).strip()
            if head and tail:
                clauses = [head, tail, *clauses[1:]]
    return clauses


class VoiceUnavailable(RuntimeError):
    pass


class _KokoroSession:
    """kokoro-onnx speed tensor adaptor and transparent attribute proxy."""

    def __init__(self, session):
        self.session = session
        self._model_path = getattr(session, '_model_path', '')

    def __getattr__(self, name):
        return getattr(self.session, name)

    def run(self, outputs, inputs):
        import numpy as np
        values = dict(inputs)
        if any(i.name == 'speed' and i.type == 'tensor(float)' for i in self.session.get_inputs()):
            values['speed'] = np.asarray(values['speed'], dtype=np.float32)
        return self.session.run(outputs, values)


class Assets:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self._verified = {}

    def file(self, component, name):
        path = self.root / 'models/voice' / component / name
        try:
            stat = path.stat()
            identity = (stat.st_size, stat.st_mtime_ns)
            if self._verified.get(path) == identity:
                return path
            data = json.loads((self.root / 'voice_assets.lock.json').read_text())
            row = next(r for r in data['files'] if r['path'] == path.relative_to(self.root).as_posix())
            h = hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda: f.read(1024 * 1024), b''):
                    h.update(block)
            if h.hexdigest() != row['sha256']:
                raise ValueError()
        except Exception:
            raise VoiceUnavailable('Voice asset missing or invalid') from None
        self._verified[path] = identity
        return path


@dataclass(frozen=True)
class Transcript:
    raw: str
    language: str
    confidence: float
    duration: float
    processing_seconds: float
    language_confidence: float | None = None


class LocalSTT:
    def __init__(self, assets=None, *, model_size='small'):
        if model_size not in ('small', 'medium'):
            raise ValueError('Unsupported local STT model')
        self.assets = assets or Assets()
        self.component = 'whisper-' + model_size
        self.model = None
        self.lock = threading.Lock()

    def transcribe(self, pcm, mode=LanguageMode.AUTO):
        import numpy as np
        if not pcm or len(pcm) % 2:
            raise ValueError('PCM16 mono required')
        audio = np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768
        if len(audio) > 16000 * 30:
            raise ValueError('Utterance exceeds 30 seconds')

        rms_lin = float(np.sqrt(np.mean(audio ** 2)))
        if rms_lin > 1e-5:
            target_rms = 0.08
            gain = min(target_rms / rms_lin, 24.0)
            if gain > 1.2:
                audio = np.clip(audio * gain, -0.98, 0.98)

        started = time.perf_counter()
        with self.lock:
            if self.model is None:
                import psutil
                if psutil.virtual_memory().available < 512 * 1024 ** 2:
                    raise VoiceUnavailable('Insufficient free memory for optional speech')
                for name in ['model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt']:
                    self.assets.file(self.component, name)
                from faster_whisper import WhisperModel
                self.model = WhisperModel(
                    str(self.assets.file(self.component, 'model.bin').parent),
                    device='cpu',
                    compute_type='int8',
                    cpu_threads=4,
                    num_workers=1,
                    local_files_only=True,
                )
            language = {'english': 'en', 'roman_urdu': 'ur', 'auto': None}[LanguageMode(mode).value]
            segments, info = self.model.transcribe(
                audio,
                language=language,
                task='transcribe',
                beam_size=1,
                vad_filter=True,
                vad_parameters={'min_silence_duration_ms': 250, 'speech_pad_ms': 150},
                condition_on_previous_text=False,
                compression_ratio_threshold=1.8,
                no_repeat_ngram_size=3,
                temperature=0.0,
            )
            segments = list(segments)
            text = ''.join(s.text for s in segments).strip()
            confidence = min((math.exp(s.avg_logprob) * (1 - s.no_speech_prob) for s in segments), default=0.0)
            return Transcript(
                text,
                info.language,
                confidence,
                len(audio) / 16000,
                time.perf_counter() - started,
                float(info.language_probability) if language is None else None,
            )


class LocalTTS:
    def __init__(self, assets=None):
        self.assets = assets or Assets()
        self.engine = None
        self.engine_key = None
        self._engines: dict[tuple[str, str], object] = {}
        self._blended_styles: dict[tuple[str, str], object] = {}
        self.lock = threading.Lock()

    def _ensure_engine(self, component: str, identifier: str):
        """Load and cache ONNX TTS engine under self.lock."""
        import onnxruntime as ort
        cache_key = (component, identifier if component != 'kokoro' else 'default')
        if cache_key in self._engines:
            eng = self._engines[cache_key]
            self.engine = eng
            self.engine_key = component
            return eng

        import psutil
        if psutil.virtual_memory().available < 512 * 1024 ** 2:
            raise VoiceUnavailable('Insufficient free memory for optional speech')

        threads = min(6, os.cpu_count() or 4)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1

        if component == 'kokoro':
            from kokoro_onnx import Kokoro
            model = self.assets.file(component, 'kokoro-v1.0.onnx')
            voices = self.assets.file(component, 'voices-v1.0.bin')
            session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
            eng = Kokoro.from_session(_KokoroSession(session), str(voices))
            try:
                vmap = eng.voices
                if 'hf_beta' in vmap and 'af_bella' in vmap:
                    self._blended_styles[('roman_urdu', 'female')] = 0.85 * vmap['hf_beta'] + 0.15 * vmap['af_bella']
                if 'hm_omega' in vmap and 'am_michael' in vmap:
                    self._blended_styles[('roman_urdu', 'male')] = 0.85 * vmap['hm_omega'] + 0.15 * vmap['am_michael']
            except Exception:
                pass
        else:
            from piper import PiperVoice
            from piper.config import PiperConfig
            model = self.assets.file(component, identifier + '.onnx')
            config_path = self.assets.file(component, identifier + '.onnx.json')
            session = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
            piper_cfg = PiperConfig.from_dict(json.loads(config_path.read_text(encoding='utf-8')))
            try:
                eng = PiperVoice(session=session, config=piper_cfg, use_tashkeel=False)
            except TypeError:
                eng = PiperVoice(session=session, config=piper_cfg)

        self._engines[cache_key] = eng
        self.engine = eng
        self.engine_key = component
        return eng

    def _synthesize_clause(
        self,
        clause: str,
        language: LanguageMode,
        voice: VoicePersona,
        component: str,
        identifier: str,
    ) -> list[tuple[int, bytes]]:
        import numpy as np
        if not _has_speakable(clause):
            return []
        with self.lock:
            eng = self._ensure_engine(component, identifier)
            if component == 'kokoro':
                if language == LanguageMode.ROMAN_URDU:
                    from core.voice_language import roman_urdu_to_ipa, _split_ipa_chunks
                    style_vec = self._blended_styles.get(('roman_urdu', voice.value), identifier)
                    ipa = roman_urdu_to_ipa(clause, getattr(eng, 'tokenizer', None))
                    if ipa and ipa.strip():
                        out_blocks: list[tuple[int, bytes]] = []
                        for sub_ipa in _split_ipa_chunks(ipa, max_len=450):
                            if not sub_ipa.strip():
                                continue
                            try:
                                audio, rate = eng.create(sub_ipa, voice=style_vec, speed=1.0, lang='hi', is_phonemes=True)
                            except ValueError as exc:
                                msg = str(exc).lower()
                                if 'phoneme' in msg or 'nothing to synthesize' in msg:
                                    continue
                                raise
                            pcm = (np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes()
                            out_blocks.append((int(rate), pcm))
                        return out_blocks
                    try:
                        audio, rate = eng.create(clause, voice=style_vec, speed=1.0, lang='hi')
                    except ValueError as exc:
                        msg = str(exc).lower()
                        if 'phoneme' in msg or 'nothing to synthesize' in msg:
                            return []
                        raise
                    return [(int(rate), (np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes())]
                else:
                    try:
                        audio, rate = eng.create(clause, voice=identifier, speed=1.0, lang='en-us')
                    except ValueError as exc:
                        msg = str(exc).lower()
                        if 'phoneme' in msg or 'nothing to synthesize' in msg:
                            return []
                        raise
                    return [(int(rate), (np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes())]
            else:
                piper_text = clause
                if not re.search(r'[\u0600-\u06ff]', piper_text):
                    from core.spoken_roman_urdu import roman_to_urdu_script
                    piper_text = roman_to_urdu_script(piper_text)
                if not _has_speakable(piper_text):
                    return []
                chunks = list(eng.synthesize(piper_text))
                out_blocks = []
                for c in chunks:
                    pcm = getattr(c, 'audio_int16_bytes', None)
                    if pcm is None:
                        arr = getattr(c, 'audio_float_array', None)
                        if arr is not None:
                            pcm = (np.clip(arr, -1, 1) * 32767).astype('<i2').tobytes()
                    if pcm:
                        out_blocks.append((int(getattr(c, 'sample_rate', 22050)), pcm))
                return out_blocks

    def _resolve_route(
        self,
        text: str,
        language,
        voice,
        engine: str | None,
    ) -> tuple[LanguageMode, VoicePersona, str, str]:
        lang_str = language.value if isinstance(language, LanguageMode) else str(language).lower()
        voice_str = voice.value if isinstance(voice, VoicePersona) else str(voice).lower()

        use_piper = (
            (engine == 'piper_ur')
            or (lang_str == 'piper_ur')
            or (voice_str == 'piper_ur')
        )
        if lang_str in ('piper_ur', 'auto'):
            lang_mode = LanguageMode.ROMAN_URDU if (use_piper or re.search(r'[\u0600-\u06ff]', text or '')) else LanguageMode.ENGLISH
        else:
            lang_mode = LanguageMode(lang_str)

        if voice_str == 'piper_ur':
            voice_persona = VoicePersona.FEMALE
        else:
            voice_persona = VoicePersona(voice_str)

        # Auto-route pure Perso-Arabic Urdu script (no Latin English tokens) to native Piper ur_PK
        if (
            not use_piper
            and lang_mode == LanguageMode.ROMAN_URDU
            and re.search(r'[\u0600-\u06ff]', text or '')
            and not re.search(r'[A-Za-z]', text or '')
        ):
            use_piper = True

        if use_piper:
            component, identifier = VOICE_MAP[('piper_ur', voice_persona.value)]
        else:
            component, identifier = VOICE_MAP[(lang_mode.value, voice_persona.value)]
        return lang_mode, voice_persona, component, identifier

    def synthesize(
        self,
        text,
        language,
        voice,
        stream_id,
        *,
        stream: bool = True,
        cancel_event: threading.Event | None = None,
        engine: str | None = None,
    ):
        lang_mode, voice_persona, component, identifier = self._resolve_route(text, language, voice, engine)
        rate = 22050 if component.startswith('piper') else 24000
        if not (text or '').strip():
            yield AudioChunk(stream_id, 0, b'', AudioFormat(rate), True)
            return
        clauses = split_tts_clauses(text) if stream else ([text.strip()] if _has_speakable(text) else [])
        if not clauses:
            yield AudioChunk(stream_id, 0, b'', AudioFormat(rate), True)
            return

        sequence = 0

        if not stream or len(clauses) <= 1:
            for cl in clauses:
                if cancel_event is not None and cancel_event.is_set():
                    break
                blocks = self._synthesize_clause(cl, lang_mode, voice_persona, component, identifier)
                for b_rate, block in blocks:
                    rate = b_rate
                    size = int(rate * 0.02) * 2
                    for offset in range(0, len(block), size):
                        if cancel_event is not None and cancel_event.is_set():
                            break
                        yield AudioChunk(stream_id, sequence, block[offset:offset + size], AudioFormat(rate))
                        sequence += 1
            yield AudioChunk(stream_id, sequence, b'', AudioFormat(rate), True)
            return

        # Producer-consumer clause streaming: synthesize clause N+1 while clause N plays
        q: queue.Queue = queue.Queue(maxsize=2)
        stop_producer = threading.Event()

        def _producer():
            try:
                for cl in clauses:
                    if stop_producer.is_set() or (cancel_event is not None and cancel_event.is_set()):
                        break
                    blocks = self._synthesize_clause(cl, lang_mode, voice_persona, component, identifier)
                    if stop_producer.is_set() or (cancel_event is not None and cancel_event.is_set()):
                        break
                    for b_rate, block in blocks:
                        while not stop_producer.is_set() and not (cancel_event is not None and cancel_event.is_set()):
                            try:
                                q.put((b_rate, block), timeout=0.05)
                                break
                            except queue.Full:
                                continue
            except Exception as exc:
                try:
                    q.put(exc, timeout=0.1)
                except Exception:
                    pass
            finally:
                try:
                    q.put(None, timeout=0.1)
                except Exception:
                    pass

        prod = threading.Thread(target=_producer, name='aura-tts-producer', daemon=True)
        prod.start()
        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    stop_producer.set()
                    break
                try:
                    item = q.get(timeout=0.05)
                except queue.Empty:
                    if not prod.is_alive():
                        break
                    continue
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise item
                b_rate, block = item
                rate = b_rate
                size = int(rate * 0.02) * 2
                for offset in range(0, len(block), size):
                    if cancel_event is not None and cancel_event.is_set():
                        stop_producer.set()
                        break
                    yield AudioChunk(stream_id, sequence, block[offset:offset + size], AudioFormat(rate))
                    sequence += 1
                if stop_producer.is_set():
                    break
        finally:
            stop_producer.set()
            prod.join(timeout=0.5)

        yield AudioChunk(stream_id, sequence, b'', AudioFormat(rate), True)
