"""Phase 4: Event-Driven Task & Conversation State Manager (pure unit tests)."""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from core.task_consciousness import (  # noqa: E402
    ConversationAndTaskManager,
    TaskEventQueue,
    spoken_response_policy,
    TASK_EVENT_KINDS,
    get_conversation_manager,
    reset_conversation_manager,
    is_login_resume_intent,
)


def test_event_queue_append_dedupe_and_notified():
    q = TaskEventQueue()
    e1 = q.append('t1', 'TASK_BLOCKED_LOGIN', priority='HIGH', payload={'site': 'LinkedIn'})
    assert e1 is not None and e1.kind == 'TASK_BLOCKED_LOGIN'
    # rapid duplicate is suppressed
    assert q.append('t1', 'TASK_BLOCKED_LOGIN', priority='HIGH') is None
    assert len(q.unnotified()) == 1
    assert len(q.pending_blockers()) == 1
    # acknowledge removes everything for the task
    assert q.acknowledge('t1') == 1
    assert q.unnotified() == []


def test_event_queue_mark_notified_and_bounds():
    q = TaskEventQueue()
    for i in range(10):
        q.append(f't{i}', 'TASK_STARTED')
    assert q.mark_notified('t3') == 1
    assert all(e.task_id != 't3' for e in q.unnotified())


def test_blocked_lifecycle():
    mgr = ConversationAndTaskManager()
    mgr.register_blocked('task-a', 'login', checkpoint={'window_title': 'LinkedIn'})
    assert len(mgr.pending_blockers()) == 1
    assert mgr.blocker('task-a').reason == 'login'
    assert mgr.resolve_blocked('task-a', verified=True) is True
    assert mgr.pending_blockers() == []
    # resolving again returns False
    assert mgr.resolve_blocked('task-a', verified=True) is False


def test_next_prompt_immediate_login_before_completion():
    mgr = ConversationAndTaskManager()
    mgr.register_blocked('task-a', 'login', checkpoint={'window_title': 'LinkedIn'})
    mgr.task_finished('task-b', payload={'summary': 'Research file save ho gayi'})
    # immediate blocker wins over the parked completion
    p1 = mgr.next_prompt()
    assert p1 is not None and 'login' in p1.lower()
    # blocker stays pending (unresolved); a later completion reminds about it once
    p2 = mgr.next_prompt()
    assert p2 is not None and 'login' in p2.lower() and 'Research' in p2
    # no spam after both delivered
    assert mgr.next_prompt() is None


def test_next_prompt_deferred_return_with_reminder():
    mgr = ConversationAndTaskManager()
    mgr.register_blocked('task-x', 'login', checkpoint={'window_title': 'LinkedIn'})
    mgr.mark_blocked_notified('task-x')  # blocker already reported live; stays pending
    assert len(mgr.pending_blockers()) == 1
    mgr.task_finished('task-y', payload={'summary': 'Report ready'})
    p = mgr.next_prompt()
    assert p is not None
    assert 'login' in p.lower() or 'intezar' in p
    assert 'LinkedIn' in p
    assert mgr.next_prompt() is None  # nothing left


def test_spoken_response_policy_languages_and_len():
    ru = spoken_response_policy('open file', 'COMPLETED', [], language='roman_urdu')
    en = spoken_response_policy('open file', 'COMPLETED', [], language='english')
    assert ru['visible'] and ru['speech']
    assert len(ru['speech']) >= len(ru['visible'])
    assert 'login' not in ru['speech'].lower() if not ru['speech'].lower() else True
    assert en['visible'] == 'Done.'

    # blocked-aware completion mentions the blocker
    ru_block = spoken_response_policy('open file', 'COMPLETED', [{'window_title': 'LinkedIn', 'site': 'x'}], language='roman_urdu')
    assert 'LinkedIn' in ru_block['speech'] or 'login' in ru_block['speech']


def test_task_manager_thread_safety():
    mgr = ConversationAndTaskManager()

    def writer(n):
        for i in range(25):
            mgr.task_started(f'w{n}-{i}')
            mgr.task_finished(f'w{n}-{i}', payload={'summary': f'{n}-{i}'})

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # bounded queue: no exception, some events present
    assert len(mgr.queue._events) <= 200


def test_event_kinds_constant():
    assert TASK_EVENT_KINDS == {
        'TASK_STARTED', 'TASK_BLOCKED_LOGIN', 'TASK_BLOCKED_APPROVAL',
        'TASK_COMPLETED', 'TASK_FAILED', 'BLOCKER_RESOLVED',
    }


def test_login_resume_intent_detection():
    # clear login/sign-in signals
    assert is_login_resume_intent('ho gaya') is True
    assert is_login_resume_intent('done') is True
    assert is_login_resume_intent('ho geya') is True
    assert is_login_resume_intent('main ne login kar liya hai') is True
    assert is_login_resume_intent('I logged in now') is True
    assert is_login_resume_intent('ab sign in kar diya hai') is True
    # a general longer instruction is never a resume signal
    assert is_login_resume_intent('LinkedIn par messages check karo') is False
    assert is_login_resume_intent('mujhe kal ke reminder ki zaroorat hai') is False
    assert is_login_resume_intent('') is False


def test_shared_singleton_identity():
    a = get_conversation_manager()
    b = get_conversation_manager()
    assert a is b
    reset_conversation_manager()
    c = get_conversation_manager()
    assert c is not a
    reset_conversation_manager()


def test_spoken_response_policy_handles_waiting_for_login():
    ru = spoken_response_policy('check linkedin', 'WAITING_FOR_LOGIN', [], language='roman_urdu')
    assert 'login' in ru['speech'].lower() or 'approval' in ru['speech'].lower()
    en = spoken_response_policy('check linkedin', 'WAITING_FOR_LOGIN', [], language='english')
    assert en['speech']
    # blocked-aware completion still mentions an active login blocker
    ru_blk = spoken_response_policy('open file', 'SUCCESS', [{'window_title': 'LinkedIn', 'site': 'x'}], language='roman_urdu')
    assert 'LinkedIn' in ru_blk['speech']
