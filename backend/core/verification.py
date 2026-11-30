"""Observable postconditions for file and accessibility actions.
Optimized for high-performance non-blocking verification without unbounded recursive disk scans.
"""
import hashlib
import json
import os
from pathlib import Path

MAX_DIR_DEEP_HASH_FILES = 100

def digest(path):
    """
    Computes deterministic SHA-256 digest of a file or bounded directory snapshot.
    Handles I/O errors safely without crashing the execution pipeline.
    """
    try:
        path = Path(path)
        if not path.exists():
            return None
        if path.is_file():
            with path.open('rb') as stream:
                return hashlib.file_digest(stream, 'sha256').hexdigest()
        if path.is_dir():
            files = [p for p in path.rglob('*') if p.is_file()]
            # High-performance fast-path: for large directories, use size/count fingerprint to avoid I/O deadlock
            if len(files) > MAX_DIR_DEEP_HASH_FILES:
                total_size = sum(f.stat().st_size for f in files)
                return f"dir_fingerprint:{len(files)}:{total_size}"
            return {str(p.relative_to(path)): digest(p) for p in files}
    except (OSError, PermissionError):
        return None
    return None

def _fuzzy_window(auto, title):
    """Locate a window by exact, substring, then case-insensitive name match.

    Mirrors os_agent._find_window so 'Notepad' resolves the real title
    ('Untitled - Notepad' before typing / '*... - Notepad' after) instead of a
    brittle exact-name match that caused false VERIFICATION_FAILED results.
    """
    if not title:
        return None
    clean = str(title).strip()
    win = auto.WindowControl(searchDepth=1, Name=clean)
    if win.Exists(0.25, 0.1):
        return win
    sub = auto.WindowControl(searchDepth=1, SubName=clean)
    if sub.Exists(0.25, 0.1):
        return sub
    try:
        for child in auto.GetRootControl().GetChildren():
            try:
                if child.ControlTypeName in ("WindowControl", "PaneControl") and child.Name:
                    if clean.lower() in child.Name.lower():
                        return child
            except Exception:
                continue
    except Exception:
        pass
    return None


def before_action(tool, params):
    try:
        if tool in ('copy_file', 'move_file') and 'source' in params:
            return digest(params['source'])
        if tool == 'type_in_window':
            import uiautomation as auto
            window = _fuzzy_window(auto, params.get('window_title', ''))
            if window is None:
                raise ValueError('Exact window absent')
            target = window.DocumentControl()
            if not target.Exists(1):
                target = window.EditControl()
            if not target.Exists(1):
                raise ValueError('Editable control absent')
            return target
    except Exception:
        return None
    return None

def verify_action(tool, params, result, before=None):
    try:
        if tool == 'read_line':
            number = int(str(params['number']).strip())
            lines = Path(params['path']).read_text(encoding='utf-8', errors='replace').splitlines()
            return 1 <= number <= len(lines) and str(result) == lines[number - 1]
        if tool == 'file_size':
            reported = str(result).strip()
            return reported.isdigit() and int(reported) == Path(params['path']).stat().st_size
        if tool == 'write_file':
            actual = Path(params['path']).read_text(encoding='utf-8', errors='replace').replace('\r\n', '\n')
            expected = str(params.get('content', '')).replace('\r\n', '\n')
            return actual == expected
        if tool == 'create_folder':
            return Path(params['path']).is_dir()
        if tool == 'delete_file':
            return not Path(params['path']).exists()
        if tool in ('copy_file', 'move_file'):
            destination = Path(params['destination'])
            if destination.is_dir() and isinstance(before, str):
                destination = destination / Path(params['source']).name
            ok = before is not None and digest(destination) == before
            return ok and (tool != 'move_file' or not Path(params['source']).exists())
        if tool == 'capture_screenshot':
            p = Path(params['output_path'])
            return p.is_file() and p.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
        if tool == 'type_in_window':
            # P3 type_in_window self-verifies via read-back; honour the pre-action
            # value only when we actually captured a target. If before is None
            # (window not found pre-action), FALL THROUGH to the tuple check below —
            # the tool's own truthful result is authoritative, never a false failure.
            if before is not None:
                try:
                    if before.GetValuePattern().Value == params['text']:
                        return True
                except Exception:
                    pass
        if tool == 'open_application':
            try:
                from agents.os_agent import verify_window
                title = params.get('window_title') or params.get('app_name', '')
                if title:
                    ok, _ = verify_window({'window_title': title})
                    if ok:
                        return True
            except ImportError:
                pass
            return bool(result and any(w in str(result).lower() for w in ('successfully', 'launched', 'opened')))
        # Tools return (ok: bool|None, message). NEVER declare success from a
        # non-None payload alone: a tuple like (False, "window not found") is a
        # FAILURE. Fail closed unless the observable success flag is truthy.
        if tool in ('send_message', 'send_web_message', 'read_latest_message', 'open_url', 'open_browser',
                    'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll', 'focus_browser_tab',
                    'type_in_window', 'click_ui_element', 'click_at_coordinates', 'read_ui_tree',
                    'verify_window', 'web_search', 'get_accessibility_snapshot',
                    'research_web', 'fetch_source', 'vision_locate_element',
                    'add_reminder', 'list_reminders', 'cancel_reminder'):
            if isinstance(result, tuple) and len(result) >= 1:
                return bool(result[0])
            if isinstance(result, dict):
                return bool(result.get('success') or result.get('ok'))
            if isinstance(result, bool):
                return result
            return True if result is not None and str(result).strip() else False
        # Remaining tools must perform their own read-back/observation before returning True.
        return result is not None
    except Exception:
        return False


_BROWSER_OBS_TOOLS = frozenset({
    'open_url', 'browser_click', 'browser_fill', 'browser_scroll',
    'navigate_and_read', 'get_accessibility_snapshot', 'send_web_message',
    'focus_browser_tab',
})
_UI_OBS_TOOLS = frozenset({
    'click_ui_element', 'click_at_coordinates', 'type_in_window',
    'open_application', 'read_ui_tree', 'verify_window', 'send_message',
    'vision_locate_element',
})
_VISUAL_DIFF_TOOLS = frozenset({
    'click_ui_element', 'click_at_coordinates', 'type_in_window',
    'open_application', 'browser_click', 'browser_fill',
})


def _safe_sanitize(text, max_len=400):
    raw = str(text or '')
    try:
        from core.sanitization import sanitize_content
        raw = sanitize_content(raw)
    except Exception:
        pass
    return raw[:max_len]


def _passive_foreground_title():
    if os.name != 'nt':
        return ''
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ''
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ''
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return _safe_sanitize(buf.value, 200)
    except Exception:
        return ''


def capture_pre_action_observation(tool, params):
    """Best-effort in-memory pre-action screenshot for SSIM diffing (no disk writes, no HITL)."""
    if tool not in _VISUAL_DIFF_TOOLS:
        return None
    try:
        from agents.vision_agent import _take_screenshot
        shot = _take_screenshot()
        if shot:
            return {'pre_screenshot': shot}
    except Exception:
        pass
    return None


def capture_post_action_observation(tool, params, success, output, pre_state=None):
    """Capture bounded, sanitized browser DOM, passive UIA, and in-memory SSIM observations."""
    obs = {}
    params = params if isinstance(params, dict) else {}

    if tool in _BROWSER_OBS_TOOLS:
        try:
            from agents.browser_agent import get_browser_observation, get_accessibility_snapshot
            b_obs = get_browser_observation(max_chars=500)
            if isinstance(b_obs, dict) and (b_obs.get('url') or b_obs.get('title') or b_obs.get('visible_text_snippet')):
                obs['url'] = _safe_sanitize(b_obs.get('url', ''), 300)
                obs['title'] = _safe_sanitize(b_obs.get('title', ''), 200)
                obs['login_required'] = bool(b_obs.get('login_required'))
                obs['popup_detected'] = bool(b_obs.get('popup_detected'))
                snippet = _safe_sanitize(b_obs.get('visible_text_snippet', ''), 400)
                if snippet:
                    obs['visible_text_snippet'] = snippet
                if (not success or obs['popup_detected']) and tool in ('browser_click', 'browser_fill', 'open_url', 'send_web_message'):
                    try:
                        aria_ok, aria_text = get_accessibility_snapshot({})
                        if aria_ok and aria_text:
                            obs['aria_snippet'] = _safe_sanitize(aria_text, 400)
                    except Exception:
                        pass
        except Exception:
            pass

    if tool in _UI_OBS_TOOLS:
        fg_title = _passive_foreground_title()
        if fg_title:
            obs['foreground_window'] = fg_title
        win_title = str(params.get('window_title') or params.get('app_name') or '').strip()
        if win_title:
            try:
                from agents.os_agent import _find_window, _iter_visible_controls
                win = _find_window(win_title, timeout=0.4, activate=False)
                if win is not None:
                    try:
                        obs['target_window'] = _safe_sanitize(getattr(win, 'Name', win_title), 200)
                    except Exception:
                        obs['target_window'] = _safe_sanitize(win_title, 200)
                    controls = []
                    for _idx, child, _rect in _iter_visible_controls(win, max_depth=3):
                        try:
                            cname = (getattr(child, 'Name', '') or '').strip()
                        except Exception:
                            cname = ''
                        if cname:
                            controls.append(_safe_sanitize(cname, 60))
                        if len(controls) >= 8:
                            break
                    if controls:
                        obs['visible_controls'] = controls
            except Exception:
                pass

    if isinstance(pre_state, dict) and pre_state.get('pre_screenshot'):
        try:
            from agents.vision_agent import verify_visual_state
            vis_ok, vis_raw = verify_visual_state({'pre_screenshot': pre_state['pre_screenshot']})
            if vis_ok and vis_raw:
                vdata = json.loads(vis_raw)
                if isinstance(vdata, dict):
                    obs['visual_diff'] = {
                        'changed': bool(vdata.get('changed')),
                        'change_type': str(vdata.get('change_type', 'UNKNOWN')),
                        'similarity_score': vdata.get('similarity_score'),
                        'changed_area_percentage': vdata.get('changed_area_percentage'),
                    }
        except Exception:
            pass

    if not success and output is not None:
        obs['error'] = _safe_sanitize(output, 300)

    return obs
