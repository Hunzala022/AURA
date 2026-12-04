"""Single global Desktop Input Lock (Phase 3B).

Every AURA flow that moves the physical mouse, steals window focus, or sends
keystrokes must acquire this lock first, so two agents never fight over the
user's keyboard and mouse. `browser_agent`, `os_agent` and the Visual Desktop
loop all share it.
"""
from __future__ import annotations

from contextlib import contextmanager
import threading

_DESKTOP_INPUT_LOCK = threading.RLock()


@contextmanager
def desktop_input_lock(timeout: float = 60.0):
    """Acquire the process-wide desktop input lock (reentrant, same-thread ok)."""
    if not _DESKTOP_INPUT_LOCK.acquire(timeout=timeout):
        raise RuntimeError('Desktop input lock is held by another agent')
    try:
        yield
    finally:
        _DESKTOP_INPUT_LOCK.release()


def desktop_input_busy() -> bool:
    return _DESKTOP_INPUT_LOCK.locked()
