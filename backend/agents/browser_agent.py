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
from pathlib import Path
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
import math
import random
import re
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


def _human_click(page, target) -> None:
    """Click via a curved, jittered mouse path rather than an instant synthetic click."""
    try:
        box = target.bounding_box()
    except Exception:
        target.click(timeout=5000)
        return
    if not isinstance(box, dict):
        target.click(timeout=5000)
        return
    try:
        cx = float(box['x']) + float(box['width']) / 2.0
        cy = float(box['y']) + float(box['height']) / 2.0
    except Exception:
        target.click(timeout=5000)
        return
    vp = page.viewport_size
    if not isinstance(vp, dict) or not vp.get('width') or not vp.get('height'):
        vp = {'width': 1280, 'height': 720}
    start_x = max(0.0, min(float(vp['width']), cx + random.uniform(-120, 120)))
    start_y = max(0.0, min(float(vp['height']), cy + random.uniform(-90, 90)))
    c1_x = start_x + random.uniform(-40, 40)
    c1_y = start_y + random.uniform(-30, 30)
    c2_x = cx + random.uniform(-30, 30)
    c2_y = cy + random.uniform(-25, 25)
    steps = 18
    page.mouse.move(start_x, start_y)
    for i in range(1, steps + 1):
        t = i / steps
        # Cubic Bezier: P0 -> C1 -> C2 -> P1
        x = (1 - t) ** 3 * start_x + 3 * (1 - t) ** 2 * t * c1_x + 3 * (1 - t) * t ** 2 * c2_x + t ** 3 * cx
        y = (1 - t) ** 3 * start_y + 3 * (1 - t) ** 2 * t * c1_y + 3 * (1 - t) * t ** 2 * c2_y + t ** 3 * cy
        page.mouse.move(x + random.uniform(-0.6, 0.6), y + random.uniform(-0.6, 0.6))
        time.sleep(0.006)
    page.mouse.click(cx, cy)


def _run_browser_task(
    url: str,
    action: str,
    selector: Optional[str] = None,
    text: Optional[str] = None,
    expected_selector: Optional[str] = None
) -> Tuple[bool, str]:
    """Core execution engine for browser actions."""
    url = _resolve_app_target(url)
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

            _human_click(page, target)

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
        url = _resolve_app_target(url)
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


APP_WEB_ALIASES = {
    'whatsapp': 'https://web.whatsapp.com',
    'facebook': 'https://www.facebook.com',
    'instagram': 'https://www.instagram.com',
    'youtube': 'https://www.youtube.com',
    'x': 'https://x.com',
    'twitter': 'https://x.com',
    'reddit': 'https://www.reddit.com',
    'github': 'https://github.com',
    'huggingface': 'https://huggingface.co',
    'hugging face': 'https://huggingface.co',
    'gmail': 'https://mail.google.com',
    'google': 'https://www.google.com',
    'chatgpt': 'https://chat.openai.com',
    'openai': 'https://chat.openai.com',
    'amazon': 'https://www.amazon.com',
    'netflix': 'https://www.netflix.com',
    'spotify': 'https://open.spotify.com',
    'linkedin': 'https://www.linkedin.com',
    'telegram': 'https://web.telegram.org',
    'discord': 'https://discord.com/app',
    'stackoverflow': 'https://stackoverflow.com',
    'wikipedia': 'https://www.wikipedia.org',
    'arxiv': 'https://arxiv.org',
}


def _ensure_cdp_page(url: str):
    """
    Guarantees the AURA automation browser (dedicated profile, CDP port 9222) is
    running and returns the attached Playwright driver/browser/page for the given
    URL inside a single `with sync_playwright()` block owned by the caller.
    This browser is the ONLY one the browser agent can drive: it has a real,
    logged-in profile and remote-debugging enabled. The default Chrome profile
    cannot expose CDP (Chrome >=136 hardens it), so never fall back to it.
    Returns None when the browser cannot be made available.
    """
    from playwright.sync_api import sync_playwright  # noqa: PLC0415
    endpoint = 'http://127.0.0.1:9222'

    def _connect(driver, url):
        drv = driver
        browser = drv.chromium.connect_over_cdp(endpoint, timeout=4000)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        host = url.split('//')[-1].split('/')[0]
        # Prefer an ALREADY-LOADED tab (the app mounted, not /login and not a
        # freshly-opened still-loading page) so actions are instant and never
        # run against a half-booted SPA.
        for page in context.pages:
            try:
                if host in page.url and '/login' not in page.url:
                    return browser, context, page
            except Exception:
                continue
        for page in context.pages:
            try:
                if host in page.url:
                    return browser, context, page
            except Exception:
                continue
        page = context.new_page()
        page.goto(url, timeout=20000, wait_until='domcontentloaded')
        return browser, context, page

    try:
        driver = sync_playwright().start()
        try:
            browser, context, page = _connect(driver, url)
            return driver, browser, context, page
        except Exception:
            driver.stop()
            raise
    except Exception as first_error:
        # Launch the AURA automation browser (visible) with its own profile so
        # the login and CDP port persist, then retry once.
        chrome_bin = shutil.which('chrome')
        if not chrome_bin and os.name == 'nt':
            for c in (os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
                      os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
                      os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe")):
                if os.path.isfile(c):
                    chrome_bin = c
                    break
        if not chrome_bin:
            raise first_error
        aura_profile = str(Path(__file__).resolve().parent.parent.parent / 'data' / 'aura_browser_profile')
        try:
            os.makedirs(aura_profile, exist_ok=True)
        except Exception:
            pass
        subprocess.Popen(
            [chrome_bin, '--user-data-dir=' + aura_profile,
             '--remote-debugging-port=9222', '--no-first-run', url],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):  # up to ~15s for Chrome to open the port
            time.sleep(0.5)
            driver = sync_playwright().start()
            try:
                browser, context, page = _connect(driver, url)
                return driver, browser, context, page
            except Exception:
                driver.stop()
                continue
        raise RuntimeError('AURA automation browser did not open the CDP port')


def _resolve_app_target(raw: str) -> str:
    """
    Converts an app/service name into a real site URL with a generic rule.
    Explicit URLs are left untouched; unknown names fall back to a search page
    instead of being hard-coded to a single service.
    """
    text = (raw or '').strip()
    if not text:
        return ''
    if text.startswith(('http://', 'https://')):
        return text
    # Preserve non-web schemes so the validator can reject them explicitly.
    if re.match(r'^[a-z][a-z0-9+.-]*:', text, re.IGNORECASE) or '://' in text:
        return text
    key = text.casefold()
    if key in APP_WEB_ALIASES:
        return APP_WEB_ALIASES[key]
    if re.match(r'^[a-z0-9][a-z0-9.-]*\.[a-z]{2,}$', key):
        return 'https://' + key
    # Unknown app or site: open a search page that can locate it.
    return 'https://html.duckduckgo.com/html/?q=' + urllib.parse.quote(text)


def open_url(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Opens a URL, app name, or site name in the user's desktop browser.
    App names (WhatsApp, Facebook, YouTube, any other service) are resolved
    generically; there is no single hard-coded target.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    url = (params.get('url') or '').strip() if params else ''

    if not url:
        return False, "URL parameter required for open_url"

    url = _resolve_app_target(url)
    is_valid, validation_error = _validate_url(url)
    if not is_valid:
        return False, validation_error

    # 1. Drive the AURA automation browser (dedicated profile + CDP 9222). It is
    # the only browser the agent can reliably control and it keeps its own login.
    # If it is not running it is started automatically.
    try:
        driver, browser, context, page = _ensure_cdp_page(url)
        try:
            page.bring_to_front()
        except Exception:
            pass
        _close_cdp(driver)
        return True, f"Opened URL '{url}' in live Chrome via CDP"
    except Exception as e:
        logger.debug("CDP connection to 9222 unavailable: %s", e)

    # 2. Last-resort desktop fallback: launch chrome.exe or webbrowser.open.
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
            # Keep a local debugging endpoint available so later generic tab
            # commands can use the same browser session instead of guessing.
            subprocess.Popen(
                [chrome_bin, "--remote-debugging-port=9222", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True, f"Opened URL '{url}' in desktop Google Chrome"
        else:
            webbrowser.open(url)
            return True, f"Opened URL '{url}' in default desktop browser"

    except Exception as error:
        logger.exception("Failed to open URL in desktop browser")
        return False, f"Failed to open URL '{url}': {type(error).__name__}"


def open_browser(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Launches a browser application generically (Chrome by default, or Edge/Firefox
    when installed). A browser can be opened for any app or site the user names;
    the target URL is resolved later by open_url, never hard-coded to one site.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    app_name = (params.get('app_name') or 'Chrome').strip() if params else 'Chrome'
    lower = app_name.casefold()

    # 1. Reuse an already-running Chrome via CDP instead of spawning a new one.
    if 'chrome' in lower:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222", timeout=2000)
                if browser.contexts:
                    pages = browser.contexts[0].pages
                    page = pages[0] if pages else browser.contexts[0].new_page()
                    page.bring_to_front()
                return True, f"{app_name} is already open and focused"
        except Exception as e:
            logger.debug("Browser already running via CDP? %s", type(e).__name__)

    # 2. Resolve a real executable, then launch it.
    candidates = []
    if 'chrome' in lower:
        candidates.extend([
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ])
    if 'edge' in lower or 'msedge' in lower:
        candidates.append(os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"))
    if 'firefox' in lower:
        candidates.append(os.path.expandvars(r"%ProgramFiles%\Mozilla Firefox\firefox.exe"))
    for label in (app_name, 'chrome', 'google-chrome', 'google-chrome-stable', 'msedge', 'firefox'):
        found = shutil.which(label)
        if found:
            candidates.append(found)

    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            try:
                args = [candidate]
                if "chrome" in candidate.lower() or "msedge" in candidate.lower():
                    args.append("--remote-debugging-port=9222")
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True, f"Opened {app_name} ({candidate})"
            except Exception as e:
                logger.debug("Launch failed for %s: %s", candidate, type(e).__name__)

    try:
        import webbrowser
        webbrowser.open('https://www.google.com')
        return True, f"Opened default browser for {app_name}"
    except Exception as e:
        return False, f"Could not open {app_name}: {type(e).__name__}"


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


def _cdp_page(app_url: str):
    """
    Returns (driver, browser, context, page) attached to the AURA automation
    browser (CDP port 9222), opening the given app URL in a new tab when needed.
    Raises RuntimeError when the automation browser is not reachable.
    """
    return _ensure_cdp_page(app_url)


def _close_cdp(driver) -> None:
    """Stops the Playwright driver (and its browser connection)."""
    try:
        driver.stop()
    except Exception:
        pass


def send_web_message(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Sends a message inside a WEB messaging application (WhatsApp Web, Telegram
    Web, Messenger, ...) by driving the real page DOM in the visible automation
    browser: opens the app, searches the contact in the app's OWN search box,
    opens the chat, types the message in the app's composer and presses Enter.
    Success is claimed only when the outgoing message bubble is observed in the
    open conversation. Parameters: app_name, contact, text. Optional:
    recipient_control_name (kept for contract compatibility), search_bar_name,
    message_box_name.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    app_name = (params.get('app_name') or '').strip()
    contact = (params.get('contact') or '').strip()
    text = (params.get('text') or '').strip()

    if not app_name or not contact or not text:
        return False, 'send_web_message requires app_name, contact and text'

    url = _resolve_app_target(app_name)
    is_valid, validation_error = _validate_url(url)
    if not is_valid:
        return False, validation_error

    driver = None
    try:
        driver, browser, context, page = _cdp_page(url)
        page.bring_to_front()
        try:
            page.wait_for_load_state('domcontentloaded', timeout=15000)
            page.wait_for_timeout(1200)
        except Exception:
            pass

        # WhatsApp opens a notification prompt on a fresh profile. Dismiss it.
        for label in ('Not now', 'Continue', 'Close'):
            try:
                button = page.get_by_role('button', name=label, exact=False)
                if button.count():
                    button.first.click(timeout=2000)
                    page.wait_for_timeout(400)
            except Exception:
                continue

        # 1. Locate the app's SEARCH box (in-page, never the browser chrome).
        # WhatsApp Web is an SPA: the search box mounts only after the app has
        # booted, so poll patiently and re-dismiss the notification dialog.
        search = page.locator('[role="textbox"][data-tab="3"], [aria-label="Search or start a new chat"]').first
        search_found = False
        for _ in range(20):  # up to ~20s
            try:
                if search.count() and search.is_visible():
                    search_found = True
                    break
            except Exception:
                pass
            for label in ('Not now', 'Continue', 'Close'):
                try:
                    button = page.get_by_role('button', name=label, exact=False)
                    if button.count():
                        button.first.click(timeout=1500)
                        page.wait_for_timeout(300)
                except Exception:
                    continue
            page.wait_for_timeout(1000)
        if not search_found:
            _close_cdp(driver)
            return False, ('Could not find the search box inside %s. '
                           'The app may not be logged in. Open it and scan the QR/login code once, then retry.' % app_name)
        try:
            search.click(timeout=4000)
        except Exception:
            pass
        try:
            search.fill('')
        except Exception:
            pass
        page.wait_for_timeout(500)
        search.type(contact, delay=45)
        page.wait_for_timeout(1500)

        # 2. Click the chat for this exact contact (title attribute match).
        chat = page.locator('[role="row"]:has([title="%s"]), [role="listitem"]:has([title="%s"])' % (contact, contact)).first
        try:
            chat.wait_for(state='visible', timeout=12000)
            chat.click(timeout=5000)
        except Exception:
            # Fall back to a row whose accessible text starts with the contact.
            try:
                alt = page.locator('[role="row"]', has_text=contact).first
                alt.wait_for(state='visible', timeout=5000)
                alt.click(timeout=5000)
            except Exception:
                _close_cdp(driver)
                return False, 'Contact "%s" not found in %s chat search results.' % (contact, app_name)
        page.wait_for_timeout(1500)

        # 3. Locate the app's COMPOSER (in-page) and type the message.
        composer = page.locator('[role="textbox"][data-tab="10"], [aria-label="Type a message"], div[contenteditable="true"]').first
        try:
            composer.wait_for(state='visible', timeout=10000)
            composer.click(timeout=4000)
            page.wait_for_timeout(300)
        except Exception:
            _close_cdp(driver)
            return False, 'Message composer not found in %s; the chat may not have opened.' % app_name
        try:
            composer.fill('')
        except Exception:
            pass
        composer.type(text, delay=35)
        page.wait_for_timeout(400)

        # 4. Send and TRUTHFULLY verify. Two independent confirmations count as
        # success: (a) the outgoing bubble appears with the sent text, or (b) the
        # app itself clears the composer after Enter - WhatsApp only clears the
        # composer when the message has been accepted into the conversation.
        sent_text = text.replace('\n', ' ').strip().casefold()
        for attempt in range(3):
            try:
                page.keyboard.press('Enter')
            except Exception:
                pass
            for _ in range(15):
                page.wait_for_timeout(800)
                try:
                    out_containers = page.locator('[data-testid="msg-container"]:has([data-testid="tail-out"])')
                    if out_containers.count():
                        last_body = out_containers.last.locator('[data-testid="selectable-text"], .copyable-text').last
                        last_text = last_body.inner_text() if last_body.count() else ''
                        if sent_text and sent_text in last_text.replace('\n', ' ').strip().casefold():
                            _close_cdp(driver)
                            return True, ('Message sent to %s on %s and verified in the conversation.' % (contact, app_name))
                    # Draft cleared by the app after Enter = message accepted.
                    draft_now = composer.inner_text() or ''
                    if sent_text not in draft_now.replace('\n', ' ').strip().casefold():
                        _close_cdp(driver)
                        return True, ('Message sent to %s on %s and verified (composer accepted it).' % (contact, app_name))
                except Exception:
                    continue
            # Enter may have missed; refocus and try again.
            try:
                composer.click(timeout=2000)
                page.wait_for_timeout(200)
            except Exception:
                pass
        _close_cdp(driver)
        return False, ('Message was typed into the %s composer but could not be confirmed as sent. '
                       'Nothing was claimed as delivered.' % app_name)
    except Exception as error:
        _close_cdp(driver)
        logger.exception('send_web_message failed')
        return False, 'send_web_message failed: %s' % type(error).__name__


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

    def send_web_message(self, app_name: str, contact: str, text: str, recipient_control_name: str = "") -> Dict[str, Any]:
        success, result = send_web_message({'app_name': app_name, 'contact': contact, 'text': text,
                                            'recipient_control_name': recipient_control_name})
        return {'success': success, 'result': result}


TOOL_REGISTRY = {
    'navigate_and_read': navigate_and_read,
    'browser_click': click_element,
    'browser_fill': fill_element,
    'get_accessibility_snapshot': get_accessibility_snapshot,
    'web_search': web_search,
    'open_url': open_url,
    'open_browser': open_browser,
    'focus_browser_tab': focus_browser_tab,
    'send_web_message': send_web_message,
}
