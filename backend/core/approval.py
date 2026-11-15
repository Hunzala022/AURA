"""Trusted-host approval adapters. Policy and tool execution stay in control_plane."""
import hashlib
import json
import time
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from uuid import uuid4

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

class ApprovalProvider(Protocol):
    def request(self, action_context: ApprovalRequest) -> ApprovalResponse: ...

class SoftwareApprovalProvider:
    """Default console confirmation: explicit yes only; cancel/EOF denies."""
    def request(self, action_context):
        action = json.loads(action_context.action_json)
        print('HIGH RISK action requires approval:', action.get('tool'))
        print('Review parameters locally:', action.get('parameters'))
        try:
            answer = input('Authorize this exact action? [y/N, cancel]: ').strip().lower()
            decision = ApprovalDecision.APPROVED if answer in ('y', 'yes') else ApprovalDecision.DENIED
        except KeyboardInterrupt:
            decision = ApprovalDecision.DENIED
        except (EOFError, OSError):
            decision = ApprovalDecision.UNAVAILABLE
        return ApprovalResponse(action_context.request_id, action_context.action_digest, decision)

def request_approval(provider, request):
    """Validate identity, exact action and freshness; malformed/error => unavailable.
    Expiry rejects late returns; it does not preempt a blocking console input.
    Providers are trusted host dependencies, never supplied by model or UI JSON.
    """
    try:
        if request.version != 1 or time.monotonic() >= request.expires_at:
            return ApprovalDecision.UNAVAILABLE
        response = provider.request(request)
        if (not isinstance(response, ApprovalResponse) or response.version != 1 or
            response.request_id != request.request_id or response.action_digest != request.action_digest or
            not isinstance(response.decision, ApprovalDecision) or time.monotonic() >= request.expires_at):
            return ApprovalDecision.UNAVAILABLE
        return response.decision
    except Exception:
        return ApprovalDecision.UNAVAILABLE

def software_approval(action, request=None):
    request = request or ApprovalRequest.create(str(uuid4()), action)
    if json.loads(request.action_json) != action:
        return False
    return request_approval(SoftwareApprovalProvider(), request) is ApprovalDecision.APPROVED
