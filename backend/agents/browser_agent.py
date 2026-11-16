"""
A.U.R.A. 1.0 Production Browser Specialist Agent.
Implements IBrowserToolProvider with robust Playwright integration,
zero-trust content sanitization, SSRF/loopback protection,
dynamic transition verification, and persistent session handling.
"""
from urllib.parse import urlsplit
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Optional, Tuple
import atexit
import ipaddress
import logging
import os
import socket

from core.sanitization import sanitize_content

logger = logging.getLogger(__name__)

# Thread-local / task-local scoped session
_session = ContextVar('aura_browser_session', default=None)

# Process-level persistent session for multi-step workflow execution
_global_session: Optional[Dict[str, Any]] = None


def is_ssrf_or_private_target(hostname: str) -> bool:
    """
    Validates whether a hostname resolves to loopback, private RFC-1918,
    link-local, cloud metadata, or multicast IP addresses (SSRF Protection).
    """
    if os.environ.get('AURA_ALLOW_LOCAL_BROWSER', '').lower() in ('1', 'true', 'yes'):
        return False

    host = hostname.strip().lower()

    # Block well-known loopback, internal domains, and cloud metadata endpoints
    blocked_hosts = {
        'localhost',
        'metadata.google.internal',
        'instance-data',
        'router.local',
    }
    if host in blocked_hosts:
        return True

    blocked_suffixes = ('.local', '.internal', '.localhost', '.lan')
    if host.endswith(blocked_suffixes):
        return True

    def _is_ip_restricted(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
        return (
            ip_obj.is_loopback
            or ip_obj.is_private
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_unspecified
            or ip_obj.is_reserved
        )

    # 1. Check if host is direct IP literal (IPv4 or IPv6)
    clean_host = host.strip('[]')
    try:
        ip = ipaddress.ip_address(clean_host)
        return _is_ip_restricted(ip)
    except ValueError:
        pass

    # 2. Check DNS resolution for rebinding / internal hosts
    try:
        addr_info = socket.getaddrinfo(host, None)
        for item in addr_info:
            resolved_ip_str = item[4][0]
            resolved_ip = ipaddress.ip_address(resolved_ip_str)
            if _is_ip_restricted(resolved_ip):
                return True
    except (socket.gaierror, socket.herror, ValueError):
        pass

    return False


def _validate_url(url: str) -> Tuple[bool, str]:
    """Validates URL scheme, structure, and SSRF guardrails."""
    if not url or not isinstance(url, str):
        return False, 'Only explicit HTTP(S) URLs are supported'

    split = urlsplit(url)
    if split.scheme not in ('http', 'https') or not split.hostname:
        return False, 'Only explicit HTTP(S) URLs are supported'

    if is_ssrf_or_private_target(split.hostname):
        return False, 'Navigation to local, loopback, or private network targets is prohibited (SSRF protection)'

    return True, ''


def _close_session_state(state: Dict[str, Any]) -> None:
    """Safely closes browser and stops driver for a session state dict."""
    if not state:
        return
    try:
        if 'browser' in state:
            try:
                state['browser'].close()
            except Exception as error:
                logger.warning('Browser cleanup failed: %s', type(error).__name__)
    finally:
        try:
            if 'driver' in state:
                try:
                    state['driver'].stop()
                except Exception as error:
                    logger.warning('Browser driver cleanup failed: %s', type(error).__name__)
        finally:
            state.clear()


@atexit.register
def _cleanup_global_session() -> None:
    """Process exit hook to prevent orphaned Chromium zombie instances."""
    global _global_session
    if _global_session:
        _close_session_state(_global_session)
        _global_session = None


@contextmanager
def browser_session():
    """
    Context manager providing a dedicated, scoped browser session.
    Automatically cleans up driver and browser instances upon context exit.
    """
    state: Dict[str, Any] = {}
    token = _session.set(state)
    try:
        yield state
    finally:
        _close_session_state(state)
        _session.reset(token)


def close_active_session() -> None:
    """Explicitly closes any active persistent browser session."""
    global _global_session
    scoped = _session.get()
    if scoped is not None:
        _close_session_state(scoped)
    if _global_session:
        _close_session_state(_global_session)
        _global_session = None


def _get_or_create_state() -> Dict[str, Any]:
    """Retrieves current scoped session or persistent process session."""
    global _global_session
    scoped = _session.get()
    if scoped is not None:
        return scoped
    if _global_session is None:
        _global_session = {}
    return _global_session


def _ensure_page(state: Dict[str, Any], url: str):
    """Initializes Playwright Chromium if needed and navigates to target URL."""
    if 'page' not in state:
        from playwright.sync_api import sync_playwright
        state['driver'] = sync_playwright().start()
        state['browser'] = state['driver'].chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage']
        )
        state['context'] = state['browser'].new_context(
            viewport={'width': 1280, 'height': 800},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
        )
        state['page'] = state['context'].new_page()

    page = state['page']

    # Normalize URLs for comparison to prevent unnecessary reload
    current_url = state.get('requested_url', '')
    if current_url != url:
        page.goto(url, timeout=15000, wait_until='domcontentloaded')
        state['requested_url'] = url

    return page


def _resolve_target(page, selector: str):
    """
    Resolves selector into a single actionable element.
    Provides intelligent fallback for multi-match elements (prioritizing visible nodes).
    """
    target = page.locator(selector)
    count = target.count()

    # Dynamic hydration grace check
    if count == 0:
        try:
            target.first.wait_for(state='attached', timeout=2000)
            count = target.count()
        except Exception:
            pass

    if count == 0:
        return None, 'Selector must identify exactly one element'

    if count == 1:
        return target, None

    # Multi-element resolution: filter to visible elements
    visible_elements = []
    for i in range(count):
        el = target.nth(i)
        try:
            if el.is_visible():
                visible_elements.append(el)
        except Exception:
            continue

    if len(visible_elements) >= 1:
        return visible_elements[0], None

    return target.first, None


def _run_browser_task(
    url: str,
    action: str,
    selector: Optional[str] = None,
    text: Optional[str] = None,
    expected_selector: Optional[str] = None
) -> Tuple[bool, str]:
    """Core execution engine for browser actions."""
    is_valid, validation_error = _validate_url(url)
    if not is_valid:
        return False, validation_error

    try:
        state = _get_or_create_state()
        page = _ensure_page(state, url)

        # 1. Action: Read
        if action == 'read':
            content = page.content()
            return True, sanitize_content(content)

        # 2. Locator verification for interactive actions
        if not selector:
            return False, 'Selector required for interactive actions'

        target, error_msg = _resolve_target(page, selector)
        if error_msg or target is None:
            return False, error_msg or 'Selector must identify exactly one element'

        # 3. Action: Fill
        if action == 'fill':
            if text is None:
                return False, 'Text parameter required for fill action'
            try:
                target.scroll_into_view_if_needed(timeout=3000)
            except Exception:
                pass

            target.fill(text, timeout=5000)

            # Verification of written input
            try:
                actual_val = target.input_value(timeout=2000)
            except Exception:
                try:
                    actual_val = target.inner_text(timeout=2000)
                except Exception:
                    actual_val = target.text_content(timeout=2000) or ''

            return actual_val == text, 'Input value read back'

        # 4. Action: Click
        if action == 'click':
            if not expected_selector:
                return False, 'Expected postcondition selector required'

            # Pre-click check: Expected transition must NOT already be visible
            pre_existing_visible = False
            try:
                post_pre = page.locator(expected_selector)
                if post_pre.count() > 0 and post_pre.first.is_visible():
                    pre_existing_visible = True
            except Exception:
                pre_existing_visible = False

            if pre_existing_visible:
                return False, 'Postcondition already true; cannot verify transition'

            # Scroll and click target
            try:
                target.scroll_into_view_if_needed(timeout=3000)
            except Exception:
                pass

            target.click(timeout=5000)

            # Wait for expected postcondition element to become visible
            post = page.locator(expected_selector)
            try:
                post.first.wait_for(state='visible', timeout=7000)
            except Exception:
                pass

            post_count = post.count()
            if post_count > 0 and post.first.is_visible():
                return True, 'Expected UI transition observed'

            return False, 'Expected UI transition not observed'

        return False, 'Unsupported browser action'

    except Exception as error:
        logger.exception('Browser action failed')
        return False, f'Browser action failed: {type(error).__name__}'


def navigate_and_read(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Navigates to URL and returns sanitized page content."""
    url = parameters.get('url', '')
    return _run_browser_task(url, 'read')


def click_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Clicks target element and verifies appearance of expected postcondition selector."""
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    expected_selector = parameters.get('expected_selector')
    return _run_browser_task(url, 'click', selector=selector, expected_selector=expected_selector)


def fill_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Fills target input element with text and verifies the value."""
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    text = parameters.get('text')
    return _run_browser_task(url, 'fill', selector=selector, text=text)


class BrowserAgent:
    """
    Standard Object-Oriented Specialist Provider.
    Structurally satisfies IBrowserToolProvider Protocol (PEP 544).
    """
    def navigate_and_read(self, url: str) -> Dict[str, Any]:
        success, result = navigate_and_read({'url': url})
        return {'success': success, 'content': result}

    def browser_click(self, url: str, selector: str, expected_selector: str) -> Dict[str, Any]:
        success, result = click_element({'url': url, 'selector': selector, 'expected_selector': expected_selector})
        return {'success': success, 'result': result}

    def browser_fill(self, url: str, selector: str, text: str) -> Dict[str, Any]:
        success, result = fill_element({'url': url, 'selector': selector, 'text': text})
        return {'success': success, 'result': result}


TOOL_REGISTRY = {
    'navigate_and_read': navigate_and_read,
    'browser_click': click_element,
    'browser_fill': fill_element,
}
