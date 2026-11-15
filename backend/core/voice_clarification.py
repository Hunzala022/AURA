"""Recognition-only answer binding. No approval capability or executor access."""
from dataclasses import dataclass
import secrets
import time
import threading
from core.voice_resolution import latin

@dataclass(frozen=True)
class PendingRecognition:
    request_id: str
    session_id: str
    evidence_digest: str
    field: str
    candidates: tuple[str,...]
    expires: float

class ClarificationRegistry:
    def __init__(self, clock=time.monotonic):
        self._clock=clock
        self._pending={}
        self._lock=threading.Lock()
        self._closed=False

    def issue(self, session_id, resolution, field, ttl=60):
        if type(session_id) is not str or not session_id or not 0<ttl<=300:raise ValueError('Invalid recognition request')
        question=next((q for q in resolution.clarifications if q.field==field),None)
        if question is None:raise ValueError('No such clarification')
        token=secrets.token_hex(16)
        request=PendingRecognition(token,session_id,resolution.evidence_digest,field,question.candidates,self._clock()+ttl)
        with self._lock:
            if self._closed:raise ValueError('Recognition session closed')
            self._pending={k:v for k,v in self._pending.items() if v.expires>self._clock()}
            if len(self._pending)>=256:raise ValueError('Too many recognition requests')
            self._pending[token]=request
        return request

    def answer(self, request_id, session_id, evidence_digest, value):
        # Consume even on mismatch: a stale capability cannot be tried again.
        with self._lock:request=self._pending.pop(request_id,None)
        if request is None or request.session_id!=session_id or request.evidence_digest!=evidence_digest or self._clock()>=request.expires:raise ValueError('Invalid recognition response')
        if type(value) is not str or not value.strip() or len(value)>256 or not latin(value) or any(ord(c)<32 for c in value):raise ValueError('Invalid field answer')
        if value.casefold().strip() in ('yes','okay','ok','approve','haan','han'):raise ValueError('Provide the field value; assent is not approval')
        if request.candidates and value not in request.candidates:raise ValueError('Answer is not a proposed candidate')
        return {'field':request.field,'value':value,'source':'explicit_recognition_answer','requires_revalidation':True,'security_approval':False}

    def revoke_session(self,session_id):
        with self._lock:
            tokens=[token for token,req in self._pending.items() if req.session_id==session_id]
            for token in tokens:del self._pending[token]
            return tokens

    def close(self):
        with self._lock:
            self._closed=True
            self._pending.clear()
