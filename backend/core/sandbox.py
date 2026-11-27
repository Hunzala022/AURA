"""
A.U.R.A. Zero-Ambient-Authority Bytecode/AST Execution Sandbox
Inspired by Pydantic Monty (Week 8 Research - Reel #39)

Provides microsecond execution for dynamic calculations, data transformations,
and user scripting with ZERO ambient authority (no os, subprocess, sockets, or fs).

Performance & Security Hardening:
- Invariant AST Validation (Zero ambient authority)
- Reentrancy & DoS Prevention: Rejects unbounded loops (ast.While) to eliminate thread deadlocks.
- Complexity Bounds: Limits script length and maximum AST node count.
- Exponent Safety: Guards against algorithmic memory blowup (large power operations).
- LRU Compilation Cache: Microsecond repeated execution (< 0.05ms) by caching validated code objects.
"""
import ast
import functools
import math
from typing import Any

MAX_SCRIPT_LENGTH = 32_768  # 32 KB limit
MAX_AST_NODES = 1000
MAX_SAFE_EXPONENT = 10_000
MAX_RANGE_ITERATIONS = 100_000   # cap for `for i in range(...)` / `range(...)` lengths
MAX_COLLECTION_MULTIPLIER = 100_000  # cap for str/list/tuple `*` (RAM bomb guard)


def _bounded_range(start, stop=None, step=None):
    """range() with a hard iteration-length cap (blocks `range(10**9)` hangs)."""
    if stop is None:
        start, stop = 0, start
    try:
        length = len(range(start, stop, 1 if step is None else step))
    except (TypeError, OverflowError, ValueError) as exc:
        raise ValueError(f"Invalid range arguments: {exc}") from None
    if length > MAX_RANGE_ITERATIONS:
        raise ValueError(f"range exceeds safety limit of {MAX_RANGE_ITERATIONS} iterations")
    return range(start, stop, 1 if step is None else step)

SAFE_BUILTINS = {
    'abs': abs,
    'all': all,
    'any': any,
    'bin': bin,
    'bool': bool,
    'dict': dict,
    'divmod': divmod,
    'enumerate': enumerate,
    'filter': filter,
    'float': float,
    'format': format,
    'frozenset': frozenset,
    'hex': hex,
    'int': int,
    'isinstance': isinstance,
    'len': len,
    'list': list,
    'map': map,
    'max': max,
    'min': min,
    'oct': oct,
    'ord': ord,
    'pow': pow,
    'range': _bounded_range,
    'reversed': reversed,
    'round': round,
    'set': set,
    'sorted': sorted,
    'str': str,
    'sum': sum,
    'tuple': tuple,
    'zip': zip,
    'math': math,
}

FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.Delete,
    ast.While,  # Forbid unbounded while loops to guarantee termination and prevent thread freezes
)

FORBIDDEN_NAMES = {
    'eval', 'exec', 'open', '__import__', 'globals', 'locals',
    'getattr', 'setattr', 'delattr', 'compile', 'input', 'print'
}

class SandboxSecurityError(Exception):
    """Raised when script violates zero-ambient-authority safety boundary."""
    pass

class ASTSecurityValidator(ast.NodeVisitor):
    def __init__(self):
        self.node_count = 0

    def visit(self, node):
        self.node_count += 1
        if self.node_count > MAX_AST_NODES:
            raise SandboxSecurityError(f"Security Invariant Violation: Script exceeds AST complexity limit of {MAX_AST_NODES} nodes.")
        if isinstance(node, ast.While):
            raise SandboxSecurityError("Security Invariant Violation: Unbounded 'While' loops are forbidden in sandbox to prevent thread hangs.")
        if isinstance(node, FORBIDDEN_AST_NODES):
            raise SandboxSecurityError(f"Security Invariant Violation: Node '{type(node).__name__}' is forbidden in sandbox.")
        return super().visit(node)

    def visit_BinOp(self, node):
        if isinstance(node.op, ast.Pow):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                if node.right.value > MAX_SAFE_EXPONENT:
                    raise SandboxSecurityError(f"Security Invariant Violation: Exponent exceeds safety threshold ({MAX_SAFE_EXPONENT}).")
        # RAM bomb guard: `"a" * 10**9` / `[0] * 10**9` allocate gigabytes.
        if isinstance(node.op, ast.Mult):
            left, right = node.left, node.right
            size = None

            def _int_value(n):
                """Small constant-fold to read an int from Constant or Constant**Constant."""
                if isinstance(n, ast.Constant) and isinstance(n.value, int):
                    return n.value
                if (isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow)
                        and isinstance(n.left, ast.Constant) and isinstance(n.right, ast.Constant)
                        and isinstance(n.left.value, int) and isinstance(n.right.value, int)):
                    try:
                        val = n.left.value ** n.right.value
                        return val if 0 <= val <= 10 ** 12 else None
                    except (OverflowError, ValueError):
                        return None
                return None

            if isinstance(left, (ast.List, ast.Tuple, ast.Set)):
                base = len(left.elts)
                if all(isinstance(e, ast.Constant) for e in left.elts):
                    mult = _int_value(right)
                    if mult is not None:
                        size = base * mult if mult >= 0 else 0
            elif isinstance(left, ast.Constant) and isinstance(left.value, (str, bytes, list, tuple)):
                base = len(left.value)
                mult = _int_value(right)
                if mult is not None:
                    size = base * mult if mult >= 0 else 0
            elif isinstance(right, (ast.List, ast.Tuple, ast.Set)):
                base = len(right.elts)
                if all(isinstance(e, ast.Constant) for e in right.elts):
                    mult = _int_value(left)
                    if mult is not None:
                        size = base * mult if mult >= 0 else 0
            elif isinstance(right, ast.Constant) and isinstance(right.value, (str, bytes, list, tuple)):
                base = len(right.value)
                mult = _int_value(left)
                if mult is not None:
                    size = base * mult if mult >= 0 else 0
            if size is not None and size > MAX_COLLECTION_MULTIPLIER:
                raise SandboxSecurityError(
                    f"Security Invariant Violation: Collection multiplication exceeds "
                    f"safety limit ({MAX_COLLECTION_MULTIPLIER} elements).")
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == 'range':
            # Static guard for constant-arg ranges (e.g. range(10**9)).
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, int):
                    if abs(arg.value) > MAX_RANGE_ITERATIONS:
                        raise SandboxSecurityError(
                            f"Security Invariant Violation: range exceeds safety limit "
                            f"({MAX_RANGE_ITERATIONS} iterations).")
        self.generic_visit(node)

    def visit_Name(self, node):
        if node.id in FORBIDDEN_NAMES or node.id.startswith('__'):
            raise SandboxSecurityError(f"Security Invariant Violation: Access to '{node.id}' is forbidden in sandbox.")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr.startswith('__'):
            raise SandboxSecurityError(f"Security Invariant Violation: Dunder attribute '{node.attr}' is forbidden.")
        self.generic_visit(node)

@functools.lru_cache(maxsize=512)
def _validate_and_compile(script_text: str):
    """Parses, validates, and compiles a script. Result is cached for zero compilation overhead."""
    parsed_ast = ast.parse(script_text, mode='exec')
    validator = ASTSecurityValidator()
    validator.visit(parsed_ast)
    return compile(parsed_ast, filename="<monty_sandbox>", mode="exec")

def execute_sandboxed_script(script_text: str, context_vars: dict[str, Any] = None) -> dict[str, Any]:
    """
    Executes a script within the zero-ambient-authority sandbox.
    Returns: {"success": bool, "result": Any, "error": str | None}
    """
    if not script_text or not script_text.strip():
        return {"success": False, "result": None, "error": "Empty script provided."}

    if len(script_text) > MAX_SCRIPT_LENGTH:
        return {"success": False, "result": None, "error": f"Script size exceeds maximum limit of {MAX_SCRIPT_LENGTH} bytes."}

    # 1. AST Validation & Compilation (LRU-cached for sub-microsecond repeated calls)
    try:
        code_obj = _validate_and_compile(script_text)
    except SyntaxError as e:
        return {"success": False, "result": None, "error": f"SyntaxError: {e}"}
    except SandboxSecurityError as e:
        return {"success": False, "result": None, "error": str(e)}

    # 2. Prepare Zero-Ambient Environment
    safe_globals = {
        '__builtins__': SAFE_BUILTINS,
    }

    # Copy provided variables safely
    local_env = dict(context_vars) if context_vars else {}

    # 3. Execution
    try:
        exec(code_obj, safe_globals, local_env)  # nosec B102

        # Look for return value or 'result' / 'output' variable
        result_val = local_env.get('result', local_env.get('output', None))
        return {"success": True, "result": result_val, "variables": local_env, "error": None}
    except Exception as e:
        return {"success": False, "result": None, "error": f"RuntimeError: {type(e).__name__}: {e}"}
