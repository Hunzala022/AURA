"""Local software application service. Only the worker owns pipeline execution.

This is an in-process trusted-host API, not an unauthenticated network server.
Public methods accept value DTOs only; constructor dependencies are host-owned.
"""
from collections import deque
from dataclasses import asdict, dataclass, replace
from enum import Enum
import json
import os
import threading
import time
from uuid import uuid4

from core.application_contracts import (Settings, TaskRequest, TaskStatus, ApplicationEvent,
    EventKind, HardwareMode, LanguageMode, VoicePersona)
from core.approval import ApprovalRequest, ApprovalResponse, ApprovalDecision
from core.encrypted_storage import EncryptedSQLite, storage_key
from core.execution_control import ExecutionCancelled


class TaskState(str, Enum):
    QUEUED='QUEUED'
    PLANNING='PLANNING'
    RUNNING='RUNNING'
    WAITING_FOR_APPROVAL='WAITING_FOR_APPROVAL'
    PAUSED='PAUSED'
    CANCELLING='CANCELLING'
    CANCELLED='CANCELLED'
    COMPLETED='COMPLETED'
    FAILED='FAILED'
    DENIED='DENIED'


TERMINAL={TaskState.CANCELLED, TaskState.COMPLETED, TaskState.FAILED, TaskState.DENIED}
TRANSITIONS={
    TaskState.QUEUED:{TaskState.PLANNING,TaskState.PAUSED,TaskState.CANCELLING,TaskState.FAILED},
    TaskState.PLANNING:{TaskState.RUNNING,TaskState.PAUSED,TaskState.CANCELLING,*TERMINAL},
    TaskState.RUNNING:{TaskState.WAITING_FOR_APPROVAL,TaskState.PAUSED,TaskState.CANCELLING,*TERMINAL},
    TaskState.WAITING_FOR_APPROVAL:{TaskState.RUNNING,TaskState.PAUSED,TaskState.CANCELLING,TaskState.DENIED,TaskState.FAILED},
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


@dataclass
class _Task:
    status: TaskStatus
    text: str=''
    pause: bool=False
    cancel: bool=False
    pending: ApprovalRequest | None=None
    response: ApprovalResponse | None=None
    approval_error: ErrorCode | None=None
    approval_deadline: float | None=None
    sequence: int=0
    events: deque | None=None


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
    """Single worker; software approvals wait on a condition, never the UI thread.

    state_store/memory_factory are trusted composition-root seams, not API fields.
    Default startup requires the already selected AES-256 production backend.
    """
    def __init__(self, *, state_store=None, memory_factory=None, event_capacity=256):
        if type(event_capacity) is not int or not 2<=event_capacity<=4096:
            raise ApplicationError(ErrorCode.INVALID_REQUEST)
        self._store=state_store
        self._production=state_store is None
        self._memory_factory=memory_factory
        self._capacity=event_capacity
        self._cv=threading.Condition(threading.RLock())
        self._tasks={}
        self._queue=deque()
        self._settings=Settings()
        self._lifecycle='STOPPED'
        self._thread=None
        self._lease=None
        self._failure=None
        self._voice=None

    def start(self):
        with self._cv:
            if self._lifecycle!='STOPPED':raise ApplicationError(ErrorCode.INVALID_REQUEST)
            self._lifecycle='STARTING'
            try:
                from core.control_plane import execute_pipeline  # Validate required service imports before READY.
                if self._production:
                    from core.storage_selection import encrypted_paths, production_memory
                    paths=encrypted_paths()
                    if paths is None:raise ValueError('AES-256 selection required')
                    key=storage_key(paths['key'],data_paths=paths.values())
                    self._store=EncryptedSQLite(paths['memory'].parent/'application.aes',key,'application-v1')
                    # Authenticate required state without running inference or embeddings.
                    for name,purpose,table in [('memory','memory','session_logs'),('quota','communication-quota','attempts')]:
                        with EncryptedSQLite(paths[name],key,purpose).transaction() as db:
                            db.execute('SELECT COUNT(*) FROM '+table).fetchone()
                    self._memory_factory=production_memory
                self._lease=_InstanceLease(self._store.path.with_suffix('.owner.lock'))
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
                self._thread=threading.Thread(target=self._worker,name='aura-application',daemon=False)
                self._thread.start()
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
            if self._voice is None or self._voice.closed:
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
        task.events.append(ApplicationEvent(task.status.task_id,task.sequence,kind,state,**kwargs))

    def _transition(self,task,state,**kwargs):
        old=TaskState(task.status.state);state=TaskState(state)
        if state!=old and state not in TRANSITIONS[old]:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        task.status=replace(task.status,state=state.value,**kwargs)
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
            task=_Task(TaskStatus(ident,TaskState.QUEUED.value,client_request_id=request.request_id),request.text,
                       events=deque(maxlen=self._capacity))
            self._emit(task,EventKind.TASK_STATE,TaskState.QUEUED.value);self._save(task)
            self._tasks[ident]=task;self._queue.append(ident);self._cv.notify_all()
            return task.status

    def task_status(self,task_id):
        with self._cv:return self._task(task_id).status

    def history(self,limit=20):
        if type(limit) is not int or not 1<=limit<=1000:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:return tuple(t.status for t in list(self._tasks.values())[-limit:][::-1])

    def get_settings(self):
        with self._cv:return self._settings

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
        return settings

    def events(self,task_id,after_sequence=0):
        if type(after_sequence) is not int or after_sequence<0:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            task=self._task(task_id)
            return EventBatch(tuple(e for e in task.events if e.sequence>after_sequence),task.sequence,
                              bool(task.events and after_sequence<task.events[0].sequence-1),task.status)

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
            if response and response.decision==ApprovalDecision.APPROVED:task.approval_deadline=request.expires_at
            task.pending=None;task.response=None
            if not task.cancel:self._transition(task,TaskState.RUNNING,approval_id=None)
            return response or ApprovalResponse(request.request_id,request.action_digest,ApprovalDecision.UNAVAILABLE)

    def _checkpoint(self,task,phase,step):
        with self._cv:
            if self._lifecycle!='READY' or task.cancel:raise ExecutionCancelled()
            if step is not None:task.status=replace(task.status,current_step=step)
            previous=TaskState(task.status.state)
            if task.pause:
                self._transition(task,TaskState.PAUSED)
                while task.pause and not task.cancel and self._lifecycle=='READY':self._cv.wait()
                if task.cancel or self._lifecycle!='READY':raise ExecutionCancelled()
                self._transition(task,previous)
            if phase=='after_planning':self._transition(task,TaskState.RUNNING)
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
        from core.control_plane import execute_pipeline
        while True:
            with self._cv:
                while self._lifecycle=='READY' and (not self._queue or self._tasks[self._queue[0]].pause):self._cv.wait()
                if self._lifecycle!='READY':
                    if self._failure:
                        for ident in self._queue:
                            pending=self._tasks[ident]
                            try:self._transition(pending,TaskState.FAILED,error_code=self._failure,approval_id=None)
                            except ApplicationError:pass  # Restart recovers durable unfinished state if storage is unavailable.
                            pending.text=''
                        self._queue.clear()
                    return
                task=self._tasks[self._queue.popleft()]
                # Ownership transfer and PLANNING transition are atomic against cancellation.
                try:self._transition(task,TaskState.PLANNING)
                except Exception:
                    task.status=replace(task.status,state=TaskState.FAILED.value,error_code=ErrorCode.STORAGE_FAILURE.value)
                    self._emit(task,EventKind.TASK_STATE,TaskState.FAILED.value)
                    task.text=''
                    continue
            try:
                service=self
                class Provider:
                    def request(self,request):return service._approval(task,request)
                class Observer:
                    def publish(self,event):service._observe(task,event)
                result=execute_pipeline(task.text,memory_factory=self._memory_factory,task_id=task.status.task_id,
                    approval_provider=Provider(),event_sink=Observer(),checkpoint=lambda phase,step: self._checkpoint(task,phase,step))
                status=result['status']
                code=None;state=TaskState.FAILED
                if status=='AUDIT_ERROR' or self._failure==ErrorCode.STORAGE_FAILURE.value:code=ErrorCode.STORAGE_FAILURE
                elif status=='CANCELLED':state=TaskState.CANCELLED;code=ErrorCode.CANCELLATION
                elif task.approval_error:state=TaskState.DENIED;code=task.approval_error
                elif status in ('COMPLETED','NO_ACTION'):state=TaskState.COMPLETED
                elif status=='BLOCKED':state=TaskState.DENIED;code=ErrorCode.POLICY_BLOCK
                elif status=='REFUSE':state=TaskState.DENIED;code=ErrorCode.POLICY_BLOCK
                elif status in ('PLAN_ERROR','INVALID_PLAN','CLARIFY'):code=ErrorCode.PLANNING_FAILURE
                elif status=='VERIFICATION_FAILED':code=ErrorCode.VERIFICATION_FAILURE
                else:
                    steps=result.get('steps',[])
                    code=ErrorCode.BROWSER_FAILURE if steps and steps[-1].get('agent')=='browser_agent' else ErrorCode.TOOL_FAILURE
                with self._cv:
                    if task.cancel and state==TaskState.COMPLETED:state=TaskState.CANCELLED;code=ErrorCode.CANCELLATION
                    self._transition(task,state,success=state==TaskState.COMPLETED,error_code=code.value if code else None,result_status=status,approval_id=None)
            except Exception as exc:
                with self._cv:
                    code=exc.code if isinstance(exc,ApplicationError) else ErrorCode.INTERNAL_FAILURE
                    try:self._transition(task,TaskState.FAILED,error_code=code.value,success=False,approval_id=None)
                    except Exception:
                        # Readable fail-closed snapshot even when durable storage is unavailable.
                        task.status=replace(task.status,state=TaskState.FAILED.value,error_code=ErrorCode.STORAGE_FAILURE.value,success=False,approval_id=None)
                        self._emit(task,EventKind.TASK_STATE,TaskState.FAILED.value)
            finally:
                with self._cv:task.text='';task.pending=None;task.response=None;self._cv.notify_all()

    def shutdown(self,timeout=30):
        if type(timeout) not in (int,float) or not 0<=timeout<=300:raise ApplicationError(ErrorCode.INVALID_REQUEST)
        with self._cv:
            if self._lifecycle=='STOPPED':return True
            self._lifecycle='STOPPING'
        audio_closed=True
        if self._voice:audio_closed=self._voice.close(timeout)
        with self._cv:
            if self._lifecycle=='STOPPED':return True
            self._lifecycle='STOPPING'
            for ident,task in self._tasks.items():
                if TaskState(task.status.state) not in TERMINAL:
                    try:self.cancel_task(ident)
                    except ApplicationError:task.cancel=True;task.pause=False;task.pending=None;task.response=None
            self._cv.notify_all()
        if self._thread:self._thread.join(timeout)
        if (self._thread and self._thread.is_alive()) or not audio_closed:return False
        with self._cv:
            if self._lease is not None:self._lease.release();self._lease=None
            self._lifecycle='STOPPED'
        return True
