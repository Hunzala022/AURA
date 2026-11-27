"""Optional CPU engines. Only explicit local verified asset paths are accepted."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import threading
import time

from core.application_contracts import LanguageMode, VoicePersona
from core.provider_contracts import AudioChunk, AudioFormat

ROOT=Path(__file__).resolve().parents[2]
VOICE_MAP = {
    ('english', 'female'): ('kokoro', 'af_bella'),
    ('english', 'male'): ('kokoro', 'am_michael'),
    ('roman_urdu', 'female'): ('kokoro', 'hf_beta'),
    ('roman_urdu', 'male'): ('kokoro', 'hm_omega'),
}


class VoiceUnavailable(RuntimeError):pass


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
    def __init__(self,root=ROOT):self.root=Path(root);self._verified={}
    def file(self,component,name):
        path=self.root/'models/voice'/component/name
        try:
            stat=path.stat();identity=(stat.st_size,stat.st_mtime_ns)
            if self._verified.get(path)==identity:return path
            data=json.loads((self.root/'voice_assets.lock.json').read_text())
            row=next(r for r in data['files'] if r['path']==path.relative_to(self.root).as_posix())
            h=hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
            if h.hexdigest()!=row['sha256']:raise ValueError()
        except Exception:raise VoiceUnavailable('Voice asset missing or invalid') from None
        self._verified[path]=identity;return path


@dataclass(frozen=True)
class Transcript:
    raw: str
    language: str
    confidence: float
    duration: float
    processing_seconds: float
    language_confidence: float | None=None


class LocalSTT:
    def __init__(self,assets=None,*,model_size='small'):
        if model_size not in ('small','medium'):raise ValueError('Unsupported local STT model')
        self.assets=assets or Assets();self.component='whisper-'+model_size;self.model=None;self.lock=threading.Lock()
    def transcribe(self,pcm,mode=LanguageMode.AUTO):
        import numpy as np
        if not pcm or len(pcm)%2:raise ValueError('PCM16 mono required')
        audio=np.frombuffer(pcm,dtype='<i2').astype(np.float32)/32768
        if len(audio)>16000*30:raise ValueError('Utterance exceeds 30 seconds')

        # ---- Automatic Gain Control (AGC) ----------------------------------
        # Some laptop microphones (especially thermal/array endpoints) deliver
        # valid speech at 1-3% of full scale, which faster-whisper hears as
        # near-silence and returns '' for. Normalize quiet-but-real audio up to
        # a healthy decode level. Genuine digital silence (rms ~ 0) is left
        # untouched so it can still be detected and reported honestly.
        rms_lin = float(np.sqrt(np.mean(audio ** 2)))
        if rms_lin > 1e-5:  # not pure digital zero
            target_rms = 0.08  # ~8% RMS == comfortable speech level for whisper
            gain = min(target_rms / rms_lin, 24.0)
            if gain > 1.2:
                audio = np.clip(audio * gain, -0.98, 0.98)

        started=time.perf_counter()
        with self.lock:
            if self.model is None:
                import psutil
                if psutil.virtual_memory().available<512*1024**2:raise VoiceUnavailable('Insufficient free memory for optional speech')
                for name in ['model.bin','config.json','tokenizer.json','vocabulary.txt']:self.assets.file(self.component,name)
                from faster_whisper import WhisperModel
                self.model=WhisperModel(str(self.assets.file(self.component,'model.bin').parent),device='cpu',compute_type='int8',cpu_threads=4,num_workers=1,local_files_only=True)
            language={'english':'en','roman_urdu':'ur','auto':None}[LanguageMode(mode).value]
            segments, info = self.model.transcribe(
                audio,
                language=language,
                task='transcribe',
                beam_size=1,
                vad_filter=True,
                vad_parameters={'min_silence_duration_ms': 250, 'speech_pad_ms': 150},
                condition_on_previous_text=False,
                temperature=0.0,
            )
            segments=list(segments)
            text=''.join(s.text for s in segments).strip()
            # Never drop uncertain words/segments and execute the remaining fragment.
            confidence=min((math.exp(s.avg_logprob)*(1-s.no_speech_prob) for s in segments),default=0.)
            return Transcript(text,info.language,confidence,len(audio)/16000,time.perf_counter()-started,
                              float(info.language_probability) if language is None else None)


class LocalTTS:
    def __init__(self,assets=None):self.assets=assets or Assets();self.engine=None;self.engine_key=None;self.lock=threading.Lock()
    def synthesize(self,text,language,voice,stream_id):
        import numpy as np
        import onnxruntime as ort
        language=LanguageMode(language);voice=VoicePersona(voice)
        component,identifier=VOICE_MAP[(language.value,voice.value)]
        with self.lock:
            if self.engine_key!=component:
                self.engine=None;self.engine_key=None
                import psutil
                if psutil.virtual_memory().available<512*1024**2:raise VoiceUnavailable('Insufficient free memory for optional speech')
                if component=='kokoro':
                    from kokoro_onnx import Kokoro
                    model=self.assets.file(component,'kokoro-v1.0.onnx');voices=self.assets.file(component,'voices-v1.0.bin')
                    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
                    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
                    self.engine=Kokoro.from_session(_KokoroSession(session),str(voices))
                else:
                    from piper import PiperVoice
                    from piper.config import PiperConfig
                    model=self.assets.file(component,identifier+'.onnx');config=self.assets.file(component,identifier+'.onnx.json')
                    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
                    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
                    self.engine=PiperVoice(session=session,config=PiperConfig.from_dict(json.loads(config.read_text(encoding='utf-8'))),use_tashkeel=False)
                self.engine_key=component
            if component == 'kokoro':
                if language == LanguageMode.ROMAN_URDU:
                    from core.voice_language import roman_to_devanagari_codeswitch
                    kokoro_text = roman_to_devanagari_codeswitch(text)
                    lang_code = 'hi'
                else:
                    kokoro_text = text
                    lang_code = 'en-us'
                audio, rate = self.engine.create(kokoro_text, voice=identifier, speed=1.0, lang=lang_code)
                blocks = [((rate, (np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes()))]
            else:
                chunks=self.engine.synthesize(text)
                blocks=((c.sample_rate,c.audio_int16_bytes) for c in chunks)
                rate=22050
            sequence=0
            for block in blocks:
                if isinstance(block,tuple):rate,block=block
                size=int(rate*.02)*2
                for offset in range(0,len(block),size):
                    yield AudioChunk(stream_id,sequence,block[offset:offset+size],AudioFormat(rate));sequence+=1
            yield AudioChunk(stream_id,sequence,b'',AudioFormat(rate),True)
