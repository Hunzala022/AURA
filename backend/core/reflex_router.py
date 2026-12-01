"""Deterministic reflex router — skips the local LLM for common desktop verbs.

Runs before planning (after the browser/web short-circuits already in propose()).
Each handler returns a raw proposal dict {'decision': 'EXECUTE', 'steps': [...]}
or None (defer to the model). Nothing here ever fabricates success: tools used are
the P2/P3/P4 self-verifying ones, and the click reflex resolves an element to its
real on-screen center via a passive (non-focus-stealing) UIA read.

Deliberately conservative: on any ambiguity or unresolved target it returns None so
the planner can handle it normally.
"""
import re

from core.planning_proposal import _recognized_browser_target

_OPEN_WORDS = ('open', 'launch', 'start', 'kholo', 'khol', 'kholna', 'open karo', 'khol do')

_TYPE_VERBS = (
    'type', 'write', 'enter', 'paste', 'type karo', 'write karo',
    'likho', 'likh', 'likh do', 'likh de', 'type karo'
)
_TYPE_VERB_LAST = ('likho', 'likh', 'type karo', 'write karo', 'likh de', 'likh do', 'type do')

_VIEW_WORDS = ('read', 'show', 'list', 'dikha', 'dikh', 'dekh', 'show me', 'dikhao')
_TREE_WORDS = ('tree', 'controls', 'buttons', 'elements', 'ui', 'controls list')

_CLICK_VERBS = ('click', 'press', 'tap', 'dabao', 'daba', 'click karo', 'press karo', 'tap karo')


def _proposal(steps):
    if not steps:
        return None
    return {'decision': 'EXECUTE', 'steps': steps}


def _type_reflex(prompt: str):
    """type/write/likh ... in APP   |   APP mein ... likh"""
    text = prompt.strip()
    # Variant A: verb first, app last.
    m = re.match(r'(?i)^(?:please\s+)?(?:' + '|'.join(re.escape(v) for v in _TYPE_VERBS) + r')\b\s*', text)
    if m:
        rest = text[m.end():].strip()
        cm = re.search(r'(?i)(?:\s+(?:in|into|mein|main|may)\s+(?P<app>[A-Za-z][A-Za-z0-9 ._-]{1,40})\s*)$', rest)
        if cm and cm.start() > 0:
            app = cm.group('app').strip()
            body = rest[:cm.start()].strip().strip('"\'“”\u2018\u2019\u201c\u201d')
            if app and body:
                return _proposal([
                    {'action': 'type_in_window', 'arguments': {'window_title': app, 'text': body}}
                ])
    # Variant B: APP mein ... likh (verb last).
    rm = re.search(
        r'(?i)^(?P<app>[A-Za-z][A-Za-z0-9 ._-]{1,40}?)\s+(?:mein|main|may)\s+'
        r'(?P<body>.+?)\s+(?:' + '|'.join(re.escape(v) for v in _TYPE_VERB_LAST) + r')\s*$',
        text)
    if rm:
        app = rm.group('app').strip()
        body = rm.group('body').strip().strip('"\'“”\u2018\u2019\u201c\u201d')
        if app and body:
            return _proposal([
                {'action': 'type_in_window', 'arguments': {'window_title': app, 'text': body}}
            ])
    return None


def _tree_reflex(prompt: str):
    """read/show the tree/controls of APP"""
    m = re.match(
        r'(?i)^(?:please\s+)?(?:' + '|'.join(re.escape(v) for v in _VIEW_WORDS) + r')\b(?:\s+(?:me|the))?\s+'
        r'(?:' + '|'.join(re.escape(w) for w in _TREE_WORDS) + r')\s+(?:of|in|for)\s+'
        r'(?P<app>[A-Za-z][A-Za-z0-9 ._-]{1,40})\s*$',
        prompt.strip())
    if not m:
        return None
    app = m.group('app').strip()
    if not app:
        return None
    return _proposal([{'action': 'read_ui_tree', 'arguments': {'window_title': app}}])


def _open_native_app_reflex(prompt: str):
    """open/launch a NATIVE desktop app (not a web app/browser — those are routed earlier)."""
    alias, browser, url = _recognized_browser_target(prompt)
    if alias or browser or url:
        return None
    m = re.match(
        r'(?i)^(?:please\s+)?(?:' + '|'.join(re.escape(v) for v in _OPEN_WORDS) + r')\b\s+'
        r'(?P<app>[A-Za-z][A-Za-z0-9 ._\-]{1,40})\s*$',
        prompt.strip())
    if not m:
        return None
    app = m.group('app').strip()
    if not app or 'http' in app.casefold():
        return None
    return _proposal([{'action': 'open_application', 'arguments': {'app_name': app}}])


def _click_reflex(prompt: str):
    """click <element> in APP → resolve element to its real screen center (passive UIA)."""
    m = re.match(
        r'(?i)^(?:please\s+)?(?:' + '|'.join(re.escape(v) for v in _CLICK_VERBS) + r')\b\s+'
        r'(?P<elem>[\"\u201c\u201d\u2018\u2019].+?[\"\u201c\u201d\u2018\u2019]|[^,]+?)'
        r'\s+(?:in|on|of|pe|par)\s+(?P<app>[A-Za-z][A-Za-z0-9 ._-]{1,40})\s*$',
        prompt.strip())
    if not m:
        return None
    app = m.group('app').strip()
    elem = m.group('elem').strip().strip('"\'“”‘’')
    if not app or not elem:
        return None
    coords = _resolve_element_center(app, elem)
    if not coords:
        return None
    x, y = coords
    return _proposal([{'action': 'click_at_coordinates', 'arguments': {'x': x, 'y': y}}])


# Keypad-style 'press' sequences (Workflow C): "Open Calculator, press 9, plus 6,
# equals". The model keeps collapsing these into a single type_in_window, which
# fails ("No exact editable target found") because it is a UI button sequence,
# not text. Deterministically emit one click_ui_element per key.
_KEYPAD_APP_WORDS = ('calculator', 'calc')
_KEYPAD_VERBS = ('press', 'tap', 'click', 'dabao', 'daba', 'press karo', 'click karo', 'tap karo')
_KEYPAD_IDENTIFIER = {
    '0': '0', '1': '1', '2': '2', '3': '3', '4': '4', '5': '5', '6': '6', '7': '7', '8': '8', '9': '9',
    'plus': 'Plus', 'add': 'Add', '+': 'Add',
    'minus': 'Minus', 'subtract': 'Minus', '-': 'Minus',
    'times': 'Multiply by', 'multiply': 'Multiply by', '*': 'Multiply by', 'x': 'Multiply by',
    'divide': 'Divide by', 'divid': 'Divide by', '/': 'Divide by',
    'equals': 'Equals', 'equal': 'Equals', '=': 'Equals',
    'enter': 'Equals', 'clear': 'Clear', 'c': 'Clear', 'ac': 'Clear',
    'decimal': 'Decimal separator', 'point': 'Decimal separator', '.': 'Decimal separator',
    'percent': 'Percent', '%': 'Percent', 'squareroot': 'Square root',
}


def _keypad_presses_reflex(prompt: str):
    """Open APP then press a comma-separated keypad sequence as button clicks."""
    text = prompt.strip()
    # Prefix: 'Open Calculator<,>' then a press verb then a key sequence.
    m = re.match(
        r'(?i)^(?:please\s+)?open\s+(?P<app>[A-Za-z][A-Za-z0-9 ._\-]{1,40}?)\s*[,;]?\s+'
        r'(?:and\s+)?(?:' + '|'.join(re.escape(v) for v in _KEYPAD_VERBS) + r')\b\s+'
        r'(?P<keys>.+)$',
        text)
    if not m:
        return None
    app_raw = m.group('app').strip()
    keys_raw = m.group('keys').strip()
    # Only fire for a known keypad app (conservative; never for arbitrary apps).
    if app_raw.casefold() not in _KEYPAD_APP_WORDS and 'calculator' not in app_raw.casefold():
        return None
    # Split keys: commas separate presses; a segment like 'plus 6' holds two
    # presses (Add, then 6) so tokenize each segment into words/operators too.
    # A single comma-less segment ('9 + 6 =') is also a valid sequence when it
    # carries at least two mapped keys.
    parts = [p.strip() for p in re.split(r'[,]', keys_raw) if p.strip()]
    if not parts:
        return None
    keys = []
    for part in parts:
        tokens = re.findall(r'[a-z0-9]+|\+|[-*/=]', part.casefold())
        if not tokens:
            return None
        for token in tokens:
            # Ordinary connecting prose must not turn into keypad operations
            # ('and'/'then' join presses but are not keys).
            if token in ('and', 'then', 'press', 'ka', 'ko', 'by', 'the'):
                continue
            mapped = _KEYPAD_IDENTIFIER.get(token)
            if mapped is None:
                return None
            keys.append(mapped)
    if len(keys) < 2:
        return None
    steps = [{'action': 'open_application', 'arguments': {'app_name': 'Calculator'}}]
    for key in keys:
        steps.append({
            'action': 'click_ui_element',
            'arguments': {'window_title': 'Calculator', 'element_name': key, 'expected_element': key},
        })
    return _proposal(steps)


_DESCRIPTION_STOPWORDS = {
    'the', 'a', 'an', 'button', 'menu', 'tab', 'icon', 'option', 'field',
    'box', 'item', 'me', 'and', 'of', 'in', 'on', 'its', 'his', 'her', 'them'
}


def _match_score(control_name: str, needle: str, tokens):
    """Score how well a control name matches a described element (higher is better)."""
    if not control_name:
        return -1
    name = control_name.casefold()
    nl = needle.casefold()
    if name == nl:
        return 1000
    if nl in name:
        return 900
    if len(name) >= 3 and name in nl:
        return 800
    best = -1
    for tok in tokens:
        if tok in name:
            best = max(best, 500 + len(tok))
        elif name and name in tok:
            best = max(best, 400 + len(name))
    return best


def _resolve_element_center(window_title: str, element: str):
    """Passively locate `element` inside `window_title` and return its rect center.

    Never activates/focuses the window. Returns None when the window or element
    cannot be resolved unambiguously so the caller defers to the model.
    """
    try:
        from agents.os_agent import _find_window, _iter_visible_controls
        win = _find_window(window_title, timeout=1.5, activate=False)
        if win is None:
            return None
        needle = element.casefold()
        tokens = [t for t in re.findall(r'[a-z0-9]+', needle) if t not in _DESCRIPTION_STOPWORDS]
        if not tokens and not needle:
            return None
        best = None
        best_score = -1
        for _index, child, rect in _iter_visible_controls(win, max_depth=6):
            try:
                name = child.Name or ''
            except Exception:
                continue
            score = _match_score(name, element, tokens)
            if score > best_score:
                best = (child, rect, name)
                best_score = score
            if best_score >= 1000:
                break
        if best is None or best_score < 0:
            return None
        _child, rect, _name = best
        cx = (rect.left + rect.right) // 2
        cy = (rect.top + rect.bottom) // 2
        return cx, cy
    except Exception:
        return None


def reflex_plan(prompt: str):
    """Return a deterministic, LLM-free plan for explicit common desktop commands."""
    if not prompt or not prompt.strip():
        return None
    # Browser/web targets are handled by the earlier direct short-circuits; never
    # shadow them here.
    alias, browser, url = _recognized_browser_target(prompt)
    if alias or browser or url:
        return None
    for handler in (_keypad_presses_reflex, _open_native_app_reflex, _tree_reflex, _type_reflex, _click_reflex):
        plan = handler(prompt)
        if plan is not None:
            return plan
    return None
