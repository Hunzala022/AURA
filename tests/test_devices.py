import pytest
from core.capabilities import CAPABILITIES

def test_device_capabilities_registry():
    assert isinstance(CAPABILITIES, dict)
    assert len(CAPABILITIES) > 0
