"""Deterministic risk decisions. Model-supplied risk never authorizes execution."""
import functools
import ntpath
import os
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
    'navigate_and_read', 'browser_click', 'browser_fill',
    'web_search', 'get_accessibility_snapshot',
    'send_message', 'read_latest_message',
    'search_files_by_name', 'search_files_by_content',
    'vision_locate_element', 'capture_screenshot',
    'run_system_command', 'overwrite_file'
}
for tool in CANONICAL_TOOLS:
    if tool not in TOOLS:
        TOOLS[tool] = None

WORKSPACE = Path(__file__).resolve().parent.parent
PATH_FIELDS = ('path', 'source', 'destination', 'directory', 'output_path')

# State-mutating / external-action tools strictly require HITL authorization
# NOTE: Read-only web inspection tools ('navigate_and_read', 'web_search', 'get_accessibility_snapshot')
# are classified as MEDIUM risk because sanitization.py neutralizes injections/hidden traps and
# browser_agent enforces SSRF/loopback boundaries, eliminating UX friction on harmless reads.
HIGH_TOOLS = {
    'delete_file', 'send_message', 'read_latest_message', 'open_application',
    'type_in_window', 'click_ui_element', 'browser_click', 'browser_fill',
    'capture_screenshot', 'run_system_command', 'overwrite_file'
}

DANGEROUS_EXTENSIONS = ('.py', '.pyw', '.ps1', '.bat', '.cmd', '.exe', '.dll', '.pyd')
SENSITIVE_TOKENS = (
    '.keys', '.ssh', '.git', '.aura-private', 'aura_memory.db', 'aura_chroma',
    'password', 'secret', 'credential', 'id_rsa', 'token', 'system32'
)

@functools.lru_cache(maxsize=4096)
def normalized_path(value):
    """Resolve links/junctions on native Windows host, then normalize spelling. Cached for sub-microsecond latency."""
    if not value:
        return ''
    return ntpath.normcase(ntpath.normpath(os.path.realpath(os.path.abspath(str(value)))))

def sensitive_path(value, workspace=None):
    if not value:
        return False
    path = normalized_path(value)
    root = normalized_path(workspace or WORKSPACE)
    if ':' in ntpath.splitdrive(path)[1]:
        return True  # Windows alternate data streams (ADS) protection.
    try:
        if ntpath.commonpath([root, path]) != root:
            return True
    except ValueError:
        return True
    relative = ntpath.relpath(path, root)
    tokens = relative.replace('\\', '/').lower()
    # A planner must not silently rewrite its own execution/security code.
    if ntpath.splitext(path)[1] in DANGEROUS_EXTENSIONS:
        return True
    return any(word in tokens for word in SENSITIVE_TOKENS)

def evaluate_risk(tool_name, parameters, workspace=None):
    if tool_name not in TOOLS:
        raise PermissionError(f"Unknown tool '{tool_name}' is not authorized")
    if tool_name in HIGH_TOOLS:
        return 'HIGH'
    if tool_name in ('copy_file', 'move_file') and Path(parameters.get('source', '')).is_dir():
        return 'HIGH'  # A directory may contain keys or sensitive descendant files.
    # Every path is checked independently, including both copy/move endpoints.
    if any(sensitive_path(parameters[field], workspace) for field in PATH_FIELDS if field in parameters):
        return 'HIGH'
    if tool_name.startswith('search_files_'):
        query = str(parameters.get('query', parameters.get('pattern', ''))).lower()
        if any(t in query for t in ('password', 'secret', 'token', 'api_key', 'id_rsa', 'credential', '.key')):
            return 'HIGH'
        # Recursive search may encounter sensitive descendants despite a benign root.
        return 'HIGH'
    return 'MEDIUM'

def authorize_high_risk_action(action_details, *, request=None):
    """Backward-compatible software default; not biometric authentication."""
    from core.approval import software_approval
    return software_approval(action_details, request)
