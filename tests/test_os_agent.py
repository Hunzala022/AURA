import pytest
from agents.os_agent import TOOL_REGISTRY, write_file

def test_os_agent_registry():
    assert 'write_file' in TOOL_REGISTRY
    assert 'copy_file' in TOOL_REGISTRY
    assert 'move_file' in TOOL_REGISTRY

def test_os_agent_file_operations(tmp_path):
    target = str(tmp_path / 'test.txt')
    success, msg = write_file({'path': target, 'content': 'Hello AURA OS'})
    assert success is True
    assert 'successfully' in msg.lower()
