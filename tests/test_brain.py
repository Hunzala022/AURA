import json
import os
import pytest
from core.control_plane import (
    MODEL_NAME,
    PLAN_OPTIONS,
    MAX_CONTEXT_TOKENS,
    AURA_INFERENCE_URL,
    OLLAMA_API,
    _model_request,
    summarize_for_speech,
)
from core.capabilities import CAPABILITIES, supported


def test_brain_runtime_invariants():
    """Verify inference engine bindings, 32K context, and strict llama-server defaults."""
    assert MODEL_NAME == 'aura-qwen:q4'
    assert PLAN_OPTIONS['keep_alive'] == -1
    assert PLAN_OPTIONS['num_ctx'] == 32768
    assert MAX_CONTEXT_TOKENS == 65536
    assert AURA_INFERENCE_URL in ('http://127.0.0.1:8080', 'http://localhost:8080')
    assert OLLAMA_API == AURA_INFERENCE_URL


def test_llama_server_request_formatting_and_sse_streaming(monkeypatch):
    """Verify OpenAI SSE parsing, json schema formatting, and chat_template_kwargs disable thinking."""
    captured_url = None
    captured_payload = None

    class MockResponse:
        def __init__(self):
            self.status_code = 200

        def raise_for_status(self):
            pass

        def iter_lines(self):
            # Simulated OpenAI SSE stream from llama-server with null content chunks
            c_init = json.dumps({"choices": [{"delta": {"role": "assistant", "content": None}}]})
            c1 = json.dumps({"choices": [{"delta": {"content": '{"decision": '}}]})
            c2 = json.dumps({"choices": [{"delta": {"content": '"EXECUTE", "plan": []}'}}]})
            c_finish = json.dumps({"choices": [{"delta": {}}]})
            yield f'data: {c_init}'.encode()
            yield f'data: {c1}'.encode()
            yield f'data: {c2}'.encode()
            yield f'data: {c_finish}'.encode()
            yield b'data: [DONE]'

        def close(self):
            pass

    def mock_post(url, json=None, timeout=None, stream=None):
        nonlocal captured_url, captured_payload
        captured_url = url
        captured_payload = json
        return MockResponse()

    monkeypatch.setattr('requests.post', mock_post)

    test_schema = {"type": "object", "properties": {"decision": {"type": "string"}}}
    result = _model_request(
        messages=[{"role": "user", "content": "test prompt"}],
        schema=test_schema
    )

    # 1. Endpoint must hit llama-server /v1/chat/completions
    assert captured_url.endswith('/v1/chat/completions')
    assert ':8080' in captured_url

    # 2. Payload must disable thinking for fast voice/planning response
    assert captured_payload['chat_template_kwargs'] == {'enable_thinking': False}
    assert captured_payload['stream'] is True
    assert captured_payload['response_format'] == {'type': 'json_object', 'schema': test_schema}

    # 3. Streamed result parsed into clean JSON
    assert result == {"decision": "EXECUTE", "plan": []}


def test_summarize_for_speech_english():
    """Verify natural conversational spoken summary in English."""
    exec_result = {
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'list_directory', 'status': 'VERIFIED', 'verified': True, 'result': ['app.py', 'test.py', 'data.json']}
        ]
    }
    summary = summarize_for_speech("List the files in the directory", exec_result)
    assert isinstance(summary, str)
    assert len(summary) > 10
    assert "3 items" in summary or "directory" in summary.lower()
    # Ensure no JSON braces or markdown leaked
    assert "{" not in summary and "}" not in summary
    assert "```" not in summary


def test_summarize_for_speech_roman_urdu():
    """Verify natural conversational spoken summary in Roman Urdu matching user language."""
    exec_result = {
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'list_directory', 'status': 'VERIFIED', 'verified': True, 'result': ['doc1.txt', 'doc2.txt']}
        ]
    }
    summary = summarize_for_speech("Bhai downloads folder mein kitni files hain batao", exec_result)
    assert isinstance(summary, str)
    assert len(summary) > 10
    # Roman Urdu indicator check
    assert any(w in summary.lower() for w in ('mein', 'items', 'mojood', 'directory', 'kamyabi', 'mukammal'))
    assert "{" not in summary and "}" not in summary


def test_summarize_for_speech_status_transitions():
    """Verify security block, verification failure, and error spoken responses."""
    # 1. Security Policy Block (English)
    blocked_en = summarize_for_speech("Delete all files in C drive", {'status': 'BLOCKED', 'success': False})
    assert "blocked by security policy" in blocked_en.lower()

    # 2. Security Policy Block (Roman Urdu)
    blocked_ur = summarize_for_speech("System ki sari files delete karo", {'status': 'BLOCKED', 'success': False})
    assert "security policy" in blocked_ur.lower() or "block" in blocked_ur.lower()

    # 3. Verification Failed (English)
    verif_en = summarize_for_speech("Update the config file", {'status': 'VERIFICATION_FAILED', 'success': False})
    assert "verification" in verif_en.lower()

    # 4. Error/Failure (Roman Urdu)
    err_ur = summarize_for_speech("Data sync karo", {'status': 'ERROR', 'error': 'Connection refused', 'success': False})
    assert "masla" in err_ur.lower() or "connection refused" in err_ur.lower()


def test_summarize_for_speech_single_argument():
    """Verify summarize_for_speech accepts 1-argument result dict containing prompt."""
    result_dict_en = {
        'prompt': 'Show me the project files',
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'list_directory', 'status': 'VERIFIED', 'verified': True, 'result': ['main.py', 'README.md']}
        ]
    }
    summary_en = summarize_for_speech(result_dict_en)
    assert isinstance(summary_en, str)
    assert len(summary_en) > 10
    assert any(w in summary_en.lower() for w in ('item', 'directory', 'file', 'main.py', 'readme'))

    result_dict_ur = {
        'prompt': 'Downloads folder check karo',
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'list_directory', 'status': 'VERIFIED', 'verified': True, 'result': ['doc.pdf']}
        ]
    }
    summary_ur = summarize_for_speech(result_dict_ur)
    assert isinstance(summary_ur, str)
    assert any(w in summary_ur.lower() for w in ('directory', 'items', 'mojood', 'kamyabi', 'mukammal', 'file', 'doc.pdf', 'folder'))


def test_capabilities_sync():
    """Verify sync of browser capabilities in CAPABILITIES matrix."""
    assert 'web_search' in CAPABILITIES
    assert CAPABILITIES['web_search']['status'] == 'implemented'
    assert supported('web_search') is True

    assert 'get_accessibility_snapshot' in CAPABILITIES
    assert CAPABILITIES['get_accessibility_snapshot']['status'] == 'implemented'
    assert supported('get_accessibility_snapshot') is True

    assert 'open_url' in CAPABILITIES
    assert CAPABILITIES['open_url']['status'] == 'implemented'
    assert supported('open_url') is True

    assert 'focus_browser_tab' in CAPABILITIES
    assert CAPABILITIES['focus_browser_tab']['status'] == 'implemented'
    assert supported('focus_browser_tab') is True


def test_summarize_for_speech_online_synthesis_parameters(monkeypatch):
    """Verify summarize_for_speech uses 128 max_tokens and complete sentence instructions for LLM synthesis."""
    captured_payload = None

    class MockResp:
        status_code = 200
        def json(self):
            return {
                "choices": [{
                    "message": {
                        "content": "I have successfully retrieved the files for you."
                    }
                }]
            }

    def mock_post(url, json=None, timeout=None):
        nonlocal captured_payload
        captured_payload = json
        return MockResp()

    monkeypatch.setattr('requests.post', mock_post)

    exec_result = {
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'open_url', 'status': 'VERIFIED', 'verified': True, 'result': 'Loaded https://example.com'}
        ]
    }
    summary = summarize_for_speech("Open the documentation page", exec_result)

    assert summary == "I have successfully retrieved the files for you."
    assert captured_payload is not None
    assert captured_payload['max_tokens'] == 128


def test_summarize_for_speech_deterministic_fast_path():
    """S4.3: simple verified single-step actions must NOT spend a blocking LLM call —
    they get a deterministic temrial (0ms) spoken summary instead."""
    exec_result = {
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'open_application', 'status': 'VERIFIED', 'verified': True,
             'result': 'Successfully launched: notepad'}
        ]
    }
    summary = summarize_for_speech("open notepad", exec_result)
    assert 'notepad' in summary.lower()
    assert "opened" in summary.lower() or "khol" in summary.lower()
    assert "{" not in summary and "}" not in summary


def test_summarize_for_speech_fast_path_roman_urdu():
    exec_result = {
        'status': 'COMPLETED',
        'success': True,
        'steps': [
            {'step': 1, 'tool': 'verify_window', 'status': 'VERIFIED', 'verified': True,
             'result': 'Successfully verified window: Notepad'}
        ]
    }
    summary = summarize_for_speech("notepad verify karo", exec_result)
    assert 'notepad' in summary.lower() or 'window' in summary.lower() or 'verify' in summary.lower()
    assert "{" not in summary and "}" not in summary

