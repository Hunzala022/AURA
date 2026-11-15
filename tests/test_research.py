import pytest
from agents.research_agent import TOOL_REGISTRY

def test_research_registry():
    assert 'search_files_by_name' in TOOL_REGISTRY
    assert 'search_files_by_content' in TOOL_REGISTRY
