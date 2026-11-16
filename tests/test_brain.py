import os
import pytest
from core.control_plane import MODEL_NAME, PLAN_OPTIONS, AURA_INFERENCE_URL, OLLAMA_API

def test_brain_runtime_invariants():
    assert MODEL_NAME == 'aura-qwen:q4'
    assert PLAN_OPTIONS['keep_alive'] == -1
    assert PLAN_OPTIONS['num_ctx'] == 2048
    assert AURA_INFERENCE_URL in ('http://localhost:8080', 'http://127.0.0.1:8080', os.environ.get('AURA_INFERENCE_URL', 'http://localhost:8080'))
    assert OLLAMA_API == AURA_INFERENCE_URL
