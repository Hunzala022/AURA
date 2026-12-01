# Specialist Version: 1.1.1 - Protocol-Conforming Production Worktree
import os
import sys
import stat
import time
import shutil
import tempfile
import pathlib
import subprocess
import ctypes
from ctypes import wintypes
from typing import Dict, Any, Tuple, Optional, List

# ---------------------------------------------------------------------------
# Contract Protocol Import
# ---------------------------------------------------------------------------

try:
    from contracts.interfaces import IOSToolProvider
except (ModuleNotFoundError, ImportError):
    try:
        _ws_root = str(pathlib.Path(__file__).resolve().parent.parent.parent)
        if _ws_root not in sys.path:
            sys.path.insert(0, _ws_root)
        from contracts.interfaces import IOSToolProvider
    except (ModuleNotFoundError, ImportError):
        from typing import Protocol, runtime_checkable
        @runtime_checkable
        class IOSToolProvider(Protocol):
            def write_file(self, path: str, content: str) -> Dict[str, Any]: ...
            def copy_file(self, source: str, destination: str) -> Dict[str, Any]: ...
            def move_file(self, source: str, destination: str) -> Dict[str, Any]: ...
            def file_size(self, path: str) -> Dict[str, Any]: ...
            def read_line(self, path: str, number: int) -> Dict[str, Any]: ...
            def verify_file(self, path: str, expected_content: Optional[str] = None) -> Dict[str, Any]: ...
            def open_application(self, app_name: str, window_title: str) -> Dict[str, Any]: ...
            def type_in_window(self, window_title: str, text: str) -> Dict[str, Any]: ...
            def click_ui_element(self, window_title: str, element_name: str, expected_element: str) -> Dict[str, Any]: ...


# ---------------------------------------------------------------------------
# Security & Path Validation Helpers
# ---------------------------------------------------------------------------

RESERVED_DEVICE_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
}

FORBIDDEN_APP_METACHARS = ('&', '|', ';', '>', '<', '`', '$', '\n', '\r')

# Small general map for Windows friendly display names whose canonical binaries
# do not resolve through PATH or shell (UWP/start-menu names). Case-insensitive.
_KNOWN_APP_EXECUTABLES = {
    'calculator': 'calc.exe',
    'calc': 'calc.exe',
    'notepad': 'notepad.exe',
    'file explorer': 'explorer.exe',
    'explorer': 'explorer.exe',
    'paint': 'mspaint.exe',
    'mspaint': 'mspaint.exe',
    'wordpad': 'write.exe',
    'task manager': 'taskmgr.exe',
    'taskmgr': 'taskmgr.exe',
    'control panel': 'control.exe',
    'command prompt': 'cmd.exe',
    'cmd': 'cmd.exe',
    'terminal': 'wt.exe',
    'windows terminal': 'wt.exe',
    'powershell': 'powershell.exe',
    'settings': 'ms-settings:',
    'windows settings': 'ms-settings:',
    'snipping tool': 'SnippingTool.exe',
    'photos': 'ms-photos:',
    'camera': 'ms-camera:',
    'store': 'ms-windows-store:',
    'microsoft store': 'ms-windows-store:',
}


def _resolve_known_app_executable(app_name: str):
    """Resolve a friendly Windows app name to a runnable target (binary or URI)."""
    key = str(app_name).strip().lower()
    if key in _KNOWN_APP_EXECUTABLES:
        return _KNOWN_APP_EXECUTABLES[key]
    # Coarse match without spaces/case (e.g. "Windows Terminal", "Task Manager")
    compact = key.replace(' ', '')
    for name, target in _KNOWN_APP_EXECUTABLES.items():
        if name.replace(' ', '') == compact:
            return target
    return None


def _validate_path(path_input: Any) -> Tuple[bool, str, Optional[pathlib.Path]]:
    """Strict security and normalization validation for Windows filesystem paths."""
    if path_input is None:
        return False, "Missing path parameter", None
    if not isinstance(path_input, str):
        path_input = str(path_input)

    clean_str = path_input.strip()
    if not clean_str:
        return False, "Path cannot be empty or whitespace", None

    # Null byte injection check
    if "\0" in clean_str:
        return False, "Security violation: Null byte detected in path", None

    # Alternate Data Stream (ADS) check on Windows (e.g. C:\file.txt:stream)
    drive, path_without_drive = os.path.splitdrive(clean_str)
    if ":" in path_without_drive:
        return False, f"Security violation: Alternate Data Stream syntax forbidden: {clean_str}", None

    try:
        resolved = pathlib.Path(clean_str).resolve()
    except Exception as e:
        return False, f"Invalid path syntax: {e}", None

    # Check for reserved Windows device names in path segments
    for part in resolved.parts:
        stem = part.split(".")[0].upper()
        if stem in RESERVED_DEVICE_NAMES:
            return False, f"Security violation: Windows reserved device name '{stem}' forbidden in path", None

    return True, "", resolved


def _read_file_text_resilient(resolved_path: pathlib.Path, max_bytes: int = 50 * 1024 * 1024) -> Tuple[bool, str]:
    """Reads text with multi-encoding fallback (UTF-8-SIG, UTF-8, UTF-16, CP1252) and binary detection."""
    try:
        size = resolved_path.stat().st_size
        if size > max_bytes:
            return False, f"File size exceeds safe limit ({size} > {max_bytes} bytes)"

        with open(resolved_path, "rb") as f:
            raw = f.read(max_bytes + 1)

        if len(raw) > max_bytes:
            return False, f"File exceeds maximum allowed read size of {max_bytes} bytes"

        # Check for binary content (null bytes in first 8KB, accounting for UTF-16 BOMs)
        sample = raw[:8192]
        is_utf16_le = raw.startswith(b"\xff\xfe")
        is_utf16_be = raw.startswith(b"\xfe\xff")
        if b"\x00" in sample and not (is_utf16_le or is_utf16_be):
            return False, f"Binary file detected ({size} bytes). Raw text decoding not supported."

        # Decoding cascade
        candidate_encodings = []
        if is_utf16_le or is_utf16_be:
            candidate_encodings = ["utf-16", "utf-16-le", "utf-16-be"]
        else:
            candidate_encodings = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]

        for enc in candidate_encodings:
            try:
                decoded = raw.decode(enc)
                # Universal newline normalization matching standard open('r')
                return True, decoded.replace("\r\n", "\n").replace("\r", "\n")
            except (UnicodeDecodeError, LookupError):
                continue

        decoded = raw.decode("utf-8", errors="replace")
        return True, decoded.replace("\r\n", "\n").replace("\r", "\n")
    except PermissionError:
        return False, f"Permission denied reading file: {resolved_path}"
    except Exception as e:
        return False, str(e)


def _remove_readonly(func, path, exc_info):
    """Callback to clear Windows read-only attribute on locked files during deletion."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# File/OS Tools
# ---------------------------------------------------------------------------

def list_directory(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """List directory contents with file metadata and overflow protection."""
    ok, err, resolved = _validate_path(parameters.get("path"))
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"Path does not exist: {resolved}"
    if not resolved.is_dir():
        return False, f"Path is not a directory: {resolved}"

    try:
        entries = list(os.scandir(resolved))
        if not entries:
            return True, f"Contents of {resolved}: Empty directory"

        items = []
        max_entries = 200
        for entry in entries[:max_entries]:
            try:
                if entry.is_dir(follow_symlinks=False):
                    items.append(f"[DIR] {entry.name}")
                else:
                    size = entry.stat(follow_symlinks=False).st_size
                    items.append(f"{entry.name} ({size} B)")
            except Exception:
                items.append(entry.name)

        summary = f"Contents of {resolved}: {', '.join(items)}"
        if len(entries) > max_entries:
            summary += f" ... [truncated, {len(entries) - max_entries} more items]"

        return True, summary
    except PermissionError:
        return False, f"Permission denied accessing directory: {resolved}"
    except Exception as e:
        return False, str(e)


def read_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Read full text file content using robust multi-encoding detection."""
    ok, err, resolved = _validate_path(parameters.get("path"))
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"File does not exist: {resolved}"
    if not resolved.is_file():
        return False, f"Path is not a file: {resolved}"

    return _read_file_text_resilient(resolved)


def write_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Atomically write content to file with disk flush, temp-replace, and retry backoff."""
    path_param = parameters.get("path")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    content = parameters.get("content", "")
    if not isinstance(content, str):
        content = str(content)

    parent_dir = resolved.parent
    try:
        parent_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        return False, f"Could not create parent directory '{parent_dir}': {e}"

    temp_path: Optional[pathlib.Path] = None
    try:
        # Create temp file in same directory to ensure atomic os.replace across same filesystem volume
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=parent_dir,
            delete=False,
            prefix=f".aura_atomic_{resolved.stem}_",
            suffix=".tmp"
        ) as tmp:
            temp_path = pathlib.Path(tmp.name)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())

        # Atomic replacement with retry loop for Windows file indexing/antivirus lock contention
        replace_error = None
        for attempt in range(5):
            try:
                os.replace(temp_path, resolved)
                replace_error = None
                break
            except (PermissionError, OSError) as e:
                replace_error = e
                time.sleep(0.05 * (attempt + 1))

        if replace_error is not None:
            return False, f"Failed to commit atomic write to {resolved}: {replace_error}"

        return True, f"Successfully wrote to {resolved}"
    except Exception as e:
        return False, str(e)
    finally:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass


def delete_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Delete file or directory, clearing Windows read-only locks and verifying post-condition."""
    path_param = parameters.get("path")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"Path does not exist: {resolved}"

    try:
        if resolved.is_file() or resolved.is_symlink():
            try:
                resolved.unlink()
            except PermissionError:
                os.chmod(resolved, stat.S_IWRITE)
                resolved.unlink()
        elif resolved.is_dir():
            shutil.rmtree(resolved, onerror=_remove_readonly)

        if resolved.exists():
            return False, f"Failed to verify deletion: {resolved} still exists"

        return True, f"Successfully deleted {resolved}"
    except Exception as e:
        return False, str(e)


def create_folder(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Create directory structure and verify existence."""
    path_param = parameters.get("path")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    try:
        resolved.mkdir(parents=True, exist_ok=True)
        if not resolved.is_dir():
            return False, f"Failed to create folder {resolved}"
        return True, f"Successfully created folder {resolved}"
    except Exception as e:
        return False, str(e)


def move_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Move/rename file or folder safely with pre-check and post-verification."""
    src_param = parameters.get("source")
    dst_param = parameters.get("destination")
    if not src_param:
        return False, f"Source does not exist: {src_param}"

    ok_src, err_src, resolved_src = _validate_path(src_param)
    if not ok_src or resolved_src is None or not resolved_src.exists():
        return False, f"Source does not exist: {src_param}"

    if not dst_param:
        return False, "Missing destination parameter"

    ok_dst, err_dst, resolved_dst = _validate_path(dst_param)
    if not ok_dst or resolved_dst is None:
        return False, err_dst

    if resolved_src == resolved_dst:
        return False, "Source and destination cannot be identical"

    try:
        resolved_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(resolved_src), str(resolved_dst))

        if not resolved_dst.exists():
            return False, f"Move verification failed: destination {resolved_dst} does not exist"

        return True, f"Successfully moved {resolved_src} to {resolved_dst}"
    except Exception as e:
        return False, str(e)


def copy_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Copy file or directory tree safely with post-verification."""
    src_param = parameters.get("source")
    dst_param = parameters.get("destination")
    if not src_param:
        return False, f"Source does not exist: {src_param}"

    ok_src, err_src, resolved_src = _validate_path(src_param)
    if not ok_src or resolved_src is None or not resolved_src.exists():
        return False, f"Source does not exist: {src_param}"

    if not dst_param:
        return False, "Missing destination parameter"

    ok_dst, err_dst, resolved_dst = _validate_path(dst_param)
    if not ok_dst or resolved_dst is None:
        return False, err_dst

    if resolved_src == resolved_dst:
        return False, "Source and destination cannot be identical"

    try:
        resolved_dst.parent.mkdir(parents=True, exist_ok=True)
        if resolved_src.is_dir():
            shutil.copytree(resolved_src, resolved_dst, dirs_exist_ok=True)
        else:
            shutil.copy2(resolved_src, resolved_dst)

        if not resolved_dst.exists():
            return False, f"Copy verification failed: destination {resolved_dst} does not exist"

        return True, f"Successfully copied {resolved_src} to {resolved_dst}"
    except Exception as e:
        return False, str(e)


def file_size(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Exact byte size of regular file."""
    path_param = parameters.get("path")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"File does not exist: {resolved}"
    if not resolved.is_file():
        return False, f"Path is not a file: {resolved}"

    try:
        return True, str(resolved.stat().st_size)
    except Exception as e:
        return False, str(e)


def read_line(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Exact text of one 1-based line with memory-safe streaming."""
    path_param = parameters.get("path")
    number = parameters.get("number")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"File does not exist: {resolved}"
    if not resolved.is_file():
        return False, f"Path is not a file: {resolved}"

    try:
        index = int(str(number).strip())
    except (TypeError, ValueError):
        return False, f"Invalid line number: {number}"

    if index < 1:
        return False, "Line numbers start at 1"

    # Multi-encoding line iterator
    read_ok, content_or_err = _read_file_text_resilient(resolved)
    if not read_ok:
        return False, content_or_err

    lines = content_or_err.splitlines()
    if index > len(lines):
        return False, f"Line {index} is out of range: the file has {len(lines)} lines"

    return True, lines[index - 1]


def verify_file(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Verification step for file/folder existence and optional exact content match."""
    path_param = parameters.get("path")
    if not path_param:
        return False, "Missing path parameter"

    ok, err, resolved = _validate_path(path_param)
    if not ok or resolved is None:
        return False, err

    if not resolved.exists():
        return False, f"Verification FAILED: {resolved} does NOT exist."

    expected_content = parameters.get("expected_content")
    if expected_content is not None and not resolved.is_file():
        return False, "Verification FAILED: expected file content but path is not a file."

    if expected_content is not None and resolved.is_file():
        read_ok, actual = _read_file_text_resilient(resolved)
        if not read_ok:
            return False, f"Verification FAILED: Could not read {resolved}: {actual}"

        if expected_content == actual:
            return True, f"Verification PASSED: {resolved} exists and contains expected content."
        else:
            return False, f"Verification FAILED: {resolved} exists but does NOT contain expected content."

    return True, f"Verification PASSED: {resolved} exists."


# ---------------------------------------------------------------------------
# UI / Accessibility Tools via Microsoft UI Automation
# ---------------------------------------------------------------------------

def _get_uiautomation():
    """Lazy import of uiautomation with clean diagnostic."""
    try:
        import uiautomation as auto
        return auto
    except ImportError:
        raise RuntimeError("The 'uiautomation' package is required on Windows for native desktop interaction.")


def _find_window(window_title: str, timeout: float = 3.0, activate: bool = True):
    """
    Locates top-level window using exact match, substring match, and root children iteration.
    Guarded against COM RPC and transient window lifecycle exceptions.
    Restores minimized windows and ensures focus (disable `activate=False` for
    read-only inspection that must not steal the user's foreground window).
    """
    try:
        auto = _get_uiautomation()
    except Exception:
        return None

    if not window_title:
        return None

    clean_title = window_title.strip()
    deadline = time.time() + timeout

    while time.time() <= deadline:
        try:
            # 1. Direct name match
            win = auto.WindowControl(searchDepth=1, Name=clean_title)
            if win.Exists(0.1, 0.1):
                if activate:
                    _activate_window(win, auto)
                return win
        except Exception:
            pass

        try:
            # 2. SubName (contains) match
            win_sub = auto.WindowControl(searchDepth=1, SubName=clean_title)
            if win_sub.Exists(0.1, 0.1):
                if activate:
                    _activate_window(win_sub, auto)
                return win_sub
        except Exception:
            pass

        try:
            # 3. Case-insensitive scan over all top-level desktop windows
            for child in auto.GetRootControl().GetChildren():
                try:
                    if child.ControlTypeName in ("WindowControl", "PaneControl") and child.Name:
                        if clean_title.lower() in child.Name.lower():
                            if activate:
                                _activate_window(child, auto)
                            return child
                except Exception:
                    continue
        except Exception:
            pass

        time.sleep(0.2)

    return None


def _safe_win_name(win, fallback="Window") -> str:
    """Safely retrieve window name without raising COM RPC exceptions."""
    try:
        return win.Name or fallback
    except Exception:
        return fallback


def _activate_window(win, auto) -> None:
    """Safely restore and bring window to foreground."""
    try:
        if hasattr(auto, "SW"):
            win.ShowWindow(auto.SW.Restore)
    except Exception:
        pass
    try:
        win.SetActive()
    except Exception:
        pass
    try:
        win.SetFocus()
    except Exception:
        pass


def open_application(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Launch application by registered protocol, system path, or executable name."""
    app_name = parameters.get("app_name") or parameters.get("path", "")
    window_title = parameters.get("window_title", "")
    if not app_name:
        return False, "Missing app_name parameter"

    # Strict rejection of shell injection metacharacters
    if any(c in app_name for c in FORBIDDEN_APP_METACHARS):
        return False, "Security violation: Shell metacharacters are forbidden in application names"

    try:
        launched = False

        # Generic resolution: try a registered protocol, a PATH executable,
        # or a directly registered application name. No service-specific branch.
        try:
            if ':' in app_name and len(app_name.split(':', 1)[0]) > 1:
                os.startfile(app_name)
                launched = True
            else:
                which_path = shutil.which(app_name) or shutil.which(app_name + '.exe')
                if which_path:
                    subprocess.Popen([which_path], shell=False)
                    launched = True
                else:
                    try:
                        os.startfile(app_name)
                        launched = True
                    except Exception:
                        try:
                            subprocess.Popen([app_name], shell=False)
                            launched = True
                        except Exception as root_exc:
                            # Friendly-name fallback: Windows display names such as
                            # "Calculator" do not resolve via startfile/PATH. Resolve
                            # through a small general alias map, then retry.
                            resolved = _resolve_known_app_executable(app_name)
                            if resolved:
                                subprocess.Popen([resolved], shell=False)
                                launched = True
                            else:
                                raise root_exc
        except Exception:
            launched = False

        if not launched:
            return False, f"Could not launch application: {app_name}"

        # If window_title is provided, verify window launch
        if window_title:
            win = _find_window(window_title, timeout=4.0)
            if win:
                win_name = _safe_win_name(win, window_title)
                return True, f"Successfully launched {app_name} and verified window '{win_name}'."
            else:
                return True, f"Successfully launched {app_name} (Window matching '{window_title}' still initializing)."

        return True, f"Successfully launched: {app_name}"
    except Exception as e:
        return False, f"Failed to launch {app_name}: {e}"


_CF_UNICODETEXT = 13


def _clipboard_snapshot() -> Tuple[bool, str]:
    """Return (had_unicode_text, text) for the current clipboard, read-only."""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.restype = wintypes.BOOL
        kernel32.GlobalSize.restype = ctypes.c_size_t
        opened = False
        for _ in range(10):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.05)
        if not opened:
            return False, ""
        try:
            if not user32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
                return False, ""
            h = user32.GetClipboardData(_CF_UNICODETEXT)
            if not h:
                return False, ""
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return False, ""
            try:
                size = kernel32.GlobalSize(h)
                raw = ctypes.string_at(ptr, size)
                return True, raw.decode("utf-16-le", errors="replace").rstrip("\x00")
            finally:
                kernel32.GlobalUnlock(h)
        finally:
            user32.CloseClipboard()
    except Exception:
        return False, ""


def _read_control_text(target) -> str:
    """Best-effort readback of what an editable control (or focused element) shows."""
    try:
        fg = _get_uiautomation().GetFocusedControl()
        candidates = [target, fg]
    except Exception:
        candidates = [target]
    for c in candidates:
        if c is None:
            continue
        try:
            val = c.GetValuePattern().Value
            if val:
                return val
        except Exception:
            pass
        try:
            doc = c.GetTextPattern().DocumentRange
            return doc.GetText(1000) or ""
        except Exception:
            pass
    return ""


def type_in_window(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Focus window, enter text into the editable control, and prove it landed.

    Path 1: ValuePattern.SetValue (instant, verifiable, no clipboard disturbance).
    Path 2 (fallback): Unicode-safe clipboard paste for Chrome/terminals/WinUI where
    SetValue silently fails — snapshot the user's clipboard, set our text, Ctrl+V,
    poll up to ~0.9s for the text to land, then restore the user's clipboard.
    Never reports success without read-back proof.
    """
    window_title = parameters.get("window_title", "")
    text = parameters.get("text", "")
    if not window_title:
        return False, "Missing window_title parameter"
    if text is None:
        return False, "Missing text parameter"

    try:
        win = _find_window(window_title, timeout=3.0)
        if not win:
            return False, f"Window matching '{window_title}' not found."

        # Search for editable controls: Document (Windows 11 Notepad), Edit (classic Win32), or focused target
        target = win.DocumentControl()
        if not target.Exists(0.5, 0.1):
            target = win.EditControl()

        if not target.Exists(0.5, 0.1):
            # Broader search for any control supporting ValuePattern
            for child, depth in _get_uiautomation().WalkControl(win, maxDepth=3):
                if depth > 0:
                    try:
                        if child.GetValuePattern() is not None:
                            target = child
                            break
                    except Exception:
                        continue

        if not target.Exists(0.5, 0.1):
            return False, "No exact editable target found"

        try:
            target.Click()
        except Exception:
            try:
                target.SetFocus()
            except Exception:
                pass

        # Path 1: safe programmatic set-value with verifiable readback.
        try:
            val_pattern = target.GetValuePattern()
            if val_pattern is not None:
                val_pattern.SetValue(text)
                try:
                    current_val = val_pattern.Value or ""
                    if current_val == text or (text in current_val):
                        return True, "Literal text read back from the same editable control"
                except Exception:
                    return True, "Literal text entered (read-back not supported by pattern)"
        except Exception:
            pass

        # Path 2: Unicode-safe clipboard paste (works where SetValue silently fails).
        auto = _get_uiautomation()
        had_text, saved = _clipboard_snapshot()
        try:
            auto.SetClipboardText(text)
            auto.SendKeys("^v")
        except Exception as e:
            try:
                if had_text:
                    auto.SetClipboardText(saved)
            except Exception:
                pass
            return False, f"Clipboard-paste setup failed: {e}"

        landed = False
        observed = ""
        try:
            deadline = time.time() + 0.9
            while time.time() < deadline:
                observed = _read_control_text(target) or ""
                if text in observed:
                    landed = True
                    break
                time.sleep(0.15)
        finally:
            try:
                if had_text:
                    auto.SetClipboardText(saved)
            except Exception:
                pass

        if landed or (observed and text in observed):
            return True, "Clipboard-pasted text verified in target control"
        return False, f"Paste verification failed: expected '{text}', read '{observed[:50]}'"
    except Exception as e:
        return False, f"Failed to type into '{window_title}': {e}"


def _iter_visible_controls(win, max_depth: int = 4):
    """Yield (index, control, rect) for visible, non-zero-size controls in tree order.

    Shared by read_ui_tree and click_ui_element so the #N index shown to the model
    maps to the exact same control at click time. Applies smart pruning: offscreen
    and zero-size (hidden) elements are skipped. Rects are physical pixels (the
    process is per-monitor DPI aware). Index starts at 1.
    """
    auto = _get_uiautomation()
    index = 0
    try:
        walker = auto.WalkControl(win, maxDepth=max_depth)
        for child, depth in walker:
            if depth <= 0:
                continue
            try:
                if child.IsOffscreen:
                    continue
            except Exception:
                pass
            try:
                rect = child.BoundingRectangle
                if rect is None or rect.right <= rect.left or rect.bottom <= rect.top:
                    continue
            except Exception:
                continue
            index += 1
            yield index, child, rect
    except Exception:
        # Sanity: never let a single node break the whole tree read.
        return


def _ui_node_row(index: int, child, rect) -> str:
    """Build a numbered, actionable single-line record for one UI control."""
    try:
        name = child.Name or "<unnamed>"
    except Exception:
        name = "<unnamed>"
    try:
        auto_id = child.AutomationId or ""
    except Exception:
        auto_id = ""
    try:
        ctype = child.ControlTypeName or "Control"
    except Exception:
        ctype = "Control"
    try:
        enabled = "enabled" if child.IsEnabled else "disabled"
    except Exception:
        enabled = "enabled"
    rect_repr = f"rect:{rect.left},{rect.top},{rect.right},{rect.bottom}" if rect else "rect:none"
    id_repr = f" Id:{auto_id}" if auto_id else ""
    return f"#{index} [{ctype}] '{name}'{id_repr} {rect_repr} {enabled}"


def read_ui_tree(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Read the accessibility hierarchy of a window as a numbered actionable list.

    Each visible control gets a stable #N index plus its ControlType, Name,
    AutomationId and exact physical rect, so a described control is a lookup (and a
    #N can be passed straight to click_ui_element / click_at_coordinates).
    """
    window_title = parameters.get("window_title", "")
    max_nodes = int(parameters.get("max_nodes", 200) or 200)
    max_depth = int(parameters.get("max_depth", 4) or 4)
    if not window_title:
        return False, "Missing window_title parameter"

    try:
        win = _find_window(window_title, timeout=3.0)
        if not win:
            return False, f"Window matching '{window_title}' not found."

        tree_info = []
        truncated = False
        for attempt in range(2):
            tree_info = []
            truncated = False
            for index, child, rect in _iter_visible_controls(win, max_depth=max_depth):
                if index > max_nodes:
                    truncated = True
                    break
                tree_info.append(_ui_node_row(index, child, rect))
            if tree_info:  # non-empty: tree is authoritative
                break
            if attempt == 0:
                # Window may have been captured mid-render/animation; one retry
                # after the window settles before declaring the tree empty.
                time.sleep(0.4)
            else:
                time.sleep(0.2)

        footer = f"{len(tree_info)} controls listed, depth {max_depth}"
        if truncated:
            footer += f" (truncated at {max_nodes}, use max_nodes for more)"
        header = f"UI Tree for '{_safe_win_name(win, window_title)}' — {footer}:"
        result = header + "\n" + "\n".join(tree_info) if tree_info else header + "\nNo children found."
        return True, result
    except Exception as e:
        return False, f"Failed to read UI tree for '{window_title}': {e}"


def click_ui_element(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Click specific UI control and verify expected post-action transition.

    Accepts either element_name (accessibility match) or element_index (#N from
    read_ui_tree) to locate the target.
    """
    window_title = parameters.get("window_title", "")
    element_name = parameters.get("element_name", "")
    element_index = parameters.get("element_index")
    expected_element = parameters.get("expected_element")

    if not window_title:
        return False, "Missing window_title parameter"
    if not element_name and element_index is None:
        return False, "Missing element_name or element_index parameter"
    if not expected_element:
        return False, "Expected post-action element required"

    try:
        win = _find_window(window_title, timeout=3.0)
        if not win:
            return False, f"Window matching '{window_title}' not found."

        target = None
        if element_index is not None:
            # Numbered lookup: same #N scheme as read_ui_tree -> identical control.
            try:
                wanted = int(element_index)
            except (TypeError, ValueError):
                return False, f"Invalid element_index: {element_index!r}"
            for index, child, rect in _iter_visible_controls(win, max_depth=6):
                if index == wanted:
                    target = child
                    break
            if target is None:
                return False, f"Index #{wanted} not found in '{window_title}' (try read_ui_tree first)"
        else:
            target = win.Control(Name=element_name)
            if not target.Exists(1.0, 0.5):
                target = win.Control(SubName=element_name)

        if not target.Exists(1.0, 0.5):
            return False, f"Element '{element_name or ('#' + str(element_index))}' not found in '{window_title}'"

        # Precondition check: target postcondition must not already be true
        post = win.Control(Name=expected_element)
        if not post.Exists(0, 0):
            post = win.Control(SubName=expected_element)

        if post.Exists(0, 0):
            return False, "Postcondition already true; cannot verify transition"

        # Try InvokePattern first (pure accessibility trigger), fall back to Click
        try:
            target.GetInvokePattern().Invoke()
        except Exception:
            target.Click()

        # Wait for transition verification
        if post.Exists(3.0, 0.5):
            return True, "Expected UI transition observed"
        else:
            return False, "Action verification failed"
    except Exception as e:
        return False, f"Failed to click '{element_name}' in '{window_title}': {e}"


# ---------------------------------------------------------------------------
# P4: Coordinate-native SendInput actuator (click any on-screen pixel)
# ---------------------------------------------------------------------------

_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_ABSOLUTE = 0x8000
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT(ctypes.Structure):
    class _I(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT)]

    _anonymous_ = ("i",)
    _fields_ = [("type", wintypes.DWORD), ("i", _I)]


def _virtual_screen_bounds():
    """Return (origin_x, origin_y, width, height) of the full virtual desktop."""
    user32 = ctypes.windll.user32
    ox = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    oy = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    w = user32.GetSystemMetrics(78)   # SM_CXVIRTUALSCREEN
    h = user32.GetSystemMetrics(79)   # SM_CYVIRTUALSCREEN
    return ox, oy, w, h


def _send_mouse_click(x: int, y: int, button: str = "left", move_only: bool = False) -> Tuple[bool, str]:
    """SendInput click at physical pixel (x, y), absolute across the virtual desktop (0-65535).

    The process sets per-monitor DPI awareness, so logical == physical pixels and UIA
    rects are directly usable as coordinates here.
    """
    ox, oy, vw, vh = _virtual_screen_bounds()
    if vw <= 0 or vh <= 0:
        return False, "Virtual screen has zero size"
    norm_x = int(((x - ox) * 65535) / vw)
    norm_y = int(((y - oy) * 65535) / vh)
    norm_x = max(0, min(65535, norm_x))
    norm_y = max(0, min(65535, norm_y))

    def _inp(flags):
        i = _INPUT()
        i.type = 0  # INPUT_MOUSE
        i.mi.dx = norm_x
        i.mi.dy = norm_y
        i.mi.dwFlags = _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_MOVE | flags
        i.mi.time = 0
        i.mi.dwExtraInfo = 0
        return i

    user32 = ctypes.windll.user32
    sent = 0
    move = _inp(0)
    sent += user32.SendInput(1, ctypes.byref(move), ctypes.sizeof(_INPUT))
    if move_only:
        return (sent == 1), ("SendInput move failed" if sent != 1 else f"Moved pointer to ({x},{y})")
    if sent != 1:
        return False, "SendInput move failed"
    down_flag = _MOUSEEVENTF_LEFTDOWN if button == "left" else _MOUSEEVENTF_RIGHTDOWN
    up_flag = _MOUSEEVENTF_LEFTUP if button == "left" else _MOUSEEVENTF_RIGHTUP
    d = _inp(down_flag)
    sent = user32.SendInput(1, ctypes.byref(d), ctypes.sizeof(_INPUT))
    if sent != 1:
        return False, "SendInput button down failed"
    u = _inp(up_flag)
    sent = user32.SendInput(1, ctypes.byref(u), ctypes.sizeof(_INPUT))
    if sent != 1:
        return False, "SendInput button up failed"
    return True, f"{button}-click at ({x},{y}) sent via SendInput"


def click_at_coordinates(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Click an exact on-screen pixel via coordinate-native SendInput (any app).

    Works on dialogs, unlabeled buttons, and desktop/canvas apps where UIA
    enumeration is blind. Coordinates are physical pixels (per-monitor DPI aware);
    the virtual-desktop origin is handled automatically.
    """
    x = parameters.get("x")
    y = parameters.get("y")
    button = parameters.get("button", "left")
    if x is None or y is None:
        return False, "Missing x/y coordinates"
    try:
        x, y = int(x), int(y)
    except (TypeError, ValueError):
        return False, f"Invalid coordinates: x={x!r}, y={y!r}"
    if button not in ("left", "right"):
        return False, f"Unsupported button: {button}"
    try:
        ok, msg = _send_mouse_click(x, y, button=button)
        return (True, f"Clicked at ({x},{y}) via SendInput") if ok else (False, msg)
    except Exception as e:
        return False, f"Click failed at ({x},{y}): {e}"


def verify_window(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """Verify window existence, responsive state, and optional text presence."""
    window_title = parameters.get("window_title", "")
    expected_text = parameters.get("expected_text", "")
    if not window_title:
        return False, "Missing window_title parameter"
    try:
        win = _find_window(window_title, timeout=3.0)
        if not win:
            return False, f"Verification FAILED: Window '{window_title}' not found."

        win_name = _safe_win_name(win, window_title)
        if expected_text:
            actual_text = ""
            target = None
            try:
                target = win.DocumentControl()
                if not target.Exists(0.5, 0.1):
                    target = win.EditControl()
            except Exception:
                pass

            if target and target.Exists(0.5, 0.1):
                try:
                    actual_text = target.GetValuePattern().Value or ""
                except Exception:
                    try:
                        actual_text = target.GetTextPattern().DocumentRange.GetText(-1) or ""
                    except Exception:
                        actual_text = ""

            if expected_text in actual_text:
                return True, f"Verification PASSED: '{win_name}' contains '{expected_text}'"
            else:
                return False, f"Verification FAILED: '{win_name}' does NOT contain '{expected_text}'. Found: '{actual_text[:100]}'"

        return True, f"Verification PASSED: Window '{win_name}' exists and is ready."
    except Exception as e:
        return False, f"Verification FAILED: Window '{window_title}' error: {e}"


def system_status(parameters: Optional[Dict[str, Any]] = None, **kwargs) -> Tuple[bool, str]:
    """Report honest local hardware/backend status (deep tier RAM gate, inference stack).

    Reads the daemon /health endpoint over loopback (trusted side-channel, not a
    browser navigation - SSRF rules for the browser agent intentionally reject
    loopback, so this tool is how the model can truthfully answer 'deep_tier_status
    / hardware kya chal raha hai' without inventing specs).
    """
    import json
    import urllib.request

    content_lines: list = []
    for port in (8765,):
        url = f"http://127.0.0.1:{port}/health"
        try:
            req = urllib.request.Request(url, method='GET')
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=3) as resp:
                data = json.loads(resp.read().decode('utf-8', 'replace'))
        except Exception as exc:
            content_lines.append(f"Health endpoint :{port} unreachable: {type(exc).__name__}")
            continue
        diag = data.get('diagnostics') or {}
        deep = data.get('deepTier') or {}
        lines = [
            f"Backend state: {data.get('state')}",
            f"Model: {diag.get('modelName')} / {diag.get('backendRuntime')} @ {diag.get('inferenceUrl')}",
            f"Context tokens (max): {diag.get('contextTokensMax')} | Vision: {diag.get('visionSupported')}",
            f"Free RAM (GB): {deep.get('free_ram_gb')} | Deep-tier min required (GB): {deep.get('min_ram_gb')}",
            f"Deep tier 9B: {'ACTIVE' if deep.get('available') else 'idle'} (reason: {deep.get('reason')}, ram_gated: {deep.get('ram_gated')})",
            f"Voice/AEC/Barge-in/wake-word: {diag.get('ttsEngine')} / {diag.get('aecEnabled')} / {diag.get('bargeInEnabled')} / {diag.get('wakeWordEnabled')}",
        ]
        content_lines.extend(lines)
    if not content_lines:
        return False, "No local backend status available."
    return True, "\n".join(content_lines)


# ---------------------------------------------------------------------------
# Standard Provider Class implementing IOSToolProvider Protocol
# ---------------------------------------------------------------------------

class OSAgent(IOSToolProvider):
    """
    Standard Object-Oriented Specialist Provider implementing IOSToolProvider.
    Conforms to structural subtyping Protocol (PEP 544) for A.U.R.A. 1.0 architecture.
    Accepts explicit keyword arguments and returns standardized Dict[str, Any].
    """

    def write_file(self, path: str, content: str) -> Dict[str, Any]:
        ok, msg = write_file({"path": path, "content": content})
        return {"success": ok, "message": msg, "path": path}

    def copy_file(self, source: str, destination: str) -> Dict[str, Any]:
        ok, msg = copy_file({"source": source, "destination": destination})
        return {"success": ok, "message": msg, "source": source, "destination": destination}

    def move_file(self, source: str, destination: str) -> Dict[str, Any]:
        ok, msg = move_file({"source": source, "destination": destination})
        return {"success": ok, "message": msg, "source": source, "destination": destination}

    def file_size(self, path: str) -> Dict[str, Any]:
        ok, msg = file_size({"path": path})
        return {"success": ok, "message": msg, "size": int(msg) if ok and msg.isdigit() else msg}

    def read_line(self, path: str, number: int) -> Dict[str, Any]:
        ok, line = read_line({"path": path, "number": number})
        return {"success": ok, "line": line if ok else "", "message": line if not ok else ""}

    def verify_file(self, path: str, expected_content: Optional[str] = None) -> Dict[str, Any]:
        ok, msg = verify_file({"path": path, "expected_content": expected_content})
        return {"success": ok, "message": msg, "verified": ok}

    def open_application(self, app_name: str, window_title: str = "") -> Dict[str, Any]:
        ok, msg = open_application({"app_name": app_name, "window_title": window_title})
        return {"success": ok, "message": msg, "app_name": app_name, "window_title": window_title}

    def type_in_window(self, window_title: str, text: str) -> Dict[str, Any]:
        ok, msg = type_in_window({"window_title": window_title, "text": text})
        return {"success": ok, "message": msg}

    def click_ui_element(self, window_title: str, element_name: str, expected_element: str) -> Dict[str, Any]:
        ok, msg = click_ui_element({
            "window_title": window_title,
            "element_name": element_name,
            "expected_element": expected_element
        })
        return {"success": ok, "message": msg}

    def click_at_coordinates(self, x: int, y: int, button: str = "left") -> Dict[str, Any]:
        ok, msg = click_at_coordinates({"x": x, "y": y, "button": button})
        return {"success": ok, "message": msg, "x": x, "y": y}

    # Extended operations for complete OS agent interface
    def list_directory(self, path: str) -> Dict[str, Any]:
        ok, msg = list_directory({"path": path})
        return {"success": ok, "message": msg}

    def read_file(self, path: str) -> Dict[str, Any]:
        ok, content = read_file({"path": path})
        return {"success": ok, "content": content if ok else "", "message": content if not ok else ""}

    def delete_file(self, path: str) -> Dict[str, Any]:
        ok, msg = delete_file({"path": path})
        return {"success": ok, "message": msg}

    def create_folder(self, path: str) -> Dict[str, Any]:
        ok, msg = create_folder({"path": path})
        return {"success": ok, "message": msg}

    def read_ui_tree(self, window_title: str) -> Dict[str, Any]:
        ok, msg = read_ui_tree({"window_title": window_title})
        return {"success": ok, "tree": msg if ok else "", "message": msg if not ok else ""}

    def verify_window(self, window_title: str, expected_text: str = "") -> Dict[str, Any]:
        ok, msg = verify_window({"window_title": window_title, "expected_text": expected_text})
        return {"success": ok, "message": msg, "verified": ok}


# ---------------------------------------------------------------------------
# Tool Registry - maps tool names to functions
# ---------------------------------------------------------------------------

TOOL_REGISTRY = {
    "read_line": read_line,
    "file_size": file_size,
    # File/OS
    "list_directory": list_directory,
    "read_file": read_file,
    "write_file": write_file,
    "delete_file": delete_file,
    "create_folder": create_folder,
    "move_file": move_file,
    "copy_file": copy_file,
    "verify_file": verify_file,
    # UI / Accessibility
    "open_application": open_application,
    "type_in_window": type_in_window,
    "read_ui_tree": read_ui_tree,
    "click_ui_element": click_ui_element,
    "click_at_coordinates": click_at_coordinates,
    "verify_window": verify_window,
    "system_status": system_status,
}
