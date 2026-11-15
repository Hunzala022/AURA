import pytest
from contracts.models import TaskRequest, TaskStatus, TaskState, ToolCallSchema
from contracts.interfaces import IOSToolProvider, IBrowserToolProvider

def test_contracts_data_model():
    req = TaskRequest(prompt='test prompt')
    assert req.prompt == 'test prompt'
    tool = ToolCallSchema(name='write_file', parameters={'path': 'test.txt', 'content': 'abc'})
    assert tool.name == 'write_file'
