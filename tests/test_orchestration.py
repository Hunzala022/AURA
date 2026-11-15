import pytest
from core.application import ApplicationService, TaskState

def test_orchestration_service_init():
    app = ApplicationService()
    h = app.health()
    assert h['version'] == 1
    assert h['state'] in ['STOPPED', 'READY']
