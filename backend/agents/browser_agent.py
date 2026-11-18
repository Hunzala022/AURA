"""
A.U.R.A. 1.0 Production Browser Specialist Agent.
Implements IBrowserToolProvider with Playwright integration,
2026-standard ARIA Accessibility Tree snapshots, semantic locators,
web search capabilities, live desktop Chrome URL opening,
tab switching via CDP & Windows UIAutomation, zero-trust content sanitization,
SSRF/loopback protection, dynamic transition verification,
and persistent session handling.
"""
from urllib.parse import urlsplit
import urllib.parse
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, List, Optional, Tuple
import atexit
import base64
import ipaddress
import json
import logging
import os
import shutil
import socket
import subprocess
import time
import webbrowser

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
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
        )
        state['page'] = state['context'].new_page()

    page = state['page']

    # Normalize URLs for comparison to prevent unnecessary reload
    current_url = state.get('requested_url', '')
    if current_url != url:
        page.goto(url, timeout=15000, wait_until='domcontentloaded')
        state['requested_url'] = url

    return page


def _build_locator(page, selector: str):
    """
    Parses semantic ARIA patterns or falls back to CSS selectors.
    Supported patterns:
      - 'role:<role>:<name>' -> page.get_by_role(role, name=name)
      - 'role:<role>'        -> page.get_by_role(role)
      - 'label:<text>'       -> page.get_by_label(text)
      - 'text:<text>'        -> page.get_by_text(text)
      - Plain text or CSS fallback
    """
    if not selector or not isinstance(selector, str):
        return None

    raw = selector.strip()

    # 1. Semantic role locator (e.g., 'role:button:Submit', 'role:textbox:Email')
    if raw.lower().startswith('role:'):
        parts = raw.split(':', 2)
        role_name = parts[1].strip()
        accessible_name = parts[2].strip() if len(parts) > 2 else None
        if accessible_name:
            return page.get_by_role(role_name, name=accessible_name)
        return page.get_by_role(role_name)

    # 2. Semantic label locator (e.g., 'label:Email Address')
    if raw.lower().startswith('label:'):
        label_val = raw.split(':', 1)[1].strip()
        return page.get_by_label(label_val)

    # 3. Semantic text locator (e.g., 'text:Submit Form')
    if raw.lower().startswith('text:'):
        text_val = raw.split(':', 1)[1].strip()
        return page.get_by_text(text_val)

    # 4. Check if selector contains CSS structural punctuation (#, ., [, ], >, +, ~, =, :)
    has_css_indicators = any(ch in raw for ch in ('#', '.', '[', ']', '>', '+', '~', '=', ':'))
    if has_css_indicators:
        try:
            return page.locator(raw)
        except Exception:
            pass

    # 5. Try semantic text match for natural language phrases before fallback
    try:
        text_loc = page.get_by_text(raw, exact=False)
        if text_loc.count() > 0:
            return text_loc
    except Exception:
        pass

    # 6. Fallback to standard page.locator
    return page.locator(raw)


def _resolve_target(page, selector: str):
    """
    Resolves selector into a single actionable element.
    Provides intelligent fallback for multi-match elements (prioritizing visible nodes).
    """
    target = _build_locator(page, selector)
    if target is None:
        return None, f"Invalid or empty selector: '{selector}'"

    count = 0
    try:
        count = target.count()
    except Exception:
        try:
            target = page.get_by_text(selector)
            count = target.count()
        except Exception:
            return None, f"Failed to parse or locate selector '{selector}'"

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


def _clean_search_redirect_url(raw_url: str) -> str:
    """Decodes target URL from search engine redirect links (DDG uddg or Bing &u=a1...)."""
    if not raw_url:
        return ""
    # DuckDuckGo redirect: /l/?uddg=https%3A%2F%2F...
    if "uddg=" in raw_url:
        try:
            parsed = urlsplit(raw_url)
            params = urllib.parse.parse_qs(parsed.query)
            if "uddg" in params:
                return params["uddg"][0]
        except Exception:
            pass
    # Bing redirect: /ck/a?...&u=a1<base64>&...
    if "bing.com/ck/a" in raw_url and "&u=" in raw_url:
        try:
            parsed = urlsplit(raw_url)
            params = urllib.parse.parse_qs(parsed.query)
            if "u" in params:
                u_val = params["u"][0]
                if u_val.startswith("a1"):
                    u_val = u_val[2:]
                padding = 4 - (len(u_val) % 4)
                if padding and padding < 4:
                    u_val += "=" * padding
                return base64.b64decode(u_val).decode("utf-8")
        except Exception:
            pass
    return raw_url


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
                post_pre = _build_locator(page, expected_selector)
                if post_pre and post_pre.count() > 0 and post_pre.first.is_visible():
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
            post = _build_locator(page, expected_selector)
            try:
                if post:
                    post.first.wait_for(state='visible', timeout=7000)
            except Exception:
                pass

            post_count = post.count() if post else 0
            if post and post_count > 0 and post.first.is_visible():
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
    """Clicks target element (CSS or ARIA locator) and verifies postcondition transition."""
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    expected_selector = parameters.get('expected_selector')
    return _run_browser_task(url, 'click', selector=selector, expected_selector=expected_selector)


def fill_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Fills target input element (CSS or ARIA locator) with text and verifies the value."""
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    text = parameters.get('text')
    return _run_browser_task(url, 'fill', selector=selector, text=text)


def get_accessibility_snapshot(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Extracts a compact, clean, token-efficient ARIA Accessibility Tree snapshot.
    Uses Playwright's locator('body').aria_snapshot() (or accessibility fallback).
    Sanitizes tree via sanitize_content() before returning to reasoning model.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    url = params.get('url') if params else None

    state = _get_or_create_state()

    if url:
        is_valid, validation_error = _validate_url(url)
        if not is_valid:
            return False, validation_error
        try:
            page = _ensure_page(state, url)
        except Exception as e:
            return False, f"Navigation failed: {type(e).__name__}"
    else:
        page = state.get('page')
        if not page:
            return False, "No active browser page; please provide a url parameter"

    try:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=5000)
        except Exception:
            pass

        # 1. 2026-standard ARIA snapshot
        try:
            raw_tree = page.locator("body").aria_snapshot()
        except Exception:
            try:
                acc = getattr(page, "accessibility", None)
                if acc and callable(getattr(acc, "snapshot", None)):
                    raw_tree = str(acc.snapshot())
                else:
                    raw_tree = page.locator("body").inner_text()
            except Exception:
                raw_tree = page.content()

        sanitized_tree = sanitize_content(raw_tree)
        return True, sanitized_tree

    except Exception as error:
        logger.exception("Failed to extract accessibility snapshot")
        return False, f"Accessibility snapshot failed: {type(error).__name__}"


def web_search(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Executes a web search using Playwright Chromium.
    Queries a clean public search engine, extracts titles/urls/snippets,
    sanitizes content via sanitize_content(), and returns structured JSON string.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    query = params.get('query', '').strip() if params else ''
    if not query:
        return False, "Query parameter required for web_search"

    max_results = int(params.get('max_results', 5)) if params else 5

    state = _get_or_create_state()
    search_engines = [
        {
            "name": "bing",
            "url": f"https://www.bing.com/search?q={urllib.parse.quote_plus(query)}",
            "container": "li.b_algo",
            "title": "h2 a",
            "snippet": ".b_caption p, .b_algoSlug, p",
        },
        {
            "name": "duckduckgo",
            "url": f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(query)}",
            "container": ".result, .web-result",
            "title": ".result__title, .result__a",
            "snippet": ".result__snippet",
        }
    ]

    try:
        results = []
        for engine in search_engines:
            target_url = engine["url"]
            try:
                page = _ensure_page(state, target_url)
                try:
                    page.wait_for_selector(engine["container"], timeout=6000)
                except Exception:
                    pass

                containers = page.locator(engine["container"])
                count = containers.count()
                if count == 0:
                    continue

                for i in range(min(max_results, count)):
                    item = containers.nth(i)
                    title_loc = item.locator(engine["title"])
                    if title_loc.count() == 0:
                        continue

                    raw_title = title_loc.first.text_content() or ""
                    raw_link = title_loc.first.get_attribute("href") or ""
                    clean_url = _clean_search_redirect_url(raw_link)

                    snippet_loc = item.locator(engine["snippet"])
                    try:
                        s_count = snippet_loc.count()
                    except Exception:
                        s_count = 0
                    raw_snippet = snippet_loc.first.text_content() if s_count > 0 else ""

                    clean_title = sanitize_content(raw_title).strip()
                    clean_snippet = sanitize_content(raw_snippet).strip()

                    if clean_title:
                        results.append({
                            "title": clean_title,
                            "url": clean_url,
                            "snippet": clean_snippet,
                        })

                if results:
                    break
            except Exception as e:
                logger.warning("Search engine %s failed: %s", engine["name"], type(e).__name__)
                continue

        return True, json.dumps(results, indent=2)

    except Exception as error:
        logger.exception("web_search execution failed")
        return False, f"web_search failed: {type(error).__name__}"


def open_url(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Opens a validated HTTP/HTTPS URL in the user's desktop Chrome / browser.
    Tries Chrome DevTools Protocol (CDP port 9222) first to open and focus a tab;
    falls back to launching via desktop chrome.exe / webbrowser so logged-in sessions (e.g. WhatsApp Web) work directly.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    url = (params.get('url') or '').strip() if params else ''

    if not url:
        return False, "URL parameter required for open_url"

    is_valid, validation_error = _validate_url(url)
    if not is_valid:
        return False, validation_error

    # 1. Try Chrome CDP connection if port 9222 is active
    cdp_endpoint = "http://127.0.0.1:9222"
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(cdp_endpoint, timeout=2000)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = context.new_page()
            page.goto(url, timeout=15000, wait_until="domcontentloaded")
            try:
                page.bring_to_front()
            except Exception:
                pass
            return True, f"Opened URL '{url}' in live Chrome via CDP"
    except Exception as e:
        logger.debug("CDP connection to %s unavailable: %s; falling back to desktop browser launch", cdp_endpoint, e)

    # 2. Desktop browser fallback: Launch chrome.exe or webbrowser.open
    try:
        chrome_bin = (
            shutil.which("chrome")
            or shutil.which("google-chrome")
            or shutil.which("google-chrome-stable")
        )
        if not chrome_bin and os.name == 'nt':
            candidates = [
                os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
                os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
            ]
            for c in candidates:
                if os.path.isfile(c):
                    chrome_bin = c
                    break

        if chrome_bin:
            subprocess.Popen([chrome_bin, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True, f"Opened URL '{url}' in desktop Google Chrome"
        else:
            webbrowser.open(url)
            return True, f"Opened URL '{url}' in default desktop browser"

    except Exception as error:
        logger.exception("Failed to open URL in desktop browser")
        return False, f"Failed to open URL '{url}': {type(error).__name__}"


def focus_browser_tab(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Finds and switches to an already-open browser tab matching tab_query.
    Tries Playwright CDP (port 9222) first, then falls back to Windows UIAutomation.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    tab_query = (params.get('tab_query') or '').strip() if params else ''
    browser_name = (params.get('browser') or 'Chrome').strip() if params else 'Chrome'

    if not tab_query:
        return False, "tab_query parameter required for focus_browser_tab"

    # Strategy 1: Playwright connect_over_cdp
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=2000)
            for context in browser.contexts:
                for page in context.pages:
                    try:
                        title = page.title() or ''
                        url = page.url or ''
                        if tab_query.lower() in title.lower() or tab_query.lower() in url.lower():
                            page.bring_to_front()
                            return True, f"Focused tab matching '{tab_query}' (title: '{title}') via CDP"
                    except Exception:
                        continue
    except Exception as e:
        logger.debug("CDP tab focus unavailable: %s; falling back to UIAutomation", e)

    # Strategy 2: Windows UIAutomation fallback
    try:
        import uiautomation as auto
    except ImportError:
        return False, "uiautomation library not available for native tab switching"

    try:
        clean_browser = browser_name.lower()
        chrome_win = None

        # Search by ClassName or Window Title
        for child in auto.GetRootControl().GetChildren():
            try:
                name = (child.Name or '').lower()
                class_name = getattr(child, 'ClassName', '') or ''
                if child.ControlTypeName in ("WindowControl", "PaneControl"):
                    if "chrome_widgetwin" in class_name.lower() or clean_browser in name or tab_query.lower() in name:
                        chrome_win = child
                        break
            except Exception:
                continue

        if not chrome_win:
            try:
                chrome_win = auto.WindowControl(searchDepth=1, SubName=browser_name)
                if not chrome_win.Exists(0.5, 0.1):
                    chrome_win = auto.WindowControl(searchDepth=1, SubName=tab_query)
            except Exception:
                pass

        if not chrome_win or not chrome_win.Exists(0.5, 0.1):
            return False, f"No open browser window matching '{browser_name}' found"

        # Bring window to foreground
        try:
            if hasattr(auto, "SW"):
                chrome_win.ShowWindow(auto.SW.Restore)
        except Exception:
            pass
        try:
            chrome_win.SetActive()
            chrome_win.SetFocus()
        except Exception:
            pass

        # Scan TabItemControl elements for tab_query
        target_tab = None
        for child, depth in auto.WalkControl(chrome_win, maxDepth=8):
            try:
                if child.ControlTypeName == "TabItemControl":
                    tab_name = child.Name or ""
                    if tab_query.lower() in tab_name.lower():
                        target_tab = child
                        break
            except Exception:
                continue

        if not target_tab:
            win_title = chrome_win.Name or ""
            if tab_query.lower() in win_title.lower():
                return True, f"Browser window is already focused on tab matching '{tab_query}'"
            return False, f"Tab matching '{tab_query}' not found in open {browser_name} tabs"

        # Activate the tab
        activated = False
        try:
            sel_pattern = target_tab.GetSelectionItemPattern()
            if sel_pattern:
                sel_pattern.Select()
                activated = True
        except Exception:
            pass

        if not activated:
            try:
                target_tab.Click()
                activated = True
            except Exception:
                pass

        if not activated:
            try:
                legacy = target_tab.GetLegacyIAccessiblePattern()
                if legacy:
                    legacy.DoDefaultAction()
                    activated = True
            except Exception:
                pass

        try:
            chrome_win.SetActive()
        except Exception:
            pass

        time.sleep(0.2)
        current_title = chrome_win.Name or ""
        matched = tab_query.lower() in current_title.lower() or activated

        if matched:
            return True, f"Successfully focused browser tab '{target_tab.Name}'"
        return False, f"Failed to confirm focus transition to tab matching '{tab_query}'"

    except Exception as error:
        logger.exception("UIAutomation tab switching failed")
        return False, f"Failed to focus tab '{tab_query}': {type(error).__name__}"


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

    def get_accessibility_snapshot(self, url: Optional[str] = None) -> Dict[str, Any]:
        success, result = get_accessibility_snapshot({'url': url} if url else {})
        return {'success': success, 'snapshot': result}

    def web_search(self, query: str, max_results: int = 5) -> Dict[str, Any]:
        success, result = web_search({'query': query, 'max_results': max_results})
        parsed_results = []
        if success:
            try:
                parsed_results = json.loads(result)
            except Exception:
                parsed_results = result
        return {'success': success, 'results': parsed_results}

    def open_url(self, url: str) -> Dict[str, Any]:
        success, result = open_url({'url': url})
        return {'success': success, 'result': result}

    def focus_browser_tab(self, tab_query: str, browser: str = "Chrome") -> Dict[str, Any]:
        success, result = focus_browser_tab({'tab_query': tab_query, 'browser': browser})
        return {'success': success, 'result': result}


TOOL_REGISTRY = {
    'navigate_and_read': navigate_and_read,
    'browser_click': click_element,
    'browser_fill': fill_element,
    'get_accessibility_snapshot': get_accessibility_snapshot,
    'web_search': web_search,
    'open_url': open_url,
    'focus_browser_tab': focus_browser_tab,
}
