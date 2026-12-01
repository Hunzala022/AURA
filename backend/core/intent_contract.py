"""Deterministic operation-to-tool compatibility for the trusted planning boundary.

The verified semantic layer states which operations the user requested. The model
chooses tools; this module refuses a plan whose tool selection does not serve the
verified operations. It cannot grant authority: it can only reject.

The canonical task text is produced by SemanticEvidenceVerifier.compile_verified and
looks like::

    Recognized user request; security approval is separate.
    copy; source="C:\\a\\memo.csv"; destination="C:\\a\\Downloads"

A clause may be prefixed with "Do not " for a prohibition; that operation must then
appear in no step at all.
"""
import ntpath
import json
import re

# Operation -> the registered tools that can legitimately serve it.
# 'open' has no document-open capability: mapping it to read_file or
# open_application would substitute a different operation, so it is refused.
OPERATION_TOOLS = {
    'read': frozenset({'read_file', 'read_line', 'verify_file'}),
    'inspect': frozenset({'read_file', 'read_line', 'file_size', 'list_directory', 'verify_file'}),
    'show': frozenset({'list_directory', 'read_file', 'read_line', 'file_size', 'verify_file'}),
    'status': frozenset({'list_directory', 'file_size', 'read_file', 'system_status'}),
    'size': frozenset({'file_size'}),
    'copy': frozenset({'copy_file', 'verify_file'}),
    'move': frozenset({'move_file', 'verify_file'}),
    'delete': frozenset({'delete_file'}),
    'edit': frozenset({'write_file', 'verify_file'}),
    'find': frozenset({'search_files_by_name', 'search_files_by_content'}),
    'search': frozenset({'search_files_by_name', 'search_files_by_content'}),
    'research': frozenset({'research_web', 'fetch_source'}),
    'web_search': frozenset({'web_search'}),
    'get_accessibility_snapshot': frozenset({'get_accessibility_snapshot'}),
    'draft': frozenset(),
    'send': frozenset({'send_message', 'send_web_message'}),
    'organize': frozenset({'move_file', 'copy_file', 'create_folder'}),
    'open': frozenset({'open_url', 'navigate_and_read', 'open_browser'}),
    'open_url': frozenset({'open_url', 'navigate_and_read', 'open_browser'}),
    'navigate': frozenset({'open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll', 'focus_browser_tab', 'open_browser'}),
    'browse': frozenset({'open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll', 'focus_browser_tab', 'open_browser'}),
    'scroll': frozenset({'browser_scroll'}),
    'browser_scroll': frozenset({'browser_scroll'}),
    'navigate_and_read': frozenset({'navigate_and_read', 'verify_file', 'write_file'}),
    'browser_click': frozenset({'browser_click'}),
    'browser_fill': frozenset({'browser_fill'}),
    'focus_browser_tab': frozenset({'focus_browser_tab'}),
    # Desktop (native UIA/SendInput) screen operations
    'click': frozenset({'click_ui_element', 'click_at_coordinates'}),
    'type': frozenset({'type_in_window'}),
    'read_ui_tree': frozenset({'read_ui_tree'}),
    'schedule': frozenset(),
}

# The tool that actually performs the operation. Extra permitted tools (for example
# verify_file after a copy) may accompany it, but can never replace it.
PRIMARY_TOOLS = {
    'read': frozenset({'read_file', 'read_line'}),
    'inspect': frozenset({'read_file', 'read_line', 'file_size', 'list_directory'}),
    'show': frozenset({'list_directory', 'read_file', 'read_line', 'file_size'}),
    'status': frozenset({'list_directory', 'file_size', 'read_file', 'system_status'}),
    'size': frozenset({'file_size'}),
    'copy': frozenset({'copy_file'}),
    'move': frozenset({'move_file'}),
    'delete': frozenset({'delete_file'}),
    'edit': frozenset({'write_file'}),
    'find': frozenset({'search_files_by_name', 'search_files_by_content'}),
    'search': frozenset({'search_files_by_name', 'search_files_by_content'}),
    'research': frozenset({'research_web', 'fetch_source'}),
    'web_search': frozenset({'web_search'}),
    'get_accessibility_snapshot': frozenset({'get_accessibility_snapshot'}),
    'draft': frozenset(),
    'send': frozenset({'send_message', 'send_web_message'}),
    'organize': frozenset({'move_file', 'copy_file', 'create_folder'}),
    'open': frozenset({'open_url', 'navigate_and_read', 'open_browser'}),
    'open_url': frozenset({'open_url', 'navigate_and_read', 'open_browser'}),
    'navigate': frozenset({'open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll', 'open_browser'}),
    'browse': frozenset({'open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'browser_scroll', 'open_browser'}),
    'scroll': frozenset({'browser_scroll'}),
    'browser_scroll': frozenset({'browser_scroll'}),
    'navigate_and_read': frozenset({'navigate_and_read'}),
    'browser_click': frozenset({'browser_click'}),
    'browser_fill': frozenset({'browser_fill'}),
    'focus_browser_tab': frozenset({'focus_browser_tab'}),
    'open_browser': frozenset({'open_browser'}),
    'click': frozenset({'click_ui_element', 'click_at_coordinates'}),
    'type': frozenset({'type_in_window'}),
    'read_ui_tree': frozenset({'read_ui_tree'}),
    'schedule': frozenset(),
}

HEADER = 'Recognized user request'

CLAUSE = re.compile(r'^(Do not )?([a-z_]+)(?:;|$)')
PAIR = re.compile(r';?\s*([a-z_]+)=([^;]*?)(?=;\s*[a-z_]+=|$)')


def _decode(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return raw.strip().strip('"')


def parse_clause(line):
    match = CLAUSE.match(line.strip())
    if match is None:
        return None
    operation = match.group(2)
    if operation not in OPERATION_TOOLS:
        return None
    parameters = {}
    for key, raw in PAIR.findall(line[match.end():]):
        parameters[key] = _decode(raw)
    return {'operation': operation, 'prohibited': bool(match.group(1)), 'parameters': parameters}


def parse_intent(semantic_text):
    """Return the verified operations, or None when the text is not canonical."""
    if type(semantic_text) is not str or not semantic_text.strip():
        return None
    clauses = []
    canonical = False
    for line in semantic_text.splitlines():
        if not line.strip():
            continue
        if line.startswith(HEADER):
            canonical = True
            continue
        clause = parse_clause(line)
        if clause is not None:
            clauses.append(clause)
    if not clauses:
        return None
    return {'canonical': canonical, 'clauses': clauses}


def allowed_tools(intent):
    """Tools that may serve at least one requested operation."""
    if intent is None:
        return None
    tools = set()
    for clause in intent['clauses']:
        if clause['prohibited']:
            continue
        tools |= OPERATION_TOOLS[clause['operation']]
    return frozenset(tools)


def prohibited_tools(intent):
    if intent is None:
        return frozenset()
    tools = set()
    for clause in intent['clauses']:
        if clause['prohibited']:
            tools |= OPERATION_TOOLS[clause['operation']]
    return frozenset(tools)


def validate_plan_tools(intent, steps):
    """(ok, outcome, detail). outcome is an internal planner diagnostic label."""
    if intent is None:
        return True, 'unverified_intent', 'no canonical operation statement was supplied'
    selected = [step.get('tool') for step in steps]
    forbidden = prohibited_tools(intent)
    for tool in selected:
        if tool in forbidden:
            return False, 'prohibited_operation_selected', tool
    unsupported = [clause['operation'] for clause in intent['clauses']
                   if not clause['prohibited'] and (
                       not OPERATION_TOOLS[clause['operation']] or
                       (clause['operation'] == 'open' and not (
                           clause['parameters'].get('url') or
                           (isinstance(clause['parameters'].get('path'), str) and clause['parameters']['path'].startswith(('http://', 'https://')))
                       ))
                   )]
    if unsupported:
        return False, 'unsupported_capability', ','.join(sorted(set(unsupported)))
    permitted = allowed_tools(intent)
    for tool in selected:
        if tool not in permitted:
            return False, 'operation_tool_mismatch', tool
    # Match primary steps one-to-one, in spoken order, including exact bound
    # parameters. Tool-family membership alone is not operation fidelity.
    primary=[step for step in steps if step.get('tool')!='verify_file']
    requested=[c for c in intent['clauses'] if not c['prohibited']]
    if len(primary)!=len(requested):
        return False,'incomplete_operation_coverage','primary step count differs'
    for clause,step in zip(requested,primary):
        operation=clause['operation'];expected=clause['parameters'];actual=step.get('parameters',{})
        if step.get('tool') not in PRIMARY_TOOLS[operation]:
            return False,'operation_order_mismatch',operation
        if operation == 'open':
            url_target = expected.get('url') or (expected.get('path') if isinstance(expected.get('path'), str) and expected.get('path').startswith(('http://', 'https://')) else None)
            if not url_target:
                return False, 'unsupported_capability', 'open'
        if expected.get('target_kind')=='folder' and operation in ('show','inspect','read','status') and step.get('tool')!='list_directory':
            return False,'operation_tool_mismatch','folder observation requires list_directory'
        if 'unresolved_target' in expected:
            return False,'unresolved_target','trusted absolute target required'
        if 'number' in expected and operation=='read' and step.get('tool')!='read_line':
            return False,'operation_tool_mismatch','specific line requires read_line'
        for key in ('path','source','destination','directory','number','recipient','content','query','pattern','url','tab_query','selector'):
            if key not in expected:continue
            value=actual.get(key);wanted=expected[key]
            if key in ('path','source','destination','directory'):
                if isinstance(wanted, str) and wanted.startswith(('http://', 'https://')):
                    actual_url = actual.get('url') or actual.get('path')
                    if actual_url != wanted:
                        return False, 'operation_parameter_mismatch', 'url'
                    continue
                if not isinstance(value,str) or ntpath.normcase(ntpath.normpath(value))!=ntpath.normcase(ntpath.normpath(wanted)):
                    # Copy/move may name the file inside the exact destination folder.
                    inside=(key=='destination' and operation in ('copy','move') and isinstance(value,str)
                            and ntpath.normcase(ntpath.normpath(value))==ntpath.normcase(ntpath.join(wanted,ntpath.basename(expected.get('source','')))))
                    if not inside:return False,'operation_parameter_mismatch',key
            elif key == 'url':
                actual_url = actual.get('url') or actual.get('path')
                if str(actual_url) != str(wanted):
                    return False, 'operation_parameter_mismatch', 'url'
            elif str(value)!=str(wanted):return False,'operation_parameter_mismatch',key
        if expected.get('constraints'):
            return False,'unimplemented_constraint','ordered/conditional execution requires review'
    for step in steps:
        if step.get('tool')=='verify_file':
            allowed={c['parameters'].get(k) for c in requested for k in ('path','source','destination')}
            if step.get('parameters',{}).get('path') not in allowed:
                return False,'operation_parameter_mismatch','verification path'
    return True, 'compatible', None
