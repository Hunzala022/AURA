import pytest
from agents.comm_agent import TOOL_REGISTRY

def test_comm_registry():
    assert 'send_message' in TOOL_REGISTRY
    assert 'read_latest_message' in TOOL_REGISTRY
