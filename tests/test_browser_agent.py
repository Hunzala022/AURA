import pytest
from agents.browser_agent import TOOL_REGISTRY

def test_browser_agent_registry():
    assert 'navigate_and_read' in TOOL_REGISTRY
    assert 'browser_click' in TOOL_REGISTRY
    assert 'browser_fill' in TOOL_REGISTRY
