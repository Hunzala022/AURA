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
import urllib.request
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import atexit
import base64
import ipaddress
import json
import logging
import os
import queue as _queue
import shutil
import socket
import subprocess
import math
import random
import re
import threading as _threading
import time
import webbrowser

from core.sanitization import sanitize_content

logger = logging.getLogger(__name__)

# Thread-local / task-local scoped session
_session = ContextVar('aura_browser_session', default=None)

# Process-level persistent session for multi-step workflow execution
_global_session: Optional[Dict[str, Any]] = None

# Shared live Chrome / Patchright runtime & stateful per-page cursor memory
_persistent_runtime: Optional[Dict[str, Any]] = None
_cursor_positions: Dict[int, Tuple[float, float]] = {}
_last_web_message_result: Optional[Dict[str, Any]] = None

# ---------------------------------------------------------------------------
# Single-owner Patchright executor.
#
# Patchright/Playwright's sync_api driver is GREENLET-THREAD-BOUND: a driver
# (and every context/page object created from it) may ONLY be touched by the
# thread that called sync_playwright().start().  The daemon executes AURA tasks
# on a pool of worker threads, so the shared persistent runtime created on one
# worker was previously reused from another worker -> every CDP/browser op died
# with `greenlet.error: Cannot switch to a different thread`.
#
# Fix: all public browser operations are serialized onto ONE dedicated
# "browser owner" thread.  The Patchright driver is created, reused, and
# destroyed exclusively on that thread; callers submit jobs and block on the
# result.  Re-entrant calls from within the owner thread run inline, so nested
# operations cannot deadlock against their own queue.
# ---------------------------------------------------------------------------
_BROWSER_OWNER_LOCK = _threading.Lock()
_BROWSER_OWNER_THREAD: Optional[_threading.Thread] = None
_BROWSER_OWNER_THREAD_ID: Optional[int] = None
_BROWSER_JOB_QUEUE: "_queue.Queue" = _queue.Queue()
_BROWSER_STOP = object()


def _browser_owner_loop() -> None:
    """Dedicated Patchright owner thread: runs every browser job inline."""
    while True:
        job = _BROWSER_JOB_QUEUE.get()
        if job is None or job[0] is _BROWSER_STOP:
            return
        fn, session_value, done, box = job
        token = None
        if session_value is not None:
            token = _session.set(session_value)
        try:
            try:
                box['value'] = fn()
            except BaseException as exc:  # noqa: BLE001 - surfaced to the caller below
                box['error'] = exc
        finally:
            if token is not None:
                _session.reset(token)
            done.set()


def _ensure_browser_owner_thread() -> bool:
    """Start the single Patchright owner thread if it is not running."""
    global _BROWSER_OWNER_THREAD, _BROWSER_OWNER_THREAD_ID
    with _BROWSER_OWNER_LOCK:
        if _BROWSER_OWNER_THREAD is not None and _BROWSER_OWNER_THREAD.is_alive():
            return True
        try:
            _BROWSER_OWNER_THREAD = _threading.Thread(
                target=_browser_owner_loop,
                name='aura-browser-owner',
                daemon=True,
            )
            _BROWSER_OWNER_THREAD.start()
        except Exception as exc:  # e.g. interpreter finalizing
            _BROWSER_OWNER_THREAD = None
            _BROWSER_OWNER_THREAD_ID = None
            raise RuntimeError(f'Could not start browser owner thread: {exc}') from exc
        _BROWSER_OWNER_THREAD_ID = _BROWSER_OWNER_THREAD.ident
    return True


def _submit_browser_job(fn, *, timeout: Optional[float] = None):
    """Run ``fn`` on the single Patchright owner thread and wait for its return value.

    - Re-entrancy: when already on the owner thread, run inline (no deadlock).
    - The caller's scoped ``_session`` ContextVar value is carried into the job so
      task-scoped state behaves exactly as if the op ran on the caller thread.
    - Exceptions raised inside the job are re-raised on the caller thread.
    """
    if _BROWSER_OWNER_THREAD_ID is not None and _threading.get_ident() == _BROWSER_OWNER_THREAD_ID:
        return fn()
    try:
        _ensure_browser_owner_thread()
    except RuntimeError:
        # Interpreter shutting down / thread creation blocked: best-effort inline.
        return fn()
    session_value = _session.get()
    done = _threading.Event()
    box: Dict[str, Any] = {'error': None}
    _BROWSER_JOB_QUEUE.put((fn, session_value, done, box))
    if not done.wait(timeout):
        raise RuntimeError('Browser operation abandoned: owner thread did not respond in time')
    if box['error'] is not None:
        raise box['error']
    return box['value']


def on_browser_owner_thread(func):
    """Decorator: execute the wrapped browser tool function on the single owner thread."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        return _submit_browser_job(lambda: func(*args, **kwargs))
    return wrapper


def _get_sync_playwright():
    """Prefer Patchright (CDP-leak patched) and fall back to Playwright only if missing."""
    try:
        from patchright.sync_api import sync_playwright
        return sync_playwright
    except ImportError:
        from playwright.sync_api import sync_playwright
        return sync_playwright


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


def _is_context_alive(context: Any) -> bool:
    """Return True when a Playwright/Patchright BrowserContext still responds.

    ``context.pages`` alone does NOT raise when the underlying Chrome has died
    or been closed, so a dead context was silently reused and every later
    ``page.content()`` threw ``TargetClosedError`` (observed live in the RS-03
    E2E after the automation Chrome died mid-daemon-session). Probe harder:
    closed pages disqualify the context, and a real CDP round-trip
    (``cookies()``) raises on a dead browser so the caller re-acquires a fresh
    one instead of failing the task on a stale runtime.
    """
    if context is None:
        return False
    try:
        pages = context.pages
        for page in pages:
            if page.is_closed():
                return False
        context.cookies()
        return True
    except Exception:
        return False


def _is_cdp_port_open(host: str = '127.0.0.1', port: int = 9222, timeout: float = 0.8) -> bool:
    """Check whether Chrome DevTools HTTP endpoint is listening on :9222."""
    try:
        req = urllib.request.Request(f'http://{host}:{port}/json/version', method='GET')
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _close_session_state_raw(state: Dict[str, Any], *, close_persistent: bool = True) -> None:
    """Raw (thread-unsafe-by-itself) browser context/driver teardown.

    Must only be called from the Patchright owner thread (or during process
    exit when no further driver use is possible).
    """
    global _persistent_runtime
    if not state:
        return
    is_cdp = bool(state.get('is_cdp'))
    is_shared = (
        not close_persistent
        and _persistent_runtime is not None
        and state.get('driver') is _persistent_runtime.get('driver')
    )
    if is_shared:
        state.clear()
        return
    try:
        if state.get('is_persistent_launch') and 'context' in state and not is_cdp:
            try:
                state['context'].close()
            except Exception as error:
                logger.warning('Persistent context cleanup failed: %s', type(error).__name__)
        elif 'browser' in state and state['browser'] is not None and not is_cdp:
            try:
                state['browser'].close()
            except Exception as error:
                logger.warning('Browser cleanup failed: %s', type(error).__name__)
    finally:
        try:
            if 'driver' in state and state['driver'] is not None:
                try:
                    state['driver'].stop()
                except Exception as error:
                    logger.warning('Browser driver cleanup failed: %s', type(error).__name__)
        finally:
            if _persistent_runtime is not None and state.get('driver') is _persistent_runtime.get('driver'):
                _persistent_runtime = None
            state.clear()


@on_browser_owner_thread
def _close_session_state(state: Dict[str, Any], *, close_persistent: bool = True) -> None:
    """Safely closes browser/context and stops driver for a session state dict.

    Dispatches the raw teardown onto the single Patchright owner thread so the
    thread-bound driver is always stopped by its own thread.
    """
    return _close_session_state_raw(state, close_persistent=close_persistent)


@atexit.register
def _cleanup_global_session() -> None:
    """Process exit hook to prevent orphaned Chromium zombie instances."""
    global _global_session, _persistent_runtime
    if _global_session:
        _close_session_state_raw(_global_session, close_persistent=True)
        _global_session = None
    if _persistent_runtime:
        _close_session_state_raw(_persistent_runtime, close_persistent=True)
        _persistent_runtime = None


@contextmanager
def browser_session():
    """
    Context manager providing a dedicated, scoped browser session.
    Closes ephemeral headless sessions on exit while keeping persistent live Chrome open.
    """
    state: Dict[str, Any] = {}
    token = _session.set(state)
    try:
        yield state
    finally:
        close_persistent = bool(state.get('ephemeral_scoped'))
        _close_session_state(state, close_persistent=close_persistent)
        _session.reset(token)


@on_browser_owner_thread
def close_active_session() -> None:
    """Explicitly closes any active persistent browser session."""
    global _global_session, _persistent_runtime
    scoped = _session.get()
    if scoped is not None:
        _close_session_state(scoped, close_persistent=True)
    if _global_session:
        _close_session_state(_global_session, close_persistent=True)
        _global_session = None
    if _persistent_runtime:
        _close_session_state(_persistent_runtime, close_persistent=True)
        _persistent_runtime = None
    _cursor_positions.clear()


def _get_or_create_state() -> Dict[str, Any]:
    """Retrieves current scoped session or persistent process session."""
    global _global_session
    scoped = _session.get()
    if scoped is not None:
        return scoped
    if _global_session is None:
        _global_session = {}
    return _global_session


def _acquire_context(state: Dict[str, Any], *, allow_launch: bool = True):
    """Acquire or reuse the unified Patchright Chrome BrowserContext.

    Tier 1: Reuse alive in-process context (`state` or `_persistent_runtime`).
    Tier 2: Ephemeral headless Chromium when `AURA_BROWSER_HEADLESS_ONLY=1`.
    Tier 3: Attach to already-open live Chrome on `:9222` (`is_cdp=True`).
    Tier 4: Launch persistent local Chrome (`channel="chrome"`, `headless=False`,
            `no_viewport=True`) using `data/aura_browser_profile` (with session
            fallback on non-CDP lock conflict).
    """
    global _persistent_runtime

    if _is_context_alive(state.get('context')):
        return state['context']

    if _persistent_runtime and _is_context_alive(_persistent_runtime.get('context')):
        for key in ('driver', 'browser', 'context', 'is_cdp', 'is_persistent_launch', 'user_data_dir'):
            if key in _persistent_runtime:
                state[key] = _persistent_runtime[key]
        state['ephemeral_scoped'] = False
        return state['context']
    elif _persistent_runtime:
        _persistent_runtime = None

    sync_pw = _get_sync_playwright()

    # Tier 2: Explicit headless test mode
    if os.environ.get('AURA_BROWSER_HEADLESS_ONLY', '') == '1':
        driver = sync_pw().start()
        browser = driver.chromium.launch(
            headless=True,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-dev-shm-usage'],
        )
        context = browser.new_context(viewport={'width': 1280, 'height': 800})
        state.update({
            'driver': driver,
            'browser': browser,
            'context': context,
            'is_cdp': False,
            'is_persistent_launch': False,
            'ephemeral_scoped': True,
        })
        return context

    # Tier 3: Attach to live Chrome already listening on :9222
    if _is_cdp_port_open():
        driver = sync_pw().start()
        try:
            browser = driver.chromium.connect_over_cdp('http://127.0.0.1:9222', timeout=2500)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            runtime = {
                'driver': driver,
                'browser': browser,
                'context': context,
                'is_cdp': True,
                'is_persistent_launch': False,
                'user_data_dir': str(Path(__file__).resolve().parent.parent.parent / 'data' / 'aura_browser_profile'),
            }
            _persistent_runtime = runtime
            state.update(runtime)
            state['ephemeral_scoped'] = False
            return context
        except Exception as cdp_err:
            logger.debug('CDP :9222 attach failed: %s', cdp_err)
            try:
                driver.stop()
            except Exception:
                pass

    if not allow_launch:
        raise RuntimeError('Live Chrome browser is not active and allow_launch=False')

    # Tier 4: Launch persistent real Chrome via Patchright
    aura_profile = str(Path(__file__).resolve().parent.parent.parent / 'data' / 'aura_browser_profile')
    os.makedirs(aura_profile, exist_ok=True)
    launch_args = [
        '--disable-blink-features=AutomationControlled',
        '--no-default-browser-check',
        '--no-first-run',
    ]

    driver = sync_pw().start()
    try:
        try:
            context = driver.chromium.launch_persistent_context(
                user_data_dir=aura_profile,
                channel='chrome',
                headless=False,
                no_viewport=True,
                args=launch_args,
            )
            used_profile = aura_profile
        except Exception as lock_err:
            # Tier 5: Non-CDP Chrome process may hold aura_browser_profile lock
            session_profile = str(Path(aura_profile).parent / 'aura_browser_profile_session')
            os.makedirs(session_profile, exist_ok=True)
            logger.warning(
                'Primary profile %s locked/unavailable (%s); falling back to %s',
                aura_profile, type(lock_err).__name__, session_profile,
            )
            context = driver.chromium.launch_persistent_context(
                user_data_dir=session_profile,
                channel='chrome',
                headless=False,
                no_viewport=True,
                args=launch_args,
            )
            used_profile = session_profile
    except Exception:
        try:
            driver.stop()
        except Exception:
            pass
        raise

    runtime = {
        'driver': driver,
        'browser': None,
        'context': context,
        'is_cdp': False,
        'is_persistent_launch': True,
        'user_data_dir': used_profile,
    }
    _persistent_runtime = runtime
    state.update(runtime)
    state['ephemeral_scoped'] = False
    return context


def _select_tab_for_url(context, url: str):
    """Select an existing tab matching the target URL host (preferring non-login)."""
    pages = list(getattr(context, 'pages', []) or [])
    host = url.split('//')[-1].split('/')[0].casefold() if url else ''
    clean_host = host[4:] if host.startswith('www.') else host
    chosen = None
    if clean_host:
        for p in pages:
            try:
                p_url = (p.url or '').casefold()
                if clean_host in p_url and '/login' not in p_url and '/accounts/login' not in p_url:
                    chosen = p
                    break
            except Exception:
                continue
        if chosen is None:
            for p in pages:
                try:
                    if clean_host in (p.url or '').casefold():
                        chosen = p
                        break
                except Exception:
                    continue
    return chosen


def _ensure_page(state: Dict[str, Any], url: str):
    """Acquire unified Patchright/Chrome context and return a ready Page for ``url``."""
    context = _acquire_context(state, allow_launch=True)

    # Prefer matching open tab in live/persistent browser contexts
    if state.get('is_cdp') or state.get('is_persistent_launch'):
        chosen = _select_tab_for_url(context, url)
        if chosen is not None:
            state['page'] = chosen
            state['requested_url'] = chosen.url
            try:
                chosen.bring_to_front()
            except Exception:
                pass
            if url and not _urls_same_app(chosen.url, url):
                chosen.goto(url, timeout=15000, wait_until='domcontentloaded')
                state['requested_url'] = url
            return chosen

    page = state.get('page')
    try:
        if page is not None and page.is_closed():
            page = None
    except Exception:
        page = None

    if page is None:
        pages = list(getattr(context, 'pages', []) or [])
        if not url and pages:
            page = pages[-1]
        elif pages and len(pages) == 1 and (pages[0].url or '') in ('', 'about:blank', 'chrome://newtab/'):
            page = pages[0]
        else:
            page = context.new_page()
        state['page'] = page

    if url:
        current_url = state.get('requested_url', '')
        if current_url != url:
            page.goto(url, timeout=15000, wait_until='domcontentloaded')
            state['requested_url'] = url
            if state.get('is_cdp') or state.get('is_persistent_launch'):
                try:
                    page.bring_to_front()
                except Exception:
                    pass
    return page


def _urls_same_app(current_url: str, target_url: str) -> bool:
    """Return True if current tab URL already satisfies target_url path/host."""
    if not current_url or not target_url:
        return False
    c_split = urlsplit(current_url)
    t_split = urlsplit(target_url)
    c_host = (c_split.hostname or '').casefold()
    t_host = (t_split.hostname or '').casefold()
    if c_host.startswith('www.'):
        c_host = c_host[4:]
    if t_host.startswith('www.'):
        t_host = t_host[4:]
    if not c_host or c_host != t_host:
        return False
    t_path = (t_split.path or '/').rstrip('/')
    if not t_path:
        return True
    return (c_split.path or '').casefold().startswith(t_path.casefold())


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

    # 6. Fallback: only bare strings that are safe CSS (no whitespace/punct that
    #    Patchright would reject). Human-readable 'expected selectors' like
    #    'Essen & Trinken' must go through get_by_text instead of page.locator,
    #    otherwise Patchright throws 'Unexpected token "&" while parsing css'.
    if re.search(r'[\s&,<>{}@]', raw):
        try:
            text_loc = page.get_by_text(raw, exact=False)
            if text_loc.count() > 0:
                return text_loc
        except Exception:
            pass
    return page.locator(raw)


def _strip_css_noise(raw: str) -> str:
    """Turn a planner-invented CSS selector into the human-readable target label.

    '#Angebote' -> 'Angebote', "a[href*='Angebote']" -> 'Angebote',
    '.cookie-popup .button' -> '' (no human label). Best-effort text candidate.
    """
    if not raw or not isinstance(raw, str):
        return ''
    s = raw.strip()
    # 1. Quoted attribute values carry the human-readable label most often:
    #    a[href*='Angebote'], [data-testid="submit"], input[placeholder="Search"]
    quoted = re.findall(r'''["']([^"'=<>\[\]]{2,60})["']''', s)
    for q in quoted:
        if re.search(r'[A-Za-z]\s+[A-Za-z]', q) or len(q.split()) <= 3:
            return ' '.join(q.split()).strip()
    # 2. Drop CSS structural punctuation and selector keywords, keep prose tokens.
    s2 = re.sub(r'[\[\]=\'"#.$^>+~*()!]', ' ', s)
    s2 = re.sub(
        r'\b(a|button|btn|link|div|span|li|ul|ol|input|img|label|href|class|id|data|text|aria|role|name|value|type|title)\b',
        ' ', s2, flags=re.IGNORECASE)
    tokens = [w for w in s2.split() if re.search(r'[A-Za-z]', w)]
    return ' '.join(tokens[:6]).strip()


def _resolve_by_text_fallback(page, selector: str) -> Any:
    """Fallback resolution of a zero-match CSS selector via visible text/role.

    Builds progressively longer candidate labels (each quoted value, the cleaned
    prose, the raw selector) and matches via get_by_text / get_by_role.
    """
    candidates = []
    quoted = re.findall(r'''["']([^"'=<>\[\]]{2,60})["']''', selector or '')
    candidates += [q.strip() for q in quoted if q.strip()]
    clean = _strip_css_noise(selector)
    if clean and clean not in candidates:
        candidates.append(clean)
    if selector and selector not in candidates:
        candidates.append(selector)
    for candidate in candidates:
        if not candidate:
            continue
        tries = [
            ('text', lambda: page.get_by_text(candidate, exact=False)),
            ('link', lambda: page.get_by_role('link', name=candidate, exact=False)),
            ('button', lambda: page.get_by_role('button', name=candidate, exact=False)),
            ('heading', lambda: page.get_by_role('heading', name=candidate, exact=False)),
        ]
        for _mode, make in tries:
            try:
                loc = make()
                if loc.count() == 0:
                    continue
                for i in range(loc.count()):
                    try:
                        if loc.nth(i).is_visible():
                            return loc.nth(i)
                    except Exception:
                        continue
                return loc.first
            except Exception:
                continue
    return None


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
        # Text-based fallback is handled by the caller (click action) so the
        # ARIA search-input fallback for fill keeps its dedicated path.
        return None, f"Selector {selector!r} matched no element on the page"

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


def _resolve_search_input(page):
    """Resolve the page's primary visible search/text input via ARIA roles.

    Modern sites (e.g. 2026 DuckDuckGo) often expose their search box only as a
    role-based combobox with no stable CSS selector, so a planner-supplied CSS
    selector may match zero elements. Fall back to the first visible ARIA
    search-capable input before admitting the fill failed.
    """
    for role in ('combobox', 'searchbox', 'textbox'):
        try:
            loc = page.get_by_role(role)
            count = loc.count()
        except Exception:
            count = 0
        for i in range(count):
            try:
                if loc.nth(i).is_visible():
                    return loc.nth(i)
            except Exception:
                continue
    # Last resort: first visible native search/text field or contenteditable.
    try:
        loc = page.locator('input[type="search"], input[type="text"], textarea, [contenteditable="true"]')
        count = loc.count()
    except Exception:
        count = 0
    for i in range(count):
        try:
            if loc.nth(i).is_visible():
                return loc.nth(i)
        except Exception:
            continue
    return None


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


def _get_viewport_dims(page) -> Tuple[float, float]:
    """Return active viewport dimensions even when ``no_viewport=True``."""
    try:
        vp = getattr(page, 'viewport_size', None)
        if isinstance(vp, dict) and vp.get('width') and vp.get('height'):
            return float(vp['width']), float(vp['height'])
    except Exception:
        pass
    try:
        dims = page.evaluate('() => ({width: window.innerWidth || 1280, height: window.innerHeight || 720})')
        if isinstance(dims, dict) and dims.get('width') and dims.get('height'):
            return float(dims['width']), float(dims['height'])
    except Exception:
        pass
    return 1280.0, 720.0


def _get_cursor_pos(page) -> Tuple[float, float]:
    """Return persistent per-page cursor position, initializing once near interior."""
    pid = id(page)
    if pid in _cursor_positions:
        return _cursor_positions[pid]
    vw, vh = _get_viewport_dims(page)
    pos = (vw * random.uniform(0.35, 0.65), vh * random.uniform(0.35, 0.65))
    _cursor_positions[pid] = pos
    return pos


def _human_move_to(page, tx: float, ty: float) -> None:
    """Move cursor from persistent per-page position to (tx, ty) via minimum-jerk Cubic Bézier + WindMouse jitter."""
    sx, sy = _get_cursor_pos(page)
    dx = tx - sx
    dy = ty - sy
    dist = math.hypot(dx, dy)
    if dist < 2.0:
        page.mouse.move(tx, ty)
        _cursor_positions[id(page)] = (tx, ty)
        return

    vw, vh = _get_viewport_dims(page)
    ux = dx / dist
    uy = dy / dist
    px, py = -uy, ux  # perpendicular unit vector

    bend = min(90.0, dist * 0.22) * random.choice((-1.0, 1.0))
    c1_x = sx + dx * random.uniform(0.22, 0.36) + px * bend * random.uniform(0.55, 1.1)
    c1_y = sy + dy * random.uniform(0.22, 0.36) + py * bend * random.uniform(0.55, 1.1)
    c2_x = sx + dx * random.uniform(0.66, 0.84) + px * bend * random.uniform(0.15, 0.55)
    c2_y = sy + dy * random.uniform(0.66, 0.84) + py * bend * random.uniform(0.15, 0.55)

    steps = max(12, min(48, int(dist / 16) + random.randint(6, 12)))
    for i in range(1, steps + 1):
        t = i / steps
        # Minimum-jerk velocity profile: slow start, smooth peak, natural deceleration
        u = 10.0 * (t ** 3) - 15.0 * (t ** 4) + 6.0 * (t ** 5)
        bx = (1 - u) ** 3 * sx + 3 * (1 - u) ** 2 * u * c1_x + 3 * (1 - u) * u ** 2 * c2_x + u ** 3 * tx
        by = (1 - u) ** 3 * sy + 3 * (1 - u) ** 2 * u * c1_y + 3 * (1 - u) * u ** 2 * c2_y + u ** 3 * ty
        if 0.1 < t < 0.9:
            bx += random.uniform(-0.7, 0.7)
            by += random.uniform(-0.7, 0.7)
        bx = max(0.0, min(vw, bx))
        by = max(0.0, min(vh, by))
        page.mouse.move(bx, by)
        delay = random.uniform(0.004, 0.014) * (1.4 - 0.6 * math.sin(math.pi * t))
        time.sleep(delay)

    # Subtle overshoot & settle on long pointer travels
    if dist > 260.0:
        over = random.uniform(1.5, 4.0)
        ox = max(0.0, min(vw, tx + ux * over + random.uniform(-0.8, 0.8)))
        oy = max(0.0, min(vh, ty + uy * over + random.uniform(-0.8, 0.8)))
        page.mouse.move(ox, oy)
        time.sleep(random.uniform(0.014, 0.028))
        page.mouse.move((ox + tx) * 0.5, (oy + ty) * 0.5)
        time.sleep(random.uniform(0.010, 0.022))

    page.mouse.move(tx, ty)
    _cursor_positions[id(page)] = (tx, ty)


def _human_click(page, target) -> None:
    """Click via stateful human cursor motion to a randomized interior point of target."""
    try:
        box = target.bounding_box()
    except Exception:
        target.click(timeout=5000)
        return
    if not isinstance(box, dict):
        target.click(timeout=5000)
        return
    try:
        bx = float(box['x'])
        by = float(box['y'])
        w = float(box['width'])
        h = float(box['height'])
        if w > 8.0 and h > 8.0:
            tx = bx + w * random.uniform(0.25, 0.75)
            ty = by + h * random.uniform(0.25, 0.75)
        else:
            tx = bx + w / 2.0
            ty = by + h / 2.0
    except Exception:
        target.click(timeout=5000)
        return

    _human_move_to(page, tx, ty)
    time.sleep(random.uniform(0.03, 0.08))
    page.mouse.down()
    time.sleep(random.uniform(0.045, 0.115))
    page.mouse.up()


def _split_typing_chunks(text: str):
    """Yield typed tokens preserving spaces/newlines so cadence pauses can land on boundaries."""
    import re as _re
    return _re.findall(r'\S+\s*|\n', text)


def _human_type(
    page,
    target,
    text: str,
    *,
    clear_existing: bool = True,
    multiline_shift_enter: bool = True,
) -> None:
    """Focus target humanly and type text with jittered cadence and Shift+Enter newlines."""
    try:
        box = target.bounding_box()
    except Exception:
        target.fill(text, timeout=5000)
        return
    if not isinstance(box, dict):
        target.fill(text, timeout=5000)
        return

    _human_click(page, target)
    time.sleep(random.uniform(0.12, 0.28))

    if clear_existing:
        page.keyboard.press('Control+a')
        time.sleep(random.uniform(0.05, 0.12))
        page.keyboard.press('Backspace')
        time.sleep(random.uniform(0.08, 0.18))

    if not text:
        return

    has_non_bmp = any(ord(c) > 0xFFFF for c in text)
    if has_non_bmp:
        # Non-BMP (emoji etc.) text cannot be staged char-by-char reliably;
        # keep a human prefix then insert the remainder (rare case).
        prefix_len = 0
        for ch in text[:12]:
            if ord(ch) > 0xFFFF or ch == '\n':
                break
            prefix_len += 1
        if prefix_len > 0 and '\n' not in text[prefix_len:]:
            for ch in text[:prefix_len]:
                page.keyboard.type(ch, delay=0)
                time.sleep(random.uniform(0.045, 0.11))
            time.sleep(random.uniform(0.06, 0.14))
            page.keyboard.insert_text(text[prefix_len:])
        else:
            page.keyboard.insert_text(text)
        return

    # Human cadence for ANY length: type word-group chunks with jittered
    # per-character delays and a natural pause between chunks. Long text used to
    # be inserted in one paste at "speed of light", which is both non-human and
    # a bot-detection red flag.
    chunk_buf = 0
    newline_key = 'Shift+Enter' if multiline_shift_enter else 'Enter'
    for word in _split_typing_chunks(text):
        if word == '\n':
            page.keyboard.press(newline_key)
            time.sleep(random.uniform(0.10, 0.22))
            chunk_buf = 0
            continue
        for ch in word:
            page.keyboard.type(ch, delay=0)
            delay = random.uniform(0.024, 0.078)
            if ch in ' .,!?;:':
                delay += random.uniform(0.06, 0.16)
            if random.random() < 0.03:
                delay += random.uniform(0.12, 0.30)
            time.sleep(delay)
            chunk_buf += 1
        if chunk_buf >= 48:
            # natural pause at a word boundary after a sizable burst
            time.sleep(random.uniform(0.10, 0.26))
            chunk_buf = 0


def _inertial_scroll(page, direction: str, pixels: int) -> None:
    """Perform ease-out inertial mouse wheel scroll pulses with SPA container fallback."""
    if direction == 'top':
        page.evaluate('window.scrollTo({top: 0, behavior: "smooth"})')
        return
    if direction == 'bottom':
        page.evaluate('window.scrollTo({top: document.body.scrollHeight, behavior: "smooth"})')
        return

    sign = 1 if direction == 'down' else -1
    before_y = int(page.evaluate('Math.round(window.scrollY)') or 0)
    n_steps = max(6, min(14, max(1, pixels // 75)))
    raw_weights = [math.sin(math.pi * (i + 0.5) / n_steps) ** 0.8 for i in range(n_steps)]
    total_w = sum(raw_weights) or 1.0
    sent = 0
    for idx, w in enumerate(raw_weights):
        if idx == n_steps - 1:
            chunk = pixels - sent
        else:
            chunk = max(1, int(round(pixels * (w / total_w))))
            sent += chunk
        if chunk != 0:
            page.mouse.wheel(0, sign * chunk)
        time.sleep(random.uniform(0.018, 0.042))

    time.sleep(0.12)
    mid_y = int(page.evaluate('Math.round(window.scrollY)') or 0)
    if mid_y == before_y:
        delta = sign * pixels
        page.evaluate(f'''() => {{
            window.scrollBy(0, {delta});
            const el = document.scrollingElement || document.documentElement;
            if (el) el.scrollTop += {delta};
            for (const sel of ['ytd-app', 'main', '[role="main"]']) {{
                const c = document.querySelector(sel);
                if (c && c.scrollHeight > c.clientHeight) c.scrollTop += {delta};
            }}
        }}''')


def _run_browser_task(
    url: str,
    action: str,
    selector: Optional[str] = None,
    text: Optional[str] = None,
    expected_selector: Optional[str] = None,
    no_verify: bool = False,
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
        if (error_msg or target is None) and action == 'fill':
            # A page's search input often has no stable CSS selector (e.g. the
            # 2026 DuckDuckGo redesign). Fall back to the page's primary visible
            # search/text input via ARIA roles before declaring the fill failed.
            fallback = _resolve_search_input(page)
            if fallback is not None:
                target, error_msg = fallback, None
        # Click fallback: the local planner (Qwen-4B) frequently invents CSS
        # paths (#Angebote, .cookie-popup .button) that match nothing on the
        # live page. When the click selector matched zero elements, retry
        # resolution by visible text / accessible role so the click genuinely
        # locates the named element (B-08 / B-06).
        if (error_msg or target is None) and action == 'click':
            fallback = _resolve_by_text_fallback(page, selector)
            if fallback is not None:
                target, error_msg = fallback, None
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

            _human_type(page, target, text, clear_existing=True, multiline_shift_enter=False)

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

            # Pre-click check: Expected transition must NOT already be visible.
            # This is bypassed in no_verify mode (e.g. popup dismissal, where the
            # correct observable is the negative transition: the banner disappears,
            # which capture_post_action_observation verifies afterwards).
            pre_existing_visible = False
            try:
                post_pre = _build_locator(page, expected_selector)
                if post_pre and post_pre.count() > 0 and post_pre.first.is_visible():
                    pre_existing_visible = True
            except Exception:
                pre_existing_visible = False

            if pre_existing_visible and not no_verify:
                return False, 'Postcondition already true; cannot verify transition'

            # Scroll and click target
            try:
                target.scroll_into_view_if_needed(timeout=3000)
            except Exception:
                pass

            pre_click_url = ''
            try:
                pre_click_url = str(page.url or '')
            except Exception:
                pass
            try:
                target_href = target.get_attribute('href')
            except Exception:
                target_href = None

            _human_click(page, target)

            # Wait for expected postcondition element to become visible
            post = _build_locator(page, expected_selector)
            post_count = 0
            post_visible = False
            try:
                if post:
                    post.first.wait_for(state='visible', timeout=7000)
                    post_count = post.count()
                    post_visible = post_count > 0 and post.first.is_visible()
            except Exception:
                post_count = 0
                post_visible = False

            if post and post_visible:
                return True, 'Expected UI transition observed'

            # Honest navigation fallback: the local planner invents CSS
            # expected_selectors that often do not exist, so a click that REALLY
            # navigated would be wrongly reported as failed. If the page URL
            # changed after the click (real transition), treat it as verified —
            # never a fabricated success, only an observed state change.
            try:
                post_click_url = str(page.url or '')
                if pre_click_url and post_click_url and post_click_url != pre_click_url:
                    # A link whose href is not a fragment; check the new URL
                    # actually moved (same-page hash jumps are not navigation).
                    same_page = pre_click_url.split('#', 1)[0] == post_click_url.split('#', 1)[0] and \
                        post_click_url.startswith(pre_click_url.split('#', 1)[0])
                    if not same_page:
                        return True, 'Expected UI transition observed (navigation)'
            except Exception:
                pass

            return False, 'Expected UI transition not observed'

        return False, 'Unsupported browser action'

    except Exception as error:
        logger.exception('Browser action failed')
        return False, f'Browser action failed: {type(error).__name__}'


@on_browser_owner_thread
def navigate_and_read(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Navigates to URL and returns sanitized page content."""
    url = str((parameters.get('url') or '') if isinstance(parameters, dict) else '').strip()
    if url:
        try:
            if bridge_available():
                ok, content = _navigate_and_read_via_bridge(url)
                if ok:
                    return True, content
        except Exception as e:
            logger.debug("bridge read path unavailable: %s", e)
    return _run_browser_task(url, 'read')


@on_browser_owner_thread
def click_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Clicks target element (CSS or ARIA locator) and verifies postcondition transition.

    no_verify=True skips the strict 'expected selector must NOT already be visible'
    gate (used by popup dismissal recovery, where the observable is the negative
    transition — the banner disappearing — verified via post-action observation).
    """
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    expected_selector = parameters.get('expected_selector')
    no_verify = bool(parameters.get('no_verify', False))
    return _run_browser_task(url, 'click', selector=selector, expected_selector=expected_selector, no_verify=no_verify)


@on_browser_owner_thread
def fill_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Fills target input element (CSS or ARIA locator) with text and verifies the value."""
    url = parameters.get('url', '')
    selector = parameters.get('selector')
    text = parameters.get('text')
    return _run_browser_task(url, 'fill', selector=selector, text=text)


@on_browser_owner_thread
def browser_scroll(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """Scrolls the active live Chrome tab (or target URL) up/down/top/bottom with inertial wheel pulses."""
    params = parameters if isinstance(parameters, dict) else kwargs
    raw_url = (params.get('url') or '').strip() if params else ''
    direction = str((params.get('direction') or 'down') if params else 'down').strip().casefold()
    if direction not in ('down', 'up', 'top', 'bottom'):
        return False, "direction must be 'down', 'up', 'top', or 'bottom'"
    try:
        pixels = int(params.get('pixels', 650)) if params else 650
    except (TypeError, ValueError):
        return False, 'pixels must be an integer'
    pixels = max(50, min(pixels, 5000))

    target_url = ''
    if raw_url:
        target_url = _resolve_app_target(raw_url)
        is_valid, validation_error = _validate_url(target_url)
        if not is_valid:
            return False, validation_error

    try:
        state = _get_or_create_state()
        if not target_url:
            context = _acquire_context(state, allow_launch=False)
            pages = list(getattr(context, 'pages', []) or [])
            if not pages:
                return False, 'No open browser tab to scroll'
            page = state.get('page') if state.get('page') in pages else pages[-1]
            for candidate in pages:
                try:
                    if candidate.evaluate('document.hasFocus()'):
                        page = candidate
                        break
                except Exception:
                    continue
        else:
            page = _ensure_page(state, target_url)
            try:
                page.bring_to_front()
            except Exception:
                pass

        before_y = int(page.evaluate('Math.round(window.scrollY)') or 0)
        _inertial_scroll(page, direction, pixels)
        time.sleep(0.18)
        after_y = int(page.evaluate('''() => Math.round(Math.max(
            window.scrollY || 0,
            (document.scrollingElement && document.scrollingElement.scrollTop) || 0,
            ...['ytd-app', 'main', '[role="main"]'].map(s => (document.querySelector(s) && document.querySelector(s).scrollTop) || 0)
        ))''') or 0)
        return True, f"Scrolled {direction} on '{page.title()}' ({before_y}px -> {after_y}px)"
    except Exception as error:
        logger.exception('browser_scroll failed')
        return False, f'browser_scroll failed: {type(error).__name__}'


@on_browser_owner_thread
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


def _resolve_active_page(page: Any = None):
    """Resolve explicit page, active session page, or live persistent context page."""
    if page is not None:
        return page
    state = _get_or_create_state()
    p = state.get('page')
    if p is not None:
        try:
            if not p.is_closed():
                return p
        except Exception:
            pass
    runtime = _persistent_runtime or state
    ctx = runtime.get('context') if isinstance(runtime, dict) else None
    if _is_context_alive(ctx):
        pages = list(getattr(ctx, 'pages', []) or [])
        for cand in pages:
            try:
                if cand.evaluate('document.hasFocus()'):
                    return cand
            except Exception:
                continue
        if pages:
            return pages[-1]
    return None


@on_browser_owner_thread
def _is_login_wall_host(host: str, title: str, raw_head: str) -> bool:
    """Host-aware login-wall detection for known social landing pages whose auth
    wall lives in the <title> or head text (e.g. LinkedIn 'Log In or Sign Up |
    LinkedIn', Instagram 'Login • Instagram', Facebook 'Log in to Facebook').
    Deliberately conservative: only matches recognizable logged-out walls on
    known hosts, never generic pages that merely contain a 'Sign in' button.
    """
    t = str(title or '').casefold()
    rh = str(raw_head or '').casefold()
    if 'linkedin.com' in host:
        return ('log in' in t and 'linkedin' in t) or ('sign in' in t and 'linkedin' in t)
    if 'instagram.com' in host:
        return 'login' in t or 'log in' in t
    if 'facebook.com' in host or 'fb.com' in host:
        return 'log in' in t or 'login' in t
    if 'twitter.com' in host or 'x.com' in host:
        return 'sign in' in t or ('log in' in t and ' x ' in f' {t} ')
    if 'whatsapp.com' in host:
        return 'use whatsapp' in rh or 'scan' in rh or 'link a device' in rh
    return False


# ---------------------------------------------------------------------------
# AURA Chrome Bridge (Phase 2 / Track 3): operate the user's ALREADY-OPEN,
# logged-in Chrome via the MV3 extension + native messaging host. This is the
# primary path for "open my current Chrome / check LinkedIn / WhatsApp". All
# DOM/UI text returned by the bridge is untrusted -> sanitize_content().
# ---------------------------------------------------------------------------
_BRIDGE_STATE: Dict[str, Any] = {}             # last bridge observation (no live page)
_BRIDGE_PROBE: Dict[str, float] = {'ts': 0.0}  # availability TTL cache


def _bridge_client() -> "ChromeBridgeClient":
    from core.chrome_bridge_client import ChromeBridgeClient
    token = os.environ.get('AURA_BRIDGE_TOKEN') or 'aura-local-dev'
    return ChromeBridgeClient(token=token)


def bridge_available(timeout: float = 0.8, _ttl: float = 1.5) -> bool:
    """True when the native host is reachable AND the extension is connected
    (host /health `connected`). Cached for `_ttl` seconds so the agent does not
    hammer a down host on every pipeline step."""
    import time as _time
    now = _time.monotonic()
    if now - _BRIDGE_PROBE['ts'] < _ttl:
        return bool(_BRIDGE_PROBE.get('value'))
    ok = False
    try:
        ok = _bridge_client().available(timeout=timeout)
    except Exception:  # noqa: BLE001
        ok = False
    _BRIDGE_PROBE['ts'] = now
    _BRIDGE_PROBE['value'] = ok
    return ok


def _clear_bridge_state() -> None:
    _BRIDGE_STATE.clear()


def _pick_bridge_tab(tabs: list, url: str) -> dict | None:
    """Prefer the already-open tab whose host matches `url`; else first tab."""
    from urllib.parse import urlparse
    host = (urlparse(url).hostname or '').casefold()
    best = None
    generic = None
    for t in tabs or []:
        u = str(t.get('url') or '')
        if not u:
            continue
        try:
            h = (urlparse(u).hostname or '').casefold()
        except Exception:  # noqa: BLE001
            h = ''
        if h and host and (host == h or host in h or h in host):
            best = t
            break
        if generic is None:
            generic = t
    return best or generic or (tabs[0] if tabs else None)


def _open_via_bridge(url: str) -> Tuple[bool, str]:
    """Navigate the user's live Chrome (via extension) to `url`. Bounded, explicit;
    never creates a second automation Chrome."""
    client = _bridge_client()
    tabs = client.get_tabs() or {}
    tabs = tabs.get('tabs') if isinstance(tabs, dict) else []
    tab = _pick_bridge_tab(tabs, url)
    if tab is None or tab.get('id') is None:
        return False, 'bridge connected but no navigable tab found'
    tab_id = int(tab['id'])
    client.navigate(tab_id, url)
    try:
        client.set_active(True)  # subtle "AURA" badge while interacting
    except Exception:  # noqa: BLE001
        pass
    hint, active = {}, {}
    try:
        hint = client.get_login_wall_hint(tab_id) or {}
    except Exception:  # noqa: BLE001
        hint = {}
    try:
        active = client.get_active_tab() or {}
    except Exception:  # noqa: BLE001
        active = {}
    final_url = str(hint.get('url') or active.get('url') or url)
    login = bool(hint.get('loginWall') or hint.get('hasPassword'))
    _BRIDGE_STATE.update({
        'url': final_url,
        'title': str(hint.get('title') or active.get('title') or ''),
        'visible_text_snippet': '',
        'login_required': login,
        'popup_detected': False,
        'source': 'chrome_bridge',
    })
    return True, f"Opened URL '{url}' in your open Chrome (AURA bridge, tab {tab_id})"


def _navigate_and_read_via_bridge(url: str) -> Tuple[bool, str]:
    """Navigate the user's live Chrome and return a SANITIZED bounded
    interactive-element map as the readable content (the extension deliberately
    never exports full page text)."""
    client = _bridge_client()
    tabs = client.get_tabs() or {}
    tabs = tabs.get('tabs') if isinstance(tabs, dict) else []
    tab = _pick_bridge_tab(tabs, url)
    if tab is None or tab.get('id') is None:
        return False, 'bridge connected but no navigable tab found'
    tab_id = int(tab['id'])
    client.navigate(tab_id, url)
    try:
        client.set_active(True)
    except Exception:  # noqa: BLE001
        pass
    elems = {}
    try:
        elems = client.query_interactive_elements(tab_id) or {}
    except Exception:  # noqa: BLE001
        elems = {}
    active = {}
    try:
        active = client.get_active_tab() or {}
    except Exception:  # noqa: BLE001
        active = {}
    parts = []
    for it in (elems.get('elements') or []):
        if not isinstance(it, dict):
            continue
        label = str(it.get('label') or it.get('placetext') or '').strip()
        role = str(it.get('role') or it.get('tag') or '').strip()
        if label:
            parts.append(f"[{role}] {label}" if role else label)
    snippet = sanitize_content(' | '.join(parts))[:1500]
    login = False
    try:
        login = bool((client.get_login_wall_hint(tab_id) or {}).get('loginWall'))
    except Exception:  # noqa: BLE001
        login = False
    _BRIDGE_STATE.update({
        'url': str(elems.get('url') or active.get('url') or url),
        'title': str(elems.get('title') or active.get('title') or ''),
        'visible_text_snippet': snippet,
        'login_required': login,
        'popup_detected': False,
        'source': 'chrome_bridge',
    })
    text = snippet or 'No readable interactive content on this page.'
    return True, text


# ---------------------------------------------------------------------------
# "Use MY current Chrome" guaranteed fallback (Track 3): when the user
# explicitly asks for their already-open browser AND the bridge extension is
# not connected, open the URL in the user's running Chrome via a SINGLE-INSTANCE
# navigate (chrome.exe <url>, no automation args) - never silently launching the
# separate AURA automation profile. Reading/clicking inside the page still needs
# the extension (or the Phase-3B Visual Desktop loop); this step guarantees the
# "open my current Chrome" part honestly without a second browser profile.
# ---------------------------------------------------------------------------
def _wants_current_chrome(params: Any) -> bool:
    return bool(params and params.get('use_current_chrome'))


def _running_chrome_window() -> bool:
    """True when at least one visible top-level Chrome browser window exists."""
    if os.name != 'nt':
        return False
    import ctypes
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _enum(hwnd, _lparam):
        if ctypes.windll.user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
            if buf.value == 'Chrome_WidgetWin_1':
                found.append(hwnd)
                return False  # stop at the first visible Chrome window
        return True

    try:
        ctypes.windll.user32.EnumWindows(_enum, None)
    except Exception:  # noqa: BLE001
        return False
    return bool(found)


def _open_in_current_chrome(url: str) -> Tuple[bool, str]:
    """Open ``url`` in the user's Chrome (single-instance navigate).

    Only called when the user explicitly asked for their current Chrome and the
    bridge extension is not connected. Uses the user's own Chrome executable
    with NO automation flags, so an already-running Chrome gets a new tab in the
    same (logged-in) window and no second automation browser profile is started.
    """
    chrome_bin = (
        shutil.which('chrome')
        or shutil.which('google-chrome')
        or shutil.which('google-chrome-stable')
    )
    if not chrome_bin and os.name == 'nt':
        for c in (
            os.path.expandvars(r'%ProgramFiles%\Google\Chrome\Application\chrome.exe'),
            os.path.expandvars(r'%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe'),
            os.path.expandvars(r'%LocalAppData%\Google\Chrome\Application\chrome.exe'),
        ):
            if os.path.isfile(c):
                chrome_bin = c
                break
    if not chrome_bin:
        return False, "Chrome is not installed; cannot open the URL in your current Chrome"
    already = _running_chrome_window()
    subprocess.Popen([chrome_bin, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if already:
        return True, f"Opened URL '{url}' in your already-open Chrome (single-instance; no second browser profile)"
    return True, f"Opened URL '{url}' in Chrome (your browser was not open, launched it)"


def get_browser_observation(page: Any = None, *, max_chars: int = 800) -> Dict[str, Any]:
    """Return structured sanitized observation of the current browser page for ReAct/adapters."""
    empty = {
        'url': '',
        'title': '',
        'visible_text_snippet': '',
        'login_required': False,
        'popup_detected': False,
    }
    target_page = _resolve_active_page(page)
    if target_page is None:
        # No Patchright page this process: fall back to the last Chrome-Bridge
        # observation (the user's real, logged-in Chrome) when one exists.
        if _BRIDGE_STATE:
            return dict(_BRIDGE_STATE)
        return empty
    # A real automation page is active: the cached bridge observation must not leak.
    _clear_bridge_state()
    if target_page is None:
        return empty

    try:
        url = str(getattr(target_page, 'url', '') or '')
    except Exception:
        url = ''
    try:
        title = str(target_page.title() or '')
    except Exception:
        title = ''

    try:
        dom_info = target_page.evaluate(
            """(maxLen) => {
                const isVisible = (el) => {
                    if (!el) return false;
                    const st = window.getComputedStyle(el);
                    if (!st || st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') === 0) return false;
                    const r = el.getBoundingClientRect();
                    return r.width > 2 && r.height > 2;
                };
                const rawText = (document.body && (document.body.innerText || document.body.textContent)) || '';
                const snippet = rawText.replace(/\\s+/g, ' ').trim().slice(0, Math.max(200, maxLen * 2));
                const hasPw = Array.from(document.querySelectorAll('input[type="password"]')).some(isVisible);
                const hasUser = Array.from(document.querySelectorAll('input#username, input[name="session_key"], input[name="username"]')).some(isVisible);
                const hasWaSearch = Array.from(document.querySelectorAll('[role="textbox"][data-tab="3"], [aria-label="Search or start a new chat"]')).some(isVisible);
                const hasWaQr = !hasWaSearch && (
                    Array.from(document.querySelectorAll('canvas[aria-label*="Scan"], [data-ref] canvas')).some(isVisible) ||
                    /use whatsapp on your computer|link a device|steps to log in|log in with phone number/i.test(rawText)
                );
                // Standard ARIA modal/dialog surfaces.
                let hasModal = Array.from(document.querySelectorAll('[role="dialog"], [aria-modal="true"]')).some(isVisible);
                // Consent/cookie overlays rarely use role="dialog"; many are
                // class/id-based fixed overlay divs (OneTrust #onetrust-banner-sdk,
                // default-consent, usercentrics, etc.). Detect a visible overlay
                // whose id/class/aria mentions cookie|consent|gdpr|privacy banner
                // semantics so popup recovery (react_popup_dismiss) can fire.
                if (!hasModal) {
                    const overlaySel = [
                        '#onetrust-banner-sdk', '#onetrust-consent-sdk', '.ot-sdk-container', '.ot-sdk-show-settings',
                        '.sp-cookie-consent', '#sp_message_container_', '.sp_choice_type_ACCEPT_ALL',
                        '[id*="usercentrics"]', '[class*="usercentrics"]',
                        '[id*="consent" i]', '[class*="consent-banner" i]', '[class*="cookie-banner" i]',
                        '[id*="cookie-banner" i]', '[class*="gdpr" i]', '#cmpbox', '.cmpbox',
                        '[data-nosnippet] [class*="consent" i], [data-nosnippet] [class*="cookie" i]',
                    ].join(', ');
                    hasModal = Array.from(document.querySelectorAll(overlaySel)).some((el) => {
                        if (!isVisible(el)) return false;
                        const st = window.getComputedStyle(el);
                        const r = el.getBoundingClientRect();
                        // An embedded inline banner (position:static) that is tiny
                        // is not an Interaction blocker; only sizable fixed/overlay
                        // elements or any element with an Accept/Reject CTA count.
                        const positionBlocking = st.position === 'fixed' || st.position === 'sticky' || st.position === 'absolute';
                        const sizeable = r.width > 180 && r.height > 28;
                        const hasCta = /accept|agree|allow|reject|manage|zabard|ok|dismiss|close/i.test(el.textContent.slice(0, 600));
                        return (positionBlocking || hasCta) && sizeable;
                    });
                }
                return {
                    snippet,
                    hasPw,
                    hasUser,
                    hasWaQr,
                    hasModal,
                    rawHead: rawText.slice(0, 1500),
                };
            }""",
            max_chars,
        )
    except Exception:
        dom_info = {}

    raw_snippet = str(dom_info.get('snippet') or '') if isinstance(dom_info, dict) else ''
    clean_snippet = sanitize_content(raw_snippet)[:max_chars]
    lower_url = url.casefold()
    raw_head = str(dom_info.get('rawHead') or '').casefold() if isinstance(dom_info, dict) else ''

    login_url_tokens = ('/login', '/checkpoint', '/authwall', '/uas/login', '/accounts/login', '/challenge')
    login_text_tokens = (
        'log in to instagram',
        'sign in to linkedin',
        'join linkedin',
        'sign up to see photos',
        'use whatsapp on your computer',
        'log in with phone number',
        # Logged-out social landing pages expose their wall in the <title>.
        'log in or sign up',
        'log in to facebook',
        'sign in to x',
        'sign in to twitter',
        'login • instagram',
    )
    host = ''
    try:
        from urllib.parse import urlparse
        host = ((urlparse(url).hostname or '') if url else '').casefold()
    except Exception:
        host = ''
    login_required = bool(
        any(tok in lower_url for tok in login_url_tokens)
        or (isinstance(dom_info, dict) and (dom_info.get('hasPw') or dom_info.get('hasUser') or dom_info.get('hasWaQr')))
        or any(tok in raw_head for tok in login_text_tokens)
        or _is_login_wall_host(host, title, raw_head)
    )
    popup_detected = bool(isinstance(dom_info, dict) and dom_info.get('hasModal'))

    return {
        'url': url,
        'title': sanitize_content(title)[:200],
        'visible_text_snippet': clean_snippet,
        'login_required': login_required,
        'popup_detected': popup_detected,
    }


@on_browser_owner_thread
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
    Guarantees the AURA automation Chrome browser (Patchright persistent profile or
    attached CDP :9222) is running and returns (driver, browser, context, page).
    """
    state = _get_or_create_state()
    context = _acquire_context(state, allow_launch=True)
    page = _select_tab_for_url(context, url)
    if page is None:
        pages = list(getattr(context, 'pages', []) or [])
        if pages and len(pages) == 1 and (pages[0].url or '') in ('', 'about:blank', 'chrome://newtab/'):
            page = pages[0]
        else:
            page = context.new_page()
        page.goto(url, timeout=20000, wait_until='domcontentloaded')
    else:
        if url and not _urls_same_app(page.url, url):
            page.goto(url, timeout=20000, wait_until='domcontentloaded')
    state['page'] = page
    state['requested_url'] = url
    return state.get('driver'), state.get('browser'), context, page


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


@on_browser_owner_thread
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

    # 0. Primary (Track 3): operate the user's ALREADY-OPEN, logged-in Chrome
    # via the AURA Chrome Bridge extension - never launch a second browser.
    try:
        if bridge_available():
            ok, bridge_msg = _open_via_bridge(url)
            if ok:
                return True, bridge_msg
            logger.debug("bridge open_url failed (%s); falling back", bridge_msg)
    except Exception as e:
        logger.debug("bridge path unavailable: %s", e)

    # 0b. "Use MY current Chrome" (bridge not connected): single-instance
    # navigate in the user's own running Chrome - never silently launch the
    # separate AURA automation profile. Honest outcome either way.
    if _wants_current_chrome(params):
        return _open_in_current_chrome(url)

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


@on_browser_owner_thread
def open_browser(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """
    Launches a browser application generically (Chrome by default, or Edge/Firefox
    when installed). A browser can be opened for any app or site the user names;
    the target URL is resolved later by open_url, never hard-coded to one site.
    """
    params = parameters if isinstance(parameters, dict) else kwargs
    app_name = (params.get('app_name') or 'Chrome').strip() if params else 'Chrome'
    lower = app_name.casefold()

    # 1. Reuse or launch the persistent Patchright Chrome context for Chrome requests.
    if 'chrome' in lower:
        try:
            state = _get_or_create_state()
            context = _acquire_context(state, allow_launch=True)
            pages = list(getattr(context, 'pages', []) or [])
            page = pages[0] if pages else context.new_page()
            page.bring_to_front()
            state['page'] = page
            return True, f"{app_name} is open and focused"
        except Exception as e:
            logger.debug("Persistent Patchright Chrome check failed: %s", type(e).__name__)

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


@on_browser_owner_thread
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

    # Strategy 1: Reuse persistent Patchright / CDP context if open
    try:
        state = _get_or_create_state()
        context = _acquire_context(state, allow_launch=False)
        for page in list(getattr(context, 'pages', []) or []):
            try:
                title = page.title() or ''
                url = page.url or ''
                if tab_query.lower() in title.lower() or tab_query.lower() in url.lower():
                    page.bring_to_front()
                    state['page'] = page
                    return True, f"Focused tab matching '{tab_query}' (title: '{title}') via CDP"
            except Exception:
                continue
    except Exception as e:
        logger.debug("CDP/Patchright tab focus unavailable: %s; falling back to UIAutomation", e)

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
    """Stops an ephemeral Playwright driver without shutting down the shared persistent runtime."""
    if driver is None:
        return
    if _persistent_runtime is not None and driver is _persistent_runtime.get('driver'):
        return
    try:
        driver.stop()
    except Exception:
        pass


_SOCIAL_PLATFORM_URLS = {
    'whatsapp': 'https://web.whatsapp.com',
    'linkedin': 'https://www.linkedin.com/messaging/',
    'instagram': 'https://www.instagram.com/direct/inbox/',
    'telegram': 'https://web.telegram.org',
    'discord': 'https://discord.com/app',
    'messenger': 'https://www.messenger.com',
    'facebook': 'https://www.facebook.com/messages/',
}


def _dismiss_consent_overlay_impl(page) -> Dict[str, Any]:
    """Overlay-scoped consent/cookie banner dismissal (B-08).

    Finds the ACTIVE visible overlay (role=dialog, [aria-modal], OneTrust
    #onetrust-banner-sdk, class/id consent/cookie banners) and clicks only a
    button/link INSIDE that overlay (Accept / Agree / Allow / Reject / Close /
    Zustimmen / Ablehnen). It never text-matches across the whole page, so it
    cannot mis-click a page link. Returns {ok, action_taken, verified_gone}.
    """
    overlay_selectors = [
        '#onetrust-banner-sdk', '#onetrust-consent-sdk',
        '[role="dialog"]', '[aria-modal="true"]',
        '#sp_message_container_', '.sp-cookie-consent',
        '[id*="consent-banner" i]', '[class*="consent-banner" i]',
        '[id*="cookie-banner" i]', '[class*="cookie-banner" i]',
        '#cmpbox', '.cmpbox', '[class*="notice" i][id*="cookie" i]',
    ]
    cta_ids = [
        '#onetrust-accept-btn-handler', '#onetrust-reject-all-handler',
        '#onetrust-pc-btn-handler', '[id*="accept" i] button',
        '[class*="accept" i] button',
    ]
    cta_labels = ('accept all', 'accept cookies', 'accept', 'agree', 'allow all', 'allow',
                  'ok', 'got it', 'yes, i agree', 'i agree', 'dismiss', 'close',
                  'zustimmen', 'ablehnen', 'zulassen', 'alle akzeptieren', 'schließen',
                  'consent', 'continue', 'confirm')
    try:
        page = _resolve_active_page(page)
        if page is None:
            return {'ok': False, 'action_taken': 'no_page', 'verified_gone': False}

        overlay = None
        for sel in overlay_selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible():
                    overlay = loc
                    break
            except Exception:
                continue
        if overlay is None:
            return {'ok': False, 'action_taken': 'no_overlay_detected', 'verified_gone': False}

        # 1) Known CTA ids inside the overlay.
        for sel in cta_ids:
            try:
                btn = overlay.locator(sel).first
                if btn.count() and btn.is_visible():
                    _human_click(page, btn)
                    gotime = _overlay_gone(page, overlay_selectors)
                    return {'ok': True, 'action_taken': f'clicked {sel}', 'verified_gone': gotime}
            except Exception:
                continue
        # 2) Buttons/links inside the overlay whose text matches a consent verb.
        for label in cta_labels:
            try:
                btn = overlay.get_by_text(label, exact=False).first if False else overlay.locator(
                    f'button:has-text("{label}"), a:has-text("{label}")'
                ).first
                if btn.count() and btn.is_visible():
                    _human_click(page, btn)
                    gotime = _overlay_gone(page, overlay_selectors)
                    return {'ok': True, 'action_taken': f'clicked "{label}" in overlay', 'verified_gone': gotime}
            except Exception:
                continue
        return {'ok': False, 'action_taken': 'no_cta_in_overlay', 'verified_gone': False}
    except Exception as error:
        return {'ok': False, 'action_taken': f'error: {type(error).__name__}', 'verified_gone': False}


def _overlay_gone(page, overlay_selectors) -> bool:
    """Check whether no visible overlay remains (post-dismiss verification)."""
    try:
        for sel in overlay_selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible():
                    return False
            except Exception:
                continue
        return True
    except Exception:
        return False


@on_browser_owner_thread
def dismiss_consent_overlay(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """Dismiss an active consent/cookie banner overlay; returns (ok, detail).

    Resolves the live AURA Chrome page (never uses a URL string as a page).
    """
    # `url` is informational; the overlay lives on the currently active page.
    res = _dismiss_consent_overlay_impl(None)
    if res.get('ok'):
        return True, f"Consent overlay dismissed ({res.get('action_taken')})"
    return False, f"Overlay dismissal failed ({res.get('action_taken')})"


def _normalize_social_platform(platform: str) -> str:
    raw = (platform or '').strip().casefold()
    raw = re.sub(r'\s+', ' ', raw)
    if raw in ('whatsapp', 'whatsapp web', 'wa'):
        return 'whatsapp'
    if raw in ('linkedin', 'linkedin messaging', 'linkedin web'):
        return 'linkedin'
    if raw in ('instagram', 'instagram direct', 'instagram dm', 'instagram web', 'ig'):
        return 'instagram'
    if raw in ('telegram', 'telegram web'):
        return 'telegram'
    if raw in ('discord', 'discord web'):
        return 'discord'
    if raw in ('messenger', 'facebook messenger'):
        return 'messenger'
    if raw in ('facebook', 'facebook web', 'fb'):
        return 'facebook'
    if raw.endswith(' web'):
        raw = raw[:-4].strip()
    return raw


def _dismiss_web_overlays(page, labels: Tuple[str, ...] = (
    'Not now', 'Not Now', 'Continue', 'Close', 'Use here', 'Dismiss',
    'Accept all cookies', 'Accept all', 'Accept cookies', 'Accept',
    'I agree', 'Agree', 'Allow all', 'Allow', 'Got it', 'OK', 'Decline',
)) -> None:
    """Safely dismiss notification/consent prompts without disturbing compose dialogs."""
    for label in labels:
        try:
            btn = page.get_by_role('button', name=label, exact=False)
            if btn.count() and btn.first.is_visible():
                _human_click(page, btn.first)
                page.wait_for_timeout(350)
        except Exception:
            continue


def _first_visible_locator(page, selectors: List[str], *, timeout_s: float = 10.0, dismiss_overlays: bool = False):
    """Poll multiple selectors (ARIA/CSS) and return the first visible locator."""
    deadline = time.monotonic() + max(0.5, timeout_s)
    while time.monotonic() < deadline:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() and loc.is_visible():
                    return loc
            except Exception:
                continue
        if dismiss_overlays:
            _dismiss_web_overlays(page)
        page.wait_for_timeout(450)
    return None


def _web_result(
    *,
    ok: bool,
    status: str,
    platform: str,
    recipient: str,
    observed_url: str = '',
    error: Optional[str] = None,
    detail: str = '',
) -> Dict[str, Any]:
    res = {
        'ok': ok,
        'status': status,
        'platform': platform,
        'recipient': recipient,
        'observed_url': observed_url,
        'error': error,
    }
    if detail:
        res['detail'] = detail
    return res


def _is_platform_login_required(page, platform: str) -> Tuple[bool, Dict[str, Any]]:
    obs = get_browser_observation(page)
    url_l = (obs.get('url') or '').casefold()
    if obs.get('login_required'):
        return True, obs
    if platform == 'linkedin':
        if any(tok in url_l for tok in ('/login', '/checkpoint', '/authwall', '/uas/login')):
            return True, obs
    elif platform == 'instagram':
        if any(tok in url_l for tok in ('/accounts/login', '/challenge')):
            return True, obs
    return False, obs


def _send_whatsapp_web_message(page, recipient: str, message: str) -> Dict[str, Any]:
    _dismiss_web_overlays(page, ('Not now', 'Continue', 'Close', 'Use here'))

    search = _first_visible_locator(
        page,
        [
            '[role="textbox"][data-tab="3"]',
            '[aria-label="Search or start a new chat"]',
            'div[contenteditable="true"][data-tab="3"]',
        ],
        timeout_s=18.0,
        dismiss_overlays=True,
    )
    if search is None:
        login_req, obs = _is_platform_login_required(page, 'whatsapp')
        if login_req:
            return _web_result(
                ok=False,
                status='login_required',
                platform='whatsapp',
                recipient=recipient,
                observed_url=obs.get('url', getattr(page, 'url', '')),
                error='whatsapp login required in AURA Chrome profile (scan QR code once)',
            )
        return _web_result(
            ok=False,
            status='search_not_found',
            platform='whatsapp',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error='Could not find the search box inside WhatsApp Web.',
        )

    _human_type(page, search, recipient, clear_existing=True, multiline_shift_enter=False)
    page.wait_for_timeout(1300)

    safe_contact = recipient.replace('"', '\\"')
    chat = page.locator(f'[role="row"]:has([title="{safe_contact}"]), [role="listitem"]:has([title="{safe_contact}"])').first
    clicked_chat = False
    try:
        chat.wait_for(state='visible', timeout=10000)
        _human_click(page, chat)
        clicked_chat = True
    except Exception:
        try:
            alt = page.locator('[role="row"]', has_text=recipient).first
            alt.wait_for(state='visible', timeout=5000)
            _human_click(page, alt)
            clicked_chat = True
        except Exception:
            clicked_chat = False

    if not clicked_chat:
        return _web_result(
            ok=False,
            status='recipient_not_found',
            platform='whatsapp',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error=f'Contact "{recipient}" not found in WhatsApp chat search results.',
        )

    page.wait_for_timeout(1200)
    composer = _first_visible_locator(
        page,
        [
            'footer [role="textbox"][data-tab="10"]',
            '[role="textbox"][data-tab="10"]',
            '[aria-label="Type a message"]',
            'footer div[contenteditable="true"]',
        ],
        timeout_s=10.0,
    )
    if composer is None:
        return _web_result(
            ok=False,
            status='composer_not_found',
            platform='whatsapp',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error='Message composer not found in WhatsApp Web; the chat may not have opened.',
        )

    _human_type(page, composer, message, clear_existing=True, multiline_shift_enter=True)
    page.wait_for_timeout(350)

    sent_norm = message.replace('\n', ' ').strip().casefold()
    for _ in range(3):
        try:
            page.keyboard.press('Enter')
        except Exception:
            pass
        for _ in range(12):
            page.wait_for_timeout(700)
            try:
                out_containers = page.locator('[data-testid="msg-container"]:has([data-testid="tail-out"])')
                if out_containers.count():
                    last_body = out_containers.last.locator('[data-testid="selectable-text"], .copyable-text').last
                    last_text = last_body.inner_text() if last_body.count() else ''
                    if sent_norm and sent_norm in last_text.replace('\n', ' ').strip().casefold():
                        return _web_result(
                            ok=True,
                            status='sent',
                            platform='whatsapp',
                            recipient=recipient,
                            observed_url=getattr(page, 'url', ''),
                            detail=f'Message sent to {recipient} on whatsapp and verified in the conversation.',
                        )
                draft_now = composer.inner_text() or ''
                if sent_norm and sent_norm not in draft_now.replace('\n', ' ').strip().casefold():
                    return _web_result(
                        ok=True,
                        status='sent',
                        platform='whatsapp',
                        recipient=recipient,
                        observed_url=getattr(page, 'url', ''),
                        detail=f'Message sent to {recipient} on whatsapp and verified (composer accepted it).',
                    )
            except Exception:
                continue
        try:
            _human_click(page, composer)
            page.wait_for_timeout(200)
        except Exception:
            pass

    return _web_result(
        ok=False,
        status='send_unconfirmed',
        platform='whatsapp',
        recipient=recipient,
        observed_url=getattr(page, 'url', ''),
        error='Message was typed into WhatsApp composer but could not be confirmed as sent.',
    )


def _send_linkedin_web_message(page, recipient: str, message: str) -> Dict[str, Any]:
    if '/messaging' not in (getattr(page, 'url', '') or '').casefold():
        try:
            page.goto('https://www.linkedin.com/messaging/', timeout=20000, wait_until='domcontentloaded')
            page.wait_for_timeout(1200)
        except Exception:
            pass

    login_req, obs = _is_platform_login_required(page, 'linkedin')
    if login_req:
        return _web_result(
            ok=False,
            status='login_required',
            platform='linkedin',
            recipient=recipient,
            observed_url=obs.get('url', getattr(page, 'url', '')),
            error='linkedin login required in AURA Chrome profile',
        )

    _dismiss_web_overlays(page, ('Not now', 'Dismiss', 'Close'))

    # Try existing conversation search first
    opened_chat = False
    search = _first_visible_locator(
        page,
        [
            'input#search-conversations',
            'input[aria-label*="Search messages"]',
            'input[placeholder*="Search messages"]',
        ],
        timeout_s=8.0,
        dismiss_overlays=True,
    )
    if search is not None:
        _human_type(page, search, recipient, clear_existing=True, multiline_shift_enter=False)
        page.wait_for_timeout(1200)
        for row_sel in (
            'li.msg-conversation-listitem',
            'li.msg-conversations-container__pillar',
            'a[href*="/messaging/thread/"]',
        ):
            try:
                match = page.locator(row_sel, has_text=recipient).first
                if match.count() and match.is_visible():
                    _human_click(page, match)
                    opened_chat = True
                    break
            except Exception:
                continue

    # Fallback: compose new message dialog
    if not opened_chat:
        compose_btn = _first_visible_locator(
            page,
            [
                'button[aria-label*="Compose"]',
                'a[href*="/messaging/compose/"]',
                'button:has-text("New message")',
            ],
            timeout_s=4.0,
        )
        if compose_btn is not None:
            _human_click(page, compose_btn)
            page.wait_for_timeout(800)
            to_input = _first_visible_locator(
                page,
                [
                    'input.msg-connections-typeahead__search-field',
                    'input[aria-label*="Type a name"]',
                    'input[placeholder*="Type a name"]',
                ],
                timeout_s=6.0,
            )
            if to_input is not None:
                _human_type(page, to_input, recipient, clear_existing=True, multiline_shift_enter=False)
                page.wait_for_timeout(1200)
                pick = _first_visible_locator(
                    page,
                    [
                        f'.msg-connections-typeahead__search-result:has-text("{recipient}")',
                        f'[role="option"]:has-text("{recipient}")',
                    ],
                    timeout_s=5.0,
                )
                if pick is not None:
                    _human_click(page, pick)
                    opened_chat = True

    if not opened_chat:
        login_req2, obs2 = _is_platform_login_required(page, 'linkedin')
        if login_req2:
            return _web_result(
                ok=False,
                status='login_required',
                platform='linkedin',
                recipient=recipient,
                observed_url=obs2.get('url', getattr(page, 'url', '')),
                error='linkedin login required in AURA Chrome profile',
            )
        return _web_result(
            ok=False,
            status='recipient_not_found',
            platform='linkedin',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error=f'Recipient "{recipient}" not found in LinkedIn Messaging.',
        )

    page.wait_for_timeout(900)
    composer = _first_visible_locator(
        page,
        [
            'div.msg-form__contenteditable[contenteditable="true"]',
            'div[role="textbox"][aria-label*="Write a message"]',
            'div.msg-form__msg-content-container [contenteditable="true"]',
        ],
        timeout_s=8.0,
    )
    if composer is None:
        return _web_result(
            ok=False,
            status='composer_not_found',
            platform='linkedin',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error='LinkedIn message composer not found.',
        )

    _human_type(page, composer, message, clear_existing=True, multiline_shift_enter=True)
    page.wait_for_timeout(350)

    send_btn = _first_visible_locator(
        page,
        [
            'button.msg-form__send-button[type="submit"]',
            'button[type="submit"]:has-text("Send")',
            'button[aria-label="Send"]',
        ],
        timeout_s=3.0,
    )
    if send_btn is not None:
        _human_click(page, send_btn)
    else:
        page.keyboard.press('Enter')

    sent_norm = message.replace('\n', ' ').strip().casefold()
    for _ in range(10):
        page.wait_for_timeout(600)
        try:
            draft_now = (composer.inner_text() or '').replace('\n', ' ').strip().casefold()
            if not draft_now or (sent_norm and sent_norm not in draft_now):
                return _web_result(
                    ok=True,
                    status='sent',
                    platform='linkedin',
                    recipient=recipient,
                    observed_url=getattr(page, 'url', ''),
                    detail=f'Message sent to {recipient} on linkedin and verified.',
                )
            msg_bodies = page.locator('.msg-s-event-listitem__body')
            if msg_bodies.count():
                last_txt = (msg_bodies.last.inner_text() or '').replace('\n', ' ').strip().casefold()
                if sent_norm and sent_norm in last_txt:
                    return _web_result(
                        ok=True,
                        status='sent',
                        platform='linkedin',
                        recipient=recipient,
                        observed_url=getattr(page, 'url', ''),
                        detail=f'Message sent to {recipient} on linkedin and verified in thread.',
                    )
        except Exception:
            continue

    return _web_result(
        ok=False,
        status='send_unconfirmed',
        platform='linkedin',
        recipient=recipient,
        observed_url=getattr(page, 'url', ''),
        error='Message was typed into LinkedIn composer but dispatch could not be confirmed.',
    )


def _send_instagram_web_message(page, recipient: str, message: str) -> Dict[str, Any]:
    if '/direct/' not in (getattr(page, 'url', '') or '').casefold():
        try:
            page.goto('https://www.instagram.com/direct/inbox/', timeout=20000, wait_until='domcontentloaded')
            page.wait_for_timeout(1200)
        except Exception:
            pass

    login_req, obs = _is_platform_login_required(page, 'instagram')
    if login_req:
        return _web_result(
            ok=False,
            status='login_required',
            platform='instagram',
            recipient=recipient,
            observed_url=obs.get('url', getattr(page, 'url', '')),
            error='instagram login required in AURA Chrome profile',
        )

    _dismiss_web_overlays(page, ('Not Now', 'Not now', 'Close'))

    opened_chat = False
    for row_sel in ('[role="listitem"]', '[role="button"]', 'a[href*="/direct/t/"]'):
        try:
            cand = page.locator(row_sel, has_text=recipient).first
            if cand.count() and cand.is_visible():
                _human_click(page, cand)
                opened_chat = True
                break
        except Exception:
            continue

    if not opened_chat:
        new_msg_btn = _first_visible_locator(
            page,
            [
                '[aria-label="New message"]',
                '[aria-label*="New message"]',
                'button:has-text("Send message")',
                'div[role="button"]:has-text("Send message")',
            ],
            timeout_s=6.0,
            dismiss_overlays=True,
        )
        if new_msg_btn is not None:
            _human_click(page, new_msg_btn)
            page.wait_for_timeout(800)
            query_box = _first_visible_locator(
                page,
                [
                    '[role="dialog"] input[name="queryBox"]',
                    '[role="dialog"] input[placeholder*="Search"]',
                    'input[name="queryBox"]',
                ],
                timeout_s=6.0,
            )
            if query_box is not None:
                _human_type(page, query_box, recipient, clear_existing=True, multiline_shift_enter=False)
                page.wait_for_timeout(1400)
                user_row = _first_visible_locator(
                    page,
                    [
                        f'[role="dialog"] [role="button"]:has-text("{recipient}")',
                        f'[role="dialog"] [role="checkbox"]:has-text("{recipient}")',
                        f'[role="dialog"] label:has-text("{recipient}")',
                    ],
                    timeout_s=6.0,
                )
                if user_row is not None:
                    _human_click(page, user_row)
                    page.wait_for_timeout(500)
                    chat_btn = _first_visible_locator(
                        page,
                        [
                            '[role="dialog"] [role="button"]:has-text("Chat")',
                            '[role="dialog"] button:has-text("Chat")',
                            '[role="dialog"] [role="button"]:has-text("Next")',
                        ],
                        timeout_s=5.0,
                    )
                    if chat_btn is not None:
                        _human_click(page, chat_btn)
                        opened_chat = True

    if not opened_chat:
        login_req2, obs2 = _is_platform_login_required(page, 'instagram')
        if login_req2:
            return _web_result(
                ok=False,
                status='login_required',
                platform='instagram',
                recipient=recipient,
                observed_url=obs2.get('url', getattr(page, 'url', '')),
                error='instagram login required in AURA Chrome profile',
            )
        return _web_result(
            ok=False,
            status='recipient_not_found',
            platform='instagram',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error=f'Recipient "{recipient}" not found in Instagram Direct.',
        )

    page.wait_for_timeout(1000)
    composer = _first_visible_locator(
        page,
        [
            'div[role="textbox"][aria-label="Message"]',
            'div[role="textbox"][contenteditable="true"]',
            'textarea[placeholder*="Message"]',
        ],
        timeout_s=8.0,
    )
    if composer is None:
        return _web_result(
            ok=False,
            status='composer_not_found',
            platform='instagram',
            recipient=recipient,
            observed_url=getattr(page, 'url', ''),
            error='Instagram Direct message composer not found.',
        )

    _human_type(page, composer, message, clear_existing=True, multiline_shift_enter=True)
    page.wait_for_timeout(350)

    sent_norm = message.replace('\n', ' ').strip().casefold()
    send_btn = _first_visible_locator(
        page,
        [
            'div[role="button"]:has-text("Send")',
            'button:has-text("Send")',
        ],
        timeout_s=2.0,
    )
    if send_btn is not None:
        _human_click(page, send_btn)
    else:
        page.keyboard.press('Enter')

    for _ in range(10):
        page.wait_for_timeout(600)
        try:
            draft_now = ''
            try:
                draft_now = composer.inner_text() or ''
            except Exception:
                draft_now = composer.input_value() or ''
            draft_norm = draft_now.replace('\n', ' ').strip().casefold()
            if not draft_norm or (sent_norm and sent_norm not in draft_norm):
                return _web_result(
                    ok=True,
                    status='sent',
                    platform='instagram',
                    recipient=recipient,
                    observed_url=getattr(page, 'url', ''),
                    detail=f'Message sent to {recipient} on instagram and verified.',
                )
            grid_items = page.locator('[role="grid"] [role="row"]')
            if grid_items.count():
                last_txt = (grid_items.last.inner_text() or '').replace('\n', ' ').strip().casefold()
                if sent_norm and sent_norm in last_txt:
                    return _web_result(
                        ok=True,
                        status='sent',
                        platform='instagram',
                        recipient=recipient,
                        observed_url=getattr(page, 'url', ''),
                        detail=f'Message sent to {recipient} on instagram and verified in thread.',
                    )
        except Exception:
            continue

    return _web_result(
        ok=False,
        status='send_unconfirmed',
        platform='instagram',
        recipient=recipient,
        observed_url=getattr(page, 'url', ''),
        error='Message was typed into Instagram composer but dispatch could not be confirmed.',
    )


@on_browser_owner_thread
def _send_web_message_impl(platform: str, recipient: str, message: str, **kwargs) -> Dict[str, Any]:
    """Unified web social messaging implementation returning structured M2 contract dict."""
    global _last_web_message_result
    norm_platform = _normalize_social_platform(platform)
    recipient_clean = (recipient or '').strip()
    message_clean = (message or '').strip()

    if not norm_platform or not recipient_clean or not message_clean:
        res = _web_result(
            ok=False,
            status='invalid_input',
            platform=norm_platform or (platform or '').strip(),
            recipient=recipient_clean,
            error='send_web_message requires app_name, contact and text',
        )
        _last_web_message_result = res
        return res

    url = _SOCIAL_PLATFORM_URLS.get(norm_platform) or _resolve_app_target(platform)
    is_valid, validation_error = _validate_url(url)
    if not is_valid:
        res = _web_result(
            ok=False,
            status='invalid_url',
            platform=norm_platform,
            recipient=recipient_clean,
            error=validation_error,
        )
        _last_web_message_result = res
        return res

    driver = None
    try:
        driver, _browser, _context, page = _cdp_page(url)
        try:
            page.bring_to_front()
        except Exception:
            pass
        try:
            page.wait_for_load_state('domcontentloaded', timeout=15000)
            page.wait_for_timeout(1000)
        except Exception:
            pass

        if norm_platform == 'whatsapp':
            res = _send_whatsapp_web_message(page, recipient_clean, message_clean)
        elif norm_platform == 'linkedin':
            res = _send_linkedin_web_message(page, recipient_clean, message_clean)
        elif norm_platform == 'instagram':
            res = _send_instagram_web_message(page, recipient_clean, message_clean)
        else:
            login_req, obs = _is_platform_login_required(page, norm_platform)
            if login_req:
                res = _web_result(
                    ok=False,
                    status='login_required',
                    platform=norm_platform,
                    recipient=recipient_clean,
                    observed_url=obs.get('url', getattr(page, 'url', '')),
                    error=f'{norm_platform} login required in AURA Chrome profile',
                )
            else:
                res = _web_result(
                    ok=False,
                    status='unsupported_platform',
                    platform=norm_platform,
                    recipient=recipient_clean,
                    observed_url=obs.get('url', getattr(page, 'url', '')),
                    error=f'No web DOM adapter implemented for platform "{norm_platform}".',
                )
        _last_web_message_result = res
        return res
    except Exception as error:
        logger.exception('send_web_message failed')
        res = _web_result(
            ok=False,
            status='error',
            platform=norm_platform,
            recipient=recipient_clean,
            error=f'send_web_message failed: {type(error).__name__}',
        )
        _last_web_message_result = res
        return res
    finally:
        _close_cdp(driver)


@on_browser_owner_thread
def send_web_message(
    parameters_or_platform: Optional[Union[Dict[str, Any], str]] = None,
    recipient: Optional[str] = None,
    message: Optional[str] = None,
    **kwargs,
) -> Union[Tuple[bool, str], Dict[str, Any]]:
    """
    Dual-signature social web messaging adapter (WhatsApp Web, LinkedIn Messaging, Instagram Direct).

    - Legacy TOOL_REGISTRY / control_plane mode (dict first arg or `app_name` kwarg):
      returns `Tuple[bool, str]`.
    - M2 contract mode (`send_web_message(platform, recipient, message)`):
      returns `{ok, status, platform, recipient, observed_url, error}`.
    """
    is_legacy = isinstance(parameters_or_platform, dict) or (
        parameters_or_platform is None and 'app_name' in kwargs
    )
    if is_legacy:
        params = parameters_or_platform if isinstance(parameters_or_platform, dict) else kwargs
        app_name = (params.get('app_name') or '').strip()
        contact = (params.get('contact') or '').strip()
        text = (params.get('text') or '').strip()
        if not app_name or not contact or not text:
            return False, 'send_web_message requires app_name, contact and text'
        res = _send_web_message_impl(app_name, contact, text)
        if res['ok']:
            return True, res.get('detail') or f"Message sent to {contact} on {res['platform']} and verified."
        return False, res.get('error') or f"send_web_message failed ({res['status']})"

    platform = parameters_or_platform if isinstance(parameters_or_platform, str) else kwargs.get('platform', '')
    rec = recipient if recipient is not None else kwargs.get('recipient', '')
    msg = message if message is not None else kwargs.get('message', '')
    return _send_web_message_impl(platform, rec, msg, **kwargs)


class BrowserAgent:
    """
    Standard Object-Oriented Specialist Provider.
    Structurally satisfies IBrowserToolProvider Protocol (PEP 544).
    """
    def get_browser_observation(self, max_chars: int = 800) -> Dict[str, Any]:
        return get_browser_observation(max_chars=max_chars)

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

    def browser_scroll(self, url: Optional[str] = None, direction: str = 'down', pixels: int = 650) -> Dict[str, Any]:
        success, result = browser_scroll({'url': url, 'direction': direction, 'pixels': pixels})
        return {'success': success, 'result': result}

    def send_web_message(self, app_name: str, contact: str, text: str, recipient_control_name: str = "") -> Dict[str, Any]:
        res = _send_web_message_impl(app_name, contact, text, recipient_control_name=recipient_control_name)
        msg = res.get('detail') or (f"Message sent to {contact} on {res['platform']}." if res['ok'] else (res.get('error') or res['status']))
        return {
            'success': res['ok'],
            'result': msg,
            'ok': res['ok'],
            'status': res['status'],
            'platform': res['platform'],
            'recipient': res['recipient'],
            'observed_url': res['observed_url'],
            'error': res['error'],
        }


TOOL_REGISTRY = {
    'navigate_and_read': navigate_and_read,
    'browser_click': click_element,
    'browser_fill': fill_element,
    'browser_scroll': browser_scroll,
    'get_accessibility_snapshot': get_accessibility_snapshot,
    'web_search': web_search,
    'open_url': open_url,
    'open_browser': open_browser,
    'focus_browser_tab': focus_browser_tab,
    'send_web_message': send_web_message,
    'dismiss_consent_overlay': dismiss_consent_overlay,
}
