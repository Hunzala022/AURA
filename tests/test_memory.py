import pytest
from core.storage_selection import encrypted_paths

def test_encrypted_storage_paths():
    paths = encrypted_paths()
    assert paths is not None
    assert 'memory' in paths
    assert 'key' in paths
