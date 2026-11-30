"""Local CPU openWakeWord ONNX detector and background listener (0 MiB VRAM)."""
from dataclasses import dataclass
from pathlib import Path
import threading
import time
from typing import Callable
import numpy as np

_ROOT = Path(__file__).resolve().parents[2]
_FEATURE_MODEL_NAMES = {'melspectrogram.onnx', 'embedding_model.onnx', 'silero_vad.onnx'}
_WAKE_MODEL_PREFERENCE = (
    'hey_aura.onnx',
    'hey_jarvis_v0.1.onnx',
    'hey_mycroft_v0.1.onnx',
    'alexa_v0.1.onnx',
)


@dataclass(frozen=True)
class WakeWordDetection:
    model_name: str
    score: float
    timestamp: float


def _find_wake_word_assets(models_dir: str | Path | None = None) -> tuple[Path | None, Path | None, Path | None, Path | None, str]:
    """Locate melspectrogram.onnx, embedding_model.onnx, and a wake-word .onnx model."""
    search_dirs: list[Path] = []
    if models_dir is not None:
        search_dirs.append(Path(models_dir))
    search_dirs.append(_ROOT / 'models' / 'voice' / 'openwakeword')
    try:
        import openwakeword
        search_dirs.append(Path(openwakeword.__file__).parent / 'resources' / 'models')
    except Exception:
        pass

    mel_path: Path | None = None
    emb_path: Path | None = None
    ww_path: Path | None = None
    found_dir: Path | None = None

    for d in search_dirs:
        if not d.exists():
            continue
        if mel_path is None and (d / 'melspectrogram.onnx').exists():
            mel_path = d / 'melspectrogram.onnx'
            found_dir = found_dir or d
        if emb_path is None and (d / 'embedding_model.onnx').exists():
            emb_path = d / 'embedding_model.onnx'
            found_dir = found_dir or d
        if ww_path is None:
            for preferred in _WAKE_MODEL_PREFERENCE:
                cand = d / preferred
                if cand.exists():
                    ww_path = cand
                    found_dir = found_dir or d
                    break
            if ww_path is None:
                for cand in sorted(d.glob('*.onnx')):
                    if cand.name not in _FEATURE_MODEL_NAMES:
                        ww_path = cand
                        found_dir = found_dir or d
                        break

    if mel_path is None or emb_path is None or ww_path is None:
        return None, None, None, found_dir, 'wake_word_models_missing'
    return mel_path, emb_path, ww_path, found_dir, 'ready'


class WakeWordDetector:
    """Thread-safe local ONNX openWakeWord scorer on 16 kHz mono int16 PCM."""

    FRAME_SAMPLES = 1280  # 80 ms @ 16 kHz

    def __init__(
        self,
        *,
        models_dir: str | Path | None = None,
        threshold: float = 0.50,
        cooldown_sec: float = 2.0,
        enabled: bool = False,
    ):
        self.threshold = float(threshold)
        self.cooldown_sec = float(cooldown_sec)
        self.enabled = bool(enabled)
        self._lock = threading.Lock()
        self._buffer = bytearray()
        self._model = None
        self.available = False
        self.reason = 'uninitialized'
        self.model_name: str | None = None
        self.models_dir: str | None = None
        self.last_detection: WakeWordDetection | None = None
        self._last_trigger_monotonic = 0.0

        self._load_model(models_dir)

    def _load_model(self, models_dir: str | Path | None) -> None:
        try:
            from openwakeword.model import Model
        except Exception:
            self.available = False
            self.reason = 'missing_package'
            return

        mel_path, emb_path, ww_path, found_dir, reason = _find_wake_word_assets(models_dir)
        self.models_dir = str(found_dir) if found_dir is not None else None
        if mel_path is None or emb_path is None or ww_path is None:
            self.available = False
            self.reason = reason
            return

        try:
            self._model = Model(
                wakeword_models=[str(ww_path)],
                inference_framework='onnx',
                melspec_model_path=str(mel_path),
                embedding_model_path=str(emb_path),
                enable_speex_noise_suppression=False,
                vad_threshold=0,
            )
            self.model_name = ww_path.stem
            self.available = True
            self.reason = 'ready'
        except Exception as exc:
            self._model = None
            self.available = False
            self.reason = f'init_failed:{type(exc).__name__}'

    def reset(self) -> None:
        with self._lock:
            self._buffer.clear()
            if self._model is not None and hasattr(self._model, 'reset'):
                try:
                    self._model.reset()
                except Exception:
                    pass

    def feed_pcm(self, pcm: bytes) -> WakeWordDetection | None:
        """Feed arbitrary-length 16 kHz mono int16 PCM; returns WakeWordDetection on hit."""
        if not self.available or self._model is None or not pcm:
            return None

        frame_bytes = self.FRAME_SAMPLES * 2
        with self._lock:
            self._buffer.extend(pcm)
            hit: WakeWordDetection | None = None
            while len(self._buffer) >= frame_bytes:
                raw_frame = bytes(self._buffer[:frame_bytes])
                del self._buffer[:frame_bytes]
                samples = np.frombuffer(raw_frame, dtype='<i2')
                scores = self._model.predict(samples)
                if not scores:
                    continue
                best_name, best_score = max(scores.items(), key=lambda kv: float(kv[1]))
                best_score_f = float(best_score)
                now_mono = time.monotonic()
                if best_score_f >= self.threshold and (now_mono - self._last_trigger_monotonic) >= self.cooldown_sec:
                    self._last_trigger_monotonic = now_mono
                    hit = WakeWordDetection(
                        model_name=str(best_name),
                        score=best_score_f,
                        timestamp=time.time(),
                    )
                    self.last_detection = hit
                    break
            return hit

    def status(self) -> dict:
        with self._lock:
            last = None
            if self.last_detection is not None:
                last = {
                    'model_name': self.last_detection.model_name,
                    'score': round(self.last_detection.score, 4),
                    'timestamp': self.last_detection.timestamp,
                }
            return {
                'available': self.available,
                'enabled': self.enabled,
                'reason': self.reason,
                'model_name': self.model_name,
                'models_dir': self.models_dir,
                'last_detection': last,
            }


class WakeWordListener:
    """Background daemon listener reading 1280-sample 16 kHz frames via sounddevice."""

    def __init__(
        self,
        detector: WakeWordDetector | None = None,
        *,
        on_detected: Callable[[WakeWordDetection], None] | None = None,
        is_capturing: Callable[[], bool] | None = None,
        device_provider: Callable[[], int | None] | None = None,
    ):
        self.detector = detector or WakeWordDetector()
        self.on_detected = on_detected
        self.is_capturing = is_capturing
        self.device_provider = device_provider
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            self.detector.enabled = True
            if not self.detector.available:
                return False
            if self._thread is not None and self._thread.is_alive():
                return True
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run, name='aura-wake-word', daemon=True)
            self._thread.start()
            return True

    def stop(self) -> None:
        with self._lock:
            self.detector.enabled = False
            self._stop_event.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        with self._lock:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None

    def status(self) -> dict:
        st = self.detector.status()
        st['listening'] = self.is_running()
        return st

    def _run(self) -> None:
        while not self._stop_event.is_set():
            if self.is_capturing is not None:
                try:
                    if self.is_capturing():
                        time.sleep(0.1)
                        continue
                except Exception:
                    pass
            try:
                import sounddevice as sd
                from core.voice_audio import _route
                dev = self.device_provider() if self.device_provider is not None else None
                device, extra = _route(dev, 'input')
                detected: WakeWordDetection | None = None
                with sd.RawInputStream(
                    device=device,
                    samplerate=16000,
                    channels=1,
                    dtype='int16',
                    blocksize=WakeWordDetector.FRAME_SAMPLES,
                    extra_settings=extra,
                ) as stream:
                    while not self._stop_event.is_set():
                        if self.is_capturing is not None and self.is_capturing():
                            break
                        data, _ovf = stream.read(WakeWordDetector.FRAME_SAMPLES)
                        det = self.detector.feed_pcm(bytes(data))
                        if det is not None:
                            detected = det
                            break
                if detected is not None and self.on_detected is not None and not self._stop_event.is_set():
                    try:
                        self.on_detected(detected)
                    except Exception:
                        pass
            except Exception:
                # Degrade cleanly if audio device is unavailable or busy
                if self._stop_event.wait(0.5):
                    break
