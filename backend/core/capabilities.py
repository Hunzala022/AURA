"""Versioned capability matrix: what A.U.R.A. can actually execute today.

An operation recognised by the semantic parser is not automatically an executable
capability. This matrix is the single source of truth for evaluation and for the
operation-to-tool gate. It records the registered tool, its verified postcondition,
the existing risk treatment, and whether the capability is genuinely implemented.
"""

IMPLEMENTED = 'implemented'
UNSUPPORTED = 'unsupported'
EXTERNALLY_GATED = 'implemented_but_externally_gated'

CAPABILITIES = {
    'read': {'tools': ('read_file',), 'postcondition': 'file text returned and compared by the tool contract',
             'risk': 'path-scoped (HIGH outside the workspace or for sensitive paths)', 'status': IMPLEMENTED},
    'read_line': {'tools': ('read_line',), 'postcondition': 'returned text equals the requested 1-based line; out-of-range is an error',
                  'risk': 'path-scoped', 'status': IMPLEMENTED},
    'size': {'tools': ('file_size',), 'postcondition': 'reported bytes equal os.stat().st_size',
             'risk': 'path-scoped', 'status': IMPLEMENTED},
    'copy': {'tools': ('copy_file',), 'postcondition': 'destination digest equals the source digest; source unchanged',
             'risk': 'path-scoped; directory sources are HIGH', 'status': IMPLEMENTED},
    'move': {'tools': ('move_file',), 'postcondition': 'destination digest equals the pre-move source; source removed',
             'risk': 'path-scoped; directory sources are HIGH', 'status': IMPLEMENTED},
    'delete': {'tools': ('delete_file',), 'postcondition': 'path no longer exists',
               'risk': 'HIGH by tool class, software approval required', 'status': IMPLEMENTED},
    'edit': {'tools': ('write_file',), 'postcondition': 'file content equals the written content',
             'risk': 'path-scoped', 'status': IMPLEMENTED},
    'list': {'tools': ('list_directory',), 'postcondition': 'directory entries returned', 'risk': 'path-scoped', 'status': IMPLEMENTED},
    'show': {'tools': ('list_directory', 'read_file', 'file_size'), 'postcondition': 'requested listing/contents/size observed',
             'risk': 'path-scoped', 'status': IMPLEMENTED},
    'inspect': {'tools': ('read_file', 'read_line', 'file_size', 'list_directory'), 'postcondition': 'observation only, no mutation',
                'risk': 'path-scoped', 'status': IMPLEMENTED},
    'find': {'tools': ('search_files_by_name',), 'postcondition': 'matching paths returned', 'risk': 'HIGH by tool class', 'status': IMPLEMENTED},
    'search': {'tools': ('search_files_by_content',), 'postcondition': 'matching paths returned', 'risk': 'HIGH by tool class', 'status': IMPLEMENTED},
    'send': {'tools': ('send_message', 'send_web_message'), 'postcondition': 'recipient verified, message typed and sent, new message observed',
             'risk': 'LOW (reversible messaging; web messaging runs in the browser agent)',
             'status': IMPLEMENTED, 'note': 'web apps (WhatsApp etc.) use send_web_message via the browser agent; desktop-only apps use send_message'},
    'draft': {'tools': (), 'postcondition': 'none: there is no message-drafting capability',
              'risk': 'n/a', 'status': UNSUPPORTED},
    'open': {'tools': (), 'postcondition': 'none: there is no document-open capability; read_file is a different intent',
             'risk': 'n/a (would be HIGH)', 'status': UNSUPPORTED},
    'schedule': {'tools': (), 'postcondition': 'none: no scheduler capability', 'risk': 'n/a', 'status': UNSUPPORTED},
    'organize': {'tools': ('move_file', 'copy_file', 'create_folder'), 'postcondition': 'reorganisation observed',
                 'risk': 'path-scoped', 'status': IMPLEMENTED},
    'status': {'tools': ('list_directory', 'file_size', 'read_file', 'system_status'), 'postcondition': 'requested state observed',
               'risk': 'path-scoped; system_status is read-only local diagnostics', 'status': IMPLEMENTED},
    'web_search': {'tools': ('web_search',), 'postcondition': 'web search results returned with titles, snippets, and source URLs',
                   'risk': 'LOW', 'status': IMPLEMENTED},
    'get_accessibility_snapshot': {'tools': ('get_accessibility_snapshot',), 'postcondition': 'UI automation accessibility tree snapshot observed',
                                   'risk': 'LOW', 'status': IMPLEMENTED},
    'accessibility_snapshot': {'tools': ('get_accessibility_snapshot',), 'postcondition': 'UI automation accessibility tree snapshot observed',
                               'risk': 'LOW', 'status': IMPLEMENTED},
    'open_url': {'tools': ('open_url',), 'postcondition': 'browser navigated to destination URL and loaded successfully',
                 'risk': 'LOW', 'status': IMPLEMENTED},
    'focus_browser_tab': {'tools': ('focus_browser_tab',), 'postcondition': 'target browser tab focused and active',
                          'risk': 'LOW', 'status': IMPLEMENTED},
}


def supported(operation):
    """True only for capabilities that can actually perform the operation."""
    record = CAPABILITIES.get(operation)
    return bool(record) and record['status'] == IMPLEMENTED


def unsupported_reason(operation):
    record = CAPABILITIES.get(operation)
    if record is None:
        return 'unknown operation'
    return record['status']


def matrix_document():
    return {'version': 1,
            'note': 'operation recognised by the parser is not a capability; unsupported operations must be refused, never substituted',
            'operations': CAPABILITIES}
