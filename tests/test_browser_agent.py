import http.server
import os
from pathlib import Path
import socketserver
import sys
import threading
from unittest.mock import MagicMock, patch
import pytest

# Ensure workspace root and subdirectories are on sys.path for standalone pytest
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))
if str(REPO_ROOT / "contracts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "contracts"))

from contracts.interfaces import IBrowserToolProvider
from agents.browser_agent import (
    TOOL_REGISTRY,
    BrowserAgent,
    navigate_and_read,
    click_element,
    fill_element,
    close_active_session,
)


def test_browser_agent_registry():
    """Verify standard tool registry exposed for planner dispatch."""
    assert 'navigate_and_read' in TOOL_REGISTRY
    assert 'browser_click' in TOOL_REGISTRY
    assert 'browser_fill' in TOOL_REGISTRY
    assert callable(TOOL_REGISTRY['navigate_and_read'])
    assert callable(TOOL_REGISTRY['browser_click'])
    assert callable(TOOL_REGISTRY['browser_fill'])


def test_browser_agent_protocol_compliance():
    """Verify BrowserAgent class strictly satisfies IBrowserToolProvider Protocol (PEP 544)."""
    agent = BrowserAgent()
    assert isinstance(agent, IBrowserToolProvider)


def test_url_validation_rejections():
    """Verify security validation blocks non-http schemes and invalid hosts."""
    invalid_cases = [
        "",
        "file:///C:/secret.txt",
        "javascript:alert(1)",
        "ftp://example.com/file",
        "http://",
        "data:text/html,<h1>hi</h1>",
    ]
    for url in invalid_cases:
        success, message = navigate_and_read({'url': url})
        assert not success
        assert "Only explicit HTTP(S) URLs are supported" in message


def test_ssrf_and_loopback_rejections():
    """Verify SSRF defense blocks loopback, private RFC-1918, and cloud metadata targets."""
    # Ensure local bypass is disabled
    with patch.dict(os.environ, {}, clear=True):
        restricted_targets = [
            "http://127.0.0.1:8765",
            "http://localhost:11434",
            "http://localhost",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/admin",
            "http://192.168.1.1",
            "http://172.16.0.5:8000",
            "http://[::1]:8080",
            "http://metadata.google.internal",
            "http://internal.daemon.local",
        ]
        for url in restricted_targets:
            success, message = navigate_and_read({'url': url})
            assert not success, f"Expected SSRF block for {url}"
            assert "SSRF protection" in message or "prohibited" in message


def test_missing_parameters():
    """Verify missing required parameters are rejected gracefully."""
    # Missing selector for fill
    success, msg = fill_element({'url': 'https://example.com', 'selector': None, 'text': 'abc'})
    assert not success

    # Missing text for fill
    with patch('agents.browser_agent._ensure_page') as mock_page:
        mock_target = MagicMock()
        mock_target.count.return_value = 1
        mock_page.return_value.locator.return_value = mock_target
        success, msg = fill_element({'url': 'https://example.com', 'selector': '#box', 'text': None})
        assert not success
        assert 'Text parameter required' in msg

    # Missing expected_selector for click
    with patch('agents.browser_agent._ensure_page') as mock_page:
        mock_target = MagicMock()
        mock_target.count.return_value = 1
        mock_page.return_value.locator.return_value = mock_target
        success, msg = click_element({'url': 'https://example.com', 'selector': '#btn', 'expected_selector': None})
        assert not success
        assert 'Expected postcondition selector required' in msg


def test_click_precondition_already_true():
    """Verify click rejects if postcondition is already visible before click."""
    with patch('agents.browser_agent._ensure_page') as mock_page:
        page = MagicMock()
        mock_page.return_value = page

        # Target button exists
        target_mock = MagicMock()
        target_mock.count.return_value = 1

        # Postcondition element ALREADY visible
        post_mock = MagicMock()
        post_mock.count.return_value = 1
        post_mock.first.is_visible.return_value = True

        def locator_side_effect(selector):
            if selector == '#btn':
                return target_mock
            elif selector == '#modal':
                return post_mock
            return MagicMock()

        page.locator.side_effect = locator_side_effect

        success, msg = click_element({
            'url': 'https://example.com',
            'selector': '#btn',
            'expected_selector': '#modal'
        })
        assert not success
        assert 'Postcondition already true' in msg


def test_click_successful_transition():
    """Verify click succeeds when postcondition becomes visible after click."""
    with patch('agents.browser_agent._ensure_page') as mock_page:
        page = MagicMock()
        mock_page.return_value = page

        target_mock = MagicMock()
        target_mock.count.return_value = 1

        # Postcondition: not visible at first, visible after click
        post_mock = MagicMock()
        post_mock.count.side_effect = [0, 1]
        post_mock.first.is_visible.return_value = True

        def locator_side_effect(selector):
            if selector == '#submit-btn':
                return target_mock
            elif selector == '#success-msg':
                return post_mock
            return MagicMock()

        page.locator.side_effect = locator_side_effect

        success, msg = click_element({
            'url': 'https://example.com',
            'selector': '#submit-btn',
            'expected_selector': '#success-msg'
        })
        assert success
        assert msg == 'Expected UI transition observed'
        target_mock.click.assert_called_once()


def test_fill_element_success():
    """Verify fill fills input and confirms with readback."""
    with patch('agents.browser_agent._ensure_page') as mock_page:
        page = MagicMock()
        mock_page.return_value = page

        target_mock = MagicMock()
        target_mock.count.return_value = 1
        target_mock.input_value.return_value = 'AURA_TEST_VAL'
        page.locator.return_value = target_mock

        success, msg = fill_element({
            'url': 'https://example.com',
            'selector': '#search-input',
            'text': 'AURA_TEST_VAL'
        })
        assert success
        assert msg == 'Input value read back'
        target_mock.fill.assert_called_with('AURA_TEST_VAL', timeout=5000)


def test_browser_agent_class_methods():
    """Verify class wrapper methods return structured dicts."""
    agent = BrowserAgent()
    with patch('agents.browser_agent._run_browser_task') as mock_run:
        mock_run.return_value = (True, 'sample text')
        res = agent.navigate_and_read('https://example.com')
        assert res['success'] is True
        assert res['content'] == 'sample text'

        mock_run.return_value = (True, 'Input value read back')
        res_fill = agent.browser_fill('https://example.com', '#name', 'AURA')
        assert res_fill['success'] is True

        mock_run.return_value = (True, 'Expected UI transition observed')
        res_click = agent.browser_click('https://example.com', '#btn', '#msg')
        assert res_click['success'] is True


# =========================================================================
# Integrated Real Playwright End-to-End Local Workflow Test
# =========================================================================

HTML_CONTENT = """<!DOCTYPE html>
<html>
<head><title>AURA Test Page</title></head>
<body>
    <h1>Welcome to AURA Automation</h1>
    <p>This is a test document for browser verification.</p>
    <input type="text" id="username" placeholder="Enter username" />
    <button id="submit-btn" onclick="document.getElementById('status-box').style.display='block'">Submit</button>
    <div id="status-box" style="display: none;">Operation Confirmed</div>
</body>
</html>
"""

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(HTML_CONTENT.encode("utf-8"))

    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="module")
def local_test_server():
    server = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    close_active_session()


def test_real_browser_e2e_workflow(local_test_server):
    """
    End-to-End integration test verifying real Playwright Chromium execution:
    1. Navigation and Content Sanitization
    2. Input fill and verification
    3. Button click and dynamic UI transition verification
    4. Multi-step session persistence
    """
    url = local_test_server
    # Allow local test execution explicitly
    with patch.dict(os.environ, {'AURA_ALLOW_LOCAL_BROWSER': '1'}):
        try:
            # Step 1: Read page
            success, content = navigate_and_read({'url': url})
            assert success is True
            assert "Welcome to AURA Automation" in content
            assert "This is a test document" in content

            # Step 2: Fill input
            success, msg = fill_element({
                'url': url,
                'selector': '#username',
                'text': 'ArchitectUser'
            })
            assert success is True
            assert msg == 'Input value read back'

            # Step 3: Click button and verify dynamic postcondition
            success, msg = click_element({
                'url': url,
                'selector': '#submit-btn',
                'expected_selector': '#status-box'
            })
            assert success is True
            assert msg == 'Expected UI transition observed'

        finally:
            close_active_session()
