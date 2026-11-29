"""Opt-in per-task inference measurements; no persistent logging by default."""
from contextlib import contextmanager
from contextvars import ContextVar

_trace = ContextVar('aura_planning_trace', default=None)
_LAST_METRICS = {'tokens_per_second': None, 'ttft_ms': None}


@contextmanager
def collect_planning_trace():
    calls = []
    token = _trace.set(calls)
    try:
        yield calls
    finally:
        _trace.reset(token)


def record_call(record):
    calls = _trace.get()
    if calls is not None:
        calls.append(record)
    # Cheap global "last measured" summary for the /health diagnostics card.
    tps = record.get('tokens_per_second')
    if tps:
        _LAST_METRICS['tokens_per_second'] = tps
    ttft = record.get('ttft_seconds')
    if ttft is not None:
        _LAST_METRICS['ttft_ms'] = ttft * 1000.0


def latest_tokens_per_second():
    return _LAST_METRICS['tokens_per_second']


def latest_ttft_ms():
    return _LAST_METRICS['ttft_ms']
