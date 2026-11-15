import pytest
from core.control_plane import MODEL_NAME, PLAN_OPTIONS

def test_brain_runtime_invariants():
    assert MODEL_NAME == 'aura-qwen:q4'
    assert PLAN_OPTIONS['keep_alive'] == -1
    assert PLAN_OPTIONS['num_ctx'] == 2048
