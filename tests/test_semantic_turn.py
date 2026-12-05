"""Phase 2D.1 - SemanticTurnWindow bounded hold logic (no hardware required)."""

import numpy as np

from core.semantic_turn import SemanticTurnWindow


class FakeSession:
    def __init__(self, result=0.9):
        self._result = result

    def run(self, *_args, **_kwargs):
        return [np.array([[self._result]], dtype=np.float32)]


def test_not_available_when_model_absent():
    win = SemanticTurnWindow(model_path='C:/definitely/not/here/smart-turn.onnx')
    assert win.available is False
    assert win.backend == 'off'
    # without any recent speech, never holds
    assert win.should_hold(silence_elapsed_s=0.8, filler_likely=True, recent_utterance_s=0.0) is False
    assert win.should_hold(silence_elapsed_s=0.0, filler_likely=True, recent_utterance_s=2.0) is False


def test_heuristic_hold_but_bounded_by_max_hold():
    win = SemanticTurnWindow(model_path='C:/nope/not/here.onnx', max_hold_s=1.8)
    # mid-clause recent utterance + short pause -> hold
    assert win.should_hold(silence_elapsed_s=0.4, filler_likely=True, recent_utterance_s=1.2) is True
    # not mid-clause (no energy evidence) -> no hold
    assert win.should_hold(silence_elapsed_s=0.4, filler_likely=False, recent_utterance_s=1.2) is False
    # pause exceeds the bounded budget -> endpoint finally closes
    assert win.should_hold(silence_elapsed_s=2.0, filler_likely=True, recent_utterance_s=1.2) is False
    assert win.metrics['holds_rejected_budget'] >= 1


def test_model_score_overrides_heuristic():
    win = SemanticTurnWindow(model_path='C:/nope/not/here.onnx')
    win.available = True
    win.backend = 'onnx'
    win._session = FakeSession(result=0.9)
    win._input_name = 'input'
    win._input_sample_len = 16
    # even when a filler heuristic would say no, a confident model score holds
    assert win.should_hold(silence_elapsed_s=0.5, filler_likely=False,
                           recent_utterance_s=1.0, model_score=0.9) is True
    # a low model score does not hold
    low = SemanticTurnWindow(model_path='C:/nope/not/here.onnx')
    low.available = True
    low.backend = 'onnx'
    low._session = FakeSession(result=0.1)
    low._input_name = 'input'
    low._input_sample_len = 16
    assert low.should_hold(silence_elapsed_s=0.5, filler_likely=False,
                           recent_utterance_s=1.0, model_score=0.1) is False


def test_model_score_shape_padding_and_none():
    win = SemanticTurnWindow(model_path='C:/nope/not/here.onnx')
    # no session -> None
    assert win.model_score(np.zeros(8, dtype=np.float32)) is None
    win.available = True
    win.backend = 'onnx'
    win._session = FakeSession(result=0.5)
    win._input_name = 'input'
    win._input_sample_len = 16
    # short window gets zero-padded to the model's expected length
    assert win.model_score(np.zeros(4, dtype=np.float32)) == 0.5
    # empty window -> None
    assert win.model_score(np.zeros(0, dtype=np.float32)) is None
    # garbage session run -> None (graceful)
    win._session.run = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError('boom'))
    assert win.model_score(np.zeros(16, dtype=np.float32)) is None


def test_session_wiring_tolerates_missing_runtime():
    # without the asset there is no crash; LaptopInput uses .available to opt in
    win = SemanticTurnWindow(model_path='C:/nope/not/here.onnx')
    assert win._session is None
    assert win.backend == 'off'
