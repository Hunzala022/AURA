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
from core.voice_language import LanguageResolver, ResponseText, execution_text, roman_transcript, display_transcript, status_response, summary_response
from core.voice_presentation import ConservativeDisplay, SCRIPT
from core.voice_ack import AcknowledgementCache, acknowledgement
from core.voice_literals import local_filename_review
from core.voice_diarization import analyze
from core.voice_audio import is_playback_active
from core.wake_word import WakeWordDetector, WakeWordListener


# Local Whisper confidence is an average log-probability score, not a calibrated
# probability. Clear commands can score below 0.5 on quiet microphones; rejecting
# them makes voice control look deaf. Keep a lower floor and require a real text.
MIN_COMMAND_CONFIDENCE = 0.15


@dataclass
class _Session:
    id: str
    state: str = 'IDLE'
    task_id: str | None = None
    stream_id: str | None = None
    raw: str = ''
    semantic: str = ''
    visible: str = ''
    response: str = ''
    response_state: str | None = None
    speech_text: str = ''
    presentation_reason: str = 'pending'
    language: str = 'english'
    decision_reason: str = ''
    error: str | None = None
    requires_typed_review: bool = False
    review_reason: str | None = None
    literal_review: tuple = ()
    sequence: int = 0
    events: deque = field(default_factory=lambda: deque(maxlen=128))
    metrics: dict = field(default_factory=dict)
    cancel: threading.Event = field(default_factory=threading.Event)
    speech_cancel: threading.Event = field(default_factory=threading.Event)


class VoiceService:
    def __init__(self, backend, *, audio_input=None, audio_output=None, stt=None, tts=None, renderer=None, wake_word_detector=None):
        from core.voice_audio import LaptopInput, LaptopOutput
        from core.voice_engines import LocalSTT, LocalTTS
        self.backend = backend
        try:
            init_settings = self.backend.get_settings()
        except Exception:
            init_settings = None
        aec_on = getattr(init_settings, 'aec_enabled', True)
        barge_on = getattr(init_settings, 'barge_in_enabled', True)
        self.input = audio_input or LaptopInput(
            automatic_endpoint=True,
            aec_enabled=aec_on,
            barge_in_enabled=barge_on,
            on_barge_in=self.stop_speech,
        )
        if hasattr(self.input, 'on_barge_in') and getattr(self.input, 'on_barge_in', None) is None:
            self.input.on_barge_in = self.stop_speech
        self.output = audio_output or LaptopOutput()
        self.stt = stt or LocalSTT()
        self.tts = tts or LocalTTS()
        self.resolver = LanguageResolver()
        self.lock = threading.RLock()
        self.sessions = {}
        self.threads = []
        self.active = None
        self.closed = False
        self.recent = None
        self.synthesis_lock = threading.Lock()
        self.renderer = renderer or ConservativeDisplay()
        self.ack_cache = AcknowledgementCache()
        self._warm_lock = threading.Lock()
        self._settings_key = None
        self._presentation_slot = threading.Lock()
        self.recent_spoken_responses = deque(maxlen=8)
        self.wake_word = WakeWordListener(
            wake_word_detector or WakeWordDetector(),
            on_detected=self._on_wake_word_detected,
            is_capturing=self._is_capturing,
            device_provider=self._current_input_device,
        )
        if getattr(init_settings, 'speech_enabled', False) and getattr(init_settings, 'wake_word_enabled', False):
            try:
                self.set_wake_word_enabled(True)
            except Exception:
                pass

    def _current_input_device(self):
        try:
            return getattr(self.backend.get_settings(), 'input_device', None)
        except Exception:
            return None

    def _is_capturing(self) -> bool:
        with self.lock:
            if self.active and self.active in self.sessions:
                return self.sessions[self.active].state in ('STARTING', 'LISTENING', 'TRANSCRIBING')
            return False

    def _on_wake_word_detected(self, detection) -> None:
        if self.closed:
            return
        try:
            settings = self.backend.get_settings()
            if not getattr(settings, 'speech_enabled', False) or not getattr(settings, 'wake_word_enabled', False):
                return
            self.stop_speech()
            if not self._is_capturing():
                self.start()
        except Exception:
            pass

    def _record_spoken_response(self, text):
        if text and text.strip():
            with self.lock:
                self.recent_spoken_responses.append(text.strip().casefold())

    def _is_acoustic_echo(self, transcript_text):
        from difflib import SequenceMatcher
        heard = transcript_text.strip().casefold().strip('.!?,؟')
        if not heard or len(heard) < 3:
            return False
        with self.lock:
            candidates = list(self.recent_spoken_responses)
        for spoken in candidates:
            sp = spoken.strip().casefold().strip('.!?,؟')
            if not sp:
                continue
            ratio = SequenceMatcher(None, heard, sp).ratio()
            if ratio >= 0.70 or (len(heard) >= 8 and heard in sp) or (len(sp) >= 8 and sp in heard):
                return True
        return False

    def _emit(self, session, state):
        with self.lock:
            session.state = state
            session.sequence += 1
            ev = ApplicationEvent(
                session.task_id or session.id,
                session.sequence,
                EventKind.SPEECH_STATE,
                state,
                voice_session_id=session.id,
                stream_id=session.stream_id,
            )
            session.events.append(ev)
            if hasattr(self.backend, '_listeners'):
                for fn in list(self.backend._listeners):
                    try:
                        fn(ev)
                    except Exception:
                        pass

    def _get(self, ident):
        if type(ident) is not str or ident not in self.sessions:
            raise ValueError('Unknown voice session')
        return self.sessions[ident]

    def snapshot(self, session_id):
        with self.lock:
            s = self._get(session_id)
            return {
                'version': 1, 'session_id': s.id, 'task_id': s.task_id, 'stream_id': s.stream_id, 'state': s.state,
                'raw_transcript': s.raw, 'semantic_text': s.semantic, 'visible_transcript': s.visible,
                'raw_stt_text': s.raw, 'semantic_task_text': s.semantic, 'display_text': s.visible,
                'speech_text': s.speech_text, 'presentation_reason': s.presentation_reason,
                'requires_typed_review': s.requires_typed_review,
                'review_reason': s.review_reason,
                'literal_review': s.literal_review,
                'response': s.response, 'response_state': s.response_state, 'language': s.language, 'decision_reason': s.decision_reason,
                'error_code': s.error, 'metrics': dict(s.metrics),
            }

    def events(self, session_id, after_sequence=0):
        if type(after_sequence) is not int or after_sequence < 0:
            raise ValueError('Invalid cursor')
        with self.lock:
            s = self._get(session_id)
            return {
                'events': tuple(e for e in s.events if e.sequence > after_sequence),
                'cursor': s.sequence,
                'gap': bool(s.events and after_sequence < s.events[0].sequence - 1),
                'snapshot': self.snapshot(session_id),
            }

    def _prepare_audio(self):
        from core.voice_audio import LaptopInput, LaptopOutput, devices
        if isinstance(self.input, LaptopInput) or isinstance(self.output, LaptopOutput):
            devices()

    def start(self):
        settings = self.backend.get_settings()
        if not settings.speech_enabled or self.closed:
            raise ValueError('Speech session disabled')
        self._prepare_audio()
        self.stop_speech()  # barge-in never calls cancel_task
        with self.lock:
            if self.active and self.sessions[self.active].state in ('STARTING', 'LISTENING', 'TRANSCRIBING'):
                raise ValueError('Capture is already active')
            session = _Session(str(uuid4()))
            self.sessions[session.id] = session
            self.active = session.id
            self.input.device = settings.input_device
            self.output.device = settings.output_device
            if hasattr(self.input, 'aec_enabled'):
                self.input.aec_enabled = getattr(settings, 'aec_enabled', True)
            if hasattr(self.input, 'barge_in_enabled'):
                self.input.barge_in_enabled = getattr(settings, 'barge_in_enabled', True)
            if hasattr(self.input, 'on_barge_in'):
                self.input.on_barge_in = self.stop_speech
            self._emit(session, 'STARTING')
            worker = threading.Thread(target=self._capture, args=(session, settings), name='aura-voice-input', daemon=False)
            self.threads.append(worker)
            worker.start()
            return session.id

    def start_listening(self) -> str:
        return self.start()

    def release(self, session_id):
        self.input.stop(self._get(session_id).id)

    def stop_listening(self, session_id: str | None = None) -> None:
        with self.lock:
            target = session_id or self.active
            if target and target in self.sessions:
                self.input.stop(target)

    def _schedule_relisten(self, source_session):
        """Opt-in hands-free conversation: reopen the mic after AURA spoke."""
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
            time.sleep(0.9)
            try:
                if self.closed or self.backend.get_settings() is None:
                    return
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

    def cancel(self, session_id):
        s = self._get(session_id)
        s.cancel.set()
        self.input.stop(s.id)
        s.speech_cancel.set()
        if s.stream_id:
            self.output.stop(s.stream_id)
        if hasattr(self.input, 'clear_aec_reference'):
            self.input.clear_aec_reference()
        self._emit(s, 'IDLE')

    def stop_speech(self):
        with self.lock:
            for s in self.sessions.values():
                s.speech_cancel.set()
                if s.stream_id:
                    self.output.stop(s.stream_id)
                if s.state == 'SPEAKING':
                    self._emit(s, 'IDLE')
            if hasattr(self.input, 'clear_aec_reference'):
                self.input.clear_aec_reference()

    def set_wake_word_enabled(self, enabled: bool) -> dict:
        enable = bool(enabled) and not self.closed
        if enable:
            self.wake_word.start()
        else:
            self.wake_word.stop()
        return self.wake_word.status()

    def get_status(self) -> dict:
        try:
            settings = self.backend.get_settings()
        except Exception:
            settings = None
        with self.lock:
            state = 'IDLE'
            if self.active and self.active in self.sessions:
                state = self.sessions[self.active].state
            return {
                'active_session_id': self.active,
                'state': state,
                'wake_word': self.wake_word.status(),
                'aec_enabled': getattr(settings, 'aec_enabled', True),
                'barge_in_enabled': getattr(settings, 'barge_in_enabled', True),
                'playback_active': is_playback_active(),
            }

    def list_events(self, session_id: str | None = None, after_sequence: int = 0) -> tuple:
        with self.lock:
            sid = session_id or self.active
            if not sid or sid not in self.sessions:
                return ()
            return self.events(sid, after_sequence)['events']

    def speak_text(self, text: str, *, language: LanguageMode | str | None = None) -> str:
        if type(text) is not str or not text.strip():
            raise ValueError('Non-empty text required')
        settings = self.backend.get_settings()
        if not settings.speech_enabled or self.closed:
            raise ValueError('Speech session disabled')
        self._prepare_audio()
        if language is None:
            lang_mode = self.resolver.resolve(text, settings.language, recent=self.recent).language
        else:
            lang_mode = LanguageMode(language)
        s = _Session(str(uuid4()), language=lang_mode.value)
        resp = ResponseText(text.strip(), text.strip(), lang_mode)
        s.response = resp.visible
        s.speech_text = resp.speech
        s.response_state = 'COMPLETED'
        with self.lock:
            self.sessions[s.id] = s
        worker = threading.Thread(target=self._speak, args=(s, resp), name='aura-speak-text', daemon=False)
        self.threads.append(worker)
        worker.start()
        return s.id

    def settings_changed(self):
        settings = self.backend.get_settings()
        key = (
            settings.language,
            settings.voice,
            settings.speech_enabled,
            settings.speech_acknowledgement,
            settings.output_device,
            getattr(settings, 'wake_word_enabled', False),
            getattr(settings, 'aec_enabled', True),
            getattr(settings, 'barge_in_enabled', True),
            getattr(settings, 'push_to_talk', True),
        )
        if hasattr(self.input, 'aec_enabled'):
            self.input.aec_enabled = getattr(settings, 'aec_enabled', True)
        if hasattr(self.input, 'barge_in_enabled'):
            self.input.barge_in_enabled = getattr(settings, 'barge_in_enabled', True)

        if key != self._settings_key:
            already_configured = self._settings_key is not None
            self.ack_cache.clear()
            self._settings_key = key
            if already_configured:
                self.stop_speech()
            if hasattr(self.output, 'close'):
                self.output.close()
        self.set_wake_word_enabled(bool(getattr(settings, 'wake_word_enabled', False) and settings.speech_enabled and not self.closed))
        if not settings.speech_enabled:
            for s in tuple(self.sessions.values()):
                self.cancel(s.id)
                self._emit(s, 'MUTED')

    def prepare(self):
        """Explicit optional warm-up; never opens a microphone or plays audio."""
        settings = self.backend.get_settings()
        if not settings.speech_enabled or self.closed:
            return False
        if not self._warm_lock.acquire(blocking=False):
            return False

        def warm():
            try:
                modes = (LanguageMode.ENGLISH, LanguageMode.ROMAN_URDU) if settings.language == LanguageMode.AUTO else (settings.language,)
                for mode in modes:
                    if self.closed:
                        break
                    self.ack_cache.warm(self.tts, mode, settings.voice)
                current = self.backend.get_settings()
                if not self.closed and current.speech_enabled and (current.voice, current.language, current.output_device) == (settings.voice, settings.language, settings.output_device):
                    cached = self.ack_cache.get(modes[0], settings.voice)
                    if cached and hasattr(self.output, 'prepare'):
                        self.output.device = settings.output_device
                        self.output.prepare(cached[0][1])
            except Exception:
                pass
            finally:
                self._warm_lock.release()

        worker = threading.Thread(target=warm, name='aura-voice-warm', daemon=False)
        self.threads.append(worker)
        worker.start()
        return True

    def _capture(self, s, settings):
        try:
            pcm = bytearray()
            for chunk in self.input.capture(s.id):
                if s.cancel.is_set() or not self.backend.get_settings().speech_enabled:
                    return
                if s.state == 'STARTING':
                    s.metrics.update(getattr(self.input, 'metrics', {}))
                    self._emit(s, 'LISTENING')
                if chunk.stream_id != s.id or chunk.format.sample_rate != 16000 or chunk.format.channels != 1:
                    raise ValueError('Unsupported capture format')
                pcm.extend(chunk.pcm)
                if len(pcm) > 16000 * 2 * 30:
                    raise ValueError('Capture duration exceeded')
            s.metrics.update(getattr(self.input, 'metrics', {}))
            s.metrics['capture_end'] = time.perf_counter()
            self._emit(s, 'TRANSCRIBING')
            if s.metrics.get('end_reason') == 'duration_limit':
                pcm.clear()
                s.requires_typed_review = True
                s.review_reason = 'other'
                s.response = (
                    'Recording reached its limit. Please type the full intended command for review.'
                    if settings.language != LanguageMode.ROMAN_URDU else
                    'Recording ki muddat poori ho gai. Poori command type karke confirm karein.'
                )
                raise ValueError('Potentially truncated capture requires review')
            raw_pcm = bytes(pcm)
            pcm.clear()
            s.metrics['decode_start'] = time.perf_counter()
            transcript = self.stt.transcribe(raw_pcm, settings.language)
            speaker_count, segments = analyze(raw_pcm)
            if speaker_count > 1 and segments:
                last = segments[-1]
                if last.duration >= 0.30:
                    last_transcript = self.stt.transcribe(last.pcm, settings.language)
                    if last_transcript.raw.strip() and last_transcript.confidence >= MIN_COMMAND_CONFIDENCE:
                        transcript = last_transcript
                s.metrics['multi_speaker'] = True
                s.metrics['speaker_count'] = speaker_count
                s.metrics['speaker_labels'] = [seg.speaker for seg in segments]
                s.metrics['utterance_duration'] = transcript.duration
            else:
                s.metrics['multi_speaker'] = False
                s.metrics['speaker_count'] = max(speaker_count, 1)
            s.metrics['decode_end'] = time.perf_counter()
            s.metrics.update(
                transcript_ready=time.perf_counter(),
                utterance_duration=transcript.duration,
                stt_seconds=transcript.processing_seconds,
                detected_language=transcript.language,
                language_confidence=transcript.language_confidence,
                recognition_score=transcript.confidence,
                transcript_length=len(transcript.raw),
            )
            if s.cancel.is_set() or not self.backend.get_settings().speech_enabled:
                return
            s.raw = transcript.raw
            # Display-only normalizer: never Devanagari/Arabic script in chat echo.
            # Raw stays in s.raw for metrics/diagnostics; execution uses raw too.
            display = display_transcript(transcript.raw, settings.language)
            s.metrics['transcript_raw'] = transcript.raw
            s.metrics['transcript_display'] = display
            with self.lock:
                s.sequence += 1
                transcript_ev = ApplicationEvent(
                    s.task_id or s.id,
                    s.sequence,
                    EventKind.VOICE_TRANSCRIPT,
                    'TRANSCRIBED',
                    voice_session_id=s.id,
                    stream_id=s.stream_id,
                    text=display,
                )
                s.events.append(transcript_ev)
                if hasattr(self.backend, '_listeners'):
                    for fn in list(self.backend._listeners):
                        try:
                            fn(transcript_ev)
                        except Exception:
                            pass
            if not transcript.raw.strip():
                try:
                    msg = (
                        'Main aapki baat nahi sun sakoon ga. Microphone check karein ya dobara boliye.'
                        if settings.language == LanguageMode.ROMAN_URDU else
                        'I could not hear you clearly. Please check the microphone and try again.'
                    )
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
                s.error = 'acoustic_echo_suppressed'
                self._emit(s, 'IDLE')
                self._schedule_relisten(s)
                return
            s.visible = self.renderer.fallback('pending').display_text if SCRIPT.search(display) else display
            s.metrics['normalization_start'] = time.perf_counter()
            text = execution_text(transcript.raw)
            s.metrics['normalization_end'] = time.perf_counter()
            if not math.isfinite(transcript.confidence) or transcript.confidence < MIN_COMMAND_CONFIDENCE:
                s.requires_typed_review = True
                s.review_reason = 'low_acoustic_confidence'
                s.response = (
                    'Alfaaz saaf samajh nahi aaye. Command type karke confirm karein.'
                    if settings.language == LanguageMode.ROMAN_URDU else
                    'Speech was uncertain. Please type the intended command for review.'
                )
                raise ValueError('Uncertain transcript requires typed review')
            if text.strip().casefold().strip('.!?') in {'yes', 'approve', 'okay', 'ok', 'haan', 'han', 'جی', 'ہاں', 'منظور'}:
                raise ValueError('Use explicit software approval')
            s.literal_review = local_filename_review(text)
            if s.literal_review:
                s.requires_typed_review = True
                s.review_reason = 'critical_filename_uncertainty'
                s.response = (
                    'File ka exact naam type karke confirm karein.'
                    if settings.language == LanguageMode.ROMAN_URDU else
                    'Please type the exact filename; the spoken name needs confirmation.'
                )
                raise ValueError('Literal needs typed review')
            s.metrics['semantic_validation_end'] = time.perf_counter()
            self._submit(s, text, settings.language, transcript.language)
        except Exception:
            if not s.cancel.is_set():
                s.review_reason = s.review_reason or 'other'
                s.error = 'voice_input_unavailable_or_uncertain'
                if s.response:
                    response = summary_response(s.response, settings.language)
                    s.speech_text = response.speech
                    s.response_state = 'FAILED'
                    if settings.speech_enabled and not s.speech_cancel.is_set():
                        self._speak(s, response)
                self._emit(s, 'FAILED')

    def _submit(self, s, text, mode, detected=None):
        decision = self.resolver.resolve(text, mode, detected=detected, recent=self.recent, habit=self.backend.language_preference())
        s.semantic = execution_text(text)
        s.language = decision.language.value
        s.decision_reason = decision.reason
        # Display handoff: normalize scripts (Devanagari/Perso-Arabic) to Roman
        # Urdu for the chat echo; execution text above is untouched.
        display = display_transcript(text, mode)
        s.visible = self.renderer.fallback('pending').display_text if SCRIPT.search(display) else display
        status = self.backend.submit_task(TaskRequest(s.semantic, 'voice-' + s.id))
        s.task_id = status.task_id
        s.metrics['task_submitted'] = time.perf_counter()
        self.recent = s.language
        try:
            self.backend.remember_language(s.language)
        except Exception:
            pass
        self._emit(s, 'PROCESSING')
        worker = threading.Thread(target=self._respond, args=(s,), name='aura-voice-response', daemon=False)
        self.threads.append(worker)
        worker.start()
        if decision.language == LanguageMode.ROMAN_URDU:
            worker = threading.Thread(target=self._render_display, args=(s, text), name='aura-presentation', daemon=False)
            self.threads.append(worker)
            worker.start()

    def _render_display(self, s, text):
        deadline = time.monotonic() + 30
        try:
            while not self.closed and not s.cancel.is_set():
                if self.backend.task_status(s.task_id).state not in ('QUEUED', 'PLANNING', 'RUNNING'):
                    break
                if time.monotonic() > deadline:
                    return
                time.sleep(0.05)
            if self.closed or s.cancel.is_set() or not self._presentation_slot.acquire(blocking=False):
                return
            try:
                result = self.renderer.render(text)
            finally:
                self._presentation_slot.release()
            with self.lock:
                if not self.closed and not s.cancel.is_set():
                    s.visible = result.display_text
                    s.presentation_reason = result.reason
                    s.metrics['display_ready'] = time.perf_counter()
        except Exception:
            s.presentation_reason = 'rendering_unavailable'

    def present_task(self, task_id, text, *, summary=None, play_audio=True):
        """Trusted host binds typed submission to the same status response channel."""
        if self.backend.get_settings().speech_enabled and play_audio:
            self._prepare_audio()
        decision = self.resolver.resolve(text, self.backend.get_settings().language, recent=self.recent, habit=self.backend.language_preference())
        s = _Session(str(uuid4()), task_id=task_id, language=decision.language.value, decision_reason=decision.reason)
        if not play_audio:
            s.speech_cancel.set()
        if summary:
            s.response = summary
            s.speech_text = summary
            s.response_state = 'COMPLETED'
        self.recent = s.language
        try:
            self.backend.remember_language(s.language)
        except Exception:
            pass
        with self.lock:
            self.sessions[s.id] = s
        worker = threading.Thread(target=self._respond, args=(s,), daemon=False)
        self.threads.append(worker)
        worker.start()
        return s.id

    def present_task_result(self, task_id: str, spoken_summary: str | None = None, language: str | None = None) -> str | None:
        """Expose clean pre-summarized natural reply handoff from Orchestration."""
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
            lang = language
            if not lang and spoken_summary and spoken_summary.strip():
                try:
                    lang = self.resolver.resolve(spoken_summary, self.backend.get_settings().language, recent=self.recent).language.value
                except Exception:
                    lang = None
            lang = lang or getattr(self, 'recent', None) or 'roman_urdu'
            target_session = _Session(str(uuid4()), task_id=task_id, language=lang)
            with self.lock:
                self.sessions[target_session.id] = target_session

        lang_mode = LanguageMode(target_session.language)
        if spoken_summary and spoken_summary.strip():
            cleaned = re.sub(r'<think>.*?</think>', '', spoken_summary, flags=re.DOTALL)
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
            # Keep clean Roman Urdu in response.speech so LocalTTS runs dual-language IPA.
            # The spoken text carries the natural human narration (a bit more than the
            # terse chat line); the visible chat text stays concise.
            from core.voice_language import spoken_expansion
            resp = ResponseText(cleaned, spoken_expansion(cleaned, lang_mode), lang_mode)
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

    def _respond(self, s):
        try:
            self._respond_status(s)
        except Exception:
            if not self.closed and not s.cancel.is_set():
                s.error = 'speech_status_unavailable'
                self._emit(s, 'FAILED')

    def _respond_status(self, s):
        last = None
        start_time = time.monotonic()
        ack_spoken = False
        while not self.closed and not s.cancel.is_set():
            status = self.backend.task_status(s.task_id)
            state = status.state
            now = time.monotonic()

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

            if state != last and state in ('WAITING_FOR_APPROVAL', 'PAUSED', 'COMPLETED', 'FAILED', 'DENIED', 'CANCELLED'):
                label = state
                if label != last:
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

                    s.response = response.visible
                    s.speech_text = response.speech
                    s.response_state = label
                    s.metrics.setdefault('response_available', time.perf_counter())
                    s.metrics['final_clause_available'] = time.perf_counter()
                    if self.backend.get_settings().speech_enabled and not s.speech_cancel.is_set():
                        self._speak(s, response)
                    else:
                        self._emit(s, 'MUTED')
                    last = label
            if state in ('COMPLETED', 'FAILED', 'DENIED', 'CANCELLED'):
                return
            time.sleep(0.05)

    def _open_tts_stream(self, text, language, voice, stream_id, cancel_event):
        try:
            return self.tts.synthesize(text, language, voice, stream_id, stream=True, cancel_event=cancel_event)
        except TypeError:
            return self.tts.synthesize(text, language, voice, stream_id)

    def _speak(self, s, response):
        with self.synthesis_lock:
            if s.speech_cancel.is_set() or self.closed:
                return
            self._record_spoken_response(response.speech)
            self._record_spoken_response(response.visible)
            s.stream_id = str(uuid4())
            s.metrics.setdefault('tts_begin', time.perf_counter())
            self._emit(s, 'SPEAKING')
            try:
                from core.provider_contracts import AudioChunk, AudioFormat
                from core.voice_audio import LaptopOutput
                push_local_ref = hasattr(self.input, 'push_aec_reference') and not isinstance(self.output, LaptopOutput)
                sequence = 0
                last_format = AudioFormat()
                settings = self.backend.get_settings()
                cached = self.ack_cache.get(response.language, settings.voice) if s.response_state == 'PROCESSING' else None
                phase = 'acknowledgement' if s.response_state == 'PROCESSING' else 'final'
                s.metrics[phase + '_synthesis_start'] = time.perf_counter()
                s.metrics[phase + '_cache_hit'] = cached is not None

                if cached:
                    for pcm, fmt in cached:
                        if s.speech_cancel.is_set() or s.cancel.is_set() or self.closed or not self.backend.get_settings().speech_enabled:
                            return
                        if self.backend.get_settings().voice != settings.voice:
                            return
                        if s.task_id and not str(s.task_id).startswith('chat-'):
                            try:
                                task_state = self.backend.task_status(s.task_id).state
                            except Exception:
                                task_state = None
                            if task_state in ('CANCELLING', 'CANCELLED'):
                                return
                        if push_local_ref:
                            self.input.push_aec_reference(pcm, fmt.sample_rate)
                        self.output.play(AudioChunk(s.stream_id, sequence, pcm, fmt))
                        sequence += 1
                        last_format = fmt
                else:
                    with closing(self._open_tts_stream(response.speech, response.language, settings.voice, s.stream_id, s.speech_cancel)) as chunks:
                        for chunk in chunks:
                            if s.speech_cancel.is_set() or s.cancel.is_set() or self.closed or not self.backend.get_settings().speech_enabled:
                                return
                            if s.task_id and not str(s.task_id).startswith('chat-'):
                                try:
                                    task_state = self.backend.task_status(s.task_id).state
                                except Exception:
                                    task_state = None
                                if task_state in ('CANCELLING', 'CANCELLED'):
                                    return
                            if chunk.stream_id != s.stream_id:
                                raise ValueError('Stale audio stream')
                            if not chunk.final:
                                last_format = chunk.format
                                if push_local_ref:
                                    self.input.push_aec_reference(chunk.pcm, chunk.format.sample_rate)
                                self.output.play(AudioChunk(s.stream_id, sequence, chunk.pcm, chunk.format))
                                sequence += 1

                self.output.play(AudioChunk(s.stream_id, sequence, b'', last_format, True))
                s.metrics.setdefault('first_audio_estimate', getattr(self.output, 'first_audio', {}).get(s.stream_id))
                s.metrics['output_endpoint'] = getattr(self.output, 'endpoints', {}).get(s.stream_id)
                s.metrics[phase + '_device_open_seconds'] = getattr(self.output, 'open_seconds', {}).get(s.stream_id)
                s.metrics[phase + '_first_output'] = getattr(self.output, 'first_audio', {}).get(s.stream_id)
                s.metrics['speech_complete'] = time.perf_counter()
                self._emit(s, 'IDLE')
                self._schedule_relisten(s)
            except Exception:
                import logging
                logging.getLogger('voice').exception('Speech output failed for session %s stream %s', s.id, s.stream_id)
                s.error = 'speech_output_unavailable'
                self._emit(s, 'FAILED')
            finally:
                self.output.stop(s.stream_id)
                if hasattr(self.input, 'clear_aec_reference'):
                    self.input.clear_aec_reference()
                if s.state == 'SPEAKING':
                    self._emit(s, 'IDLE')

    def close(self, timeout=30):
        self.closed = True
        self.wake_word.stop()
        for s in tuple(self.sessions.values()):
            self.cancel(s.id)
        end = time.monotonic() + timeout
        for worker in self.threads:
            if worker is not threading.current_thread():
                try:
                    if worker.is_alive():
                        worker.join(max(0, end - time.monotonic()))
                except RuntimeError:
                    pass
        if hasattr(self.output, 'close'):
            self.output.close()
        return not any(w.is_alive() for w in self.threads)
