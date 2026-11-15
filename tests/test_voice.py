import pytest
from stage3h_bilingual_runtime import repeated_words, degenerate

def test_voice_runtime_guards():
    assert repeated_words('a a a a a') is True
    assert repeated_words('hello world how are you') is False
    assert degenerate('repeat ' * 50, [0]) is True
