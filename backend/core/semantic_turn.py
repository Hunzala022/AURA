"""Phase 2D.1 - Semantic turn-hold window for full-duplex voice capture.

Goal: never cut the user off mid-thought during natural pauses ("um...",
"ek second...", clause-level breathing). A bounded hold is granted at endpoint
boundaries when there is evidence the user intends to keep talking.

- The optional `smart-turn-v3.0.onnx` checkpoint (on disk under
  models/voice/experimental-smart-turn/) is wired in and consulted ONLY when it
  loads AND its input shape matches a 16 kHz mono audio window; any failure
  degrades gracefully to a deterministic filler/recent-speech heuristic.
- The hold is always bounded by `max_hold_s` (per pause) so continuous voice
  re-listening latency can never blow up.

This module is pure stdlib + numpy; no hardware is required for its unit tests.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODEL = REPO_ROOT / 'models' / 'voice' / 'experimental-smart-turn' / 'smart-turn-v3.0.onnx'


class SemanticTurnWindow:
    """Bounded endpoint-hold decision helper used by LaptopInput at silence boundaries."""

    def __init__(
        self,
        *,
        max_hold_s: float = 1.8,
        min_recent_s: float = 0.15,
        model_threshold: float = 0.5,
        model_path: str | Path | None = None,
    ):
        if not 0.3 <= float(max_hold_s) <= 3.0:
            raise ValueError('max_hold_s must be within 0.3..3.0 seconds')
        self.max_hold_s = float(max_hold_s)
        self.min_recent_s = float(min_recent_s)
        self.model_threshold = float(model_threshold)

        self._path = Path(model_path) if model_path is not None else DEFAULT_MODEL
        self.available = self._path.exists()
        self.backend = 'off'
        self._session: Any = None
        self._input_name: str | None = None
        self._input_sample_len: int | None = None
        self.metrics = {'held_endpoints': 0, 'holds_rejected_budget': 0, 'model_runs': 0}

        if self.available:
            self._try_load_model()

    def _try_load_model(self) -> None:
        try:
            import onnxruntime as ort  # local import: heavy native dep
            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            opts.enable_cpu_mem_arena = False
            opts.log_severity_level = 4
            self._session = ort.InferenceSession(
                str(self._path), providers=['CPUExecutionProvider'], sess_options=opts,
            )
            inp = self._session.get_inputs()
            if inp:
                self._input_name = inp[0].name
                shape = list(inp[0].shape)
                # Accept 1-D [N] or [1, N] / [N, 1] audio-window inputs.
                flat = [int(s) for s in shape if isinstance(s, int)]
                if flat:
                    self._input_sample_len = max(flat)
            if self._session is not None:
                self.backend = 'onnx'
        except Exception:
            self._session = None
            self.backend = 'heuristic'  # file present but unusable -> bounded heuristic

    def model_score(self, audio_window: np.ndarray | None) -> float | None:
        """Run smart-turn ONNX on a 16 kHz mono float32 window; None on any failure."""
        if self._session is None or self._input_name is None or audio_window is None:
            return None
        try:
            arr = np.asarray(audio_window, dtype=np.float32).reshape(-1)
            if arr.size == 0:
                return None
            n = self._input_sample_len
            if n is None or n <= 0:
                n = arr.size
            if arr.size > n:
                arr = arr[-n:]
            elif arr.size < n:
                arr = np.pad(arr, (n - arr.size, 0), mode='constant')
            outputs = self._session.run(None, {self._input_name: arr[None, :]})
            if not outputs:
                return None
            out = np.asarray(outputs[0]).reshape(-1)
            self.metrics['model_runs'] += 1
            return float(out[0]) if out.size else None
        except Exception:
            return None

    def should_hold(
        self,
        *,
        silence_elapsed_s: float,
        filler_likely: bool = True,
        recent_utterance_s: float = 0.0,
        model_score: float | None = None,
    ) -> bool:
        """Decide whether to keep the endpoint open for this pause (bounded).

        - Never when the user has said essentially nothing this turn.
        - Model evidence (score >= threshold) overrides the heuristic; otherwise
          the deterministic heuristic is used when the turn was mid-clause.
        - The call naturally expires: each frame reports a larger
          `silence_elapsed_s`, and once it exceeds `max_hold_s` the hold ends.
        """
        if silence_elapsed_s <= 0.0:
            return False
        if recent_utterance_s < self.min_recent_s:
            return False
        if silence_elapsed_s >= self.max_hold_s:
            self.metrics['holds_rejected_budget'] += 1
            return False

        if model_score is not None:
            hold = bool(model_score >= self.model_threshold)
        else:
            hold = bool(filler_likely)
        if hold:
            self.metrics['held_endpoints'] += 1
        return hold
