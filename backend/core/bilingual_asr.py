"""Stage 3I CPU-first adaptive candidate path; frozen Stage 3H is unchanged."""
import math,time
import numpy as np
from stage3h_bilingual_runtime import BilingualCPURecognizer,Recognition,choose_hypothesis,repeated_words,degenerate

def acoustic_retry_required(avg, no_speech, language_probability, language_margin, degenerate_output):
    """Semantic executability is deliberately not an input to ASR escalation."""
    return (degenerate_output or math.exp(avg)*(1-no_speech)<.5
            or language_probability<.5 or language_margin<.1)


def context_hotwords(context):
    """Bounded names from host context, never references or arbitrary instructions."""
    from pathlib import PureWindowsPath
    import re
    values=[]
    for candidate in context.candidates:
        if candidate.kind not in ('file','folder','recipient','application'):continue
        name=PureWindowsPath(candidate.value).name
        if not name or len(name)>64 or not re.fullmatch(r"[\w .@+-]+",name):continue
        if name not in values:
            if len(' '.join([*values,name]))>384:break
            values.append(name)
        if len(values)>=24:break
    return ' '.join(values)


class AdaptiveBilingualCPURecognizer(BilingualCPURecognizer):
    def __init__(self,path,*,threads=4,beam=5,dual=False,device='cpu',compute_type='int8',use_context_hints=False):
        # Local exports only; acquisition is a separate explicit operation.
        from faster_whisper import WhisperModel
        import ctranslate2
        if device not in ('cpu','cuda'):raise ValueError('Explicit CPU or CUDA required')
        if compute_type not in ctranslate2.get_supported_compute_types(device):raise ValueError('Unsupported compute type')
        self.dual=dual;self.beam=beam;self.threads=threads;self.use_context_hints=use_context_hints
        start=time.perf_counter()
        self.model=WhisperModel(str(path),device=device,compute_type=compute_type,cpu_threads=threads,num_workers=1,local_files_only=True)
        self.load_seconds=time.perf_counter()-start

    def _decoder_order(self, ranked):
        return ranked

    def transcribe_with_context(self,audio,context,sample_rate=16000):
        from faster_whisper.vad import get_speech_timestamps,collect_chunks,VadOptions
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer
        if sample_rate!=16000 or not isinstance(audio,np.ndarray) or audio.ndim!=1 or not np.isfinite(audio).all() or not 0<len(audio)<=30*16000:raise ValueError('Bounded finite mono 16kHz required')
        start=time.perf_counter();segments=get_speech_timestamps(audio,VadOptions(min_silence_duration_ms=500));pieces,_=collect_chunks(audio,segments);clean=np.concatenate(pieces) if pieces else (audio if np.max(np.abs(audio))>0.01 else np.zeros(0,dtype=np.float32));vad=time.perf_counter()
        if not len(clean):return Recognition('','unknown',(),'unknown',True,0.,(),0.,1.,(('vad',vad-start),('total',vad-start)),len(audio)/16000,0)
        features=pad_or_trim(self.model.feature_extractor(clean));feature=time.perf_counter();encoded=self.model.encode(features);encoder=time.perf_counter()
        probs=tuple((t.replace('<|','').replace('|>',''),float(p)) for t,p in self.model.model.detect_language(encoded)[0]);relevant=sorted(((l,p) for l,p in probs if l in ('en','ur')),key=lambda x:x[1],reverse=True)
        if len(relevant)!=2:raise ValueError('Language evidence missing')
        language_end=time.perf_counter();hypotheses=[];timing=[]
        for language,prob in self._decoder_order(relevant):
            began=time.perf_counter();tok=Tokenizer(self.model.hf_tokenizer,self.model.model.is_multilingual,task='transcribe',language=language)
            hints_str = ('read ' + context_hotwords(context)).strip() if self.use_context_hints else None
            out=self.model.model.generate(encoded,[self.model.get_prompt(tok,[],without_timestamps=True,hotwords=hints_str)],beam_size=self.beam,patience=1,num_hypotheses=1,length_penalty=1,repetition_penalty=1,no_repeat_ngram_size=0,max_length=448,return_scores=True,return_no_speech_prob=True,suppress_blank=True,suppress_tokens=[-1],sampling_topk=1,sampling_temperature=1)[0]
            ids=tuple(out.sequences_ids[0]);avg=float(out.scores[0])*len(ids)/(len(ids)+1);no_speech=float(out.no_speech_prob);text=tok.decode(ids).strip();hypotheses.append((language,text,avg,no_speech,ids));timing.append(('decode_'+str(len(hypotheses)),time.perf_counter()-began))
            if len(hypotheses)==1 and text:
                _,bad=choose_hypothesis(hypotheses)
                if not acoustic_retry_required(avg,no_speech,prob,relevant[0][1]-relevant[1][1],bad):break

        chosen,bad=choose_hypothesis(hypotheses);language,text,avg,no_speech,ids=chosen
        uncertain=bad or (len(hypotheses)==2 and abs(hypotheses[0][2]-hypotheses[1][2])<.1 and hypotheses[0][1]!=hypotheses[1][1])
        end=time.perf_counter();phases=(('vad',vad-start),('mel',feature-vad),('encoder',encoder-feature),('language',language_end-encoder),*timing,('total',end-start))
        return Recognition(text,language,probs,max(probs,key=lambda x:x[1])[0],uncertain,math.exp(avg)*(1-no_speech),ids,avg,no_speech,phases,len(audio)/16000,len(hypotheses),tuple((h[0],h[1],h[2]) for h in hypotheses))
