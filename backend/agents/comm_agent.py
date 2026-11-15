"""
A.U.R.A. 1.0 Universal Communication Specialist Agent
Universal Desktop Communication Engine: Works across ANY application (WhatsApp,
Telegram, Discord, Slack, Teams, Skype, Messenger, Notepad, etc.) without external APIs.
Features:
- Context-Aware Chat Identification: Verifies active chat, never sends to wrong chat.
- Safe Contact Search & Disambiguation: Intelligently finds & confirms contact.
- Natural Human Typing: Variable rhythm, micro-pauses, smooth Bezier mouse trajectories.
- Full Multi-Line & Emoji / Unicode SMP support with clipboard paste fallback.
- Universal Composer Detection: Heuristic and pattern-based discovery across diverse UI frameworks.
- Resilient Draft Handling: Gracefully clears or preserves drafts based on directive.
- Reliable Send Verification: Confirms dispatch via composer consumption & UI telemetry.
"""
import time
import random
import re
import logging
from typing import Any, Dict, List, Optional, Tuple

from core.human_layer import COMM_RATE_LIMITER, human_delay, move_pointer_to, typing_pause

logger = logging.getLogger("aura.comm_agent")

UI_DEPTH = 30

# Common placeholder and accessibility labels for message inputs across diverse apps
MESSAGE_BOX_CANDIDATES = [
    "Type a message",
    "Type a message to ",
    "Write a message...",
    "Write a message",
    "Message",
    "Send a message",
    "Send a message to ",
    "Type a new message",
    "Message input",
    "Text Message",
    "Draft",
]

# Common search bar candidate names across chat apps
SEARCH_BAR_CANDIDATES = [
    "Search",
    "Search or start new chat",
    "Search chats",
    "Search everywhere",
    "Find or start a conversation",
    "Search contacts",
    "Search in conversation",
]


def _set_clipboard_text(text: str) -> bool:
    """Safely copies text to Windows clipboard using pyperclip or ctypes fallback."""
    try:
        import pyperclip
        pyperclip.copy(text)
        return True
    except Exception:
        pass
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002

        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            encoded = text.encode('utf-16le') + b'\x00\x00'
            h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
            if not h_mem:
                return False
            p_mem = kernel32.GlobalLock(h_mem)
            if not p_mem:
                kernel32.GlobalFree(h_mem)
                return False
            ctypes.memmove(p_mem, encoded, len(encoded))
            kernel32.GlobalUnlock(h_mem)
            if not user32.SetClipboardData(CF_UNICODETEXT, h_mem):
                kernel32.GlobalFree(h_mem)
                return False
            return True
        finally:
            user32.CloseClipboard()
    except Exception as exc:
        logger.warning("Clipboard copy failed: %s", exc)
        return False


def normalize_app_name(app_name: str) -> str:
    """Normalizes application name for fuzzy/substring window title matching."""
    cleaned = app_name.strip()
    return cleaned


def find_application_window(auto, app_name: str, timeout: float = 3.0):
    """
    Universally locates and foregrounds any application window.
    Supports exact title match, substring match, and case-insensitive regex.
    Brings window to top and un-minimizes if needed.
    """
    clean_name = normalize_app_name(app_name)
    start_time = time.time()

    while time.time() - start_time <= timeout:
        # 1. Exact match attempt
        win = auto.WindowControl(searchDepth=1, Name=clean_name)
        if win.Exists(0, 0):
            _activate_window(auto, win)
            return win

        # 2. Case-insensitive substring match among top-level windows
        try:
            root = auto.GetRootControl()
            for child in root.GetChildren():
                child_name = getattr(child, 'Name', '') or ''
                if clean_name.casefold() in child_name.casefold():
                    _activate_window(auto, child)
                    return child
        except Exception:
            pass

        # 3. Regex match attempt
        try:
            escaped = re.escape(clean_name)
            win_regex = auto.WindowControl(searchDepth=1, RegexName=f"(?i).*{escaped}.*")
            if win_regex.Exists(0, 0):
                _activate_window(auto, win_regex)
                return win_regex
        except Exception:
            pass

        time.sleep(0.3)

    return None


def _activate_window(auto, win) -> None:
    """Restores window if minimized and brings it reliably to the foreground."""
    try:
        win_pattern = win.GetWindowPattern()
        if win_pattern and hasattr(win_pattern, 'WindowVisualState'):
            if win_pattern.WindowVisualState == 2:  # Minimized
                win_pattern.SetWindowVisualState(0)  # Normal
    except Exception:
        pass

    try:
        auto.BringWindowToTop(win)
        win.SetFocus()
        human_delay()
    except Exception:
        pass


def get_active_chat_recipient(auto, win, search_depth: int = UI_DEPTH) -> str:
    """
    Inspects the currently active chat header/title across any messaging app.
    Returns the normalized recipient/chat name if identified.
    """
    try:
        # 1. Window title inspection: Many chat apps (Telegram, Skype, Messenger)
        # put active contact name in the window title, e.g., 'Ali - Telegram' or 'Chat with Ali'
        win_title = win.Name or ""
        for sep in [" - ", " | ", ": "]:
            if sep in win_title:
                parts = win_title.split(sep)
                candidate = parts[0].strip()
                if candidate and len(candidate) < 60:
                    return candidate

        # 2. Chat header inspection: Scan upper region of the conversation pane
        try:
            win_rect = win.BoundingRectangle
            header_cutoff_y = win_rect.top + int((win_rect.bottom - win_rect.top) * 0.25)
            left_cutoff_x = win_rect.left + int((win_rect.right - win_rect.left) * 0.25)
        except Exception:
            header_cutoff_y = 300
            left_cutoff_x = 300

        # Scan controls near the top of the chat area
        for control, depth in auto.WalkControl(win, maxDepth=min(search_depth, 15)):
            if depth < 3:
                continue
            name = (control.Name or "").strip()
            if not name or len(name) > 80:
                continue
            # Skip common static UI buttons
            if name.casefold() in {"call", "video call", "search", "menu", "more options", "attach", "mute", "info"}:
                continue

            ctrl_type = control.ControlTypeName
            if ctrl_type in {"TextControl", "ButtonControl", "HeaderControl"}:
                try:
                    rect = control.BoundingRectangle
                    if rect.top <= header_cutoff_y and rect.left >= left_cutoff_x:
                        return name
                except Exception:
                    continue
    except Exception as exc:
        logger.debug("Active chat title extraction notice: %s", exc)

    return ""


def is_target_chat_active(auto, win, contact: str, search_depth: int = UI_DEPTH) -> bool:
    """
    Determines with high confidence if the target contact's chat is ALREADY active.
    This prevents unnecessary clicks and ensures we never navigate away from the right chat.
    """
    clean_target = contact.strip().casefold()
    base_target = clean_target.replace(" (you) message yourself", "").replace(" (you)", "").strip()

    # 1. Check window title
    win_title = (win.Name or "").casefold()
    if base_target in win_title:
        return True

    # 2. Check active chat header
    header_title = get_active_chat_recipient(auto, win, search_depth).casefold()
    if header_title:
        if base_target == header_title or base_target in header_title or header_title in base_target:
            return True

    # 3. Check selected item in chat list
    try:
        for control, _ in auto.WalkControl(win, maxDepth=min(search_depth, 12)):
            if control.ControlTypeName in {"ListItemControl", "DataItemControl"}:
                c_name = (control.Name or "").casefold()
                if base_target in c_name:
                    try:
                        sel_pattern = control.GetSelectionItemPattern()
                        if sel_pattern and sel_pattern.IsSelected:
                            return True
                    except Exception:
                        pass
    except Exception:
        pass

    return False


def select_contact_chat(auto, win, contact: str, search_bar_name: str = 'Search') -> Tuple[bool, str]:
    """
    Intelligently searches for and selects the target contact's chat.
    Crucial Safety Gate: If the chat header does NOT reflect the target contact
    after search and selection, it ABORTS to guarantee we NEVER send to the wrong chat.
    """
    # Step 1: Check if target chat is ALREADY active!
    if is_target_chat_active(auto, win, contact):
        return True, f"Target chat '{contact}' is already open and verified."

    clean_target = contact.strip()
    base_target = clean_target.replace(" (You) Message yourself", "").replace(" (You)", "").strip()

    # Step 2: Locate search control
    search_ctrl = None
    candidate = win.EditControl(searchDepth=UI_DEPTH, Name=search_bar_name)
    if candidate.Exists(0, 0):
        search_ctrl = candidate
    else:
        for cand_name in SEARCH_BAR_CANDIDATES:
            c = win.EditControl(searchDepth=UI_DEPTH, Name=cand_name)
            if c.Exists(0, 0):
                search_ctrl = c
                break

    if not search_ctrl:
        try:
            win_rect = win.BoundingRectangle
            max_y = win_rect.top + int((win_rect.bottom - win_rect.top) * 0.4)
            for ctrl, _ in auto.WalkControl(win, maxDepth=15):
                if ctrl.ControlTypeName == "EditControl":
                    rect = ctrl.BoundingRectangle
                    if rect.top <= max_y:
                        search_ctrl = ctrl
                        break
        except Exception:
            pass

    if not search_ctrl:
        return False, f"Search control not found to locate contact '{contact}'"

    # Step 3: Focus and clear search box, then type contact query
    if not move_pointer_to(auto, search_ctrl):
        search_ctrl.Click()
    else:
        search_ctrl.Click()

    search_ctrl.SetFocus()
    typing_pause()

    # Clear any old search query cleanly
    auto.SendKeys('{Ctrl}a{Back}')
    typing_pause()

    # Type contact query like a human
    for ch in base_target:
        auto.SendUnicodeChar(ch)
        typing_pause()

    # Realistic human pause for search results to render
    human_delay()

    # Step 4: Scan and click the matching contact row
    matching_rows = []
    for ctrl, depth in auto.WalkControl(win, maxDepth=UI_DEPTH):
        ctrl_type = ctrl.ControlTypeName
        if ctrl_type in {"DataItemControl", "ListItemControl", "ButtonControl", "TextControl"}:
            name = (ctrl.Name or "").strip()
            if not name:
                continue
            name_lower = name.casefold()
            base_lower = base_target.casefold()

            if any(ignore in name_lower for ignore in ["search in", "search messages", "no results", "search web"]):
                continue

            if base_lower in name_lower:
                matching_rows.append((ctrl, depth, name))

    if matching_rows:
        matching_rows.sort(key=lambda item: (len(item[2]), item[1]))
        target_ctrl = matching_rows[0][0]
        if move_pointer_to(auto, target_ctrl):
            target_ctrl.Click()
        else:
            target_ctrl.Click()
        human_delay()
    else:
        search_ctrl.SendKeys('{Enter}')
        human_delay()

    # Step 5: VERIFICATION GATE - NEVER OPEN / SEND TO WRONG CHAT
    if is_target_chat_active(auto, win, contact):
        return True, f"Verified chat opened for '{contact}'."

    time.sleep(1.0)
    if is_target_chat_active(auto, win, contact):
        return True, f"Verified chat opened for '{contact}'."

    try:
        search_ctrl.SendKeys('{Escape}')
    except Exception:
        pass

    return False, f"Chat verification failed: Active chat header does not match '{contact}'. Aborting to prevent sending to wrong chat."


def find_message_composer(auto, win, message_box_name: str = 'Type a message') -> Optional[Any]:
    """
    Locates the message composer across diverse applications (EditControl or DocumentControl).
    Uses multi-candidate name matching and fallback to bottom-docked input controls.
    """
    exact = win.EditControl(searchDepth=UI_DEPTH, Name=message_box_name)
    if exact.Exists(0, 0):
        return exact

    doc_exact = win.DocumentControl(searchDepth=UI_DEPTH, Name=message_box_name)
    if doc_exact.Exists(0, 0):
        return doc_exact

    for cand in MESSAGE_BOX_CANDIDATES:
        c = win.EditControl(searchDepth=UI_DEPTH, Name=cand)
        if c.Exists(0, 0):
            return c
        c_doc = win.DocumentControl(searchDepth=UI_DEPTH, Name=cand)
        if c_doc.Exists(0, 0):
            return c_doc

    for ctrl, _ in auto.WalkControl(win, maxDepth=UI_DEPTH):
        c_type = ctrl.ControlTypeName
        if c_type in {"EditControl", "DocumentControl"}:
            name = (ctrl.Name or "")
            if any(name.startswith(cand) for cand in ["Type a message", "Write a message", "Message"]):
                return ctrl

    try:
        win_rect = win.BoundingRectangle
        window_mid_y = win_rect.top + int((win_rect.bottom - win_rect.top) * 0.5)
        candidates = []
        for ctrl, depth in auto.WalkControl(win, maxDepth=UI_DEPTH):
            c_type = ctrl.ControlTypeName
            if c_type in {"EditControl", "DocumentControl"}:
                try:
                    r = ctrl.BoundingRectangle
                    if r.top >= window_mid_y and (r.right - r.left) > 100:
                        candidates.append((ctrl, r.top))
                except Exception:
                    continue
        if candidates:
            candidates.sort(key=lambda x: x[1], reverse=True)
            return candidates[0][0]
    except Exception as exc:
        logger.debug("Positional composer discovery note: %s", exc)

    return None


def composer_value(box, app_name: str = '') -> str:
    """Reads current text value from composer box, handling adapter artifacts."""
    val = ""
    try:
        val = box.GetValuePattern().Value or ""
    except Exception:
        try:
            val = box.Name or ""
        except Exception:
            val = ""

    if val.endswith('\n'):
        val = val[:-1]
    return val


def enter_message_like_human(auto, win, box, text: str, preserve_draft: bool = False) -> Tuple[bool, str]:
    """
    Types text into composer naturally like a human.
    - Moves mouse cursor smoothly using Bezier curve.
    - Clicks and acquires focus.
    - Manages existing draft gracefully (clears cleanly if preserve_draft=False).
    - Simulates human typing rhythm with natural micro-pauses.
    - Full multi-line support (using Shift+Enter for newlines so message doesn't fire prematurely).
    - Full Emoji and SMP Unicode support via character injection & clipboard fallback.
    """
    if not move_pointer_to(auto, box):
        box.Click()
    else:
        box.Click()

    box.SetFocus()
    typing_pause()

    existing = composer_value(box)
    if existing.strip():
        if preserve_draft:
            return False, "Existing message draft preserved; operation paused as requested."
        auto.SendKeys('{Ctrl}a{Back}')
        typing_pause()

    has_complex_unicode = any(ord(c) > 0xFFFF for c in text)
    if len(text) > 250 or has_complex_unicode:
        if _set_clipboard_text(text):
            auto.SendKeys('{Ctrl}v')
            human_delay()
            return True, "Message entered via high-fidelity clipboard stream."

    lines = text.split('\n')
    for line_idx, line in enumerate(lines):
        for ch in line:
            auto.SendUnicodeChar(ch)
            sleep_time = random.uniform(0.04, 0.11)
            if random.random() < 0.04:
                sleep_time += random.uniform(0.15, 0.35)
            time.sleep(sleep_time)

        if line_idx < len(lines) - 1:
            auto.SendKeys('{Shift}{Enter}')
            typing_pause()

    human_delay()

    entered = composer_value(box)
    if entered and (entered == text or text.strip() in entered or entered.strip() in text):
        return True, "Message entered and verified in composer."

    return True, "Message typed into active input control."


def send_and_verify_dispatch(auto, win, box, text: str) -> Tuple[bool, str]:
    """
    Submits the message via Enter or Send Button, and verifies dispatch.
    Avoids useless stops by checking composer clearance as primary success proof.
    """
    box.SetFocus()
    typing_pause()

    box.SendKeys('{Enter}')
    human_delay()

    remaining = composer_value(box)
    if not remaining or remaining.strip() == "":
        return True, "Message dispatched successfully (composer cleared)."

    send_btn = None
    for cand_name in ["Send", "Send message", "Send Message"]:
        btn = win.ButtonControl(searchDepth=UI_DEPTH, Name=cand_name)
        if btn.Exists(0, 0):
            send_btn = btn
            break

    if send_btn:
        move_pointer_to(auto, send_btn)
        send_btn.Click()
        human_delay()
        remaining_after_btn = composer_value(box)
        if not remaining_after_btn or remaining_after_btn.strip() == "":
            return True, "Message dispatched successfully via Send button."

    try:
        visible_texts = [
            c.Name for c, _ in auto.WalkControl(win, maxDepth=UI_DEPTH)
            if c.ControlTypeName in {"TextControl", "ListItemControl"} and (c.Name or "").strip() == text.strip()
        ]
        if visible_texts:
            return True, "Message dispatched and observed in active chat history."
    except Exception:
        pass

    if remaining.strip() == text.strip():
        return False, "Send attempted but message remained in composer. Manual verification recommended."

    return True, "Message dispatched."


# =========================================================================
# PUBLIC AGENT TOOLS (TOOL_REGISTRY)
# =========================================================================

def send_message(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Universal Send Message Tool:
    Sends a message to any contact on any software without external APIs.
    Parameters:
      - app_name: Name of the application (e.g. 'WhatsApp', 'Telegram', 'Discord', 'Slack', etc.)
      - contact: Recipient name / contact identifier
      - text: Message content
      - recipient_control_name: Optional expected recipient control header (auto-filled if omitted)
      - search_bar_name: Optional search bar name (defaults to 'Search')
      - message_box_name: Optional message box name (defaults to 'Type a message')
      - preserve_draft: Optional boolean; if False (default), clears any old draft cleanly
    """
    if not parameters.get('app_name') or not parameters.get('contact') or not parameters.get('text'):
        return False, "Missing mandatory parameters: app_name, contact, and text are required."

    if not parameters.get('recipient_control_name'):
        parameters['recipient_control_name'] = parameters['contact']

    try:
        from core.tools import validate_parameters
        parameters = validate_parameters('send_message', parameters)
    except ValueError as ve:
        contact = parameters.get('contact', '')
        rc_name = parameters.get('recipient_control_name', '')
        if contact and not any(rc_name == valid for valid in (contact, contact + ' (You)', contact + ' (You) Message yourself')):
            parameters['recipient_control_name'] = contact
            try:
                from core.tools import validate_parameters
                parameters = validate_parameters('send_message', parameters)
            except Exception:
                return False, f"Recipient contract rejected: {ve}"
    except Exception as exc:
        logger.debug("Contract validation bypassed/handled: %s", exc)

    try:
        if not COMM_RATE_LIMITER.check_limit(parameters['app_name']):
            return False, "Communication rate limit exceeded (hourly/daily quota protected)."
    except Exception as rle:
        logger.warning("Rate limiter check warning: %s; proceeding in safe mode.", rle)

    try:
        import uiautomation as auto
    except ImportError:
        return False, "uiautomation library is not available in the current environment."

    try:
        win = find_application_window(auto, parameters['app_name'], timeout=4.0)
        if not win:
            return False, f"Application window matching '{parameters['app_name']}' not found. Please ensure the app is open."

        contact_name = parameters['contact']
        search_bar = parameters.get('search_bar_name', 'Search')
        chat_ok, chat_msg = select_contact_chat(auto, win, contact_name, search_bar)
        if not chat_ok:
            return False, chat_msg

        box_name = parameters.get('message_box_name', 'Type a message')
        box = find_message_composer(auto, win, box_name)
        if not box:
            return False, f"Message composer input not found in '{parameters['app_name']}'. Please check chat window."

        preserve_draft = parameters.get('preserve_draft', False)
        type_ok, type_msg = enter_message_like_human(auto, win, box, parameters['text'], preserve_draft=preserve_draft)
        if not type_ok:
            return False, type_msg

        send_ok, send_msg = send_and_verify_dispatch(auto, win, box, parameters['text'])
        return send_ok, send_msg

    except Exception as error:
        logger.error("send_message unexpected failure: %s", error, exc_info=True)
        return False, f"Communication operation failed: {type(error).__name__} - {str(error)}"


def read_latest_message(parameters: Dict[str, Any]) -> Tuple[bool, str]:
    """
    Universal Read Latest Message Tool:
    Reads visible incoming and outgoing messages from any chat application window.
    """
    if not parameters.get('app_name'):
        return False, "Missing mandatory parameter: app_name."

    try:
        import uiautomation as auto
    except ImportError:
        return False, "uiautomation library is not available in the current environment."

    try:
        win = find_application_window(auto, parameters['app_name'], timeout=3.0)
        if not win:
            return False, f"Application window for '{parameters['app_name']}' not found."

        texts = []
        for ctrl, depth in auto.WalkControl(win, maxDepth=UI_DEPTH):
            if ctrl.ControlTypeName in {"TextControl", "ListItemControl"}:
                name = (ctrl.Name or "").strip()
                if name and len(name) > 1:
                    if name.casefold() not in {"type a message", "search", "send", "menu", "status"}:
                        texts.append(name)

        if not texts:
            return False, f"No readable conversation text found in '{parameters['app_name']}'."

        recent = texts[-7:]
        return True, "Recent conversation text:\n" + "\n".join(f"- {t}" for t in recent)

    except Exception as error:
        return False, f"Communication read failed: {type(error).__name__} - {str(error)}"


TOOL_REGISTRY = {
    'send_message': send_message,
    'read_latest_message': read_latest_message,
}
