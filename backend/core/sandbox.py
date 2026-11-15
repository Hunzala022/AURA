"""
A.U.R.A. Zero-Ambient-Authority Bytecode/AST Execution Sandbox
Inspired by Pydantic Monty (Week 8 Research - Reel #39)

Provides microsecond execution for dynamic calculations, data transformations,
and user scripting with ZERO ambient authority (no os, subprocess, sockets, or fs).
"""
import ast
import math
from typing import Any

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
    'range': range,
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
)

FORBIDDEN_NAMES = {
    'eval', 'exec', 'open', '__import__', 'globals', 'locals',
    'getattr', 'setattr', 'delattr', 'compile', 'input', 'print'
}

class SandboxSecurityError(Exception):
    """Raised when script violates zero-ambient-authority safety boundary."""
    pass

class ASTSecurityValidator(ast.NodeVisitor):
    def visit(self, node):
        if isinstance(node, FORBIDDEN_AST_NODES):
            raise SandboxSecurityError(f"Security Invariant Violation: Node '{type(node).__name__}' is forbidden in sandbox.")
        return super().visit(node)

    def visit_Name(self, node):
        if node.id in FORBIDDEN_NAMES or node.id.startswith('__'):
            raise SandboxSecurityError(f"Security Invariant Violation: Access to '{node.id}' is forbidden in sandbox.")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr.startswith('__'):
            raise SandboxSecurityError(f"Security Invariant Violation: Dunder attribute '{node.attr}' is forbidden.")
        self.generic_visit(node)

def execute_sandboxed_script(script_text: str, context_vars: dict[str, Any] = None) -> dict[str, Any]:
    """
    Executes a script within the zero-ambient-authority sandbox.
    Returns: {"success": bool, "result": Any, "error": str | None}
    """
    if not script_text or not script_text.strip():
        return {"success": False, "result": None, "error": "Empty script provided."}

    # 1. AST Validation Gate
    try:
        parsed_ast = ast.parse(script_text, mode='exec')
        validator = ASTSecurityValidator()
        validator.visit(parsed_ast)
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
        code_obj = compile(parsed_ast, filename="<monty_sandbox>", mode="exec")
        exec(code_obj, safe_globals, local_env) # nosec B102
        
        # Look for return value or 'result' variable
        result_val = local_env.get('result', local_env.get('output', None))
        return {"success": True, "result": result_val, "variables": local_env, "error": None}
    except Exception as e:
        return {"success": False, "result": None, "error": f"RuntimeError: {type(e).__name__}: {e}"}
