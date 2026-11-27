"""Explicit-session laptop audio; no recording files or background listening."""
import threading
import time
from core.provider_contracts import AudioChunk, AudioFormat

# Global Hardware Half-Duplex Mutex & Acoustic Hangover Shield
_PLAYBACK_ACTIVE = False
_PLAYBACK_UNTIL = 0.0
_PLAYBACK_LOCK = threading.Lock()


def set_playback_active(active: bool, hangover_sec: float = 0.5):
    """Signal whether speaker playback is active, with acoustic decay hangover."""
    global _PLAYBACK_ACTIVE, _PLAYBACK_UNTIL
    with _PLAYBACK_LOCK:
        _PLAYBACK_ACTIVE = active
        if not active:
            _PLAYBACK_UNTIL = time.monotonic() + max(0.0, float(hangover_sec))
        else:
            _PLAYBACK_UNTIL = time.monotonic() + 3600.0


def is_playback_active() -> bool:
    """Return True if laptop speakers are playing or acoustic reverb decay is settling."""
    with _PLAYBACK_LOCK:
        return _PLAYBACK_ACTIVE or (time.monotonic() < _PLAYBACK_UNTIL)


def _route(device, direction):
    """Prefer Windows shared-mode audio; retain explicit device selection."""
    import sounddevice as sd
    if device is None:
        if direction == 'input':
            chosen = _select_input_device()
            if chosen is not None:
                device = chosen
        if device is None:
            for host in sd.query_hostapis():
                if host['name'] == 'Windows WASAPI':
                    candidate = host['default_' + direction + '_device']
                    if candidate >= 0:
                        device = candidate
                    break
    info = sd.query_devices(device, direction)
    host = sd.query_hostapis(info['hostapi'])
    extra = sd.WasapiSettings(auto_convert=True) if host['name'] == 'Windows WASAPI' else None
    return device, extra


# ---- Adaptive microphone auto-selection ---------------------------------
# Default OS endpoints (e.g. "Microsoft Sound Mapper - Input" and some USB
# devices) frequently return digital silence even when a working built-in
# array exists nearby. We briefly probe every real input endpoint and pick
# the one that actually delivers a measurable signal, falling back to the
# WASAPI default only if nothing responds. The probe result is cached for a
# few seconds so it does not re-open the microphone on every capture.
_INPUT_SELECTOR = {'lock': threading.Lock(), 'chosen': None, 'ts': 0.0}
_INPUT_SELECTOR_TTL = 12.0


def _select_input_device():
    import sounddevice as sd
    import numpy as np
    now = time.monotonic()
    with _INPUT_SELECTOR['lock']:
        if _INPUT_SELECTOR['chosen'] is not None and (now - _INPUT_SELECTOR['ts']) < _INPUT_SELECTOR_TTL:
            return _INPUT_SELECTOR['chosen']
        best, best_score = None, -1.0
        # Do not probe while audio is playing (echo would skew the reading).
        if not is_playback_active():
            for i, d in enumerate(sd.query_devices()):
                try:
                    if d['max_input_channels'] <= 0:
                        continue
                    # Skip raw WDM-KS endpoints that reject shared-style opens.
                    host = sd.query_hostapis(d['hostapi'])['name']
                    if host in ('Windows WDM-KS',):
                        continue
                    samples = []
                    with sd.RawInputStream(device=i, samplerate=16000, channels=1,
                                           dtype='int16', blocksize=320) as s:
                        end = time.time() + 0.18
                        while time.time() < end:
                            data, _ovf = s.read(320)
                            samples.append(data)
                    if not samples:
                        continue
                    arr = np.concatenate(samples)
                    f32 = np.frombuffer(arr, dtype='<i2').astype(np.float32)
                    rms = float(np.sqrt(np.mean(f32 ** 2)))
                    peak = float(np.max(np.abs(f32)))
                    clipped = int(np.count_nonzero(np.abs(f32) >= 32760))
                    # Real signal fingerprrint: some energy, low clipping ratio.
                    if rms < 0.05:
                        continue
                    ratio = clipped / max(1, f32.size)
                    score = rms * (1.0 if ratio <= 0.001 else 0.2)
                    if score > best_score:
                        best, best_score = i, score
                except Exception:
                    continue
        if best is not None:
            _INPUT_SELECTOR['chosen'], _INPUT_SELECTOR['ts'] = best, now
            return best
        # Fall back: WASAPI/Ollama default input, but never remember a mapper.
        return None


def devices():
    import sounddevice as sd
    return tuple({'id': i, 'name': d['name'], 'input_channels': d['max_input_channels'],
                  'output_channels': d['max_output_channels'], 'sample_rate': d['default_samplerate'],
                  'host_api': sd.query_hostapis(d['hostapi'])['name'],
                  'classification': _classification(d['name'])}
                 for i, d in enumerate(sd.query_devices()))


def _classification(name):
    if 'usb' in name.casefold(): return 'usb_external'
    if 'intel' in name.casefold() and ('microphone array' in name.casefold() or 'speakers' in name.casefold()):
        return 'builtin_name_identified'
    return 'unknown'


def endpoint(device, direction):
    import sounddevice as sd
    info = sd.query_devices(device, direction)
    return {'id': device, 'name': info['name'], 'host_api': sd.query_hostapis(info['hostapi'])['name'],
            'classification': _classification(info['name']), 'recorded_at': 'stream_open'}


class LaptopInput:
    def __init__(self, device=None, *, automatic_endpoint=True, max_seconds=30, silence_timeout=0.7):
        if type(automatic_endpoint) is not bool or not 1 <= max_seconds <= 30:
            raise ValueError('Invalid capture bounds')
        self.device = device
        self._stopped = set()
        self._lock = threading.Lock()
        self.metrics = {}
        self.ready = threading.Event()
        self.automatic_endpoint = automatic_endpoint
        self.max_seconds = max_seconds
        self.silence_timeout = max(0.3, float(silence_timeout))

    def stop(self, stream_id):
        with self._lock:
            self._stopped.add(stream_id)

    def capture(self, stream_id):
        import numpy as np
        import sounddevice as sd
        device, extra = _route(self.device, 'input')
        sd.check_input_settings(device=device, channels=1, dtype='int16', samplerate=16000, extra_settings=extra)
        self.ready.clear()
        last_voice = None
        sequence = 0
        sum_squares = 0.0
        sample_count = 0
        peak = 0.0
        clipped = 0
        self.metrics = {}
        end_reason = 'duration_limit'

        # Adaptive Noise Floor & VAD Debounce Tracking
        noise_samples = []
        voice_threshold = 120.0
        ambient = 50.0
        voice_streak = 0
        trailing_energy = 0.0

        # PTT release ends capture; energy endpoint only cuts trailing silence.
        # Authoritative no-speech rejection is Silero VAD in faster-whisper.
        with sd.RawInputStream(device=device, samplerate=16000, channels=1, dtype='int16', blocksize=320, extra_settings=extra) as stream:
            started = time.perf_counter()
            self.metrics = {'microphone_start': started, 'input_endpoint': endpoint(stream.device, 'input')}
            self.ready.set()
            while time.perf_counter() - started < self.max_seconds:
                with self._lock:
                    if stream_id in self._stopped:
                        end_reason = 'released'
                        break
                data, overflow = stream.read(320)
                if overflow:
                    raise RuntimeError('Microphone overflow')
                pcm = bytes(data)
                now = time.perf_counter()

                samples = np.frombuffer(pcm, dtype='<i2').astype(np.float32)
                squares = float(np.sum(samples ** 2))
                energy = float(np.sqrt(squares / len(samples)))

                # Ambient noise floor calibration during initial 150ms
                if now - started < 0.15:
                    noise_samples.append(energy)
                    if len(noise_samples) >= 6:
                        ambient = float(np.mean(noise_samples))
                        voice_threshold = max(75.0, min(ambient * 1.8, 300.0))

                # Hardware Acoustic Gate: If speakers are active or in reverb decay, zero out incoming audio
                if is_playback_active():
                    pcm = b'\x00' * len(pcm)
                    energy = 0.0
                    voice_streak = 0
                    trailing_energy = 0.0
                else:
                    if energy > voice_threshold:
                        voice_streak += 1
                        if voice_streak >= 2:
                            last_voice = now
                            trailing_energy = energy
                    else:
                        voice_streak = 0

                sum_squares += squares
                sample_count += len(samples)
                peak = max(peak, float(np.max(np.abs(samples))))
                clipped += int(np.count_nonzero(np.abs(samples) >= 32760))

                yield AudioChunk(stream_id, sequence, pcm, AudioFormat())
                sequence += 1

                if self.automatic_endpoint:
                    # Adaptive end-of-turn: 0.7s default, extending to 1.4s if speech energy is trailing mid-clause
                    is_trailing_mid_clause = trailing_energy > max(ambient * 1.5, voice_threshold * 0.65)
                    active_hangover = 1.4 if is_trailing_mid_clause else self.silence_timeout

                    if last_voice is not None and (now - started) >= 0.8 and (now - last_voice) >= active_hangover:
                        end_reason = 'silence'
                        break
                    if last_voice is None and (now - started) >= 5.0:
                        end_reason = 'no_speech'
                        break

        ended = time.perf_counter()
        self.metrics.update(speech_end=last_voice or ended, vad_end=ended, vad_end_delay=ended - (last_voice or ended),
                            end_reason=end_reason,
                            rms=float(np.sqrt(sum_squares / max(1, sample_count))) / 32768,
                            peak=peak / 32768, clipped_fraction=clipped / max(1, sample_count),
                            voice_threshold=voice_threshold)
        yield AudioChunk(stream_id, sequence, b'', AudioFormat(), True)


class LaptopOutput:
    def __init__(self, device=None):
        self.device = device
        self._cancelled = set()
        self._lock = threading.RLock()
        self._stream = None
        self._id = None
        self.first_audio = {}
        self.finished = {}
        self.endpoints = {}
        self.stop_metrics = {}
        self._format = None
        self._prepared_endpoint = None
        self.open_seconds = {}
        self._open_seconds = 0.0

    def prepare(self, format):
        """Open the shared output endpoint silently; never capture or synthesize."""
        import sounddevice as sd
        with self._lock:
            if self._stream is not None and self._id is not None:
                return False
            if self._stream is not None and self._format == format:
                return True
            if self._stream is not None:
                self._stream.close()
                self._stream = None
            started = time.perf_counter()
            device, extra = _route(self.device, 'output')
            sd.check_output_settings(device=device, channels=format.channels, dtype='int16', samplerate=format.sample_rate, extra_settings=extra)
            self._stream = sd.RawOutputStream(device=device, samplerate=format.sample_rate, channels=format.channels, dtype='int16', latency='low', extra_settings=extra)
            self._stream.start()
            self._id = None
            self._format = format
            self._prepared_endpoint = endpoint(self._stream.device, 'output')
            self._open_seconds = time.perf_counter() - started
            return True

    def close(self):
        with self._lock:
            set_playback_active(False, hangover_sec=0.0)
            if self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None

    def stop(self, stream_id):
        requested = time.perf_counter()
        with self._lock:
            self._cancelled.add(stream_id)
            set_playback_active(False, hangover_sec=0.1)
            if self._id == stream_id and self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None
                self.stop_metrics[stream_id] = {'request': requested, 'host_stopped': time.perf_counter()}

    def play(self, chunk):
        import sounddevice as sd
        with self._lock:
            if chunk.stream_id in self._cancelled:
                return
            if chunk.final:
                if self._id == chunk.stream_id and self._stream:
                    self._stream.stop()
                    self._stream.close()
                    self._stream = None
                    self.finished[chunk.stream_id] = time.perf_counter()
                set_playback_active(False, hangover_sec=0.5)
                return

            set_playback_active(True)
            if self._stream is None:
                self._id = None
                self.prepare(chunk.format)
            if self._id is None:
                if self._format != chunk.format:
                    self.prepare(chunk.format)
                self._id = chunk.stream_id
                self.endpoints[chunk.stream_id] = dict(self._prepared_endpoint)
                self.open_seconds[chunk.stream_id] = self._open_seconds
            if self._id != chunk.stream_id:
                raise RuntimeError('Overlapping audio streams rejected')
            if chunk.stream_id not in self.first_audio:
                # Host estimate, not an acoustic-loopback measurement.
                self.first_audio[chunk.stream_id] = time.perf_counter() + float(self._stream.latency)
            self._stream.write(chunk.pcm)
