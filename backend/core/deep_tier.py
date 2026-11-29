"""Two-tier brain supervisor: deterministic router + on-demand 9B deep tier.

Fully local — no downloads (the deep model is already on disk:
models/Qwen3.5-9B-MTP-SWE-Agent-UD-IQ4_XS.gguf, 9.2B, 5,512 MB).

Deep tier runs on a SECOND llama-server (:8081) CPU-only (-ngl 0) with a small
context so it NEVER spills VRAM or displaces the hot 4B. Generations are
serialized: a deep call only starts when no hot generation and no other deep
generation is in flight; otherwise it fails back to the hot tier.

Phased rollout (per the 6GB feasibility research):
  - shadow (default): route_tier() records its decision as telemetry but every
    plan is still produced by the hot 4B. Zero behaviour change.
  - additive: set AURA_DEEP_TIER=1. Complex tasks then plan on the deep 9B with
    a hard fail-back to the hot tier on ANY error, timeout or resource check.

Env:
  AURA_DEEP_TIER=1              enable additive routing (default: shadow only)
  AURA_DEEP_URL=http://127.0.0.1:8081
  AURA_DEEP_MODEL=<path>        default below (the real 9B on disk)
  AURA_DEEP_MIN_RAM_GB=6        do not spawn if free RAM is below this
  AURA_DEEP_KEEP_SECONDS=600    warm-keep TTL after the last deep call
"""
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DEEP_MODEL = REPO_ROOT / "models" / "Qwen3.5-9B-MTP-SWE-Agent-UD-IQ4_XS.gguf"

DEEP_URL = os.environ.get("AURA_DEEP_URL", "http://127.0.0.1:8081").rstrip("/")
DEEP_MODEL = os.environ.get("AURA_DEEP_MODEL", "") or str(DEFAULT_DEEP_MODEL)
# S4.4: tuned for the 16GB box — the IQ4_XS file mmaps ~5.5GB, so allow spawn from
# ~4.5GB free (was 6GB, which blocked the live stack), and keep the tier warm for
# only 3 minutes after the last deep call.
DEEP_MIN_RAM_GB = float(os.environ.get("AURA_DEEP_MIN_RAM_GB", "4.5"))
DEEP_KEEP_SECONDS = int(os.environ.get("AURA_DEEP_KEEP_SECONDS", "180"))
DEEP_ENABLED = os.environ.get("AURA_DEEP_TIER", "") == "1"

# Serialization: deep generation may only run while nothing else is generating.
_HOT_ACTIVE = [0]
_DEEP_LOCK = threading.Lock()
_process = {"popen": None, "since": None}
_last_used = {"t": 0.0}
_state = {"reason": "idle"}


def deep_enabled() -> bool:
    """Additive routing is on (shadow decisions otherwise)."""
    return DEEP_ENABLED


def set_hot_active(active: bool):
    """Called by control_plane around a hot-tier generation so the deep tier
    never overlaps the 4B (the 6GB box cannot run two generations at once)."""
    if active:
        _HOT_ACTIVE[0] += 1
    else:
        _HOT_ACTIVE[0] = max(0, _HOT_ACTIVE[0] - 1)


# ---------------------------------------------------------------------------
# Deterministic router (pure Python, ~0-2ms, NO extra model call)
# ---------------------------------------------------------------------------
_DEEP_KEYWORDS = (
    'research', 'analy', 'compare', 'plan', 'outline', 'summari', 'analyze',
    'write a', 'compose', 'draft a', 'code', 'script', 'from scratch',
    'multi-step', 'complex', 'study', 'deep dive', 'tahqeeq', 'research karo',
    'investigat', 'evaluate', 'design', 'architect', 'print report',
)
_STEP_CONNECTORS = ('then', 'and then', 'after that', 'next,', 'uske baad', 'phir', 'pehle', 'fir')
_DOMAINS = (
    ('file', ('write ', 'read ', 'delete ', 'move ', 'copy ', 'create ', 'rename ', 'file')),
    ('browser', ('open ', 'browse', 'search ', 'google', 'youtube', 'whatsapp', 'website', 'web')),
    ('message', ('send ', 'message ', 'text ', 'bhejo', 'whatsapp')),
    ('desktop', ('click', 'type ', 'open ', 'app', 'notepad', 'calculator', 'window')),
)


def route_tier(prompt: str, memory_context: str = "") -> str:
    """Return 'deep' for clearly-complex multi-step work, else 'hot'.

    Deterministic, latency ~0-2ms. Deliberately conservative: only unmistakably
    complex prompts escalate; everyday commands stay on the hot 4B.
    """
    text = (prompt or "").strip()
    score = 0
    if len(text) > 600:
        score += 3
    if len(text) > 1200:
        score += 1
    # Multi-step language (English + Roman-Urdu step connectors / numbered lists).
    connectors = sum(text.casefold().count(c) for c in _STEP_CONNECTORS)
    if connectors >= 3:
        score += 3
    elif connectors == 2:
        score += 2
    elif connectors == 1:
        score += 1
    numbered = len(re.findall(r"\b\d{1,2}[.)]\s", text))
    if numbered >= 3:
        score += 3
    elif numbered == 2:
        score += 1
    # Clause density: commas and coordinating ' and ' / ' then ' signal a staged task.
    low = text.casefold()
    clauses = len(re.findall(r"[,;]", text)) + low.count(" and ") + low.count(" then ")
    if clauses >= 4:
        score += 2
    elif clauses == 3:
        score += 1
    # Tool-domain fan-out: how many distinct capability domains the request spans.
    domains = set()
    for domain, markers in _DOMAINS:
        if any(m in low for m in markers):
            domains.add(domain)
    fan = len(domains)
    if fan >= 3:
        score += 4
    elif fan == 2:
        score += 2
    # Deep-intent keywords.
    kw = sum(1 for k in _DEEP_KEYWORDS if k in low)
    if kw >= 2:
        score += 3
    elif kw == 1:
        score += 1
    # Time/deadline/conditional pressure often implies a staged task.
    if re.search(r"\b(before|by|until)\b", low) or 'agar' in low or low.startswith('if '):
        score += 1

    decision = 'deep' if score >= 6 else 'hot'
    record_decision(prompt, decision, score)
    return decision


def record_decision(prompt: str, decision: str, score: int):
    """Persist router telemetry (used by shadow-mode tuning)."""
    try:
        from core import planning_trace
        planning_trace.record_call({
            'purpose': 'route_tier', 'tier': decision, 'score': score,
            'raw_plan': {'prompt': (prompt or '')[:300], 'decision': decision},
        })
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Deep server lifecycle (CPU-only, small context, warm-keep)
# ---------------------------------------------------------------------------
def _free_ram_gb() -> float:
    try:
        import ctypes
        from ctypes import wintypes
        class M(ctypes.Structure):
            _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            def __init__(self):
                self.dwLength = ctypes.sizeof(self)
        m = M()
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys / (1024 ** 3) if ok else -1.0
    except Exception:
        return -1.0


def deep_available(timeout: float = 0.4) -> bool:
    """Quick health probe of the deep llama-server."""
    try:
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(DEEP_URL + "/health", method="GET")
        with opener.open(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def ensure_deep_server() -> bool:
    """Start the :8081 llama-server if needed (respecting the RAM watchdog)."""
    if deep_available(0.2):
        _state["reason"] = "healthy"
        return True
    now = time.time()
    if _process["popen"] is not None and _process["popen"].poll() is None:
        # process alive but not healthy yet — wait briefly
        return _wait_healthy(12.0)
    if _last_used["t"] and (now - _last_used["t"]) < DEEP_KEEP_SECONDS:
        return _wait_healthy(12.0)
    ram = _free_ram_gb()
    if 0 <= ram < DEEP_MIN_RAM_GB:
        _state["reason"] = f"low-ram {ram:.1f}GB < {DEEP_MIN_RAM_GB}GB"
        return False
    llm = REPO_ROOT / "bin" / "llama-server.exe"
    if not llm.exists():
        _state["reason"] = "llama-server.exe missing"
        return False
    model = Path(DEEP_MODEL)
    if not model.exists():
        _state["reason"] = f"deep model missing: {model}"
        return False
    cmd = [
        str(llm),
        "-m", str(model),
        "-ngl", "0", "-fa", "on", "-c", "4096",
        "--parallel", "1", "--cache-reuse", "256",
        "-ctk", "q4_0", "-ctv", "q4_0", "-b", "1024", "-ub", "512",
        "--reasoning-budget", "0", "--port", DEEP_URL.rsplit(":", 1)[-1], "--jinja",
    ]
    try:
        err_path = REPO_ROOT / "scratch" / "server_9b.err"
        err_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            cmd, stdout=subprocess.DEVNULL, stderr=open(err_path, "ab"), creationflags=0)
        _process["popen"] = proc
        _process["since"] = now
        if _wait_healthy(20.0):
            _state["reason"] = "started"
            return True
        _state["reason"] = "start-timeout"
        return False
    except Exception as exc:
        _state["reason"] = f"spawn-error {exc}"
        return False


def _wait_healthy(seconds: float) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if deep_available(0.3):
            return True
        time.sleep(0.35)
    return False


def stop_deep_server():
    """Best-effort teardown (called on daemon shutdown if deep was used)."""
    p = _process["popen"]
    if p is not None:
        try:
            p.terminate()
            p.wait(timeout=4)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
    _process["popen"] = None


def status() -> dict:
    return {
        'enabled': DEEP_ENABLED,
        'available': deep_available(0.25),
        'reason': _state['reason'],
        'url': DEEP_URL,
        'model_ok': Path(DEEP_MODEL).exists(),
        'free_ram_gb': round(_free_ram_gb(), 2),
        'min_ram_gb': DEEP_MIN_RAM_GB,
    }


# ---------------------------------------------------------------------------
# Deep inference (serialized, additive, fail-back)
# ---------------------------------------------------------------------------
def deep_infer(messages, schema=None, timeout: float = 240) -> dict:
    """Run one serialized request on the deep tier. Raises on any failure.

    The caller MUST treat this as best-effort and fall back to the hot tier.
    """
    if _HOT_ACTIVE[0] > 0:
        _state["reason"] = "hot-busy"
        raise RuntimeError("hot tier generating; deep tier serialized")
    if not _DEEP_LOCK.acquire(blocking=False):
        _state["reason"] = "deep-busy"
        raise RuntimeError("deep tier already generating")
    try:
        if not ensure_deep_server():
            raise RuntimeError(_state.get("reason") or "deep server unavailable")
        _last_used["t"] = time.time()
        import requests as _requests
        body = {
            'model': os.environ.get('AURA_DEEP_MODEL_NAME', 'aura-deep:q4'),
            'messages': messages,
            'stream': True,
            'temperature': 0,
            'max_tokens': 768,
            'chat_template_kwargs': {'enable_thinking': False},
        }
        if schema:
            body['response_format'] = {'type': 'json_object', 'schema': schema}
        response = _requests.post(DEEP_URL + "/v1/chat/completions", json=body, timeout=timeout, stream=True)
        response.raise_for_status()
        content = ''
        started = time.time()
        for line in response.iter_lines():
            if time.time() - started > timeout:
                raise TimeoutError('Deep tier deadline exceeded')
            if not line:
                continue
            decoded = line.decode('utf-8') if isinstance(line, bytes) else line
            if not decoded.startswith('data: '):
                continue
            data_str = decoded[6:].strip()
            if data_str == '[DONE]':
                break
            chunk = json.loads(data_str)
            tok = chunk.get('choices', [{}])[0].get('delta', {}).get('content') or ''
            content += tok
        response.close()
        cleaned = re.sub(r' thinking.*? response', '', content, flags=re.DOTALL).strip()
        return json.loads(cleaned or content)
    finally:
        _DEEP_LOCK.release()


def plan_with_deep(messages, schema, prompt: str, context: str = ""):
    """Best-effort deep planning: returns a parsed proposal dict or None.

    Only attempts when additive routing is on AND the router escalates AND the
    deep tier can be brought up. Any failure returns None so propose() falls
    back to the trusted hot 4B.
    """
    if not DEEP_ENABLED:
        return None
    if route_tier(prompt, context) != 'deep':
        return None
    try:
        return deep_infer(messages, schema=schema)
    except Exception:
        return None


def try_exit_idle_loop():
    pass
