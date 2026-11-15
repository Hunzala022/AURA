"""Isolated CPU bilingual recognition; no UI-language or reference inputs.

One encoder pass, evidence-ranked English/Urdu language tokens, one deterministic
beam decode. Unsupported dominant language is recorded, never an oracle label.
This module is not imported by production VoiceService.
"""
from dataclasses import dataclass,asdict
import math,time,zlib
import numpy as np

@dataclass(frozen=True)
class Recognition:
    raw_stt_text:str
    language:str
    language_probabilities:tuple
    global_language:str
    language_uncertain:bool
    confidence:float
    token_ids:tuple
    avg_log_probability:float
    no_speech_probability:float
    phase_seconds:tuple
    audio_seconds:float
    generation_attempts:int=1
    alternatives:tuple=()

def repeated_words(text):
    import re
    if re.search(r'(?<!\w)(\w+)(?:[\s,]+\1){2,}(?!\w)',text,re.I):
        return True
    # A looping decoder can repeat a phrase without tripling any one word.
    words=re.findall(r'\w+',text.casefold())
    for width in range(2,7):
        for start in range(len(words)-2*width-1):
            block=words[start:start+width]
            if (words[start+width:start+2*width]==block and
                    words[start+2*width:start+2*width+2]==block[:2]):
                return True
    return False

def degenerate(text,ids):
    data=text.encode('utf-8')
    return len(ids)>=444 or (len(data)>0 and len(data)/len(zlib.compress(data))>2.4) or repeated_words(text)

def choose_hypothesis(hypotheses):
    usable=[h for h in hypotheses if not degenerate(h[1],h[4])]
    return max(usable or hypotheses,key=lambda h:h[2]),not bool(usable)

class BilingualCPURecognizer:
    def __init__(self,path,*,threads=4,beam=5,dual=False):
        from faster_whisper import WhisperModel
        self.dual=dual;self.beam=beam;self.threads=threads;t=time.perf_counter()
        self.model=WhisperModel(str(path),device='cpu',compute_type='int8',cpu_threads=threads,num_workers=1,local_files_only=True)
        self.load_seconds=time.perf_counter()-t
        assert self.model.model.device=='cpu' and self.model.model.compute_type in ('int8','int8_float32')
    def transcribe(self,audio,sample_rate=16000):
        from faster_whisper.vad import get_speech_timestamps,collect_chunks,VadOptions
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer
        if sample_rate!=16000 or not isinstance(audio,np.ndarray) or audio.ndim!=1 or not np.isfinite(audio).all():raise ValueError('Expected finite mono 16 kHz PCM')
        if not 0<len(audio)<=30*16000:raise ValueError('Explicitly bounded utterance required')
        start=time.perf_counter();segments=get_speech_timestamps(audio,VadOptions(min_silence_duration_ms=500));pieces,_=collect_chunks(audio,segments)
        clean=np.concatenate(pieces) if pieces else np.zeros(0,dtype=np.float32);vad=time.perf_counter()
        if not len(clean):return Recognition('','unknown',(),'unknown',True,0.,(),0.,1.,(('vad',vad-start),('total',vad-start)),len(audio)/16000,0)
        features=pad_or_trim(self.model.feature_extractor(clean));feature_end=time.perf_counter();encoded=self.model.encode(features);encoder_end=time.perf_counter()
        all_probs=self.model.model.detect_language(encoded)[0]
        parsed=tuple((token.replace('<|','').replace('|>',''),float(prob)) for token,prob in all_probs)
        relevant=[(lang,p) for lang,p in parsed if lang in ('en','ur')]
        if len(relevant)!=2:raise ValueError('Bilingual language evidence unavailable')
        language,prob=max(relevant,key=lambda x:x[1]);global_language=max(parsed,key=lambda x:x[1])[0]
        uncertain=prob<.25 or abs(relevant[0][1]-relevant[1][1])<.10
        language_end=time.perf_counter();hypotheses=[]
        for candidate in (('en','ur') if self.dual else (language,)):
            tok=Tokenizer(self.model.hf_tokenizer,self.model.model.is_multilingual,task='transcribe',language=candidate)
            prompt=list(tok.sot_sequence)+[tok.no_timestamps]
            result=self.model.model.generate(encoded,[prompt],beam_size=self.beam,patience=1,num_hypotheses=1,length_penalty=1,repetition_penalty=1,no_repeat_ngram_size=0,max_length=448,return_scores=True,return_no_speech_prob=True,suppress_blank=True,suppress_tokens=[-1],sampling_topk=1,sampling_temperature=1)[0]
            ids=tuple(result.sequences_ids[0]);avg=float(result.scores[0])*len(ids)/(len(ids)+1);no_speech=float(result.no_speech_prob)
            hypotheses.append((candidate,tok.decode(ids).strip(),avg,no_speech,ids))
        chosen,failed_quality=choose_hypothesis(hypotheses);language,raw,avg,no_speech,ids=chosen
        if self.dual:uncertain=abs(hypotheses[0][2]-hypotheses[1][2])<.10 and hypotheses[0][1]!=hypotheses[1][1]
        uncertain=uncertain or failed_quality
        end=time.perf_counter()
        return Recognition(raw,language,parsed,global_language,uncertain,math.exp(avg)*(1-no_speech),ids,avg,no_speech,(('vad',vad-start),('features',feature_end-vad),('encoder',encoder_end-feature_end),('language_resolution',language_end-encoder_end),('decode',end-language_end),('total',end-start)),len(audio)/16000,len(hypotheses),tuple((h[0],h[1],h[2]) for h in hypotheses))
