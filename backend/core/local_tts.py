"""Local TTS adapters that honour each ONNX model's real input contract.

The installed kokoro-onnx build feeds `speed` as int32 while kokoro-v1.0.onnx
declares float32 (verified with onnxruntime: input_ids int64, style float[1,256],
speed float[1]). Rather than casting blindly, this adapter drives the session with
the declared dtypes and keeps the package only for text normalisation/phonemes.

Piper Urdu is unchanged and exercised through its own public API.
"""
from dataclasses import dataclass
import numpy as np

KOKORO_SAMPLE_RATE=24000
PIPER_SAMPLE_RATE=22050

@dataclass(frozen=True)
class SynthesizedAudio:
    samples: object
    sample_rate: int
    engine: str

    @property
    def seconds(self):return round(len(self.samples)/self.sample_rate,3)

    @property
    def peak(self):return float(np.max(np.abs(self.samples))) if len(self.samples) else 0.0

    def report(self):
        return {'engine':self.engine,'seconds':self.seconds,'sample_rate':self.sample_rate,
                'peak':round(self.peak,4),'silent':self.peak<1e-3,'samples':int(len(self.samples))}

class KokoroEnglishVoice:
    """English synthesis with the model's declared input types."""
    ENGINE='kokoro-onnx english'

    def __init__(self,model_path,voices_path,voice='af_sarah'):
        from kokoro_onnx import Kokoro
        self._kokoro=Kokoro(str(model_path),str(voices_path))
        self._inputs={item.name:item.type for item in self._kokoro.sess.get_inputs()}
        available=list(self._kokoro.get_voices())
        self.voice=voice if voice in available else available[0]

    def synthesize(self,text,voice=None,speed=1.0,lang='en-us'):
        kokoro=self._kokoro
        phonemes=kokoro.tokenizer.phonemize(str(text),lang)
        from kokoro_onnx import MAX_PHONEME_LENGTH
        phonemes=phonemes[:MAX_PHONEME_LENGTH]
        tokens=np.array(kokoro.tokenizer.tokenize(phonemes),dtype=np.int64)
        style=np.array(kokoro.voices[voice or self.voice][len(tokens)],dtype=np.float32)
        feed={
            'input_ids':np.array([[0,*tokens.tolist(),0]],dtype=np.int64),
            'style':style,
            'speed':np.array([float(speed)],dtype=np.float32),
        }
        unexpected=set(feed)-set(self._inputs)
        if unexpected:raise ValueError('Kokoro input mismatch: '+','.join(sorted(unexpected)))
        waveform=kokoro.sess.run(None,feed)[0]
        audio=np.asarray(waveform,dtype=np.float32).reshape(-1)
        return SynthesizedAudio(audio,KOKORO_SAMPLE_RATE,self.ENGINE)

class PiperUrduVoice:
    """Urdu synthesis through the existing piper-tts public API."""
    ENGINE='piper ur_PK'

    def __init__(self,model_path):
        from piper import PiperVoice
        self._voice=PiperVoice.load(str(model_path))

    def synthesize(self,text):
        arrays=[];rate=PIPER_SAMPLE_RATE
        for chunk in self._voice.synthesize(str(text)):
            arrays.append(np.asarray(chunk.audio_float_array,dtype=np.float32))
            rate=getattr(chunk,'sample_rate',rate)
        audio=np.concatenate(arrays) if arrays else np.zeros(1,dtype=np.float32)
        return SynthesizedAudio(audio,int(rate),self.ENGINE)

def write_wav(audio,path):
    """Write 16-bit mono PCM; used by tests and the acceptance runner."""
    import wave
    samples=np.clip(np.asarray(audio.samples,dtype=np.float32),-1,1)
    with wave.open(str(path),'wb') as handle:
        handle.setnchannels(1);handle.setsampwidth(2);handle.setframerate(audio.sample_rate)
        handle.writeframes((samples*32767).astype('<i2').tobytes())
    return str(path)
