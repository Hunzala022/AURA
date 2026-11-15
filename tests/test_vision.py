import pytest
from agents.vision_agent import TOOL_REGISTRY

def test_vision_registry():
    assert 'capture_screenshot' in TOOL_REGISTRY
    assert 'vision_locate_element' in TOOL_REGISTRY
