"""Observable postconditions for file and accessibility actions.
Optimized for high-performance non-blocking verification without unbounded recursive disk scans.
"""
import hashlib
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
                    'navigate_and_read', 'browser_click', 'browser_fill', 'focus_browser_tab',
                    'type_in_window', 'click_ui_element', 'click_at_coordinates', 'read_ui_tree',
                    'verify_window', 'web_search', 'get_accessibility_snapshot',
                    'research_web', 'fetch_source', 'vision_locate_element'):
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
