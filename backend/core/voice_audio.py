"""Explicit-session laptop audio with CPU AEC, Silero ONNX VAD, and full-duplex barge-in."""
from pathlib import Path
import threading
import time
from typing import Callable
import numpy as np
from core.provider_contracts import AudioChunk, AudioFormat

# Playback state tracking for telemetry, adaptive device probing, and barge-in gating
_PLAYBACK_ACTIVE = False
_PLAYBACK_UNTIL = 0.0
_PLAYBACK_STARTED_AT = 0.0
_PLAYBACK_GENERATION = 0
_PLAYBACK_LOCK = threading.Lock()


def set_playback_active(active: bool, hangover_sec: float = 0.5):
    """Signal whether speaker playback is active, with acoustic decay hangover."""
    global _PLAYBACK_ACTIVE, _PLAYBACK_UNTIL, _PLAYBACK_STARTED_AT, _PLAYBACK_GENERATION
    with _PLAYBACK_LOCK:
        was_active = _PLAYBACK_ACTIVE
        _PLAYBACK_ACTIVE = active
        if not active:
            _PLAYBACK_UNTIL = time.monotonic() + max(0.0, float(hangover_sec))
        else:
            now = time.monotonic()
            _PLAYBACK_UNTIL = now + 3600.0
            if not was_active:
                _PLAYBACK_STARTED_AT = now
                _PLAYBACK_GENERATION += 1


def is_playback_active() -> bool:
    """Return True if laptop speakers are playing or acoustic reverb decay is settling."""
    with _PLAYBACK_LOCK:
        return _PLAYBACK_ACTIVE or (time.monotonic() < _PLAYBACK_UNTIL)


def _playback_state() -> tuple[bool, bool, int, float]:
    """Return (active_or_hangover, strictly_active, generation, started_at)."""
    with _PLAYBACK_LOCK:
        now = time.monotonic()
        return (_PLAYBACK_ACTIVE or now < _PLAYBACK_UNTIL), _PLAYBACK_ACTIVE, _PLAYBACK_GENERATION, _PLAYBACK_STARTED_AT


class SpeakerReferenceRingBuffer:
    """Thread-safe 16 kHz mono int16 speaker reference ring buffer for AEC."""

    def __init__(self, capacity: int = 48000, target_rate: int = 16000):
        self.capacity = int(capacity)
        self.target_rate = int(target_rate)
        self._buf = np.zeros(self.capacity, dtype=np.int16)
        self._read_idx = 0
        self._write_idx = 0
        self._count = 0
        self._lock = threading.Lock()
        self.last_push_ts = 0.0

    def push(self, pcm: bytes, sample_rate: int, latency_sec: float = 0.0) -> None:
        if not pcm or len(pcm) < 2 or sample_rate <= 0:
            return
        usable = len(pcm) - (len(pcm) % 2)
        if usable <= 0:
            return
        samples = np.frombuffer(pcm[:usable], dtype='<i2')
        if samples.size == 0:
            return
        if sample_rate != self.target_rate:
            src_len = samples.size
            dst_len = max(1, int(round(src_len * self.target_rate / float(sample_rate))))
            x_old = np.linspace(0.0, 1.0, num=src_len, endpoint=False)
            x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
            resampled = np.interp(x_new, x_old, samples.astype(np.float32))
            samples = np.clip(np.rint(resampled), -32768, 32767).astype(np.int16)

        with self._lock:
            n = int(samples.size)
            if n >= self.capacity:
                samples = samples[-self.capacity:]
                n = self.capacity
                self._read_idx = 0
                self._write_idx = 0
                self._count = 0
            elif self._count + n > self.capacity:
                drop = (self._count + n) - self.capacity
                self._read_idx = (self._read_idx + drop) % self.capacity
                self._count -= drop

            first = min(n, self.capacity - self._write_idx)
            self._buf[self._write_idx:self._write_idx + first] = samples[:first]
            rem = n - first
            if rem > 0:
                self._buf[0:rem] = samples[first:]
            self._write_idx = (self._write_idx + n) % self.capacity
            self._count += n
            self.last_push_ts = time.monotonic()

    def pop_reference(self, num_samples: int = 320) -> np.ndarray | None:
        now = time.monotonic()
        with self._lock:
            if self._count == 0:
                return None
            if not is_playback_active() and (now - self.last_push_ts) > 0.6:
                self._read_idx = 0
                self._write_idx = 0
                self._count = 0
                return None
            take = min(num_samples, self._count)
            out = np.zeros(num_samples, dtype=np.int16)
            first = min(take, self.capacity - self._read_idx)
            out[:first] = self._buf[self._read_idx:self._read_idx + first]
            rem = take - first
            if rem > 0:
                out[first:take] = self._buf[0:rem]
            self._read_idx = (self._read_idx + take) % self.capacity
            self._count -= take
            return out

    def clear(self) -> None:
        with self._lock:
            self._read_idx = 0
            self._write_idx = 0
            self._count = 0
            self.last_push_ts = 0.0


_GLOBAL_AEC_REF = SpeakerReferenceRingBuffer()


def push_aec_reference(pcm: bytes, sample_rate: int, latency_sec: float = 0.0) -> None:
    """Push speaker playback PCM into the global 16 kHz AEC reference buffer."""
    _GLOBAL_AEC_REF.push(pcm, sample_rate, latency_sec)


def clear_aec_reference() -> None:
    """Flush queued AEC reference frames when playback stops."""
    _GLOBAL_AEC_REF.clear()


class FastDelayAligner:
    """Real-time acoustic delay estimator using circular 16 kHz buffers and FFT NCC + GCC-PHAT."""

    def __init__(self, max_delay: int = 2400, margin: int = 48, buf_len: int = 16000):
        self.max_delay = int(max_delay)
        self.margin = int(margin)
        self.buf_len = int(buf_len)
        self.nfft = 8192
        self._ref_buf = np.zeros(self.buf_len, dtype=np.float32)
        self._mic_buf = np.zeros(self.buf_len, dtype=np.float32)
        self._write_idx = 0
        self._filled = 0
        self._frame_count = 0
        self._last_est_frame = -999
        self._prev_cand_lag: int | None = None
        self.est_lag: int = 0
        self.active_delay: int = 0
        self.locked: bool = False
        self.best_corr: float = 0.0

    def reset(self) -> None:
        self._ref_buf.fill(0.0)
        self._mic_buf.fill(0.0)
        self._write_idx = 0
        self._filled = 0
        self._frame_count = 0
        self._last_est_frame = -999
        self._prev_cand_lag = None
        self.est_lag = 0
        self.active_delay = 0
        self.locked = False
        self.best_corr = 0.0

    def _read_recent(self, buf: np.ndarray, length: int) -> np.ndarray:
        start = (self._write_idx - length) % self.buf_len
        if start + length <= self.buf_len:
            return buf[start:start + length].copy()
        first = self.buf_len - start
        return np.concatenate((buf[start:], buf[:length - first]))

    def feed(self, mic_f32: np.ndarray, ref_f32: np.ndarray) -> tuple[int, bool]:
        """Push normalized float32 mic/ref frames; return (active_delay, delay_shifted)."""
        mic_arr = np.asarray(mic_f32, dtype=np.float32).reshape(-1)
        ref_arr = np.asarray(ref_f32, dtype=np.float32).reshape(-1)
        n = min(mic_arr.size, ref_arr.size)
        if n <= 0:
            return self.active_delay, False
        if n >= self.buf_len:
            self._mic_buf[:] = mic_arr[-self.buf_len:]
            self._ref_buf[:] = ref_arr[-self.buf_len:]
            self._write_idx = 0
            self._filled = self.buf_len
        else:
            first = min(n, self.buf_len - self._write_idx)
            self._mic_buf[self._write_idx:self._write_idx + first] = mic_arr[:first]
            self._ref_buf[self._write_idx:self._write_idx + first] = ref_arr[:first]
            rem = n - first
            if rem > 0:
                self._mic_buf[:rem] = mic_arr[first:n]
                self._ref_buf[:rem] = ref_arr[first:n]
            self._write_idx = (self._write_idx + n) % self.buf_len
            self._filled = min(self.buf_len, self._filled + n)

        self._frame_count += 1
        if self._filled < 960:
            return self.active_delay, False

        should_run = (not self.locked) or ((self._frame_count - self._last_est_frame) >= 15)
        if not should_run:
            return self.active_delay, False

        self._last_est_frame = self._frame_count
        shifted = self._estimate_delay()
        return self.active_delay, shifted

    def _estimate_delay(self) -> bool:
        win_len = min(self._filled, 4096)
        max_lag = min(self.max_delay, win_len - 320)
        if max_lag < 0:
            return False

        ref_win = self._read_recent(self._ref_buf, win_len)
        mic_win = self._read_recent(self._mic_buf, win_len)

        ref_sq = ref_win.astype(np.float64) ** 2
        mic_sq = mic_win.astype(np.float64) ** 2
        ref_cs = np.cumsum(ref_sq)
        mic_cs = np.cumsum(mic_sq)
        if ref_cs[-1] < 1e-6 or mic_cs[-1] < 1e-6:
            return False

        R = np.fft.rfft(ref_win, n=self.nfft)
        M = np.fft.rfft(mic_win, n=self.nfft)
        P = M * np.conj(R)
        cc = np.fft.irfft(P, n=self.nfft)[:max_lag + 1]
        phat = np.fft.irfft(P / (np.abs(P) + 1e-9), n=self.nfft)[:max_lag + 1]

        E_m = np.empty(max_lag + 1, dtype=np.float64)
        E_r = np.empty(max_lag + 1, dtype=np.float64)
        E_m[0] = mic_cs[-1]
        E_r[0] = ref_cs[-1]
        if max_lag > 0:
            E_m[1:] = mic_cs[-1] - mic_cs[:max_lag]
            E_r[1:] = ref_cs[win_len - 2:win_len - 2 - max_lag:-1]

        valid = (E_m > 1e-6) & (E_r > 1e-6)
        ncc = np.zeros(max_lag + 1, dtype=np.float64)
        ncc[valid] = np.abs(cc[valid]) / (np.sqrt(E_m[valid] * E_r[valid]) + 1e-12)

        lag_ncc = int(np.argmax(ncc))
        corr_ncc = float(ncc[lag_ncc])

        phat_abs = np.abs(phat)
        if not np.any(valid):
            return False
        phat_masked = np.where(valid, phat_abs, 0.0)
        lag_phat = int(np.argmax(phat_masked))
        corr_phat = float(ncc[lag_phat])

        # Prefer GCC-PHAT's sharp peak when it matches NCC energy well; check for an earlier direct-path tap in RIRs
        if corr_phat >= 0.85 * corr_ncc and corr_phat > 0.35:
            cand_lag = lag_phat
            best_corr = max(corr_phat, corr_ncc)
        else:
            cand_lag = lag_ncc
            best_corr = corr_ncc

        # If an RIR produced a strong early reflection/tail peak, anchor to the earliest strong direct-path peak
        if cand_lag > 0:
            early_start = max(0, cand_lag - 192)
            early_phat = phat_masked[early_start:cand_lag + 1]
            peak_val = float(phat_masked[cand_lag])
            if peak_val > 0.0:
                hits = np.flatnonzero(early_phat >= 0.55 * peak_val)
                if hits.size > 0:
                    first_lag = early_start + int(hits[0])
                    if ncc[first_lag] >= 0.45:
                        cand_lag = first_lag

        self.best_corr = best_corr

        if not self.locked:
            lock_strong = best_corr > 0.72
            lock_consistent = (
                self._prev_cand_lag is not None
                and abs(cand_lag - self._prev_cand_lag) <= 32
                and best_corr > 0.50
            )
            self._prev_cand_lag = cand_lag
            if lock_strong or lock_consistent:
                prev_active = self.active_delay
                self.est_lag = cand_lag
                self.active_delay = max(0, cand_lag - self.margin)
                self.locked = True
                return self.active_delay != prev_active
            return False

        # Already locked: detect genuine mid-stream delay shifts > 96 samples
        if best_corr > 0.72 and abs(cand_lag - self.est_lag) > 96:
            self.est_lag = cand_lag
            self.active_delay = max(0, cand_lag - self.margin)
            self._prev_cand_lag = cand_lag
            return True

        self._prev_cand_lag = cand_lag
        return False


class _DelayAlignedTwoPathNlmsAec:
    """Delay-aligned two-path shadow/foreground NLMS acoustic echo canceller."""

    def __init__(self, frame_size: int = 320, filter_length: int = 512, mu: float = 0.5, max_delay: int = 2400):
        self.frame_size = int(frame_size)
        self.filter_length = int(filter_length)
        self.mu = float(mu)
        self.max_delay = int(max_delay)
        self.eps = 1e-4

        self.aligner = FastDelayAligner(max_delay=self.max_delay, margin=48, buf_len=16000)
        self.w_fg = np.zeros(self.filter_length, dtype=np.float32)
        self.w_bg = np.zeros(self.filter_length, dtype=np.float32)

        self._hist_len = self.max_delay + self.filter_length - 1
        self._ref_hist = np.zeros(self._hist_len, dtype=np.float32)

        self._mic_ema = 0.0
        self._fg_ema = 0.0
        self._bg_ema = 0.0
        self._conv_streak = 0

        self.converged: bool = False
        self.cos_e_yhat: float = 0.0
        self.erle_linear: float = 1.0
        self.y_hat_rms: float = 0.0
        self.last_stats: dict = {
            'cos_e_yhat': 0.0,
            'erle_linear': 1.0,
            'y_hat_rms': 0.0,
            'aec_converged': False,
            'active_delay': 0,
            'aligner_locked': False,
        }

    def reset(self) -> None:
        self.aligner.reset()
        self.w_fg.fill(0.0)
        self.w_bg.fill(0.0)
        self._ref_hist.fill(0.0)
        self._mic_ema = 0.0
        self._fg_ema = 0.0
        self._bg_ema = 0.0
        self._conv_streak = 0
        self.converged = False
        self.cos_e_yhat = 0.0
        self.erle_linear = 1.0
        self.y_hat_rms = 0.0
        self.last_stats = {
            'cos_e_yhat': 0.0,
            'erle_linear': 1.0,
            'y_hat_rms': 0.0,
            'aec_converged': False,
            'active_delay': 0,
            'aligner_locked': False,
        }

    def _reset_weights(self) -> None:
        self.w_fg.fill(0.0)
        self.w_bg.fill(0.0)
        self._mic_ema = 0.0
        self._fg_ema = 0.0
        self._bg_ema = 0.0
        self._conv_streak = 0
        self.converged = False

    def cancel_echo(self, rec_i16: np.ndarray, echo_i16: np.ndarray) -> np.ndarray:
        n = rec_i16.size
        inv_scale = np.float32(1.0 / 32768.0)
        mic = rec_i16.astype(np.float32) * inv_scale
        ref = echo_i16.astype(np.float32) * inv_scale

        active_delay, delay_shifted = self.aligner.feed(mic, ref)
        if delay_shifted:
            self._reset_weights()
        active_delay = min(max(0, active_delay), self.max_delay)

        seq = np.concatenate((self._ref_hist, ref))
        win_start = self._hist_len - active_delay - self.filter_length + 1
        win_end = self._hist_len - active_delay + n
        win_src = seq[win_start:win_end]
        X_mat = np.ascontiguousarray(
            np.lib.stride_tricks.sliding_window_view(win_src, self.filter_length)[:, ::-1]
        )

        # Update rolling reference history for the next frame
        if n >= self._hist_len:
            self._ref_hist[:] = ref[-self._hist_len:]
        else:
            self._ref_hist[:-n] = self._ref_hist[n:]
            self._ref_hist[-n:] = ref

        # Vectorized foreground prediction
        y_fg = X_mat @ self.w_fg
        efg = mic - y_fg

        mic_e = float(np.mean(mic * mic))
        mic_rms = float(np.sqrt(mic_e))
        ref_raw_rms = float(np.sqrt(np.mean(ref * ref)))
        ref_cur_rms = float(np.sqrt(np.mean(X_mat[:, 0] ** 2)))
        ref_hist_rms = float(np.sqrt(np.mean(win_src * win_src)))
        eff_ref_rms = max(ref_cur_rms, ref_raw_rms, ref_hist_rms)

        # Background NLMS adaptation (only when reference active and not strong near-end dominant)
        adapt = (eff_ref_rms > 1e-4) and (mic_rms <= 1.8 * eff_ref_rms)
        if adapt:
            w_bg = self.w_bg
            y_bg = np.empty(n, dtype=np.float32)
            e_bg = np.empty(n, dtype=np.float32)
            mu_f32 = np.float32(self.mu)
            eps_f32 = np.float32(self.eps)
            x_norms = np.einsum('ij,ij->i', X_mat, X_mat)
            gains = np.where(x_norms > np.float32(1e-7), mu_f32 / (x_norms + eps_f32), np.float32(0.0))
            np_dot = np.dot
            for i in range(n):
                x = X_mat[i]
                yb = np_dot(w_bg, x)
                eb = mic[i] - yb
                y_bg[i] = yb
                e_bg[i] = eb
                g = gains[i]
                if g > 0.0:
                    w_bg += (g * eb) * x
            np.clip(w_bg, np.float32(-2.5), np.float32(2.5), out=w_bg)
        else:
            y_bg = X_mat @ self.w_bg
            e_bg = mic - y_bg

        efg_e = float(np.mean(efg * efg))
        ebg_e = float(np.mean(e_bg * e_bg))

        alpha = 0.25
        self._mic_ema = (1.0 - alpha) * self._mic_ema + alpha * mic_e
        self._fg_ema = (1.0 - alpha) * self._fg_ema + alpha * efg_e
        self._bg_ema = (1.0 - alpha) * self._bg_ema + alpha * ebg_e

        y_used = y_fg
        out = efg

        # Shadow-to-foreground transfer when background filter reliably outperforms foreground
        if self._mic_ema > 1e-6 and self._bg_ema < 0.94 * min(self._fg_ema, self._mic_ema) and ebg_e < mic_e:
            self.w_fg[:] = self.w_bg
            self._fg_ema = self._bg_ema
            y_used = y_bg
            out = e_bg
            efg_e = ebg_e

        # Per-frame divergence guards
        if mic_e > 1e-12 and ebg_e > 1.8 * mic_e:
            self.w_bg[:] = self.w_fg
            self._bg_ema = self._fg_ema

        if mic_e > 1e-12 and efg_e > 1.2 * mic_e:
            out = mic
            y_used = np.zeros_like(mic)

        out_e = float(np.mean(out * out))
        erle_linear = (mic_e / max(out_e, 1e-12)) if mic_e > 1e-10 else 1.0
        out_norm = float(np.linalg.norm(out))
        y_norm = float(np.linalg.norm(y_used))
        cos_e_yhat = abs(float(np.dot(out, y_used))) / (out_norm * y_norm + 1e-12) if (out_norm > 1e-12 and y_norm > 1e-12) else 0.0
        y_hat_rms = float(np.sqrt(np.mean(y_used * y_used)))

        if not self.converged:
            if self.aligner.locked and mic_rms > 0.005 and erle_linear >= 4.0:
                self._conv_streak += 1
                if self._conv_streak >= 3:
                    self.converged = True
            else:
                self._conv_streak = 0

        self.cos_e_yhat = cos_e_yhat
        self.erle_linear = erle_linear
        self.y_hat_rms = y_hat_rms
        self.last_stats = {
            'cos_e_yhat': cos_e_yhat,
            'erle_linear': erle_linear,
            'y_hat_rms': y_hat_rms,
            'aec_converged': self.converged,
            'active_delay': active_delay,
            'aligner_locked': self.aligner.locked,
        }

        return np.clip(np.rint(out * 32768.0), -32768, 32767).astype(np.int16)


class CpuAec:
    """Real-time CPU acoustic echo canceller (`_DelayAlignedTwoPathNlmsAec` primary)."""

    def __init__(
        self,
        sample_rate: int = 16000,
        frame_size: int = 320,
        filter_length: int = 512,
        enable_preprocess: bool = False,
        max_delay: int = 2400,
    ):
        self.sample_rate = int(sample_rate)
        self.frame_size = int(frame_size)
        self.filter_length = min(512, int(filter_length)) if int(filter_length) > 0 else 512
        self.enable_preprocess = bool(enable_preprocess)
        self.max_delay = int(max_delay)
        self.backend_name = 'delay_aligned_two_path_nlms'
        self._nlms = _DelayAlignedTwoPathNlmsAec(
            frame_size=self.frame_size,
            filter_length=self.filter_length,
            mu=0.5,
            max_delay=self.max_delay,
        )

    @property
    def converged(self) -> bool:
        return self._nlms.converged

    @property
    def last_stats(self) -> dict:
        return dict(self._nlms.last_stats)

    def reset(self) -> None:
        self._nlms.reset()

    def process(self, mic_frame_i16: np.ndarray, ref_frame_i16: np.ndarray | None) -> np.ndarray:
        mic = np.asarray(mic_frame_i16, dtype=np.int16)
        if ref_frame_i16 is None or mic.size != self.frame_size:
            return mic
        ref = np.asarray(ref_frame_i16, dtype=np.int16)
        if ref.size != self.frame_size:
            padded = np.zeros(self.frame_size, dtype=np.int16)
            take = min(self.frame_size, ref.size)
            padded[:take] = ref[:take]
            ref = padded
        return self._nlms.cancel_echo(mic, ref)


class StreamingSileroVAD:
    """Streaming Silero VAD v6 over onnxruntime (512-sample windows + 64-sample context)."""

    WINDOW_SAMPLES = 512
    CONTEXT_SAMPLES = 64

    def __init__(self, model_path: str | Path | None = None):
        self.session = None
        self.backend_name = 'rms_fallback'
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.CONTEXT_SAMPLES, dtype=np.float32)
        self._pending = np.zeros(0, dtype=np.float32)
        self.last_prob = 0.0

        try:
            import onnxruntime as ort
            resolved = Path(model_path) if model_path is not None else None
            if resolved is None:
                import faster_whisper
                resolved = Path(faster_whisper.__file__).parent / 'assets' / 'silero_vad_v6.onnx'
            if resolved.exists():
                opts = ort.SessionOptions()
                opts.inter_op_num_threads = 1
                opts.intra_op_num_threads = 1
                opts.enable_cpu_mem_arena = False
                opts.log_severity_level = 4
                self.session = ort.InferenceSession(str(resolved), providers=['CPUExecutionProvider'], sess_options=opts)
                self.backend_name = 'silero_onnx'
        except Exception:
            self.session = None

    def reset(self) -> None:
        self._h.fill(0.0)
        self._c.fill(0.0)
        self._context.fill(0.0)
        self._pending = np.zeros(0, dtype=np.float32)
        self.last_prob = 0.0

    def feed(self, samples_f32: np.ndarray) -> float | None:
        """Feed normalized [-1, 1] float32 mono 16 kHz samples. Returns probability on window completion."""
        arr = np.asarray(samples_f32, dtype=np.float32).reshape(-1)
        if arr.size == 0:
            return None
        if self.session is None:
            rms = float(np.sqrt(np.mean(arr * arr)))
            self.last_prob = float(min(1.0, max(0.0, (rms - 0.004) / 0.03)))
            return self.last_prob

        self._pending = np.concatenate((self._pending, arr))
        latest: float | None = None
        while self._pending.size >= self.WINDOW_SAMPLES:
            window = self._pending[:self.WINDOW_SAMPLES]
            self._pending = self._pending[self.WINDOW_SAMPLES:]
            inp = np.concatenate((self._context, window))[None, :]
            out, self._h, self._c = self.session.run(
                None,
                {'input': inp, 'h': self._h, 'c': self._c},
            )
            self._context = window[-self.CONTEXT_SAMPLES:].copy()
            latest = float(np.asarray(out).reshape(-1)[0])
            self.last_prob = latest
        return latest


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
_INPUT_SELECTOR = {'lock': threading.Lock(), 'chosen': None, 'ts': 0.0}
_INPUT_SELECTOR_TTL = 12.0


def _select_input_device():
    import sounddevice as sd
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
                    clipped = int(np.count_nonzero(np.abs(f32) >= 32760))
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
    def __init__(
        self,
        device=None,
        *,
        automatic_endpoint=True,
        max_seconds=30,
        silence_timeout=0.7,
        aec_enabled: bool = True,
        barge_in_enabled: bool = True,
        on_barge_in: Callable[[], None] | None = None,
        on_wake_frame: Callable[[bytes], None] | None = None,
    ):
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
        self.aec_enabled = bool(aec_enabled)
        self.barge_in_enabled = bool(barge_in_enabled)
        self.on_barge_in = on_barge_in
        self.on_wake_frame = on_wake_frame
        self._aec_ref = SpeakerReferenceRingBuffer()
        self._local_ref_active = False
        self._aec = CpuAec(sample_rate=16000, frame_size=320, filter_length=512, enable_preprocess=False)
        self._vad = StreamingSileroVAD()
        # Phase 2D.1: bounded semantic turn-hold (smart-turn-v3.0 when present,
        # deterministic filler heuristic otherwise). No-op when the asset is absent.
        self._semantic_turn = None
        try:
            from core.semantic_turn import SemanticTurnWindow
            _st = SemanticTurnWindow()
            if _st.available:
                self._semantic_turn = _st
        except Exception:
            self._semantic_turn = None
        self._last_frame_stats = {
            'pre_aec_rms': 0.0,
            'post_aec_rms': 0.0,
            'ref_rms': 0.0,
            'attenuation': 1.0,
            'cos_e_yhat': 0.0,
            'erle_linear': 1.0,
            'aec_converged': False,
        }

    def push_aec_reference(self, pcm: bytes, sample_rate: int, latency_sec: float = 0.0) -> None:
        self._local_ref_active = True
        self._aec_ref.push(pcm, sample_rate, latency_sec)

    def clear_aec_reference(self) -> None:
        self._local_ref_active = False
        self._aec_ref.clear()

    def stop(self, stream_id):
        with self._lock:
            self._stopped.add(stream_id)

    def _pop_reference(self) -> np.ndarray | None:
        if self._local_ref_active:
            return self._aec_ref.pop_reference(320)
        ref = self._aec_ref.pop_reference(320)
        if ref is None:
            ref = _GLOBAL_AEC_REF.pop_reference(320)
        return ref

    def process_frame(self, pcm: bytes) -> tuple[bytes, float | None, float, bool]:
        """Run CPU AEC + Silero VAD on a single 320-sample (20 ms) 16 kHz mono frame."""
        usable = len(pcm) - (len(pcm) % 2)
        if usable <= 0:
            self._last_frame_stats = {
                'pre_aec_rms': 0.0,
                'post_aec_rms': 0.0,
                'ref_rms': 0.0,
                'attenuation': 1.0,
                'cos_e_yhat': 0.0,
                'erle_linear': 1.0,
                'aec_converged': self._aec.converged,
            }
            return b'', None, 0.0, False
        pcm_even = pcm[:usable]
        samples_i16 = np.frombuffer(pcm_even, dtype='<i2')
        raw_f32 = samples_i16.astype(np.float32)
        pre_aec_rms = float(np.sqrt(np.mean(raw_f32 ** 2))) if raw_f32.size else 0.0

        ref = self._pop_reference()
        ref_rms = 0.0
        if ref is not None and ref.size > 0:
            ref_f32 = ref.astype(np.float32)
            ref_rms = float(np.sqrt(np.mean(ref_f32 ** 2)))

        aec_used = False
        if self.aec_enabled and ref is not None:
            samples_i16 = self._aec.process(samples_i16, ref)
            pcm_out = samples_i16.tobytes()
            aec_used = True
            aec_stats = self._aec.last_stats
        else:
            pcm_out = pcm_even
            aec_stats = {
                'cos_e_yhat': 0.0,
                'erle_linear': 1.0,
                'aec_converged': self._aec.converged,
            }

        samples_f32 = samples_i16.astype(np.float32)
        energy = float(np.sqrt(np.mean(samples_f32 ** 2))) if samples_f32.size else 0.0
        attenuation = pre_aec_rms / max(energy, 1.0)
        self._last_frame_stats = {
            'pre_aec_rms': pre_aec_rms,
            'post_aec_rms': energy,
            'ref_rms': ref_rms,
            'attenuation': attenuation,
            'cos_e_yhat': float(aec_stats.get('cos_e_yhat', 0.0)),
            'erle_linear': float(aec_stats.get('erle_linear', 1.0)),
            'aec_converged': bool(aec_stats.get('aec_converged', self._aec.converged)),
        }
        prob = self._vad.feed(samples_f32 / 32768.0)
        return pcm_out, prob, energy, aec_used

    def capture(self, stream_id):
        import sounddevice as sd
        device, extra = _route(self.device, 'input')
        sd.check_input_settings(device=device, channels=1, dtype='int16', samplerate=16000, extra_settings=extra)
        self.ready.clear()
        self._vad.reset()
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
        barge_in_streak = 0
        barge_in_triggered = False
        aec_active_ever = False
        trailing_energy = 0.0
        was_playback_active = False
        last_playback_gen = -1
        ref_rms_recent = 0.0

        with sd.RawInputStream(device=device, samplerate=16000, channels=1, dtype='int16', blocksize=320, extra_settings=extra) as stream:
            started = time.perf_counter()
            self.metrics = {
                'microphone_start': started,
                'input_endpoint': endpoint(stream.device, 'input'),
                'aec_backend': self._aec.backend_name,
                'vad_backend': self._vad.backend_name,
            }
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

                playback_active, playback_strict, playback_gen, _pb_started = _playback_state()

                # Reset barge-in streak and AEC state cleanly on playback onset / generation change
                if playback_active and (not was_playback_active or playback_gen != last_playback_gen):
                    barge_in_streak = 0
                    voice_streak = 0
                    ref_rms_recent = 0.0
                    self._aec.reset()
                elif not playback_active:
                    ref_rms_recent = 0.0
                was_playback_active = playback_active
                last_playback_gen = playback_gen

                pcm, vad_prob, energy, aec_used = self.process_frame(pcm)
                stats = self._last_frame_stats
                pre_aec_rms = stats['pre_aec_rms']
                post_aec_rms = stats['post_aec_rms']
                ref_rms = stats['ref_rms']
                cos_e_yhat = stats.get('cos_e_yhat', 0.0)
                aec_converged = bool(stats.get('aec_converged', False))
                if aec_used:
                    aec_active_ever = True

                if self.on_wake_frame is not None:
                    try:
                        self.on_wake_frame(pcm)
                    except Exception:
                        pass

                samples = np.frombuffer(pcm, dtype='<i2').astype(np.float32) if len(pcm) >= 2 else np.zeros(0, dtype=np.float32)
                squares = float(np.sum(samples ** 2))

                # Ambient noise floor calibration during initial 150ms (only when playback inactive)
                if now - started < 0.15 and not playback_active:
                    noise_samples.append(energy)
                    if len(noise_samples) >= 6:
                        ambient = float(np.mean(noise_samples))
                        voice_threshold = max(75.0, min(ambient * 1.8, 300.0))

                if playback_active:
                    ref_rms_recent = max(ref_rms, 0.85 * ref_rms_recent)

                    # Full-duplex barge-in detection with AEC convergence & cos_e_yhat orthogonality gate
                    if self.barge_in_enabled and vad_prob is not None:
                        if aec_used:
                            near_dominant = pre_aec_rms > 1.25 * max(ref_rms_recent, 100.0)
                            if not aec_converged:
                                req_streak = 4
                                is_barge = (vad_prob >= 0.65) and (
                                    near_dominant
                                    or (
                                        post_aec_rms >= max(240.0, ambient * 2.5, 0.35 * ref_rms_recent)
                                        and cos_e_yhat < 0.35
                                    )
                                )
                            else:
                                req_streak = 3
                                is_barge = (
                                    (vad_prob >= 0.65)
                                    and (post_aec_rms >= max(160.0, ambient * 2.5, 0.025 * ref_rms_recent))
                                    and (near_dominant or cos_e_yhat < 0.48)
                                )
                        else:
                            # Hangover (no active reference) or AEC disabled
                            req_streak = 4 if not playback_strict else 5
                            is_barge = vad_prob >= 0.65 and post_aec_rms >= max(120.0, ambient * 2.0)

                        if is_barge:
                            barge_in_streak += 1
                            if barge_in_streak >= req_streak:
                                last_voice = now
                                trailing_energy = energy
                                if not barge_in_triggered:
                                    barge_in_triggered = True
                                    if self.on_barge_in is not None:
                                        try:
                                            self.on_barge_in()
                                        except Exception:
                                            pass
                        else:
                            barge_in_streak = 0
                else:
                    barge_in_streak = 0
                    speech_active = (
                        (vad_prob is not None and vad_prob >= 0.50 and energy >= max(30.0, ambient * 1.1))
                        or (self._vad.last_prob >= 0.50 and energy > voice_threshold * 0.7)
                        or (energy > voice_threshold)
                    )
                    if speech_active:
                        voice_streak += 1
                        if voice_streak >= 2:
                            last_voice = now
                            trailing_energy = energy
                    else:
                        voice_streak = 0

                sum_squares += squares
                sample_count += len(samples)
                if samples.size:
                    peak = max(peak, float(np.max(np.abs(samples))))
                    clipped += int(np.count_nonzero(np.abs(samples) >= 32760))

                yield AudioChunk(stream_id, sequence, pcm, AudioFormat())
                sequence += 1

                if self.automatic_endpoint:
                    is_trailing_mid_clause = trailing_energy > max(ambient * 1.5, voice_threshold * 0.65)
                    active_hangover = 1.4 if is_trailing_mid_clause else self.silence_timeout

                    if last_voice is not None and (now - started) >= 0.8 and (now - last_voice) >= active_hangover:
                        _keep = False
                        _st = self._semantic_turn
                        if _st is not None and (last_voice - started) >= _st.min_recent_s:
                            _ms = None
                            if _st.backend == 'onnx' and samples.size:
                                _ms = _st.model_score(samples[-2048:])
                            _keep = _st.should_hold(
                                silence_elapsed_s=now - last_voice,
                                filler_likely=is_trailing_mid_clause,
                                recent_utterance_s=last_voice - started,
                                model_score=_ms,
                            )
                        if not _keep:
                            end_reason = 'silence'
                            break
                    if last_voice is None and not is_playback_active() and (now - started) >= 5.0:
                        end_reason = 'no_speech'
                        break

        ended = time.perf_counter()
        self.metrics.update(
            speech_end=last_voice or ended,
            vad_end=ended,
            vad_end_delay=ended - (last_voice or ended),
            end_reason=end_reason,
            rms=float(np.sqrt(sum_squares / max(1, sample_count))) / 32768,
            peak=peak / 32768,
            clipped_fraction=clipped / max(1, sample_count),
            voice_threshold=voice_threshold,
            aec_active=aec_active_ever,
            vad_backend=self._vad.backend_name,
            barge_in_triggered=barge_in_triggered,
        )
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
            clear_aec_reference()
            if self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None

    def stop(self, stream_id):
        requested = time.perf_counter()
        with self._lock:
            self._cancelled.add(stream_id)
            set_playback_active(False, hangover_sec=0.1)
            clear_aec_reference()
            if self._id == stream_id and self._stream is not None:
                self._stream.abort()
                self._stream.close()
                self._stream = None
                self.stop_metrics[stream_id] = {'request': requested, 'host_stopped': time.perf_counter()}

    def play(self, chunk):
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
                clear_aec_reference()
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
            latency_sec = float(getattr(self._stream, 'latency', 0.0) or 0.0)
            push_aec_reference(chunk.pcm, chunk.format.sample_rate, latency_sec=latency_sec)
            if chunk.stream_id not in self.first_audio:
                self.first_audio[chunk.stream_id] = time.perf_counter() + latency_sec
            self._stream.write(chunk.pcm)
