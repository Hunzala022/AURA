"""Phase 2D: Event-Driven Shared Task & Conversation State Manager.

A durable, thread-safe task-event queue (Apache-Maka-style transition events)
plus a `ConversationAndTaskManager` that:
- parks tasks blocked on the user (login / approval) instead of silently dying,
- publishes structured transitions (TASK_STARTED, TASK_BLOCKED_LOGIN,
  TASK_BLOCKED_APPROVAL, TASK_COMPLETED, TASK_FAILED, BLOCKER_RESOLVED),
- enforces a Return-to-User Policy: exactly ONE natural spoken prompt when the
  user is free, never spamming the same task, never polling the LLM.

The control plane (core/control_plane.py) and the application service
(core/application.py) integrate it: login walls become WAITING_FOR_LOGIN parked
tasks (`submit_login_resume`), foreground completions speak a deferred reminder
when another task is still blocked, and `spoken_response_policy` keeps the chat
terse while speech stays conversational. A process-wide `get_conversation_manager()`
singleton keeps all layers consistent.

Pure stdlib on purpose; the control plane integrates it by calling these hooks.
"""
from __future__ import annotations

import re
import time
import threading
from dataclasses import dataclass, field
from typing import Any

TASK_EVENT_KINDS = {
    'TASK_STARTED', 'TASK_BLOCKED_LOGIN', 'TASK_BLOCKED_APPROVAL',
    'TASK_COMPLETED', 'TASK_FAILED', 'BLOCKER_RESOLVED',
}
BLOCKER_EVENT_KINDS = {'TASK_BLOCKED_LOGIN', 'TASK_BLOCKED_APPROVAL'}
HIGH_PRIORITY_KINDS = {'TASK_BLOCKED_LOGIN', 'TASK_BLOCKED_APPROVAL', 'TASK_COMPLETED', 'TASK_FAILED'}
_BLOCKER_DEDUP_S = 10.0
_MAX_EVENTS = 200

_DEDUP_HINT_RE = (r'(?:login|sign ?in|password|credential|ca(?:n|nn)ot proceed|blocked)',)


@dataclass(frozen=True)
class TaskEvent:
    kind: str
    task_id: str
    priority: str = 'SILENT'
    notified_to_user: bool = False
    created_at: float = field(default_factory=time.time)
    payload: dict = field(default_factory=dict)


@dataclass(frozen=True)
class BlockedTask:
    task_id: str
    reason: str          # 'login' | 'approval' | 'other'
    checkpoint: dict = field(default_factory=dict)
    registered_at: float = field(default_factory=time.time)


class TaskEventQueue:
    """Thread-safe, bounded, deduplicated transition-event queue."""

    def __init__(self):
        self._events: list[TaskEvent] = []
        self._lock = threading.Lock()

    def append(self, task_id: str, kind: str, *, priority: str = 'SILENT',
               payload: dict | None = None) -> TaskEvent | None:
        if kind not in TASK_EVENT_KINDS:
            raise ValueError(f'Unknown task event kind: {kind}')
        priority = 'HIGH' if kind in HIGH_PRIORITY_KINDS else (priority or 'SILENT')
        event = TaskEvent(kind, str(task_id), priority,
                          payload=dict(payload or {}))
        with self._lock:
            now = time.time()
            for existing in reversed(self._events):
                if existing.kind == kind and existing.task_id == event.task_id:
                    if now - existing.created_at < _BLOCKER_DEDUP_S:
                        return None  # dedupe rapid repeats
                    break
            self._events.append(event)
            if len(self._events) > _MAX_EVENTS:
                self._events[: len(self._events) - _MAX_EVENTS] = []
            return event

    def unnotified(self) -> list[TaskEvent]:
        with self._lock:
            return [e for e in self._events if not e.notified_to_user]

    def pending_blockers(self) -> list[TaskEvent]:
        with self._lock:
            return [e for e in self._events
                    if e.kind in BLOCKER_EVENT_KINDS and not e.notified_to_user]

    def pending_completions(self) -> list[TaskEvent]:
        with self._lock:
            return [e for e in self._events
                    if e.kind in ('TASK_COMPLETED', 'TASK_FAILED') and not e.notified_to_user]

    def mark_notified(self, task_id: str) -> int:
        with self._lock:
            n = 0
            for i, e in enumerate(self._events):
                if e.task_id == task_id and not e.notified_to_user:
                    self._events[i] = TaskEvent(e.kind, e.task_id, e.priority, True, e.created_at, e.payload)
                    n += 1
            return n

    def acknowledge(self, task_id: str) -> int:
        with self._lock:
            before = len(self._events)
            self._events = [e for e in self._events if e.task_id != task_id]
            return before - len(self._events)

    def reset(self) -> int:
        with self._lock:
            n = len(self._events)
            self._events = []
            return n


class ConversationAndTaskManager:
    """Shared task state + Return-to-User policy (event-driven, never polls LLM)."""

    def __init__(self, queue: TaskEventQueue | None = None):
        self.queue = queue or TaskEventQueue()
        self._blocked: dict[str, BlockedTask] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------- blocked tasks
    def register_blocked(self, task_id: str, reason: str, checkpoint: dict | None = None):
        if reason not in ('login', 'approval', 'other'):
            raise ValueError(f'Unsupported blocked reason: {reason}')
        reason = 'login' if reason == 'login' else ('approval' if reason == 'approval' else 'other')
        with self._lock:
            prior = self._blocked.get(task_id)
            self._blocked[task_id] = BlockedTask(task_id, reason, dict(checkpoint or {}))
        kind = 'TASK_BLOCKED_LOGIN' if reason == 'login' else 'TASK_BLOCKED_APPROVAL'
        self.queue.append(task_id, kind, priority='HIGH', payload={
            'reason': reason, 'checkpoint': dict(checkpoint or {})})
        return prior

    def resolve_blocked(self, task_id: str, *, verified: bool = True) -> bool:
        with self._lock:
            existed = task_id in self._blocked
            self._blocked.pop(task_id, None)
        if existed and verified:
            self.queue.append(task_id, 'BLOCKER_RESOLVED', priority='HIGH',
                              payload={'verified': True})
        return existed

    def pending_blockers(self) -> list[BlockedTask]:
        with self._lock:
            return list(self._blocked.values())

    def blocker(self, task_id: str) -> BlockedTask | None:
        with self._lock:
            return self._blocked.get(task_id)

    def mark_blocked_notified(self, task_id: str) -> int:
        """User was already told about this blocker: suppress re-prompt, keep it
        pending (registered) so a later completion can still remind about it."""
        n = self.queue.mark_notified(task_id)
        with self._lock:
            return 1 if task_id in self._blocked else n

    # ------------------------------------------------------------- completions
    def task_started(self, task_id: str):
        self.queue.append(task_id, 'TASK_STARTED', priority='SILENT')

    def task_finished(self, task_id: str, payload: dict | None = None):
        """Park a COMPLETED event (HIGH) but do NOT notify yet (deferred return)."""
        self.queue.append(task_id, 'TASK_COMPLETED', priority='HIGH', payload=dict(payload or {}))
        # a completed task is no longer blocked
        self.resolve_blocked(task_id, verified=True)

    def task_failed(self, task_id: str, payload: dict | None = None):
        self.queue.append(task_id, 'TASK_FAILED', priority='HIGH', payload=dict(payload or {}))
        self.resolve_blocked(task_id, verified=True)

    # ------------------------------------------------------------- return policy
    def _immediate_blocker_prompt(self, bt: BlockedTask) -> str:
        checkpoint = bt.checkpoint or {}
        target = (checkpoint.get('window_title') or checkpoint.get('site') or
                  checkpoint.get('app') or 'is kaam')
        if bt.reason == 'login':
            return (
                f'Sir, {target} ka kaam login karne ka intezar kar raha hai. '
                f'Aap sign in kar dein to main wahi kaam aage barha doon?'
            )
        if bt.reason == 'approval':
            return (
                f'Sir, {target} ke kaam ke liye aapki approval chahiye. '
                f'Approval dein to main turant aage barh jaaon?'
            )
        return f'Sir, {target} ka kaam aapke intezar mein hai. Kya aap abhi isay mukammal karein?'

    def _deferred_return_prompt(self, complete: TaskEvent, blocker: BlockedTask | None,
                                language: str = 'roman_urdu') -> str:
        """The deferred Return-to-User sentence is generated by the unified
        `spoken_response_policy` (summary + optionally a still-parked blocker's
        reminder), so the chat/voice wording has ONE policy owner."""
        if blocker is not None:
            target = (blocker.checkpoint or {}).get('window_title') or \
                     (blocker.checkpoint or {}).get('site') or 'pichla kaam'
            pol_state = 'COMPLETED' if complete.kind == 'TASK_COMPLETED' else 'FAILED'
            pol = spoken_response_policy('', pol_state,
                                         [{'window_title': target, 'site': target}],
                                         language=language,
                                         summary=(complete.payload or {}).get('summary') or '')
            return pol['speech']
        head = (complete.payload or {}).get('summary') or 'aapka pichla kaam'
        done = 'ok hai' if complete.kind == 'TASK_COMPLETED' else 'mukammal nahi ho saka'
        return f'Sir, {head} {done}.'

    def next_prompt(self, language: str = 'roman_urdu', *, force: bool = False) -> str | None:
        """Return-to-User Policy: at most ONE natural prompt per call.

        Priority: unnotified HIGH blocker -> (deferred) completion + blocker
        reminder -> plain completion. Marks events notified so nothing spams;
        a delivered blocker stays pending (unresolved) for later reminders.
        """
        with self._lock:
            pending = list(self._blocked.values())

        pending_by_id = {bt.task_id: bt for bt in pending}
        login_events = [e for e in self.queue.pending_blockers()
                        if e.kind == 'TASK_BLOCKED_LOGIN']

        # 1. Immediate blocker (never yet reported): notify + speak once.
        if login_events:
            ev = login_events[0]
            bt = pending_by_id.get(ev.task_id)
            self.queue.mark_notified(ev.task_id)
            if bt is not None:
                return self._immediate_blocker_prompt(bt)
            with self._lock:
                self._blocked.pop(ev.task_id, None)
            return f'Sir, task {ev.task_id} aapke intezar mein hai.'

        # 2. Deferred return-to-user: one natural sentence after foreground work,
        #    reminding about any still-pending (unresolved) login blocker.
        completions = self.queue.pending_completions()
        if completions:
            comp = completions[0]
            reminder = next((bt for tid, bt in pending_by_id.items() if tid != comp.task_id), None)
            if reminder is None and comp.kind == 'TASK_COMPLETED':
                reminder = pending_by_id.get(comp.task_id)
            prompt = self._deferred_return_prompt(comp, reminder, language)
            self.queue.mark_notified(comp.task_id)
            return prompt

        return None

    # ------------------------------------------------------------- introspection
    def state(self) -> dict:
        with self._lock:
            blockers = [{'task_id': b.task_id, 'reason': b.reason, 'checkpoint': b.checkpoint}
                        for b in self._blocked.values()]
        unnotified = self.queue.unnotified()
        return {
            'blockers': blockers,
            'blocked_count': len(blockers),
            'unnotified_events': [{'task_id': e.task_id, 'kind': e.kind, 'priority': e.priority}
                                  for e in unnotified],
            'unnotified_high': [{'task_id': e.task_id, 'kind': e.kind} for e in unnotified
                                if e.priority == 'HIGH'],
        }


def spoken_response_policy(user_intent: str, verified_task_state: str,
                           active_blockers: list, language: str = 'roman_urdu',
                           summary: str | None = None) -> dict:
    """Unified Spoken Response Policy: 1-2 natural sentences.

    `visible` stays terse/factual for the chat; `speech` is conversational and
    a bit longer, aware of blocked tasks. Never invents facts beyond
    `verified_task_state` and `active_blockers`. `summary` (the verified task
    summary) is carried into the spoken line when present.
    """
    language = 'english' if str(language).lower() == 'english' else 'roman_urdu'
    blockers = list(active_blockers or [])
    state = str(verified_task_state or '').strip().upper()
    en = language == 'english'
    summary = (summary or '').strip()

    if not en:
        if state in ('COMPLETED', 'SUCCESS'):
            if blockers:
                tgt = (blockers[0].get('window_title') or blockers[0].get('site') or 'pichla kaam')
                head = f'Sir, {summary}.' if summary else 'Aapka kaam mukammal ho gaya hai.'
                return {'visible': f'Ho gaya. {tgt} abhi login ke intezar mein hai.',
                        'speech': f'{head} Waise {tgt} abhi login ka intezar kar raha hai — kya aap abhi login kar rahe hain?'}
            if summary:
                return {'visible': summary, 'speech': f'Sir, {summary}. Aur koi kaam ho to bata dena.'}
            return {'visible': 'Ho gaya.', 'speech': 'Aapka kaam kamyabi se mukammal ho gaya hai. Aur koi kaam ho to bata dena.'}
        if state in ('FAILED', 'ERROR'):
            return {'visible': 'Kaam mukammal nahi ho saka.', 'speech': 'Maaf kijiye, yeh kaam mukammal nahi ho saka. Kya aap chahte hain ke main dobara koshish karoond? ' + ('Aur note karein: pichla kaam abhi intezar mein hai.' if blockers else '')}
        if state in ('BLOCKED_ON_USER', 'WAITING_FOR_APPROVAL', 'WAITING_FOR_LOGIN'):
            return {'visible': 'Aapki zaroorat hai.', 'speech': 'Sir, is kaam ke liye aapka login ya approval chahiye. Aap ready hon to main aage barh jaaon?'}
        return {'visible': user_intent or 'Kya karna hai?', 'speech': user_intent or 'Main aapki kya madad kar sakta hoon?'}

    if state in ('COMPLETED', 'SUCCESS'):
        if blockers:
            tgt = (blockers[0].get('window_title') or blockers[0].get('site') or 'the other task')
            head = f'{summary} Done.' if summary else 'Your task is done.'
            return {'visible': f'Done. {tgt} is waiting for login.',
                    'speech': f'{head} By the way, {tgt} is still waiting for you to log in — shall I continue once you are in?'}
        if summary:
            return {'visible': summary, 'speech': f'{summary} Let me know if you need anything else.'}
        return {'visible': 'Done.', 'speech': 'Your task completed successfully. Let me know if there is anything else.'}
    if state in ('FAILED', 'ERROR'):
        return {'visible': 'The task could not be completed.', 'speech': 'Sorry, that task could not be completed. ' + ('Also, a previous task is still waiting for you.' if blockers else 'Would you like me to try again?')}
    if state in ('BLOCKED_ON_USER', 'WAITING_FOR_APPROVAL', 'WAITING_FOR_LOGIN'):
        return {'visible': 'Your action is needed.', 'speech': 'This task needs your login or approval. Let me know when you are ready and I will continue.'}
    return {'visible': user_intent or 'How can I help?', 'speech': user_intent or 'How can I help you?'}


# --------------------------------------------------------------------------
# Process-wide shared instance: control_plane, application and voice all read
# the SAME blocked-task / event state so a parked login task is never lost and
# the Return-to-User prompt speaks exactly once.
# --------------------------------------------------------------------------
_SINGLETON_LOCK = threading.Lock()
_SINGLETON: ConversationAndTaskManager | None = None


def get_conversation_manager() -> ConversationAndTaskManager:
    """Return the shared ConversationAndTaskManager (created once, thread-safe)."""
    global _SINGLETON
    if _SINGLETON is None:
        with _SINGLETON_LOCK:
            if _SINGLETON is None:
                _SINGLETON = ConversationAndTaskManager()
    return _SINGLETON


def reset_conversation_manager() -> ConversationAndTaskManager | None:
    """Replace the shared instance (test/diagnostics use only). Returns the old one."""
    global _SINGLETON
    with _SINGLETON_LOCK:
        old, _SINGLETON = _SINGLETON, None
    return old


# --------------------------------------------------------------------------
# Natural-language login-resume detection (plan 2D: "ho gaya" / "I logged in"
# -> auto-resume the parked WAITING_FOR_LOGIN task). Pure + conservative; the
# caller only acts when at least one task is actually parked on login.
# --------------------------------------------------------------------------
_STRONG_LOGIN_RESUME_RE = re.compile(
    r'\b(?:'
    r'logged\s*in|log\s*in\s+(?:kar|karo|ho|hoga|mukammal)|login\s*(?:kar|karo|ho|gaya|geya)|'
    r'sign\s*in\s+(?:kar|karo|ho|gaya|geya)|signin'
    r')\b',
    re.IGNORECASE,
)
_SHORT_DONE_RE = re.compile(
    r'^(?:ho\s+gaya|ho\s+geya|ho\s+gayi|ho\s+chuka|ho\s+chuki|done|kar\s+liya|kar\s+diya|'
    r'kro\s+resume|resume|continue)\W*$',
    re.IGNORECASE,
)


def is_login_resume_intent(text: str) -> bool:
    """True when the user is signalling they have (just) logged in, so a task parked
    on WAITING_FOR_LOGIN can be resumed. Conservative: a clear login/sign-in verb wins;
    a short completion phrase ("ho gaya" / "done") counts only because the caller also
    requires parked tasks, and a multi-word general sentence never matches."""
    t = str(text or '').strip()
    if not t:
        return False
    if _STRONG_LOGIN_RESUME_RE.search(t):
        return True
    return len(t.split()) <= 4 and bool(_SHORT_DONE_RE.match(t))
