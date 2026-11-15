import pytest
from core.policy import evaluate_risk, sensitive_path
from core.sandbox import execute_sandboxed_script

def test_security_sensitive_paths():
    assert sensitive_path('C:\\Windows\\System32\\cmd.exe') is True
    assert sensitive_path('C:\\Users\\SBT\\.ssh\\id_rsa') is True

def test_security_ast_sandbox():
    res = execute_sandboxed_script('x = 5 + 5\nresult = x * 2')
    assert res['success'] is True
    assert res['result'] == 20
    # verify dangerous import is rejected
    bad = execute_sandboxed_script('import os')
    assert bad['success'] is False
    assert 'Security Invariant' in bad['error']
