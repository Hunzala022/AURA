"""Optional voice coordinator. The only execution entry is submit_task(text).

No approval API is referenced here. Output is a reviewed status message, never
tool output, hidden audit, exception text or arbitrary model-generated content.
"""
from collections import deque
from contextlib import closing
from dataclasses import dataclass, field
import re
import math
import threading
import time
from uuid import uuid4

from core.application_contracts import ApplicationEvent, EventKind, TaskRequest, LanguageMode
from core.voice_language import LanguageResolver, execution_text, roman_transcript, status_response, summary_response
from core.voice_presentation import ConservativeDisplay, SCRIPT
from core.voice_ack import AcknowledgementCache, acknowledgement
from core.voice_literals import local_filename_review
from core.voice_diarization import analyze
from core.voice_audio import is_playback_active


# Local Whisper confidence is an average log-probability score, not a calibrated
# probability. Clear commands can score below 0.5 on quiet microphones; rejecting
# them makes voice control look deaf. Keep a lower floor and require a real text.
MIN_COMMAND_CONFIDENCE = 0.15


@dataclass
class _Session:
    id: str
    state: str='IDLE'
    task_id: str | None=None
    stream_id: str | None=None
    raw: str=''
    semantic: str=''
    visible: str=''
    response: str=''
    response_state: str | None=None
    speech_text: str=''
    presentation_reason: str='pending'
    language: str='english'
    decision_reason: str=''
    error: str | None=None
    requires_typed_review: bool=False
    review_reason: str | None=None
    literal_review: tuple=()
    sequence: int=0
    events: deque=field(default_factory=lambda:deque(maxlen=128))
    metrics: dict=field(default_factory=dict)
    cancel: threading.Event=field(default_factory=threading.Event)
    speech_cancel: threading.Event=field(default_factory=threading.Event)


class VoiceService:
    def __init__(self,backend,*,audio_input=None,audio_output=None,stt=None,tts=None,renderer=None):
        from core.voice_audio import LaptopInput,LaptopOutput
        from core.voice_engines import LocalSTT,LocalTTS
        self.backend=backend;self.input=audio_input or LaptopInput(automatic_endpoint=True);self.output=audio_output or LaptopOutput()
        self.stt=stt or LocalSTT();self.tts=tts or LocalTTS();self.resolver=LanguageResolver()
        self.lock=threading.RLock();self.sessions={};self.threads=[];self.active=None;self.closed=False
        self.recent=None;self.synthesis_lock=threading.Lock()
        self.renderer=renderer or ConservativeDisplay()
        self.ack_cache=AcknowledgementCache();self._warm_lock=threading.Lock()
        self._settings_key=None
        self._presentation_slot=threading.Lock()
        self.recent_spoken_responses=deque(maxlen=8)

    def _record_spoken_response(self,text):
        if text and text.strip():
            with self.lock:
                self.recent_spoken_responses.append(text.strip().casefold())

    def _is_acoustic_echo(self,transcript_text):
        from difflib import SequenceMatcher
        heard=transcript_text.strip().casefold().strip('.!?,؟')
        if not heard or len(heard)<3:return False
        with self.lock:
            candidates=list(self.recent_spoken_responses)
        for spoken in candidates:
            sp=spoken.strip().casefold().strip('.!?,؟')
            if not sp:continue
            ratio=SequenceMatcher(None,heard,sp).ratio()
            if ratio>=0.70 or (len(heard)>=8 and heard in sp) or (len(sp)>=8 and sp in heard):
                return True
        return False

    def _emit(self,session,state):
        with self.lock:
            session.state=state;session.sequence+=1
            ev=ApplicationEvent(session.task_id or session.id,session.sequence,EventKind.SPEECH_STATE,state,
                voice_session_id=session.id,stream_id=session.stream_id)
            session.events.append(ev)
            if hasattr(self.backend, '_listeners'):
                for fn in list(self.backend._listeners):
                    try:fn(ev)
                    except Exception:pass

    def _get(self,ident):
        if type(ident) is not str or ident not in self.sessions:raise ValueError('Unknown voice session')
        return self.sessions[ident]

    def snapshot(self,session_id):
        with self.lock:
            s=self._get(session_id)
            return {'version':1,'session_id':s.id,'task_id':s.task_id,'stream_id':s.stream_id,'state':s.state,
                    'raw_transcript':s.raw,'semantic_text':s.semantic,'visible_transcript':s.visible,
                    'raw_stt_text':s.raw,'semantic_task_text':s.semantic,'display_text':s.visible,
                    'speech_text':s.speech_text,'presentation_reason':s.presentation_reason,
                    'requires_typed_review':s.requires_typed_review,
                    'review_reason':s.review_reason,
                    'literal_review':s.literal_review,
                    'response':s.response,'response_state':s.response_state,'language':s.language,'decision_reason':s.decision_reason,
                    'error_code':s.error,'metrics':dict(s.metrics)}

    def events(self,session_id,after_sequence=0):
        if type(after_sequence) is not int or after_sequence<0:raise ValueError('Invalid cursor')
        with self.lock:
            s=self._get(session_id)
            return {'events':tuple(e for e in s.events if e.sequence>after_sequence),'cursor':s.sequence,
                    'gap':bool(s.events and after_sequence<s.events[0].sequence-1),'snapshot':self.snapshot(session_id)}

    def _prepare_audio(self):
        # Initialize PortAudio on the activating host thread before workers use it.
        # Optional fixture/provider implementations do not touch laptop hardware.
        from core.voice_audio import LaptopInput,LaptopOutput,devices
        if isinstance(self.input,LaptopInput) or isinstance(self.output,LaptopOutput):devices()

    def start(self):
        settings=self.backend.get_settings()
        if not settings.speech_enabled or self.closed:raise ValueError('Speech session disabled')
        self._prepare_audio()
        self.stop_speech()  # barge-in never calls cancel_task
        with self.lock:
            if self.active and self.sessions[self.active].state in ('STARTING','LISTENING','TRANSCRIBING'):raise ValueError('Capture is already active')
            session=_Session(str(uuid4()));self.sessions[session.id]=session;self.active=session.id
            self.input.device=settings.input_device;self.output.device=settings.output_device
            self._emit(session,'STARTING')
            worker=threading.Thread(target=self._capture,args=(session,settings),name='aura-voice-input',daemon=False)
            self.threads.append(worker);worker.start();return session.id

    def release(self,session_id):self.input.stop(self._get(session_id).id)

    def _schedule_relisten(self, source_session):
        """Opt-in hands-free conversation: reopen the mic after AURA spoke.

        Privacy invariant: only runs when settings.continuous_voice is explicitly
        True and while AURA is not still generating an audio reply (echo shield).
        A short debounce keeps the loop from fighting the tail of AURA's own
        speech or a burst of ambient noise after a response.
        """
        try:
            if self.closed:
                return
            s = self.backend.get_settings()
            if not getattr(s, 'continuous_voice', False) or not getattr(s, 'speech_enabled', True):
                return
            if source_session.cancel.is_set() or self.active in self.sessions:
                return
            if is_playback_active():
                return
        except Exception:
            return

        def _relisten():
            time.sleep(0.9)  # let the last audio tail and any reverb settle
            try:
                if self.closed or self.backend.get_settings() is None:
                    return
                # Guard against racing with another session start.
                with self.lock:
                    if self.active and self.sessions.get(self.active) is not None and \
                       self.sessions[self.active].state in ('STARTING', 'LISTENING', 'TRANSCRIBING'):
                        return
                    cur = self.backend.get_settings()
                    if not getattr(cur, 'continuous_voice', False) or self.closed:
                        return
                try:
                    self.start()
                except Exception:
                    pass
            except Exception:
                pass

        w = threading.Thread(target=_relisten, name='aura-continuous-listener', daemon=True)
        w.start()

    def cancel(self,session_id):
        s=self._get(session_id);s.cancel.set();self.input.stop(s.id);s.speech_cancel.set()
        if s.stream_id:self.output.stop(s.stream_id)
        self._emit(s,'IDLE')

    def stop_speech(self):
        with self.lock:
            for s in self.sessions.values():
                s.speech_cancel.set()
                if s.stream_id:self.output.stop(s.stream_id)
                if s.state=='SPEAKING':self._emit(s,'IDLE')

    def settings_changed(self):
        settings=self.backend.get_settings();key=(settings.language,settings.voice,settings.speech_enabled,settings.speech_acknowledgement,settings.output_device)
        if key!=self._settings_key:
            already_configured=self._settings_key is not None
            self.ack_cache.clear();self._settings_key=key
            if already_configured:self.stop_speech()
            if hasattr(self.output,'close'):self.output.close()
        if not self.backend.get_settings().speech_enabled:
            for s in tuple(self.sessions.values()):self.cancel(s.id);self._emit(s,'MUTED')

    def prepare(self):
        """Explicit optional warm-up; never opens a microphone or plays audio."""
        settings=self.backend.get_settings()
        if not settings.speech_enabled or self.closed:return False
        if not self._warm_lock.acquire(blocking=False):return False
        def warm():
            try:
                modes=(LanguageMode.ENGLISH,LanguageMode.ROMAN_URDU) if settings.language==LanguageMode.AUTO else (settings.language,)
                for mode in modes:
                    if self.closed:break
                    self.ack_cache.warm(self.tts,mode,settings.voice)
                current=self.backend.get_settings()
                if not self.closed and current.speech_enabled and (current.voice,current.language,current.output_device)==(settings.voice,settings.language,settings.output_device):
                    cached=self.ack_cache.get(modes[0],settings.voice)
                    if cached and hasattr(self.output,'prepare'):
                        self.output.device=settings.output_device;self.output.prepare(cached[0][1])
            except Exception:pass  # Optional warm-up cannot disable text or task execution.
            finally:self._warm_lock.release()
        worker=threading.Thread(target=warm,name='aura-voice-warm',daemon=False)
        self.threads.append(worker);worker.start();return True

    def _capture(self,s,settings):
        try:
            pcm=bytearray()
            for chunk in self.input.capture(s.id):
                if s.cancel.is_set() or not self.backend.get_settings().speech_enabled:return
                if s.state=='STARTING':
                    s.metrics.update(getattr(self.input,'metrics',{}));self._emit(s,'LISTENING')
                if chunk.stream_id!=s.id or chunk.format.sample_rate!=16000 or chunk.format.channels!=1:raise ValueError('Unsupported capture format')
                pcm.extend(chunk.pcm)
                if len(pcm)>16000*2*30:raise ValueError('Capture duration exceeded')
            s.metrics.update(getattr(self.input,'metrics',{}));s.metrics['capture_end']=time.perf_counter();self._emit(s,'TRANSCRIBING')
            if s.metrics.get('end_reason')=='duration_limit':
                pcm.clear();s.requires_typed_review=True;s.review_reason='other'
                s.response=('Recording reached its limit. Please type the full intended command for review.'
                            if settings.language!=LanguageMode.ROMAN_URDU else
                            'Recording ki muddat poori ho gai. Poori command type karke confirm karein.')
                raise ValueError('Potentially truncated capture requires review')
            raw_pcm = bytes(pcm)
            pcm.clear()
            s.metrics['decode_start']=time.perf_counter()
            transcript=self.stt.transcribe(raw_pcm,settings.language)
            speaker_count, segments = analyze(raw_pcm)
            if speaker_count > 1 and segments:
                last = segments[-1]
                if last.duration >= 0.30:
                    last_transcript = self.stt.transcribe(last.pcm, settings.language)
                    if last_transcript.raw.strip() and last_transcript.confidence >= MIN_COMMAND_CONFIDENCE:
                        transcript = last_transcript  # command comes from the final speaker
                s.metrics['multi_speaker']=True
                s.metrics['speaker_count']=speaker_count
                s.metrics['speaker_labels']=[seg.speaker for seg in segments]
                s.metrics['utterance_duration']=transcript.duration
            else:
                s.metrics['multi_speaker']=False
                s.metrics['speaker_count']=max(speaker_count, 1)
            s.metrics['decode_end']=time.perf_counter()
            s.metrics.update(transcript_ready=time.perf_counter(),utterance_duration=transcript.duration,
                             stt_seconds=transcript.processing_seconds,detected_language=transcript.language,
                             language_confidence=transcript.language_confidence,recognition_score=transcript.confidence,
                             transcript_length=len(transcript.raw))
            if s.cancel.is_set() or not self.backend.get_settings().speech_enabled:return
            s.raw=transcript.raw
            with self.lock:
                s.sequence+=1
                transcript_ev=ApplicationEvent(
                    s.task_id or s.id,
                    s.sequence,
                    EventKind.VOICE_TRANSCRIPT,
                    'TRANSCRIBED',
                    voice_session_id=s.id,
                    stream_id=s.stream_id,
                    text=transcript.raw
                )
                s.events.append(transcript_ev)
                if hasattr(self.backend, '_listeners'):
                    for fn in list(self.backend._listeners):
                        try:fn(transcript_ev)
                        except Exception:pass
            if not transcript.raw.strip():
                # Honest, non-silent failure: the mic produced no recognisable
                # speech phrase. Surface a clear message (and speak it only when
                # the desktop audio output is free) instead of silently dropping
                # the user's attempt. This block commonly fires when the OS
                # selected a muted/near-silent input endpoint.
                try:
                    audio_level = s.metrics.get('rms', 0.0) or 0.0
                    msg = ('Main aapki baat nahi sun sakoon ga. Microphone check karein ya dobara boliye.'
                           if settings.language == LanguageMode.ROMAN_URDU else
                           'I could not hear you clearly. Please check the microphone and try again.')
                    s.response = msg
                    s.response_state = 'FAILED'
                    s.error = 'no_audible_speech'
                    s.speech_text = msg
                    if settings.speech_enabled and not s.speech_cancel.is_set() and not is_playback_active():
                        resp = summary_response(msg, settings.language)
                        self._speak(s, resp)
                except Exception:
                    pass
                self._emit(s, 'IDLE')
                self._schedule_relisten(s)
                return
            if self._is_acoustic_echo(transcript.raw):
                s.error='acoustic_echo_suppressed'
                self._emit(s,'IDLE')
                self._schedule_relisten(s)
                return
            s.visible=self.renderer.fallback('pending').display_text if SCRIPT.search(transcript.raw) else transcript.raw
            s.metrics['normalization_start']=time.perf_counter()
            text=execution_text(transcript.raw)
            s.metrics['normalization_end']=time.perf_counter()
            if not math.isfinite(transcript.confidence) or transcript.confidence < MIN_COMMAND_CONFIDENCE:
                s.requires_typed_review=True;s.review_reason='low_acoustic_confidence'
                s.response=('Alfaaz saaf samajh nahi aaye. Command type karke confirm karein.'
                            if settings.language==LanguageMode.ROMAN_URDU else
                            'Speech was uncertain. Please type the intended command for review.')
                raise ValueError('Uncertain transcript requires typed review')
            # Spoken approval-shaped input is never routed to the approval channel.
            if text.strip().casefold().strip('.!?') in {'yes','approve','okay','ok','haan','han','جی','ہاں','منظور'}:
                raise ValueError('Use explicit software approval')
            s.literal_review=local_filename_review(text)
            if s.literal_review:
                s.requires_typed_review=True;s.review_reason='critical_filename_uncertainty'
                s.response=('File ka exact naam type karke confirm karein.'
                            if settings.language==LanguageMode.ROMAN_URDU else
                            'Please type the exact filename; the spoken name needs confirmation.')
                raise ValueError('Literal needs typed review')
            s.metrics['semantic_validation_end']=time.perf_counter()
            self._submit(s,text,settings.language,transcript.language)
        except Exception:
            if not s.cancel.is_set():
                s.review_reason=s.review_reason or 'other'
                s.error='voice_input_unavailable_or_uncertain'
                if s.response:
                    response = summary_response(s.response, settings.language)
                    s.speech_text = response.speech
                    s.response_state = 'FAILED'
                    if settings.speech_enabled and not s.speech_cancel.is_set():
                        self._speak(s, response)
                self._emit(s, 'FAILED')

    def _submit(self,s,text,mode,detected=None):
        decision=self.resolver.resolve(text,mode,detected=detected,recent=self.recent,habit=self.backend.language_preference())
        s.semantic=execution_text(text);s.language=decision.language.value;s.decision_reason=decision.reason
        s.visible=self.renderer.fallback('pending').display_text if SCRIPT.search(text) else text
        # Presentation and TTS text never replace semantic input.
        status=self.backend.submit_task(TaskRequest(s.semantic,'voice-'+s.id))
        s.task_id=status.task_id;s.metrics['task_submitted']=time.perf_counter();self.recent=s.language
        try:self.backend.remember_language(s.language)
        except Exception:pass  # Preference persistence is optional, never task authority.
        self._emit(s,'PROCESSING')
        worker=threading.Thread(target=self._respond,args=(s,),name='aura-voice-response',daemon=False)
        self.threads.append(worker);worker.start()
        if decision.language==LanguageMode.ROMAN_URDU:
            worker=threading.Thread(target=self._render_display,args=(s,text),name='aura-presentation',daemon=False)
            self.threads.append(worker);worker.start()

    def _render_display(self,s,text):
        # Never let optional presentation contend with this task's planning call.
        deadline=time.monotonic()+30
        try:
            while not self.closed and not s.cancel.is_set():
                if self.backend.task_status(s.task_id).state not in ('QUEUED','PLANNING','RUNNING'):break
                if time.monotonic()>deadline:return
                time.sleep(.05)
            if self.closed or s.cancel.is_set() or not self._presentation_slot.acquire(blocking=False):return
            try:result=self.renderer.render(text)
            finally:self._presentation_slot.release()
            with self.lock:
                if not self.closed and not s.cancel.is_set():
                    s.visible=result.display_text;s.presentation_reason=result.reason
                    s.metrics['display_ready']=time.perf_counter()
        except Exception:
            s.presentation_reason='rendering_unavailable'

    def present_task(self,task_id,text,*,summary=None,play_audio=True):
        """Trusted host binds typed submission to the same status response channel."""
        if self.backend.get_settings().speech_enabled and play_audio:self._prepare_audio()
        decision=self.resolver.resolve(text,self.backend.get_settings().language,recent=self.recent,habit=self.backend.language_preference())
        s=_Session(str(uuid4()),task_id=task_id,language=decision.language.value,decision_reason=decision.reason)
        if not play_audio:
            s.speech_cancel.set()
        if summary:
            s.response=summary
            s.speech_text=summary
            s.response_state='COMPLETED'
        self.recent=s.language
        try:self.backend.remember_language(s.language)
        except Exception:pass
        with self.lock:self.sessions[s.id]=s
        worker=threading.Thread(target=self._respond,args=(s,),daemon=False);self.threads.append(worker);worker.start()
        return s.id

    def present_task_result(self, task_id: str, spoken_summary: str | None = None, language: str | None = None) -> str | None:
        """Expose clean pre-summarized natural reply handoff from Orchestration.

        If spoken_summary is provided, it is sanitized and directly spoken.
        If omitted, summary_response() automatically cleans and summarizes raw task output.
        The optional language lets a chat-only handoff speak in the user's language
        instead of the last remembered voice language.
        """
        with self.lock:
            target_session = None
            for s in reversed(list(self.sessions.values())):
                if s.task_id == task_id:
                    target_session = s
                    break

        if not target_session:
            settings = self.backend.get_settings()
            if settings.speech_enabled:
                self._prepare_audio()
            lang = language or getattr(self, 'recent', None) or 'roman_urdu'
            target_session = _Session(str(uuid4()), task_id=task_id, language=lang)
            with self.lock:
                self.sessions[target_session.id] = target_session

        lang_mode = LanguageMode(target_session.language)
        if spoken_summary and spoken_summary.strip():
            cleaned = re.sub(r'<think>.*?</think>', '', spoken_summary, flags=re.DOTALL)
            # Preserve single underscores (filenames like hello_aura_live).
            cleaned = re.sub(r'\*\*|__', '', cleaned).strip()
            cleaned = re.sub(r'[#`~]', '', cleaned).strip()
            if len(cleaned) > 280:
                window = cleaned[:280]
                delim_indices = [window.rfind(d) for d in ('.', '?', '!', '।', '۔')]
                last_delim = max(delim_indices)
                if last_delim > 0:
                    cleaned = window[:last_delim + 1].strip()
                else:
                    cleaned = window.rsplit(' ', 1)[0].strip()
            if lang_mode == LanguageMode.ROMAN_URDU:
                from core.voice_language import roman_to_devanagari_codeswitch, ResponseText
                speech_text = roman_to_devanagari_codeswitch(cleaned)
                resp = ResponseText(cleaned, speech_text, lang_mode)
            else:
                from core.voice_language import ResponseText
                resp = ResponseText(cleaned, cleaned, lang_mode)
        else:
            raw_output = None
            if hasattr(self.backend, 'task_output'):
                try:
                    raw_output = self.backend.task_output(task_id)
                except Exception:
                    pass
            resp = summary_response(raw_output, lang_mode)

        target_session.response = resp.visible
        target_session.speech_text = resp.speech
        target_session.response_state = 'COMPLETED'
        target_session.metrics.setdefault('response_available', time.perf_counter())
        target_session.metrics['final_clause_available'] = time.perf_counter()

        if self.backend.get_settings().speech_enabled and not target_session.speech_cancel.is_set():
            worker = threading.Thread(target=self._speak, args=(target_session, resp), name='aura-pre-summarized-voice', daemon=False)
            self.threads.append(worker)
            worker.start()
        else:
            self._emit(target_session, 'MUTED')

        return target_session.id

    def _respond(self,s):
        try:
            self._respond_status(s)
        except Exception:
            if not self.closed and not s.cancel.is_set():
                s.error='speech_status_unavailable';self._emit(s,'FAILED')

    def _respond_status(self,s):
        last=None
        start_time=time.monotonic()
        ack_spoken=False
        while not self.closed and not s.cancel.is_set():
            status=self.backend.task_status(s.task_id)
            state=status.state
            now=time.monotonic()

            # Ultra-short natural ack on PROCESSING only if task execution takes > 1.2s
            if not ack_spoken and (now - start_time) >= 1.2:
                if state in ('QUEUED', 'PLANNING', 'RUNNING'):
                    if self.backend.get_settings().speech_acknowledgement and self.backend.get_settings().speech_enabled and not s.speech_cancel.is_set():
                        ack_resp = acknowledgement(s.language)
                        s.response = ack_resp.visible
                        s.speech_text = ack_resp.speech
                        s.response_state = 'PROCESSING'
                        s.metrics.setdefault('response_available', time.perf_counter())
                        s.metrics['acknowledgement_available'] = time.perf_counter()
                        self._speak(s, ack_resp)
                    ack_spoken = True

            if state!=last and state in ('WAITING_FOR_APPROVAL','PAUSED','COMPLETED','FAILED','DENIED','CANCELLED'):
                label=state
                if label!=last:
                    # On COMPLETED, synthesize a concise 1-2 sentence spoken summary from verified orchestrator output
                    if label == 'COMPLETED':
                        if s.response_state == 'COMPLETED' and s.speech_text:
                            last = label
                            return
                        raw_output = None
                        if hasattr(self.backend, 'task_output'):
                            try:
                                raw_output = self.backend.task_output(s.task_id)
                            except Exception:
                                pass
                        response = summary_response(raw_output, s.language)
                    else:
                        response = status_response(label, s.language)

                    s.response=response.visible;s.speech_text=response.speech;s.response_state=label
                    s.metrics.setdefault('response_available',time.perf_counter())
                    s.metrics['final_clause_available']=time.perf_counter()
                    if self.backend.get_settings().speech_enabled and not s.speech_cancel.is_set():
                        self._speak(s,response)
                    else:self._emit(s,'MUTED')
                    last=label
            if state in ('COMPLETED','FAILED','DENIED','CANCELLED'):return
            time.sleep(.05)

    def _speak(self,s,response):
        import re
        with self.synthesis_lock:
            if s.speech_cancel.is_set() or self.closed:return
            self._record_spoken_response(response.speech)
            self._record_spoken_response(response.visible)
            s.stream_id=str(uuid4());s.metrics.setdefault('tts_begin',time.perf_counter());self._emit(s,'SPEAKING')
            try:
                # Clause-by-clause streaming synthesis: split on . ? ! , or newline for instant playback
                raw_clauses = re.split(r'(?<=[.!?۔,\n])\s+', response.speech)
                clauses = []
                for cl in raw_clauses:
                    cl = cl.strip()
                    if not cl:
                        continue
                    if clauses and len(cl) <= 2:
                        clauses[-1] = f"{clauses[-1]} {cl}"
                    else:
                        clauses.append(cl)
                if not clauses:
                    clauses = [response.speech]

                from core.provider_contracts import AudioChunk,AudioFormat
                sequence=0;last_format=AudioFormat()
                settings=self.backend.get_settings()
                cached=self.ack_cache.get(response.language,settings.voice) if s.response_state=='PROCESSING' else None
                phase='acknowledgement' if s.response_state=='PROCESSING' else 'final'
                s.metrics[phase+'_synthesis_start']=time.perf_counter();s.metrics[phase+'_cache_hit']=cached is not None
                if cached:
                    for pcm,fmt in cached:
                        if s.speech_cancel.is_set() or s.cancel.is_set() or self.closed or not self.backend.get_settings().speech_enabled:return
                        if self.backend.get_settings().voice!=settings.voice:return
                        if s.task_id and not str(s.task_id).startswith('chat-'):
                            try:
                                task_state = self.backend.task_status(s.task_id).state
                            except Exception:
                                task_state = None
                            if task_state in ('CANCELLING','CANCELLED'):return
                        self.output.play(AudioChunk(s.stream_id,sequence,pcm,fmt));sequence+=1;last_format=fmt
                    clauses=[]
                for clause in clauses:
                    settings=self.backend.get_settings()
                    with closing(self.tts.synthesize(clause,response.language,settings.voice,s.stream_id)) as chunks:
                        for chunk in chunks:
                            if s.speech_cancel.is_set() or s.cancel.is_set() or self.closed or not self.backend.get_settings().speech_enabled:return
                            if s.task_id and not str(s.task_id).startswith('chat-'):
                                try:
                                    task_state = self.backend.task_status(s.task_id).state
                                except Exception:
                                    task_state = None
                                if task_state in ('CANCELLING','CANCELLED'):return
                            if chunk.stream_id!=s.stream_id:raise ValueError('Stale audio stream')
                            if not chunk.final:
                                last_format=chunk.format
                                self.output.play(AudioChunk(s.stream_id,sequence,chunk.pcm,chunk.format))
                                sequence+=1
                self.output.play(AudioChunk(s.stream_id,sequence,b'',last_format,True))
                s.metrics.setdefault('first_audio_estimate',getattr(self.output,'first_audio',{}).get(s.stream_id))
                s.metrics['output_endpoint']=getattr(self.output,'endpoints',{}).get(s.stream_id)
                s.metrics[phase+'_device_open_seconds']=getattr(self.output,'open_seconds',{}).get(s.stream_id)
                s.metrics[phase+'_first_output']=getattr(self.output,'first_audio',{}).get(s.stream_id)
                s.metrics['speech_complete']=time.perf_counter();self._emit(s,'IDLE')
                # Hands-free conversation: re-open the mic after AURA's reply.
                self._schedule_relisten(s)
            except Exception as exc:
                import logging
                logging.getLogger('voice').exception('Speech output failed for session %s stream %s', s.id, s.stream_id)
                s.error='speech_output_unavailable';self._emit(s,'FAILED')
            finally:
                self.output.stop(s.stream_id)
                if s.state=='SPEAKING':self._emit(s,'IDLE')

    def close(self,timeout=30):
        self.closed=True
        for s in tuple(self.sessions.values()):self.cancel(s.id)
        end=time.monotonic()+timeout
        for worker in self.threads:
            if worker is not threading.current_thread():
                try:
                    if worker.is_alive():
                        worker.join(max(0,end-time.monotonic()))
                except RuntimeError:
                    pass
        if hasattr(self.output,'close'):self.output.close()
        return not any(w.is_alive() for w in self.threads)
