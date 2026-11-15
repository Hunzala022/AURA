import pytest
from core.intent_contract import parse_intent

def test_reasoning_intent_parsing():
    task_text = 'Recognized user request; security approval is separate.\ncopy; source="C:\\a" destination="C:\\b"'
    intent = parse_intent(task_text)
    assert intent is not None
    assert intent['canonical'] is True
    assert len(intent['clauses']) > 0
