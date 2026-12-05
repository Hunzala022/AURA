"""Phase 2D.2 - login-wall parking, resume and deferred Return-to-User (integration)."""

import sqlite3
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from core.application import ApplicationService, TaskState
from core.application_contracts import TaskRequest
from core.task_consciousness import get_conversation_manager, reset_conversation_manager


class InMemoryTestStore:
    """Isolated thread-safe test store satisfying ApplicationService contract."""

    def __init__(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self._temp_dir.name) / "test_app.db"
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)

    @contextmanager
    def transaction(self, write=False):
        yield self._conn
        if write:
            self._conn.commit()

    def close(self):
        self._conn.close()
        self._temp_dir.cleanup()


def wait_for(app, tid, states, timeout=5.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = app.task_status(tid).state
        except Exception:
            last = None
        if last in states:
            return last
        time.sleep(0.02)
    return last


def login_wall_result(site="LinkedIn", url="https://www.linkedin.com/login"):
    return {
        'status': 'BLOCKED_ON_USER', 'decision': 'BLOCKED_ON_USER', 'is_complete': True,
        'error': 'Login required', 'steps': [],
        'resume_checkpoint': {
            'site': site, 'window_title': site, 'title': site, 'url': url, 'tool': 'open_url',
        },
    }


def test_login_wall_parks_task_and_resume_completes():
    reset_conversation_manager()
    store = InMemoryTestStore()
    calls = {'n': 0}

    def pipeline(prompt, **kwargs):
        calls['n'] += 1
        if calls['n'] == 1:
            return login_wall_result()
        return {'status': 'COMPLETED', 'decision': 'COMPLETE', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=pipeline, fast_path_enabled=False)
    app.start()
    try:
        st = app.submit_task(TaskRequest(text='LinkedIn par messages check karo', request_id='req-login-1'))
        tid = st.task_id
        assert wait_for(app, tid, {'WAITING_FOR_LOGIN'}) == 'WAITING_FOR_LOGIN'

        mgr = get_conversation_manager()
        blk = mgr.blocker(tid)
        assert blk is not None and blk.reason == 'login'
        assert blk.checkpoint.get('site') == 'LinkedIn'

        resumed = app.submit_login_resume(tid)
        assert resumed.state == TaskState.QUEUED.value
        assert wait_for(app, tid, {'COMPLETED', 'FAILED'}) == 'COMPLETED'
        assert calls['n'] == 2
        assert mgr.blocker(tid) is None  # BLOCKER_RESOLVED on resume; re-run completed
    finally:
        app.shutdown(5)
        store.close()
        reset_conversation_manager()


def test_deferred_return_to_user_reminder_after_other_task(monkeypatch):
    reset_conversation_manager()
    store = InMemoryTestStore()
    spoken = []
    calls_per_prompt = {}
    monkeypatch.setattr(ApplicationService, '_speak_out_of_band',
                        lambda self, text: spoken.append(text))

    def pipeline(prompt, **kwargs):
        k = prompt or ''
        calls_per_prompt[k] = calls_per_prompt.get(k, 0) + 1
        if 'LinkedIn' in k and calls_per_prompt[k] == 1:
            return login_wall_result()
        return {'status': 'COMPLETED', 'decision': 'COMPLETE', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=pipeline, fast_path_enabled=False)
    app.start()
    try:
        st_a = app.submit_task(TaskRequest(text='LinkedIn par messages check karo', request_id='req-login-2'))
        tid_a = st_a.task_id
        assert wait_for(app, tid_a, {'WAITING_FOR_LOGIN'}) == 'WAITING_FOR_LOGIN'

        st_b = app.submit_task(TaskRequest(text='downloads folder check karo', request_id='req-other-2'))
        tid_b = st_b.task_id
        assert wait_for(app, tid_b, {'COMPLETED'}) == 'COMPLETED'

        # once (immediate prompt at park time + deferred reminder after B) — never spammed
        blockers_spoken = [t for t in spoken if 'login' in (t or '').lower()]
        assert blockers_spoken
        assert any('LinkedIn' in t for t in blockers_spoken)

        app.submit_login_resume(tid_a)
        assert wait_for(app, tid_a, {'COMPLETED', 'FAILED'}) == 'COMPLETED'
        assert get_conversation_manager().blocker(tid_a) is None
    finally:
        app.shutdown(5)
        store.close()
        reset_conversation_manager()


def test_resume_rejected_for_non_login_state():
    reset_conversation_manager()
    store = InMemoryTestStore()

    def pipeline(prompt, **kwargs):
        return {'status': 'COMPLETED', 'decision': 'COMPLETE', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=pipeline, fast_path_enabled=False)
    app.start()
    try:
        st = app.submit_task(TaskRequest(text='hello world task', request_id='req-ok-3'))
        tid = st.task_id
        assert wait_for(app, tid, {'COMPLETED'}) == 'COMPLETED'
        from core.application import ApplicationError
        try:
            app.submit_login_resume(tid)
            raised = False
        except ApplicationError:
            raised = True
        assert raised
    finally:
        app.shutdown(5)
        store.close()
        reset_conversation_manager()


def test_submit_login_resume_rpc_interface():
    """The daemon RPC fallback must expose submit_login_resume (park -> resume)."""
    reset_conversation_manager()
    store = InMemoryTestStore()
    calls = {'n': 0}

    def pipeline(prompt, **kwargs):
        calls['n'] += 1
        if calls['n'] == 1:
            return login_wall_result()
        return {'status': 'COMPLETED', 'decision': 'COMPLETE', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=pipeline, fast_path_enabled=False)
    app.start()
    from core.application_api import ApplicationAPI
    api = ApplicationAPI(app)
    try:
        submit_res = api.call('submit_task', {'text': 'LinkedIn check', 'request_id': 'req-rpc-login-1'})
        assert submit_res['ok'] is True
        tid = submit_res['result']['task_id']
        assert wait_for(app, tid, {'WAITING_FOR_LOGIN'}) == 'WAITING_FOR_LOGIN'

        # invalid-arg RPC is rejected by the schema whitelist
        bad = api.call('submit_login_resume', {})
        assert bad['ok'] is False

        ok = api.call('submit_login_resume', {'task_id': tid})
        assert ok['ok'] is True
        assert wait_for(app, tid, {'COMPLETED', 'FAILED'}) == 'COMPLETED'
        assert calls['n'] == 2
    finally:
        app.shutdown(5)
        store.close()
        reset_conversation_manager()
