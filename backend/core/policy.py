"""Deterministic risk decisions. Model-supplied risk never authorizes execution."""
import functools
import hashlib
import json
import ntpath
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

try:
    from core.tools import TOOLS as SYSTEM_TOOLS
    TOOLS = dict(SYSTEM_TOOLS)
except ImportError:
    TOOLS = {}

# Canonical tool catalog ensuring decoupled standalone policy evaluation
CANONICAL_TOOLS = {
    'list_directory', 'read_file', 'delete_file', 'create_folder',
    'write_file', 'copy_file', 'move_file', 'file_size',
    'read_line', 'verify_file', 'open_application', 'type_in_window',
    'read_ui_tree', 'click_ui_element', 'verify_window',
    'click_at_coordinates',
    'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll',
    'web_search', 'get_accessibility_snapshot',
    'dismiss_consent_overlay',
    'open_browser', 'research_web', 'fetch_source',
    'send_message', 'read_latest_message', 'send_web_message',
    'search_files_by_name', 'search_files_by_content',
    'vision_locate_element', 'capture_screenshot',
    'add_reminder', 'list_reminders', 'cancel_reminder',
    'run_system_command', 'overwrite_file',
    'system_status'
}
for tool in CANONICAL_TOOLS:
    if tool not in TOOLS:
        TOOLS[tool] = None

WORKSPACE = Path(__file__).resolve().parent.parent
PATH_FIELDS = ('path', 'source', 'destination', 'directory', 'output_path')

# Purely read-only inspection tools: evaluate to LOW or MEDIUM risk on normal disk paths and user directories
READ_ONLY_TOOLS = {
    'read_file', 'read_line', 'list_directory', 'file_size',
    'search_files_by_name', 'search_files_by_content',
    'verify_file', 'verify_window', 'read_ui_tree',
    'navigate_and_read', 'web_search', 'get_accessibility_snapshot',
    'research_web',
    'read_latest_message', 'vision_locate_element',
    'list_reminders', 'system_status',
}

# State-mutating / external-action tools strictly require HITL authorization.
# IMPORTANT (product decision per user requirement): opening a browser or app,
# browsing, clicking inside a page, filling a form, or sending a message in a
# messaging app are NORMAL, expected desktop-agent actions — NOT destructive.
# They must run directly so the software gives the user ease, not friction.
# Only genuinely destructive/irreversible/system-op actions stay HIGH risk.
HIGH_TOOLS = {
    'delete_file', 'overwrite_file', 'move_file',
    'run_system_command',
    'capture_screenshot',  # potentially records the screen; keep gated
    'send_message', 'send_web_message',  # strict recipient confirmation required
}
# Communicating read-only inspection, browsing and app-launch tools are
# reversible, non-destructive operator actions: they proceed directly.
LOW_TOOLS = {
    'open_application', 'open_browser', 'open_url',
    'type_in_window', 'click_ui_element', 'click_at_coordinates', 'verify_window',
    'browser_click', 'browser_fill', 'browser_scroll', 'focus_browser_tab',
    'read_latest_message',
    'add_reminder', 'cancel_reminder',
}

DANGEROUS_EXTENSIONS = ('.py', '.pyw', '.ps1', '.bat', '.cmd', '.exe', '.dll', '.pyd')

# Sensitive targets that MUST escalate even read-only tools to HIGH risk
SENSITIVE_CREDENTIAL_TOKENS = (
    '.keys', '.ssh', '.git', '.aura-private', 'aura_memory.db', 'aura_chroma',
    'password', 'passwords', 'secret', 'credential', 'id_rsa', 'token',
    'api_key', '.env', 'system32'
)

@functools.lru_cache(maxsize=4096)
def normalized_path(value):
    """Resolve links/junctions on native Windows host, then normalize spelling. Cached for sub-microsecond latency."""
    if not value:
        return ''
    return ntpath.normcase(ntpath.normpath(os.path.realpath(os.path.abspath(str(value)))))

def is_scratch_path(value):
    """Checks if path is within designated scratch workspace.

    Uses a resolved, normalized containment test (is_relative_to) instead of a
    string substring match, so a directory that merely *contains* the token
    "scratch" (e.g. C:/data/scratchpad or a sibling like scratch-prod) is never
    mistaken for AURA's own scratch workspace. The scratch root is the repo
    root's scratch/ directory (policy.py lives in backend/core/, two levels
    below backend and three below the repo root).
    """
    if not value:
        return False
    repo_root = Path(__file__).resolve().parent.parent.parent
    scratch_root = (repo_root / 'scratch').resolve()
    try:
        path = Path(os.path.realpath(os.path.abspath(str(value))))
        return path == scratch_root or path.is_relative_to(scratch_root)
    except (ValueError, OSError):
        pass
    norm = normalized_path(str(value)).replace('\\', '/').lower()
    return norm.endswith('/scratch')

def is_sensitive_target(value):
    """
    Checks if a target path or query explicitly references sensitive credentials,
    secrets, private keys, or critical OS system files (.ssh, id_rsa, .keys, .aura-private,
    passwords, .env, System32, SAM).
    """
    if not value:
        return False
    val_str = str(value).strip()
    drive, rest = ntpath.splitdrive(val_str)
    if ':' in rest:
        return True  # Windows alternate data streams (ADS) protection
    tokens = val_str.replace('\\', '/').lower()
    if any(t in tokens for t in SENSITIVE_CREDENTIAL_TOKENS):
        return True
    parts = tokens.split('/')
    if 'sam' in parts or tokens.endswith('/sam') or tokens.endswith('config/sam'):
        return True
    return False

def sensitive_path(value, workspace=None):
    """
    Evaluates whether a path is sensitive for state-mutating actions (including executable rewriting).
    Maintains backward compatibility for sensitive path assertions.
    """
    if not value:
        return False
    if is_sensitive_target(value):
        return True
    path = normalized_path(value)
    # A planner must not silently rewrite its own execution/security code.
    if ntpath.splitext(path)[1] in DANGEROUS_EXTENSIONS:
        return True
    return False

def evaluate_risk(tool_name, parameters, workspace=None):
    if tool_name not in TOOLS:
        raise PermissionError(f"Unknown tool '{tool_name}' is not authorized")

    # 0. Reversible operator actions (browser/app/messaging) run directly.
    if tool_name in LOW_TOOLS:
        return 'LOW'

    # 1. State-mutating / external-action tools are strictly HIGH risk
    if tool_name in HIGH_TOOLS:
        return 'HIGH'

    # 2. write_file outside scratch is strictly HIGH risk; inside scratch it is permitted
    if tool_name == 'write_file':
        target_path = parameters.get('path', '')
        if not is_scratch_path(target_path) or sensitive_path(target_path, workspace):
            return 'HIGH'
        return 'MEDIUM'

    # 3. copy_file: directory copy or copying sensitive/outside targets is HIGH
    if tool_name == 'copy_file':
        if Path(parameters.get('source', '')).is_dir():
            return 'HIGH'
        dest = parameters.get('destination', '')
        src = parameters.get('source', '')
        if sensitive_path(src, workspace) or sensitive_path(dest, workspace):
            return 'HIGH'
        return 'MEDIUM'

    # 4. Purely read-only inspection tools: LOW/MEDIUM risk on normal disk paths
    if tool_name in READ_ONLY_TOOLS:
        # Check query / pattern for sensitive credential keywords
        if tool_name.startswith('search_files_'):
            query = str(parameters.get('query', parameters.get('pattern', ''))).lower()
            if any(t in query for t in ('password', 'secret', 'token', 'api_key', 'id_rsa', 'credential', '.key', '.env', 'sam')):
                return 'HIGH'
        # Check if target path explicitly touches sensitive credential/system targets
        if any(is_sensitive_target(parameters[field]) for field in PATH_FIELDS if field in parameters):
            return 'HIGH'
        return 'MEDIUM'

    # 5. Default fallback for any remaining unclassified tools
    if any(sensitive_path(parameters[field], workspace) for field in PATH_FIELDS if field in parameters):
        return 'HIGH'

    return 'MEDIUM'

def requires_message_approval(tool_name, parameters):
    """Smart-messaging gate: does this outbound message NEED a confirmation card?

    Benign plain-text messages to an ALREADY-confirmed recipient auto-send (the
    caller still requires the persisted one-time confirmation). A file attachment
    or credential/harmful content always requires confirmation.
    """
    params = parameters if isinstance(parameters, dict) else {}
    if str(tool_name or '') not in ('send_message', 'send_web_message'):
        return False
    if any(params.get(k) for k in ('file_path', 'file_paths', 'attachment', 'attachment_path')):
        return True
    text = str(params.get('text') or params.get('message') or params.get('payload') or '')
    if not text:
        return True
    low = text.casefold()
    if re.search(r'\b(password|passwd|secret(?!ary)|token|api[_\s]?key|credential|credz|'
                 r'id_rsa|private[_\s]?key|seed[_ ]?phrase)\b', low):
        return True
    if re.search(r'\b[A-Za-z]:[\\/]|/etc/|/home/|/root/|\\\\|powershell|cmd\.exe|rundll32|'
                 r'net\s+(user|localgroup)', text, re.IGNORECASE):
        return True
    if re.search(r'\b(delete|wipe|format|drop[ _]?table|shutdown\b|rm[ \t]*-rf|brick|keylogger)\b', low):
        return True
    return False


def canonical_message_action_key(tool_name, parameters):
    """Deterministic SHA-256 key over normalized outbound message (tool, platform, recipient, text).

    Used strictly by trusted host code to avoid duplicate SEND_MESSAGE prompts
    when a ReAct retry re-executes the exact same already-approved message within
    the same task before token expiry. Any change to platform, recipient, or
    message body produces a completely different key and forces fresh approval.
    """
    params = parameters if isinstance(parameters, dict) else {}
    platform = str(params.get('app_name') or params.get('platform') or '').strip().casefold()
    recipient = str(
        params.get('contact')
        or params.get('recipient')
        or params.get('recipient_control_name')
        or ''
    ).strip().casefold()
    text = str(params.get('text') or params.get('message') or '')
    body = json.dumps(
        {
            'tool': str(tool_name or ''),
            'platform': platform,
            'recipient': recipient,
            'text': text,
        },
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
    )
    return hashlib.sha256(body.encode('utf-8')).hexdigest()


def authorize_high_risk_action(action_details, *, request=None):
    """Backward-compatible software default; not biometric authentication."""
    from core.approval import software_approval
    return software_approval(action_details, request)
