"""Local software application service. Only the worker owns pipeline execution.

This is an in-process trusted-host API, not an unauthenticated network server.
Public methods accept value DTOs only; constructor dependencies are host-owned.
"""
from collections import deque
from dataclasses import asdict, dataclass, field, replace
from enum import Enum
import inspect
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
from uuid import uuid4

from core.application_contracts import (Settings, TaskRequest, TaskStatus, ApplicationEvent,
    EventKind, HardwareMode, LanguageMode, VoicePersona)
try:
    from core.approval import ApprovalRequest, ApprovalResponse, ApprovalDecision
except ImportError:
    import hashlib
    class ApprovalDecision(str, Enum):
        APPROVED = 'approved'
        DENIED = 'denied'
        UNAVAILABLE = 'unavailable'

    @dataclass(frozen=True)
    class ApprovalRequest:
        request_id: str
        task_id: str
        action_json: str
        action_digest: str
        expires_at: float
        version: int = 1

        @classmethod
        def create(cls, task_id, action, lifetime_seconds=300):
            if not task_id or not 0 < lifetime_seconds <= 300:
                raise ValueError('Task identity and bounded approval lifetime required')
            body = json.dumps(action, sort_keys=True, separators=(',', ':'), allow_nan=False)
            return cls(str(uuid4()), task_id, body, hashlib.sha256(body.encode()).hexdigest(),
                       time.monotonic()+lifetime_seconds)

    @dataclass(frozen=True)
    class ApprovalResponse:
        request_id: str
        action_digest: str
        decision: ApprovalDecision
        version: int = 1

from core.execution_control import (
    ExecutionCancelled, TaskDAG, DAGNode, MicroDAGExecutor, build_plan_dag,
    IterativeLoopController, StepObservation, trace_completed_cleanly,
    trace_unresolved_action_failures
)
try:
    from core.sanitization import sanitize_content
except ImportError:
    def sanitize_content(raw: str) -> str:
        return str(raw) if raw is not None else ""

from core.task_consciousness import get_conversation_manager  # noqa: E402  (shared task/voice state)


class TaskState(str, Enum):
    QUEUED='QUEUED'
    PLANNING='PLANNING'
    RUNNING='RUNNING'
    WAITING_FOR_APPROVAL='WAITING_FOR_APPROVAL'
    WAITING_FOR_LOGIN='WAITING_FOR_LOGIN'
    PAUSED='PAUSED'
    CANCELLING='CANCELLING'
    CANCELLED='CANCELLED'
    COMPLETED='COMPLETED'
    FAILED='FAILED'
    DENIED='DENIED'


TERMINAL={TaskState.CANCELLED, TaskState.COMPLETED, TaskState.FAILED, TaskState.DENIED}
TRANSITIONS={
    TaskState.QUEUED:{TaskState.PLANNING,TaskState.PAUSED,TaskState.CANCELLING,TaskState.FAILED},
    TaskState.PLANNING:{TaskState.RUNNING,TaskState.WAITING_FOR_LOGIN,TaskState.PAUSED,TaskState.CANCELLING,*TERMINAL},
    TaskState.RUNNING:{TaskState.PLANNING,TaskState.WAITING_FOR_APPROVAL,TaskState.WAITING_FOR_LOGIN,TaskState.PAUSED,TaskState.CANCELLING,*TERMINAL},
    TaskState.WAITING_FOR_APPROVAL:{TaskState.RUNNING,TaskState.PAUSED,TaskState.CANCELLING,TaskState.DENIED,TaskState.FAILED},
    TaskState.WAITING_FOR_LOGIN:{TaskState.QUEUED,TaskState.PAUSED,TaskState.CANCELLING,TaskState.CANCELLED,TaskState.FAILED,TaskState.DENIED},
    TaskState.PAUSED:{TaskState.QUEUED,TaskState.PLANNING,TaskState.RUNNING,TaskState.WAITING_FOR_APPROVAL,TaskState.CANCELLING,TaskState.FAILED},
    TaskState.CANCELLING:{TaskState.CANCELLED,TaskState.FAILED,TaskState.DENIED},
    **{state:set() for state in TERMINAL},
}


class ErrorCode(str, Enum):
    INVALID_REQUEST='invalid_request'
    PLANNING_FAILURE='planning_failure'
    POLICY_BLOCK='policy_block'
    APPROVAL_DENIAL='approval_denial'
    APPROVAL_TIMEOUT='approval_timeout'
    CANCELLATION='cancellation'
    TOOL_FAILURE='tool_failure'
    VERIFICATION_FAILURE='verification_failure'
    STORAGE_FAILURE='storage_failure'
    BROWSER_FAILURE='browser_failure'
    INTERNAL_FAILURE='internal_application_failure'
    INTERRUPTED='interrupted_by_restart'


class ApplicationError(Exception):
    def __init__(self, code):
        self.code=ErrorCode(code)
        super().__init__(self.code.value.replace('_',' '))


def settings_from_dict(data):
    if type(data) is not dict or set(data)-set(Settings.__dataclass_fields__):
        raise ValueError('Invalid settings fields')
    values=dict(data)
    for key,enum in [('hardware_mode',HardwareMode),('language',LanguageMode),('voice',VoicePersona)]:
        if key in values:values[key]=enum(values[key])
    return Settings(**values)


@dataclass(frozen=True)
class EventBatch:
    events: tuple[ApplicationEvent,...]
    cursor: int
    gap: bool
    snapshot: TaskStatus


class FastPathClassifier:
    """Deterministic two-tier dispatch router: Conversational Dialogue vs Tool Action."""
    ACTION_KEYWORDS = frozenset({
        'create', 'delete', 'remove', 'write', 'read', 'open', 'launch', 'close', 'kill',
        'copy', 'move', 'rename', 'find', 'search', 'research', 'locate', 'download', 'install',
        'execute', 'run', 'type', 'click', 'navigate', 'browse', 'send', 'message',
        'save', 'edit', 'modify', 'update', 'clean', 'screenshot', 'capture',
        'check', 'verify', 'inspect', 'review', 'status', 'test', 'setup', 'configure',
        'summarize', 'summarise',
        'kholo', 'khol', 'kholna', 'banao', 'banayein', 'likho', 'likhein', 'parho',
        'bhejo', 'chalao', 'dhundo', 'hatao', 'karo', 'kro', 'kijiye', 'karke', 'karna'
    })
    PATH_OR_EXT_PATTERN = re.compile(
        r'([a-zA-Z]:[\\/]|/|[\\/]|https?://|www\.|\.(txt|csv|py|json|exe|pdf|docx?|xlsx?|png|jpg|mp3|wav|zip|tar|gz|sh|bat|ps1|com|org|net|io)\b)',
        re.IGNORECASE
    )
    DIALOGUE_PATTERNS = (
        re.compile(r'^(hi|hello|hey|salam|assalam\s*o?\s*alaikum|aoa|hola|namaste|greetings)(\s+aura)?[\s!.,?]*$', re.I),
        re.compile(r'^(good\s+(morning|afternoon|evening|night|day))(\s+aura)?[\s!.,?]*$', re.I),
        re.compile(r'.*\b(can you hear me|are you (there|online|listening|ready)|kya aap sun sakte hain|sun rahe ho|meri aawaz aa rahi hai|test mic|testing)\b.*', re.I),
        re.compile(r'.*\b(who are you|who made you|what is your name|tum kaun ho|aap kaun hain|tumhara naam kya hai|aapka naam|what can you do|tum kya kar sakte ho|aap kya kar sakte hain|introduce yourself|apna taruf)\b.*', re.I),
        re.compile(r'.*\b(thank you|thanks|shukriya|meherbani|jazakallah|welcome|you\'re welcome)\b.*', re.I),
        re.compile(r'.*\b(bye|goodbye|see you|take care|allah hafiz|khuda hafiz)\b.*', re.I),
        re.compile(r'.*\b(how are you|how do you do|kaise ho|kya haal hai|kya chal raha hai|what\'s up|whats up|how\'s it going|tell me a joke|joke sunao|shayari sunao)\b.*', re.I),
        re.compile(r'^(what is|who is|why is|explain|define|tell me about|kya hota hai|kya hai)\s+[a-zA-Z0-9\s?]{2,60}\??$', re.I)
    )

    @classmethod
    def is_pure_dialogue(cls, text: str) -> bool:
        if not text or not text.strip():
            return False
        norm = text.strip()
        if cls.PATH_OR_EXT_PATTERN.search(norm):
            return False
        words = re.findall(r'[a-zA-Z_]+', norm.lower())
        for w in words:
            if w in cls.ACTION_KEYWORDS:
                return False
        for pat in cls.DIALOGUE_PATTERNS:
            if pat.search(norm):
                return True
        return False


@dataclass
class _Task:
    status: TaskStatus
    text: str=''
    output_text: str=''
    pause: bool=False
    cancel: bool=False
    pending: ApprovalRequest | None=None
    response: ApprovalResponse | None=None
    approval_error: ErrorCode | None=None
    approval_deadline: float | None=None
    sequence: int=0
    events: deque | None=None
    _holding_planning_lock: bool=False
    execution_trace: list = field(default_factory=list)
    trace_calls: list = field(default_factory=list)
    confirmed_approvals: dict = field(default_factory=dict)
    request: Any = None

    def __post_init__(self):
        if self.request is None:
            if (self.text or '').strip():
                self.request = TaskRequest(text=self.text, request_id=getattr(self.status, 'client_request_id', '') or 'req-default')
        elif not hasattr(self.request, 'text'):
            if str(self.request).strip():
                self.request = TaskRequest(text=str(self.request), request_id=getattr(self.status, 'client_request_id', '') or 'req-default')


class _InstanceLease:
    """Nonblocking OS lock; release is safe from any lifecycle caller thread."""
    def __init__(self,path):self.path=path;self.stream=None

    def acquire(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        stream=self.path.open('a+b')
        try:
            if stream.tell()==0:stream.write(b'\x00');stream.flush()
            stream.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.stream=stream
        except Exception:stream.close();raise

    def release(self):
        if self.stream is not None:
            self.stream.close();self.stream=None


class ApplicationService:
    """Multi-worker execution engine; software approvals wait on condition without HoL blocking.

    state_store/memory_factory are trusted composition-root seams, not API fields.
    Default startup requires the already selected AES-256 production backend.
    """
    def __init__(self, *, state_store=None, memory_factory=None, event_capacity=256, pipeline_executor=None, max_workers=4, fast_path_enabled=True, conversational_responder=None):
        if type(event_capacity) is not int or not 2<=event_capacity<=4096:
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        self._store=state_store
        self._production=state_store is None
        self._memory_factory=memory_factory
        self._pipeline_executor=pipeline_executor
        self._capacity=event_capacity
        self._cv=threading.Condition(threading.RLock())
        self._tasks={}
        self._queue=deque()
        self._settings=Settings()
        self._lifecycle='STOPPED'
        self._max_workers=max(1, min(max_workers, 16))
        self._threads=[]
        self._planning_lock=threading.Lock()
        self._fast_path_enabled=fast_path_enabled
        self._conversational_responder=conversational_responder
        self._lease=None
        self._failure=None
        self._voice=None
        self._proactive=None
        self._listeners=[]
        self._companion_listeners=[]
        self._approval_fanout={}      # action_digest -> list of tasks sharing an existing card
        self._approval_outcomes={}    # action_digest -> (ApprovalDecision, expires_at) resolved by primary

    def add_event_listener(self, listener):
        with self._cv:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_event_listener(self, listener):
        with self._cv:
            if listener in self._listeners:
                self._listeners.remove(listener)

    def add_companion_listener(self, listener):
        with self._cv:
            if listener not in self._companion_listeners:
                self._companion_listeners.append(listener)

    def remove_companion_listener(self, listener):
        with self._cv:
            if listener in self._companion_listeners:
                self._companion_listeners.remove(listener)

    def _on_proactive_notify(self, payload: dict):
        with self._cv:
            listeners = list(self._companion_listeners)
        for listener in listeners:
            try:
                listener(payload)
            except Exception:
                pass

    def task_output(self, task_id):
        with self._cv:
            task = self._tasks.get(task_id)
            return getattr(task, 'output_text', '') if task else None

    def task_trace(self, task_id):
        with self._cv:
            task = self._tasks.get(task_id)
            return list(getattr(task, 'execution_trace', [])) if task else []

    def task_detail(self, task_id):
        """Rich per-task snapshot for live progress streaming (frontend Task steps) & telemetry.

        Returns backend-shaped steps (step/tool/agent/status/output) drawn from the
        real execution_trace plus LLM/tool call telemetry and usage metrics.
        """
        with self._cv:
            task = self._tasks.get(task_id)
            if task is None:
                return {}
            status = task.status
            trace = list(getattr(task, 'execution_trace', None) or [])
            trace_calls = list(getattr(task, 'trace_calls', None) or [])
            steps = []
            tool_calls = []
            for i, obs in enumerate(trace, 1):
                if not isinstance(obs, dict):
                    continue
                tool = str(obs.get('tool') or '')
                agent = str(obs.get('agent') or '')
                verified = bool(obs.get('verified', True))
                raw_st = str(obs.get('status') or '').upper()
                step_num = int(obs.get('step') or i)
                if raw_st in ('BLOCKED', 'DENIED'):
                    ui_status = raw_st.lower()
                else:
                    ui_status = 'verified' if verified else 'failed'
                steps.append({
                    'step': step_num,
                    'tool': tool,
                    'agent': agent,
                    'status': ui_status,
                    'output': obs.get('observation'),
                })
                if tool:
                    tool_calls.append({
                        'kind': 'tool',
                        'step': step_num,
                        'tool': tool,
                        'agent': agent,
                        'status': raw_st or ('VERIFIED' if verified else 'FAILED'),
                        'verified': verified,
                        'error': obs.get('error'),
                    })
            steps.sort(key=lambda s: s['step'])  # steps may be recorded out of order

            # Include pending approval tool call when WAITING_FOR_APPROVAL
            if getattr(status, 'state', None) == TaskState.WAITING_FOR_APPROVAL.value and task.pending is not None:
                try:
                    pending_action = json.loads(task.pending.action_json)
                except Exception:
                    pending_action = {}
                p_tool = str(pending_action.get('tool') or '')
                if p_tool:
                    try:
                        from core.tools import TOOLS
                        p_agent = TOOLS[p_tool].agent if p_tool in TOOLS else ''
                    except Exception:
                        p_agent = ''
                    tool_calls.append({
                        'kind': 'tool',
                        'tool': p_tool,
                        'agent': p_agent,
                        'status': 'WAITING_FOR_APPROVAL',
                        'verified': False,
                        'parameters': pending_action.get('parameters') or {},
                    })

            llm_calls = []
            prompt_tokens = 0
            completion_tokens = 0
            llm_count = 0
            latency_ms = 0.0
            routed_tier = 'hot'
            for c in trace_calls:
                if not isinstance(c, dict):
                    continue
                purpose = str(c.get('purpose') or 'plan')
                pt = int(c.get('prompt_eval_count') or 0)
                ct = int(c.get('eval_count') or 0)
                elapsed_s = float(c.get('elapsed_seconds') or 0.0)
                if purpose == 'route_tier':
                    routed_tier = str(c.get('tier') or routed_tier)
                    llm_calls.append({
                        'kind': 'route',
                        'purpose': purpose,
                        'tier': routed_tier,
                        'score': c.get('score'),
                    })
                else:
                    llm_count += 1
                    prompt_tokens += pt
                    completion_tokens += ct
                    latency_ms += elapsed_s * 1000.0
                    llm_calls.append({
                        'kind': 'llm',
                        'purpose': purpose,
                        'tier': str(c.get('tier') or 'hot'),
                        'model': c.get('model'),
                        'prompt_tokens': pt,
                        'completion_tokens': ct,
                        'elapsed_seconds': round(elapsed_s, 4),
                        'ttft_seconds': c.get('ttft_seconds'),
                        'error': c.get('error'),
                    })

            instruction = ''
            try:
                if task.request is not None and hasattr(task.request, 'text'):
                    instruction = str(task.request.text or '')
                elif task.text:
                    instruction = str(task.text)
            except Exception:
                instruction = ''

            try:
                dt_stat = self.deep_tier_status()
            except Exception:
                dt_stat = {'enabled': False, 'available': False, 'reason': 'unavailable'}

            return {
                'task_id': task_id,
                'instruction': instruction or 'Executing instruction',
                'state': getattr(status, 'state', 'COMPLETED'),
                'current_step': (getattr(status, 'current_step', None)
                                 if getattr(status, 'current_step', None) is not None
                                 else (len(steps) if steps else 1)),
                'steps': steps,
                'success': bool(getattr(status, 'success', False)),
                'calls': llm_calls + tool_calls,
                'usage': {
                    'prompt_tokens': prompt_tokens,
                    'completion_tokens': completion_tokens,
                    'total_tokens': prompt_tokens + completion_tokens,
                    'llm_calls': llm_count,
                    'latency_ms': round(latency_ms, 1),
                },
                'deep_tier': {
                    'enabled': bool(dt_stat.get('enabled', False)),
                    'routed_tier': routed_tier,
                    'reason': dt_stat.get('reason', 'idle'),
                },
            }

    def _generate_dialogue(self, prompt: str) -> str:
        if self._conversational_responder is not None:
            try:
                return self._conversational_responder(prompt)
            except Exception:
                pass
        return self._default_dialogue(prompt)

    def _default_dialogue(self, prompt: str) -> str:
        """Conversational reply over the canonical local inference path.

        Uses structured chat messages instead of a hand-built chat template, so
        untrusted user text cannot forge role boundaries.
        """
        from core import inference
        from core.planning_trace import record_call
        started = time.perf_counter()
        profile: dict[str, Any] = {}
        err_name = None
        try:
            content, profile = inference.chat_json(
                [{'role': 'system', 'content': 'You are AURA, a responsive local AI assistant. '
                                              'Respond naturally, warmly and concisely in 1 to 2 spoken sentences.'},
                 {'role': 'user', 'content': prompt}],
                timeout=5.0, temperature=0.25, num_predict=40)
            clean = re.sub(r"<think(?:ing)?>.*?</think(?:ing)?>", "", content, flags=re.DOTALL).strip()
            return clean or "A.U.R.A. is online and ready."
        except Exception as exc:
            err_name = type(exc).__name__
            return "A.U.R.A. is online and ready."
        finally:
            record_call({
                'purpose': 'chat',
                'tier': 'hot',
                'model': profile.get('model', inference.MODEL_NAME),
                'elapsed_seconds': round(time.perf_counter() - started, 4),
                'eval_count': profile.get('eval_count'),
                'prompt_eval_count': profile.get('prompt_eval_count'),
                'error': err_name,
            })

    def _acquire_planning(self, task):
        if getattr(task, '_holding_planning_lock', False):
            return
        while self._lifecycle == 'READY' and not task.cancel:
            acquired = self._planning_lock.acquire(timeout=0.1)
            if acquired:
                task._holding_planning_lock = True
                return
        if task.cancel or self._lifecycle != 'READY':
            raise ExecutionCancelled()

    def _release_planning(self, task):
        if getattr(task, '_holding_planning_lock', False):
            task._holding_planning_lock = False
            try:
                self._planning_lock.release()
            except RuntimeError:
                pass

    def _prepare_summary_result(self, task, result: Any = None) -> dict:
        """Ensures the execution result dict includes concrete step outputs and traces for speech synthesis."""
        res = dict(result) if isinstance(result, dict) else {'status': 'COMPLETED', 'success': True}
        res.setdefault('status', 'COMPLETED')
        res.setdefault('success', True)

        steps = list(res.get('steps', []))
        if getattr(task, 'execution_trace', None):
            trace_steps = []
            for obs in task.execution_trace:
                if isinstance(obs, dict):
                    trace_steps.append({
                        'step': obs.get('step', 1),
                        'tool': obs.get('tool', ''),
                        'agent': obs.get('agent', ''),
                        'result': obs.get('observation'),
                        'output': obs.get('observation'),
                        'verified': obs.get('verified', True),
                        'status': obs.get('status', 'VERIFIED'),
                    })
            if not steps:
                steps = trace_steps
            else:
                existing_step_nums = {s.get('step') for s in steps if isinstance(s, dict) and 'step' in s}
                for ts in trace_steps:
                    if ts.get('step') not in existing_step_nums:
                        steps.append(ts)
        res['steps'] = steps

        if getattr(task, 'execution_trace', None):
            res['execution_trace'] = list(task.execution_trace)

        trace_calls = list(getattr(task, 'trace_calls', []) or [])
        tool_calls = [
            {
                'kind': 'tool',
                'tool': s.get('tool', ''),
                'agent': s.get('agent', ''),
                'status': s.get('status', ''),
                'verified': bool(s.get('verified')),
            }
            for s in steps if isinstance(s, dict) and s.get('tool')
        ]
        res['calls'] = trace_calls + tool_calls

        last_out = None
        if steps:
            for s in reversed(steps):
                if isinstance(s, dict):
                    v = s.get('result') if s.get('result') is not None else s.get('output')
                    if v is not None:
                        last_out = v
                        break
        res['last_output'] = last_out
        return res

    def _extract_final_summary(self, task, result: Any = None) -> str:
        """Extracts or synthesizes the concise verified answer for task completion and speech."""
        prompt_text = ''
        if getattr(task, 'request', None) and hasattr(task.request, 'text'):
            prompt_text = str(task.request.text or '')
        elif getattr(task, 'text', None):
            prompt_text = str(task.text or '')

        enriched_result = self._prepare_summary_result(task, result)

        if enriched_result.get('summary') and str(enriched_result['summary']).strip():
            return str(enriched_result['summary']).strip()

        try:
            from core.control_plane import summarize_for_speech
            try:
                summary = summarize_for_speech(prompt_text, enriched_result)
            except TypeError:
                summary = summarize_for_speech(enriched_result)
            if summary and str(summary).strip():
                return str(summary).strip()
        except (ImportError, AttributeError):
            pass

        if isinstance(enriched_result.get('outcome'), dict) and enriched_result['outcome'].get('summary'):
            return str(enriched_result['outcome']['summary']).strip()

        steps = enriched_result.get('steps', [])
        if steps:
            for s in reversed(steps):
                if isinstance(s, dict) and s.get('status') in ('VERIFIED', 'COMPLETED'):
                    val = s.get('result') if s.get('result') is not None else s.get('output')
                    if val is not None and str(val).strip():
                        if isinstance(val, (list, tuple)):
                            if len(val) == 0:
                                return "No matching items found."
                            return f"Found {len(val)} item(s): {', '.join(str(x) for x in val[:5])}."
                        return str(val).strip()

        if enriched_result.get('last_output') is not None and str(enriched_result['last_output']).strip():
            return str(enriched_result['last_output']).strip()

        if getattr(task, 'output_text', None) and str(task.output_text).strip():
            return str(task.output_text).strip()

        return "Task completed successfully."

    def _present_result_voice(self, task_id: str, summary_text: str):
        """Passes the verified final summary to VoiceService to speak the real answer."""
        if not summary_text:
            return
        try:
            v = self.voice()
            if hasattr(v, 'present_task_result'):
                try:
                    v.present_task_result(task_id, summary_text)
                except Exception:
                    pass
            elif hasattr(v, 'present_task'):
                def _fallback_present_task_result(tid, summary):
                    with getattr(v, 'lock', threading.Lock()):
                        for s in getattr(v, 'sessions', {}).values():
                            if getattr(s, 'task_id', None) == tid:
                                s.response = summary
                                s.speech_text = summary
                                return s.id
                    return None
                try:
                    setattr(v, 'present_task_result', _fallback_present_task_result)
                    v.present_task_result(task_id, summary_text)
                except Exception:
                    pass
        except Exception:
            pass

    # --------------------------------------------------------- task consciousness
    def _speak_out_of_band(self, text: str) -> None:
        """Speak a proactive Return-to-User / blocker prompt without a task card."""
        if not text:
            return
        try:
            v = self.voice()
            if v is not None and hasattr(v, 'speak_text'):
                v.speak_text(text)
        except Exception:
            pass

    def _conversation_task_started(self, task_id: str) -> None:
        try:
            get_conversation_manager().task_started(task_id)
        except Exception:
            pass

    def _park_on_login(self, task_id: str, checkpoint: dict) -> None:
        """Register a login blocker, publish TASK_BLOCKED_LOGIN and speak ONE immediate prompt."""
        try:
            mgr = get_conversation_manager()
            mgr.register_blocked(task_id, 'login', checkpoint=checkpoint)
            prompt = mgr.next_prompt(force=True) if mgr.pending_blockers() else None
            if prompt:
                self._speak_out_of_band(prompt)
        except Exception:
            pass

    def _conversation_terminal(self, task_id: str, state: TaskState, output_text: str = '') -> None:
        """Publish the terminal transition to the shared manager and, when a COMPLETED
        foreground task leaves a DIFFERENT task parked on login, speak the single
        deferred Return-to-User reminder (never spamming). A completion with no other
        park is drained silently so the FIFO never points at a stale summary."""
        try:
            mgr = get_conversation_manager()
            if state == TaskState.COMPLETED:
                mgr.task_finished(task_id, payload={'summary': output_text or ''})
                others = [b for b in mgr.pending_blockers() if b.task_id != task_id]
                if others:
                    prompt = mgr.next_prompt()
                    if prompt:
                        self._speak_out_of_band(prompt)
                    else:
                        mgr.queue.mark_notified(task_id)
                else:
                    # The summary already spoken by _present_result_voice is the single
                    # response; mark this completion delivered so a later parked task
                    # can never be reminded with THIS stale summary.
                    mgr.queue.mark_notified(task_id)
            elif state in (TaskState.FAILED, TaskState.CANCELLED, TaskState.DENIED):
                # Failures surface an error card to the user; drain their terminal
                # event so it can never be mis-referenced by a later return-to-user.
                mgr.task_failed(task_id, payload={'summary': output_text or ''})
                mgr.queue.mark_notified(task_id)
        except Exception:
            pass

    def submit_login_resume(self, task_id: str):
        """Resume a task parked on WAITING_FOR_LOGIN after the user signs in.

        The task re-runs its original instruction; the pipeline re-verifies
        login_required on the next open/observe step (never assumes success).
        """
        with self._cv:
            self._ready()
            task = self._task(task_id)
            if TaskState(task.status.state) != TaskState.WAITING_FOR_LOGIN or task.cancel:
                raise ApplicationError(ErrorCode.INVALID_REQUEST)
            try:
                instruction = (str(task.request.text) if getattr(task, 'request', None) is not None
                               and hasattr(task.request, 'text') else str(task.text or ''))
            except Exception:
                instruction = str(task.text or '')
            task.text = instruction
            task.pause = False
            task.pending = None
            task.response = None
            self._transition(task, TaskState.QUEUED)
            if task_id not in self._queue:
                self._queue.append(task_id)
            self._cv.notify_all()
        try:
            get_conversation_manager().resolve_blocked(task_id, verified=True)
        except Exception:
            pass
        return task.status

    def conversation_status(self):
        """Read-only view of the shared task consciousness (blocked/parked tasks + events)."""
        try:
            from core.task_consciousness import get_conversation_manager
            return get_conversation_manager().state()
        except Exception:
            return {'blockers': [], 'blocked_count': 0, 'unnotified_events': [], 'unnotified_high': []}

    def parked_login_task_ids(self):
        """Task ids currently parked on WAITING_FOR_LOGIN (resumable after sign-in)."""
        with self._cv:
            return [
                tid for tid, t in self._tasks.items()
                if not getattr(t, 'cancel', False)
                and TaskState(t.status.state) == TaskState.WAITING_FOR_LOGIN
            ]

    def resume_parked_logins(self):
        """Auto-resume every task parked on WAITING_FOR_LOGIN (used after the user says
        'ho gaya' / 'I logged in'). Returns the list of resumed task ids; the pipeline
        re-verifies login_required on its next open/observe step."""
        resumed = []
        for tid in self.parked_login_task_ids():
            try:
                self.submit_login_resume(tid)
                resumed.append(tid)
            except Exception:
                pass
        return resumed

    def create_dag_executor(self, steps: list, step_runner: Any, max_concurrency: int = 4) -> MicroDAGExecutor:
        """Instantiates a MicroDAGExecutor for dependency-aware concurrent step execution."""
        dag = build_plan_dag(steps)
        return MicroDAGExecutor(dag, step_runner, max_concurrency=max_concurrency)

    def start(self):
        with self._cv:
            if self._lifecycle!='STOPPED':raise ApplicationError(ErrorCode.INVALID_REQUEST)
            self._lifecycle='STARTING'
            try:
                if self._pipeline_executor is not None:
                    _ = self._pipeline_executor
                else:
                    from core.control_plane import execute_pipeline  # Validate required service imports before READY.
                if self._production:
                    from core.storage_selection import encrypted_paths, production_memory
                    from core.encrypted_storage import EncryptedSQLite, storage_key
                    paths=encrypted_paths()
                    if paths is None:raise ValueError('AES-256 selection required')
                    key=storage_key(paths['key'],data_paths=paths.values())
                    self._store=EncryptedSQLite(paths['memory'].parent/'application.aes',key,'application-v1')
                    # Authenticate required state without running inference or embeddings.
                    for name,purpose,table in [('memory','memory','session_logs'),('quota','communication-quota','attempts')]:
                        with EncryptedSQLite(paths[name],key,purpose).transaction() as db:
                            db.execute('SELECT COUNT(*) FROM '+table).fetchone()
                    self._memory_factory=production_memory
                store_path = getattr(self._store, 'path', None)
                if store_path is not None:
                    self._lease=_InstanceLease(Path(store_path).with_suffix('.owner.lock'))
                    self._lease.acquire()
                with self._store.transaction(write=True) as db:
                    db.execute('CREATE TABLE IF NOT EXISTS app_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)')
                    db.execute('CREATE TABLE IF NOT EXISTS app_tasks (id TEXT PRIMARY KEY, request_id TEXT UNIQUE, body TEXT NOT NULL, sequence INTEGER NOT NULL)')
                    row=db.execute("SELECT value FROM app_meta WHERE name='settings'").fetchone()
                    self._settings=settings_from_dict(json.loads(row[0])) if row else Settings()
                    db.execute('INSERT OR REPLACE INTO app_meta VALUES (?,?)',('settings',json.dumps(asdict(self._settings))))
                    self._tasks={}
                    for ident,body,sequence in db.execute('SELECT id,body,sequence FROM app_tasks ORDER BY rowid'):
                        status=TaskStatus(**json.loads(body))
                        if TaskState(status.state) not in TERMINAL:
                            status=replace(status,state=TaskState.FAILED.value,success=False,approval_id=None,
                                           error_code=ErrorCode.INTERRUPTED.value,result_status='INTERRUPTED')
                            sequence+=1
                            db.execute('UPDATE app_tasks SET body=?,sequence=? WHERE id=?',(json.dumps(asdict(status)),sequence,ident))
                        task=_Task(status,sequence=sequence,events=deque(maxlen=self._capacity))
                        task.events.append(ApplicationEvent(ident,sequence,EventKind.TASK_STATE,status.state))
                        self._tasks[ident]=task
                self._queue.clear()
                self._failure=None
                self._lifecycle='READY'
                try:
                    from core.proactive_companion import ProactiveCompanion, set_active_companion
                    p_store = None
                    p_key = None
                    if not self._production and store_path is not None:
                        p_store = Path(store_path).with_name('proactive_test.db')
                        p_key = Path(store_path).with_name('proactive_test.key')
                    self._proactive = ProactiveCompanion(
                        enabled=bool(getattr(self._settings, 'proactive_companion_enabled', False)),
                        screen_context_consent=bool(getattr(self._settings, 'proactive_screen_context_consent', False)),
                        on_notify=self._on_proactive_notify,
                        store_path=p_store,
                        key_file=p_key,
                    )
                    set_active_companion(self._proactive)
                    self._proactive.start()
                except Exception:
                    self._proactive = None
                self._threads=[
                    threading.Thread(target=self._worker, name=f'aura-worker-{i}', daemon=False)
                    for i in range(self._max_workers)
                ]
                for t in self._threads:
                    t.start()
            except Exception:
                if self._lease is not None:
                    try:self._lease.release()
                    except Exception:pass
                    self._lease=None
                self._lifecycle='FAILED';self._failure=ErrorCode.STORAGE_FAILURE.value
                raise ApplicationError(ErrorCode.STORAGE_FAILURE) from None
        return self.health()

    def health(self):
        with self._cv:
            return {'version':1,'state':self._lifecycle,'error_code':self._failure,
                    'storage':'aes256_gcm','approval_provider':'software','hardware_required':False,
                    'voice_engine':self._voice is not None,'memory_status':'available' if self._lifecycle=='READY' else 'unavailable'}

    def language_preference(self):
        with self._cv:
            with self._store.transaction() as db:
                row=db.execute("SELECT value FROM app_meta WHERE name='language_preference'").fetchone()
            return row[0] if row and row[0] in ('english','roman_urdu') else None

    def remember_language(self,language):
        if language not in ('english','roman_urdu'):raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            with self._store.transaction(write=True) as db:
                db.execute('INSERT OR REPLACE INTO app_meta VALUES (?,?)',('language_preference',language))

    def voice(self):
        with self._cv:
            self._ready()
            if self._voice is None or getattr(self._voice, 'closed', False) is True:
                from core.voice import VoiceService
                self._voice=VoiceService(self)
            return self._voice

    def audio_devices(self):
        from core.voice_audio import devices
        return devices()

    def start_voice(self):return self.voice().start()
    def prepare_voice(self):return self.voice().prepare()
    def release_voice(self,session_id):self.voice().release(session_id);return True
    def cancel_voice(self,session_id):self.voice().cancel(session_id);return True
    def stop_speech(self):
        if self._voice:self._voice.stop_speech()
        return True
    def voice_status(self,session_id):return self.voice().snapshot(session_id)
    def voice_events(self,session_id,after_sequence=0):return self.voice().events(session_id,after_sequence)

    def _ready(self):
        if self._lifecycle!='READY':raise ApplicationError(ErrorCode.INTERNAL_FAILURE)

    def _task(self,task_id):
        if type(task_id) is not str or task_id not in self._tasks:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        return self._tasks[task_id]

    def _save(self,task):
        try:
            with self._store.transaction(write=True) as db:
                db.execute('INSERT INTO app_tasks VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,sequence=excluded.sequence',
                           (task.status.task_id,task.status.client_request_id,json.dumps(asdict(task.status)),task.sequence))
        except Exception:
            self._lifecycle='FAILED';self._failure=ErrorCode.STORAGE_FAILURE.value
            self._cv.notify_all()
            raise ApplicationError(ErrorCode.STORAGE_FAILURE) from None

    def _emit(self,task,kind,state,**kwargs):
        task.sequence+=1
        event = ApplicationEvent(task.status.task_id,task.sequence,kind,state,**kwargs)
        task.events.append(event)
        listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(event)
            except Exception:
                pass

    def _transition(self,task,state,**kwargs):
        old=TaskState(task.status.state);state=TaskState(state)
        if state!=old and state not in TRANSITIONS[old]:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        task.status=replace(task.status,state=state.value,**kwargs)
        if getattr(task, 'output_text', None):
            try:
                object.__setattr__(task.status, 'output_text', task.output_text)
            except Exception:
                pass
        self._emit(task,EventKind.TASK_STATE,state.value)
        self._save(task)
        self._cv.notify_all()

    def submit_task(self,request):
        try:
            if type(request) is not TaskRequest:raise ValueError()
            TaskRequest(**asdict(request))
        except Exception:raise ApplicationError(ErrorCode.INVALID_REQUEST) from None
        with self._cv:
            self._ready()
            if len(self._queue)>=64:raise ApplicationError(ErrorCode.INVALID_REQUEST)
            if any(t.status.client_request_id==request.request_id for t in self._tasks.values()):
                raise ApplicationError(ErrorCode.INVALID_REQUEST)
            ident=str(uuid4())
            task=_Task(
                TaskStatus(ident,TaskState.QUEUED.value,client_request_id=request.request_id),
                text=request.text,
                output_text='',
                request=request,
                events=deque(maxlen=self._capacity)
            )
            self._emit(task,EventKind.TASK_STATE,TaskState.QUEUED.value);self._save(task)
            self._tasks[ident]=task;self._queue.append(ident);self._cv.notify_all()
            return task.status

    def task_status(self,task_id):
        with self._cv:
            task = self._task(task_id)
            status = task.status
            out = getattr(task, 'output_text', '')
            try:
                object.__setattr__(status, 'output_text', out)
            except Exception:
                pass
            return status

    def history(self,limit=20):
        if type(limit) is not int or not 1<=limit<=1000:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:return tuple(t.status for t in list(self._tasks.values())[-limit:][::-1])

    def history_detail(self, limit=20):
        """History entries enriched with the REAL per-task steps/agents/tools so the
        UI never falls back to generic 'os_tool' placeholders (Fix 7c)."""
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            tasks = list(self._tasks.values())[-limit:][::-1]
            entries = []
            for task in tasks:
                detail = self.task_detail(task.status.task_id) if task.status else {}
                steps = detail.get('steps') or []
                tool = next((s.get('tool') for s in steps if s.get('tool')), '')
                agent = next((s.get('agent') for s in steps if s.get('agent')), '')
                entries.append({
                    'task_id': task.status.task_id,
                    'text': detail.get('instruction') or getattr(task, 'text', '') or 'Historical task',
                    'state': detail.get('state') or task.status.state,
                    'success': bool(getattr(task.status, 'success', False)),
                    'current_step': detail.get('current_step') or 1,
                    'steps': steps,
                    'tool': tool,
                    'agent': agent,
                })
            return entries

    def get_settings(self):
        with self._cv:return self._settings

    def _memory(self):
        """Cached handle to the production (encrypted) memory provider."""
        ref = getattr(self, '_memory_manager_ref', None)
        if ref is None:
            from core.storage_selection import production_memory
            factory = self._memory_factory if self._memory_factory is not None else production_memory
            ref = factory()
            self._memory_manager_ref = ref
        return ref

    @staticmethod
    def _memory_item(record: dict) -> dict:
        meta = record.get('metadata') or {}
        created = meta.get('createdAt') or meta.get('updatedAt') or ''
        raw_cat = meta.get('category') or 'saved_knowledge'
        cat = raw_cat if raw_cat in ('about_you', 'work_preferences', 'conversation_preferences', 'saved_knowledge') else 'saved_knowledge'
        return {
            'id': record.get('id', ''),
            'category': cat,
            'title': meta.get('title', str(record.get('content', ''))[:60]),
            'content': str(record.get('content', '')),
            'createdAt': created,
            'updatedAt': meta.get('updatedAt') or created,
            'sourceTaskId': meta.get('sourceTaskId'),
            'isEditable': True,
            'retentionType': 'deterministic_fact',
        }

    def memory_summary(self):
        mem = self._memory()
        items = mem.list_memories(1000)
        counts = {'about_you': 0, 'work_preferences': 0, 'conversation_preferences': 0, 'saved_knowledge': 0}
        for it in items:
            raw_cat = (it.get('metadata') or {}).get('category') or 'saved_knowledge'
            cat = raw_cat if raw_cat in counts else 'saved_knowledge'
            counts[cat] = counts.get(cat, 0) + 1
        try:
            size = mem.store.path.stat().st_size
        except Exception:
            size = sum(len(str(it.get('content', ''))) for it in items)
        return {
            'isEnabled': True,
            'totalItems': len(items),
            'categoryCounts': counts,
            'encryptedStorageBytes': int(size),
            'lastUpdated': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        }

    def memory_query(self, searchTerm='', category='all', limit=50):
        mem = self._memory()
        items = mem.list_memories(int(limit) if isinstance(limit, int) and limit > 0 else 50)
        if category and str(category) != 'all':
            items = [it for it in items if (it.get('metadata') or {}).get('category') == str(category)]
        needle = str(searchTerm).casefold().strip()
        if needle:
            items = [it for it in items if needle in str(it.get('content', '')).casefold()
                     or needle in str((it.get('metadata') or {}).get('title', '')).casefold()]
        return [self._memory_item(it) for it in items]

    def memory_add(self, content, category='saved_knowledge', title='', sourceTaskId=''):
        if not str(content or '').strip():
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        cat = str(category) if str(category) in ('about_you', 'work_preferences', 'conversation_preferences', 'saved_knowledge') else 'saved_knowledge'
        now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        meta = {'category': cat, 'title': str(title) or str(content)[:60], 'createdAt': now, 'updatedAt': now}
        if sourceTaskId:
            meta['sourceTaskId'] = str(sourceTaskId)
        mem = self._memory()
        mid = mem.add_memory(str(content), meta)
        return self._memory_item({'id': mid, 'content': str(content), 'metadata': meta})

    def memory_update(self, memory_id, content, category='saved_knowledge', title=''):
        if not str(content or '').strip():
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        cat = str(category) if str(category) in ('about_you', 'work_preferences', 'conversation_preferences', 'saved_knowledge') else 'saved_knowledge'
        now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        meta = {'category': cat, 'title': str(title) or str(content)[:60], 'updatedAt': now}
        mem = self._memory()
        mem.update_memory(str(memory_id), str(content), meta)
        return self._memory_item({'id': str(memory_id), 'content': str(content), 'metadata': meta})

    def memory_delete(self, memory_id):
        mem = self._memory()
        return bool(mem.delete_memory(str(memory_id)))

    def memory_clear(self, category='all'):
        mem = self._memory()
        cleared = mem.clear_memories(None if str(category) == 'all' else str(category))
        return int(cleared or 0)

    def _preferences(self):
        from core.preferences import PreferenceStore
        self._preference_store = getattr(self, '_preference_store', None)
        if self._preference_store is None:
            self._preference_store = PreferenceStore()
        return self._preference_store

    def set_preference(self, namespace, key, value):
        """Teach AURA once (user-confirmed fact): stored and never re-asked."""
        store = self._preferences()
        if namespace == 'asked':
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        ok = store.set(str(namespace), str(key), value)
        if not ok:
            raise ApplicationError(ErrorCode.STORAGE_FAILURE)
        return ok

    def get_preferences(self, namespace='', limit=200):
        store = self._preferences()
        if namespace:
            return store.list_namespace(str(namespace), limit)
        return store.all_facts(limit)

    def deep_tier_status(self):
        """Read-only live status of the optional 9B deep-planning tier."""
        from core.deep_tier import status
        st = status()
        if isinstance(st, dict):
            try:
                free_gb = float(st.get('free_ram_gb', -1))
                min_gb = float(st.get('min_ram_gb', 4.5))
                st.setdefault('ram_gated', 0 <= free_gb < min_gb)
            except Exception:
                st.setdefault('ram_gated', False)
        return st

    def chrome_bridge_status(self):
        """Read-only status of the Phase 2 Chrome bridge (user's logged-in Chrome).

        Uses the local AURA Chrome MV3 extension + native messaging host
        (127.0.0.1:8766, token-gated). Returns availability plus a bounded tab
        view when connected. Read-only: never navigates or injects here.
        """
        from core.chrome_bridge_client import ChromeBridgeClient
        client = ChromeBridgeClient(token=os.environ.get('AURA_BRIDGE_TOKEN') or 'aura-local-dev')
        try:
            health = client.health()
            connected = bool(health.get('connected') and health.get('ok'))
            tabs = None
            if connected:
                try:
                    tabs = client.get_tabs(timeout=5)
                except Exception:
                    tabs = None
            return {
                'available': connected,
                'connected': connected,
                'host_pid': health.get('pid'),
                'endpoint': f'{client.base}',
                'bridge': 'aura-chrome-bridge (extension + native host)',
                'tabs': tabs,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                'available': False, 'connected': False, 'tabs': None,
                'error': 'bridge not installed, Chrome not open, or host not running',
                'detail': str(exc)[:200],
            }

    def proactive(self):
        with self._cv:
            self._ready()
            if self._proactive is None:
                from core.proactive_companion import ProactiveCompanion, set_active_companion
                self._proactive = ProactiveCompanion(
                    enabled=bool(getattr(self._settings, 'proactive_companion_enabled', False)),
                    screen_context_consent=bool(getattr(self._settings, 'proactive_screen_context_consent', False)),
                    on_notify=self._on_proactive_notify,
                )
                set_active_companion(self._proactive)
                self._proactive.start()
            return self._proactive

    def proactive_status(self):
        return self.proactive().status()

    def proactive_configure(self, enabled=None, screen_context_consent=None):
        curr = self.get_settings()
        new_en = bool(curr.proactive_companion_enabled) if enabled is None else bool(enabled)
        new_sc = bool(curr.proactive_screen_context_consent) if screen_context_consent is None else bool(screen_context_consent)
        self.update_settings(replace(
            curr,
            proactive_companion_enabled=new_en,
            proactive_screen_context_consent=new_sc,
        ))
        return self.proactive().status()

    def add_reminder(self, message, delay_seconds=60.0, due_at=None):
        return self.proactive().add_reminder(message, delay_seconds=delay_seconds, due_at=due_at)

    def list_reminders(self):
        return self.proactive().list_reminders()

    def cancel_reminder(self, id='', reminder_id=''):
        rid = str(id or reminder_id or '')
        return {'cancelled': bool(self.proactive().cancel_reminder(rid))}

    def wake_word_toggle(self, enabled):
        flag = bool(enabled)
        curr = self.get_settings()
        new_speech = True if flag else bool(curr.speech_enabled)
        new_ptt = curr.push_to_talk if (flag or curr.continuous_voice or curr.barge_in_enabled) else True
        self.update_settings(replace(
            curr,
            speech_enabled=new_speech,
            wake_word_enabled=flag,
            push_to_talk=new_ptt,
        ))
        try:
            v = self.voice()
            if hasattr(v, 'set_wake_word_enabled'):
                v.set_wake_word_enabled(flag)
            return v.get_status() if hasattr(v, 'get_status') else {'enabled': flag}
        except Exception:
            return {'enabled': flag, 'wake_word': {'enabled': flag}}

    def voice_status_full(self):
        try:
            v = self.voice()
            st = v.get_status() if hasattr(v, 'get_status') else {}
        except Exception:
            st = {}
        return {**st, 'proactive': self.proactive_status()}

    def update_settings(self,settings):
        try:
            if type(settings) is not Settings:raise ValueError()
            settings=Settings(**asdict(settings))
        except Exception:raise ApplicationError(ErrorCode.INVALID_REQUEST) from None
        with self._cv:
            self._ready()
            try:
                with self._store.transaction(write=True) as db:
                    db.execute('INSERT OR REPLACE INTO app_meta VALUES (?,?)',('settings',json.dumps(asdict(settings))))
            except Exception:raise ApplicationError(ErrorCode.STORAGE_FAILURE) from None
            self._settings=settings
        if self._voice:self._voice.settings_changed()
        if self._proactive is not None:
            try:
                self._proactive.configure(
                    enabled=bool(settings.proactive_companion_enabled),
                    screen_context_consent=bool(settings.proactive_screen_context_consent),
                )
            except Exception:
                pass
        return settings

    def events(self,task_id,after_sequence=0):
        if type(after_sequence) is not int or after_sequence<0:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            task=self._task(task_id)
            return EventBatch(tuple(e for e in task.events if e.sequence>after_sequence),task.sequence,
                              bool(task.events and after_sequence<task.events[0].sequence-1),task.status)

    def recent_events(self, limit=50):
        """Global Activity Feed: newest events across ALL tasks (Fix 7d)."""
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            all_events = []
            for task in self._tasks.values():
                if not task.events:
                    continue
                all_events.extend(e for e in task.events if e.kind not in (EventKind.SPEECH_STATE, EventKind.VOICE_TRANSCRIPT))
            all_events.sort(key=lambda e: e.sequence, reverse=True)
            return tuple(all_events[:limit])

    def pause_task(self,task_id):
        with self._cv:
            task=self._task(task_id)
            if TaskState(task.status.state) in TERMINAL or task.cancel:raise ApplicationError(ErrorCode.INVALID_REQUEST)
            task.pause=True
            if task.status.state==TaskState.QUEUED:self._transition(task,TaskState.PAUSED)
            self._cv.notify_all()
            return task.status

    def resume_task(self,task_id):
        with self._cv:
            self._ready();task=self._task(task_id)
            if not task.pause or task.cancel:raise ApplicationError(ErrorCode.INVALID_REQUEST)
            task.pause=False
            if task.status.task_id in self._queue:self._transition(task,TaskState.QUEUED)
            self._cv.notify_all()
            return task.status

    def cancel_task(self,task_id):
        with self._cv:
            task=self._task(task_id)
            if TaskState(task.status.state) in TERMINAL:return task.status
            task.cancel=True;task.pause=False;task.pending=None;task.response=None
            self._transition(task,TaskState.CANCELLING,approval_id=None)
            if task_id in self._queue:
                self._queue.remove(task_id);self._transition(task,TaskState.CANCELLED,error_code=ErrorCode.CANCELLATION.value)
                task.text=''
            self._cv.notify_all()
            return task.status

    def pending_approval(self,task_id):
        with self._cv:
            task=self._task(task_id)
            req=task.pending
            return req if req and time.monotonic()<req.expires_at and task.response is None and not task.cancel and not task.pause else None

    def submit_approval(self,task_id,response):
        with self._cv:
            task=self._task(task_id);req=task.pending
            if (self._lifecycle!='READY' or type(response) is not ApprovalResponse or
                type(response.version) is not int or response.version!=1 or
                not isinstance(response.decision,ApprovalDecision) or not req or task.response is not None or
                task.cancel or task.pause or task.status.state!=TaskState.WAITING_FOR_APPROVAL or
                req.task_id!=task_id or req.request_id!=response.request_id or
                req.action_digest!=response.action_digest or time.monotonic()>=req.expires_at):return False
            task.response=response;self._cv.notify_all();return True

    def _approval(self,task,request):
        with self._cv:
            if task.cancel or self._lifecycle!='READY':
                return ApprovalResponse(request.request_id,request.action_digest,ApprovalDecision.UNAVAILABLE)
            request=replace(request,expires_at=min(request.expires_at,time.monotonic()+self._settings.approval_timeout_seconds))
            digest=request.action_digest
            # Dedup pass: if an IDENTICAL action is already parked on another task's
            # approval card, do NOT spawn a duplicate card. This task shares that
            # card and consumes its outcome (single "yes" grants every waiter).
            primary=None
            for t in self._tasks.values():
                t_pending=getattr(t,'pending',None)
                if t is not task and t_pending is not None and t_pending.action_digest==digest and getattr(t,'status',None) and t.status.state==TaskState.WAITING_FOR_APPROVAL:
                    primary=(t,t_pending)
                    break
            if primary is not None and task not in self._approval_fanout.get(digest, []):
                waiters=self._approval_fanout.setdefault(digest, [])
                waiters.append(task)             # no task.pending -> no second card
                self._transition(task,TaskState.WAITING_FOR_APPROVAL)
                while (digest in self._approval_fanout and task in self._approval_fanout[digest]
                       and not task.cancel and self._lifecycle=='READY'):
                    if task.pause and task.status.state!=TaskState.PAUSED:self._transition(task,TaskState.PAUSED)
                    if not task.pause and task.status.state==TaskState.PAUSED:self._transition(task,TaskState.WAITING_FOR_APPROVAL)
                    self._cv.wait(0.5)
                decision=ApprovalDecision.UNAVAILABLE
                outcome=self._approval_outcomes.get(digest)
                if outcome is not None:
                    decision, _exp=outcome
                if (task.cancel or self._lifecycle!='READY' or decision!=ApprovalDecision.APPROVED):
                    if task.cancel or self._lifecycle!='READY':
                        decision=ApprovalDecision.UNAVAILABLE
                    elif decision!=ApprovalDecision.APPROVED:
                        task.approval_error=ErrorCode.APPROVAL_DENIAL
                if self._lifecycle=='READY' and not task.cancel:
                    self._transition(task,TaskState.RUNNING,approval_id=None)
                return ApprovalResponse(request.request_id,request.action_digest,decision)
            task.pending=request;task.response=None
            self._transition(task,TaskState.WAITING_FOR_APPROVAL,approval_id=request.request_id)
            while task.response is None and not task.cancel and self._lifecycle=='READY':
                remaining=request.expires_at-time.monotonic()
                if remaining<=0:break
                if task.pause and task.status.state!=TaskState.PAUSED:self._transition(task,TaskState.PAUSED)
                if not task.pause and task.status.state==TaskState.PAUSED:self._transition(task,TaskState.WAITING_FOR_APPROVAL)
                self._cv.wait(remaining)
            response=task.response
            if time.monotonic()>=request.expires_at:
                response=None;task.approval_error=ErrorCode.APPROVAL_TIMEOUT
            elif response is None or response.decision!=ApprovalDecision.APPROVED:
                task.approval_error=ErrorCode.APPROVAL_DENIAL
            if task.approval_error is not None:task.pause=False
            # Fan-out: resolve every task sharing this card with the same outcome.
            resolved_decision=(response.decision if response and response.decision==ApprovalDecision.APPROVED
                               else ApprovalDecision.DENIED if task.approval_error is not None else ApprovalDecision.UNAVAILABLE)
            self._approval_outcomes[digest]=(resolved_decision, request.expires_at)
            if resolved_decision==ApprovalDecision.APPROVED:
                token_entry={'request_id': request.request_id,'expires_at': request.expires_at}
                try:
                    act=json.loads(request.action_json)
                    t_name=str(act.get('tool') or '')
                    t_params=act.get('parameters') if isinstance(act.get('parameters'),dict) else {}
                except Exception:
                    act,t_name,t_params={},'',''
                for waiter in self._approval_fanout.get(digest, []):
                    if getattr(waiter,'cancel',False) or self._lifecycle!='READY':
                        continue
                    waiter.confirmed_approvals[digest]=dict(token_entry)
                    if t_name in ('send_message','send_web_message') and isinstance(t_params,dict):
                        try:
                            from core.policy import canonical_message_action_key
                            waiter.confirmed_approvals[canonical_message_action_key(t_name,t_params)]=dict(token_entry)
                        except Exception:
                            pass
            if digest in self._approval_fanout:
                del self._approval_fanout[digest]
            self._cv.notify_all()
            if response and response.decision==ApprovalDecision.APPROVED:
                task.approval_deadline=request.expires_at
                token_entry = {'request_id': request.request_id, 'expires_at': request.expires_at}
                task.confirmed_approvals[request.action_digest] = token_entry
                try:
                    act = json.loads(request.action_json)
                    t_name = str(act.get('tool') or '')
                    t_params = act.get('parameters') if isinstance(act.get('parameters'), dict) else {}
                    if t_name in ('send_message', 'send_web_message'):
                        from core.policy import canonical_message_action_key
                        task.confirmed_approvals[canonical_message_action_key(t_name, t_params)] = token_entry
                except Exception:
                    pass
            task.pending=None;task.response=None
            if not task.cancel:self._transition(task,TaskState.RUNNING,approval_id=None)
            return response or ApprovalResponse(request.request_id,request.action_digest,ApprovalDecision.UNAVAILABLE)

    def _checkpoint(self,task,phase,step):
        if phase=='before_planning':
            self._acquire_planning(task)
        with self._cv:
            if self._lifecycle!='READY' or task.cancel:raise ExecutionCancelled()
            if step is not None:task.status=replace(task.status,current_step=step)
            previous=TaskState(task.status.state)
            if task.pause:
                self._transition(task,TaskState.PAUSED)
                while task.pause and not task.cancel and self._lifecycle=='READY':self._cv.wait()
                if task.cancel or self._lifecycle!='READY':raise ExecutionCancelled()
                self._transition(task,previous)
            if phase=='after_planning':
                self._release_planning(task)
                self._transition(task,TaskState.RUNNING)
            if phase=='between_steps':task.approval_deadline=None
            if phase in ('before_tool','tool_dispatch') and task.approval_deadline is not None and time.monotonic()>=task.approval_deadline:
                task.approval_error=ErrorCode.APPROVAL_TIMEOUT
                raise ApplicationError(ErrorCode.APPROVAL_TIMEOUT)

    def _observe(self,task,event):
        with self._cv:
            # Pipeline terminal events are mapped only after its final audit returns.
            if event.kind==EventKind.TASK_STATE:return
            self._emit(task,event.kind,event.state,step=event.step,tool=event.tool,agent=event.agent,approval_id=event.approval_id)
            self._save(task)

    def _worker(self):
        import contextlib
        _com_cm = contextlib.nullcontext()
        if os.name == 'nt':
            try:
                import uiautomation as auto
                if hasattr(auto, 'UIAutomationInitializerInThread'):
                    _com_cm = auto.UIAutomationInitializerInThread()
            except Exception:
                _com_cm = contextlib.nullcontext()
        with _com_cm:
            self._worker_loop()

    def _worker_loop(self):
        if self._pipeline_executor is not None:
            execute_pipeline = self._pipeline_executor
        else:
            from core.control_plane import execute_pipeline
        while True:
            with self._cv:
                while self._lifecycle=='READY':
                    target_id = None
                    for tid in self._queue:
                        if not self._tasks[tid].pause:
                            target_id = tid
                            break
                    if target_id is not None:
                        self._queue.remove(target_id)
                        task = self._tasks[target_id]
                        break
                    self._cv.wait()

                if self._lifecycle!='READY':
                    if self._failure:
                        for ident in list(self._queue):
                            pending=self._tasks[ident]
                            try:self._transition(pending,TaskState.FAILED,error_code=self._failure,approval_id=None)
                            except ApplicationError:pass  # Restart recovers durable unfinished state if storage is unavailable.
                            pending.text=''
                        self._queue.clear()
                    return
                # Ownership transfer and PLANNING transition are atomic against cancellation.
                try:self._transition(task,TaskState.PLANNING)
                except Exception:
                    task.status=replace(task.status,state=TaskState.FAILED.value,error_code=ErrorCode.STORAGE_FAILURE.value)
                    self._emit(task,EventKind.TASK_STATE,TaskState.FAILED.value)
                    task.text=''
                    continue
            if self._fast_path_enabled and FastPathClassifier.is_pure_dialogue(task.text):
                try:
                    reply = self._generate_dialogue(task.text)
                    task.output_text = reply
                    with self._cv:
                        if not task.cancel:
                            self._transition(task, TaskState.COMPLETED, success=True, result_status='CONVERSATIONAL')
                    self._present_result_voice(task.status.task_id, reply)
                except Exception as exc:
                    with self._cv:
                        code = exc.code if isinstance(exc, ApplicationError) else ErrorCode.INTERNAL_FAILURE
                        self._transition(task, TaskState.FAILED, error_code=code.value, success=False)
                finally:
                    with self._cv:
                        task.text = ''
                        task.pending = None
                        task.response = None
                        self._cv.notify_all()
                continue
            try:
                service=self
                class Provider:
                    def request(self,request):return service._approval(task,request)
                class Observer:
                    def publish(self,event):service._observe(task,event)

                max_iterations = 8
                loop_ctrl = IterativeLoopController(max_iterations=max_iterations, sanitizer=sanitize_content)
                task.execution_trace = []
                result = None
                state = TaskState.FAILED
                code = None
                status = 'UNKNOWN'
                self._conversation_task_started(task.status.task_id)

                for iteration in range(1, max_iterations + 1):
                    loop_ctrl.current_iteration = iteration
                    if task.cancel or self._lifecycle != 'READY':
                        state = TaskState.CANCELLED
                        code = ErrorCode.CANCELLATION
                        status = 'CANCELLED'
                        break

                    sig = inspect.signature(execute_pipeline)
                    call_kwargs = {
                        'memory_factory': self._memory_factory,
                        'task_id': task.status.task_id,
                        'approval_provider': Provider(),
                        'event_sink': Observer(),
                        'checkpoint': lambda phase, step: self._checkpoint(task, phase, step),
                    }
                    if 'execution_trace' in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                        call_kwargs['execution_trace'] = list(task.execution_trace)
                    if 'iteration' in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                        call_kwargs['iteration'] = iteration
                    if 'approved_tokens' in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                        call_kwargs['approved_tokens'] = dict(getattr(task, 'confirmed_approvals', {}) or {})

                    from core.planning_trace import collect_planning_trace
                    with collect_planning_trace() as _trace_calls:
                        result = execute_pipeline(task.text, **call_kwargs)
                    task.trace_calls = list(getattr(task, 'trace_calls', []) or []) + list(_trace_calls)
                    status = result.get('status') if isinstance(result, dict) else 'COMPLETED'
                    decision = result.get('decision') if isinstance(result, dict) else 'COMPLETE'
                    step_mode = result.get('step_mode', 'BATCH') if isinstance(result, dict) else 'BATCH'

                    # Immediate stop conditions
                    if task.cancel:
                        state = TaskState.CANCELLED
                        code = ErrorCode.CANCELLATION
                        status = 'CANCELLED'
                        break

                    if task.status.state == TaskState.WAITING_FOR_APPROVAL:
                        break

                    if task.approval_error:
                        state = TaskState.DENIED
                        code = task.approval_error
                        break

                    # Record executed/attempted step trace BEFORE terminal breaks so failed
                    # or blocked steps (including vision fallback traces) remain observable.
                    if isinstance(result, dict):
                        steps = result.get('steps', [])
                        used_steps = {obs.get('step') for obs in task.execution_trace if isinstance(obs, dict)}
                        if steps:
                            for s in steps:
                                res_val = s.get('result') if s.get('result') is not None else s.get('output')
                                obs_val = s.get('observation')
                                err_val = s.get('error')
                                if obs_val is not None and res_val is not None and str(res_val) != '':
                                    out = {'result': res_val, 'observation': obs_val}
                                elif obs_val is not None:
                                    out = obs_val
                                elif res_val is not None:
                                    out = res_val
                                else:
                                    out = err_val or ''
                                raw_step = s.get('step')
                                if raw_step is None or raw_step in used_steps:
                                    step_num = len(loop_ctrl.execution_trace) + 1
                                    while step_num in used_steps:
                                        step_num += 1
                                    if isinstance(s, dict):
                                        s['step'] = step_num
                                else:
                                    step_num = raw_step
                                used_steps.add(step_num)
                                loop_ctrl.add_observation(
                                    iteration=iteration,
                                    step=step_num,
                                    tool=s.get('tool', ''),
                                    agent=s.get('agent', ''),
                                    output=out,
                                    verified=s.get('verified', True),
                                    status=s.get('status', 'VERIFIED'),
                                    error=err_val,
                                    parameters=s.get('parameters'),
                                )
                        elif result.get('output') or result.get('result'):
                            out = result.get('output') or result.get('result')
                            step_num = len(loop_ctrl.execution_trace) + 1
                            while step_num in used_steps:
                                step_num += 1
                            used_steps.add(step_num)
                            loop_ctrl.add_observation(
                                iteration=iteration,
                                step=step_num,
                                tool=result.get('tool', ''),
                                agent=result.get('agent', ''),
                                output=out,
                                verified=result.get('verified', True),
                                status=result.get('status', 'VERIFIED'),
                                error=result.get('error'),
                                parameters=result.get('parameters'),
                            )
                        task.execution_trace = list(loop_ctrl.execution_trace)
                        if result.get('error') and not getattr(task, 'output_text', ''):
                            task.output_text = str(result.get('error'))

                    if status == 'AUDIT_ERROR' or self._failure == ErrorCode.STORAGE_FAILURE.value:
                        code = ErrorCode.STORAGE_FAILURE
                        state = TaskState.FAILED
                        break
                    elif status == 'CANCELLED':
                        state = TaskState.CANCELLED
                        code = ErrorCode.CANCELLATION
                        break
                    elif status in ('BLOCKED', 'REFUSE'):
                        state = TaskState.DENIED
                        code = ErrorCode.POLICY_BLOCK
                        break
                    elif status == 'BLOCKED_ON_USER':
                        # Pause/resume instead of silently dying: the pipeline hit a
                        # login wall and handed back a resumable checkpoint. Park the
                        # task, publish a HIGH blocker event and speak one proactive
                        # prompt; submit_login_resume() re-queues it after the user
                        # signs in (login_required re-verified on the next run).
                        state = TaskState.WAITING_FOR_LOGIN
                        code = None
                        cp = dict(result.get('resume_checkpoint') or {}) if isinstance(result, dict) else {}
                        cp.setdefault('user_prompt',
                                      str(getattr(getattr(task, 'request', None), 'text', '') or ''))
                        cp.setdefault('task_id', task.status.task_id)
                        self._park_on_login(task.status.task_id, cp)
                        break
                    elif status in ('PLAN_ERROR', 'INVALID_PLAN', 'CLARIFY'):
                        code = ErrorCode.PLANNING_FAILURE
                        state = TaskState.FAILED
                        break
                    elif status == 'VERIFICATION_FAILED':
                        code = ErrorCode.VERIFICATION_FAILURE
                        state = TaskState.FAILED
                        break
                    elif status in ('FAILED', 'ERROR'):
                        steps = result.get('steps', []) if isinstance(result, dict) else []
                        code = ErrorCode.BROWSER_FAILURE if steps and steps[-1].get('agent') == 'browser_agent' else ErrorCode.TOOL_FAILURE
                        state = TaskState.FAILED
                        break

                    if status == 'NO_ACTION' and task.execution_trace and not trace_completed_cleanly(task.execution_trace):
                        has_browser = any(
                            isinstance(e, dict) and e.get('agent') == 'browser_agent'
                            for e in task.execution_trace
                        )
                        code = ErrorCode.BROWSER_FAILURE if has_browser else ErrorCode.TOOL_FAILURE
                        state = TaskState.FAILED
                        break

                    is_iterative = (step_mode == 'ITERATIVE' or status in ('CONTINUE', 'STEP_COMPLETED'))
                    is_complete = (decision == 'COMPLETE' or result.get('is_complete') is True or (status in ('COMPLETED', 'NO_ACTION') and not is_iterative))

                    # Honesty guard: a task must never be reported COMPLETED when
                    # a goal-carrying action (search fill/click/send) failed and no
                    # later verified step of the same tool succeeded — e.g. the model
                    # gave up on a botched browser search and only read the page.
                    if status in ('COMPLETED', 'NO_ACTION') and task.execution_trace:
                        unresolved = trace_unresolved_action_failures(task.execution_trace)
                        if unresolved:
                            first = unresolved[0]
                            err_txt = str(first.get('error') or first.get('observation') or first.get('tool') or 'step failed')[:300]
                            has_browser = any(
                                isinstance(e, dict) and e.get('agent') == 'browser_agent'
                                for e in task.execution_trace
                            )
                            code = ErrorCode.BROWSER_FAILURE if has_browser else ErrorCode.TOOL_FAILURE
                            state = TaskState.FAILED
                            status = 'FAILED'
                            task.output_text = (
                                "A.U.R.A. could not complete this request (browser action failed). "
                                f"Step {first.get('tool')} did not succeed: {err_txt}"
                            )
                            break

                    if is_complete or not is_iterative or iteration >= max_iterations:
                        state = TaskState.COMPLETED
                        status = 'COMPLETED' if status in ('CONTINUE', 'STEP_COMPLETED') else status
                        break

                    # Re-enter PLANNING cleanly: acquire planning lock and transition
                    self._acquire_planning(task)
                    with self._cv:
                        if task.cancel or self._lifecycle != 'READY':
                            state = TaskState.CANCELLED
                            code = ErrorCode.CANCELLATION
                            break
                        self._transition(task, TaskState.PLANNING)

                with self._cv:
                    if task.cancel and state == TaskState.COMPLETED:
                        state = TaskState.CANCELLED
                        code = ErrorCode.CANCELLATION
                    if state == TaskState.COMPLETED:
                        final_summary = self._extract_final_summary(task, result)
                        task.output_text = final_summary
                        try:
                            object.__setattr__(task.status, 'output_text', final_summary)
                        except Exception:
                            pass
                    self._transition(task, state, success=state == TaskState.COMPLETED,
                                     error_code=code.value if code else None,
                                     result_status=status, approval_id=None)

                if state == TaskState.COMPLETED:
                    if task.output_text:
                        self._present_result_voice(task.status.task_id, task.output_text)
                    self._conversation_terminal(task.status.task_id, state, str(task.output_text or ''))
                elif state in (TaskState.FAILED, TaskState.CANCELLED, TaskState.DENIED):
                    self._conversation_terminal(task.status.task_id, state, str(task.output_text or ''))
            except Exception as exc:
                with self._cv:
                    code=exc.code if isinstance(exc,ApplicationError) else ErrorCode.INTERNAL_FAILURE
                    try:self._transition(task,TaskState.FAILED,error_code=code.value,success=False,approval_id=None)
                    except Exception:
                        # Readable fail-closed snapshot even when durable storage is unavailable.
                        task.status=replace(task.status,state=TaskState.FAILED.value,error_code=ErrorCode.STORAGE_FAILURE.value,success=False,approval_id=None)
                        self._emit(task,EventKind.TASK_STATE,TaskState.FAILED.value)
            finally:
                self._release_planning(task)
                with self._cv:task.text='';task.pending=None;task.response=None;self._cv.notify_all()

    def shutdown(self,timeout=30):
        if type(timeout) not in (int,float) or not 0<=timeout<=300:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            if self._lifecycle=='STOPPED':return True
            self._lifecycle='STOPPING'
        audio_closed=True
        if self._voice:audio_closed=self._voice.close(timeout)
        if self._proactive is not None:
            try:
                from core.proactive_companion import get_active_companion, set_active_companion
                self._proactive.stop(timeout=min(2.0, float(timeout)))
                if get_active_companion() is self._proactive:
                    set_active_companion(None)
            except Exception:
                pass
        with self._cv:
            if self._lifecycle=='STOPPED':return True
            self._lifecycle='STOPPING'
            for ident,task in self._tasks.items():
                if TaskState(task.status.state) not in TERMINAL:
                    try:self.cancel_task(ident)
                    except ApplicationError:task.cancel=True;task.pause=False;task.pending=None;task.response=None
            self._cv.notify_all()
        deadline = time.monotonic() + timeout
        for t in self._threads:
            rem = max(0.05, deadline - time.monotonic())
            t.join(rem)
        alive = any(t.is_alive() for t in self._threads)
        if alive or not audio_closed:return False
        with self._cv:
            if self._lease is not None:self._lease.release();self._lease=None
            self._lifecycle='STOPPED'
        return True
