"""
A.U.R.A. 1.0 Shared Contracts Package
Central, immutable type definitions, interface protocols, and event contracts.
All 13 specialist workspaces integrate against these contracts.
"""

from .models import (
    TaskRequest,
    TaskStatus,
    TaskState,
    ApplicationEvent,
    EventKind,
    Settings,
    ApprovalRequest,
    ApprovalResponse,
    ApprovalDecision,
    ToolCallSchema,
)
from .interfaces import (
    IOSToolProvider,
    IBrowserToolProvider,
    ICommToolProvider,
    IResearchToolProvider,
    IVisionToolProvider,
    ISecurityPolicyEngine,
    IMemoryProvider,
    IVoiceEngine,
)
from .boundaries import (
    SPECIALIST_DOMAINS,
    get_specialist_boundaries,
    is_path_authorized_for_specialist,
)

__all__ = [
    "TaskRequest",
    "TaskStatus",
    "TaskState",
    "ApplicationEvent",
    "EventKind",
    "Settings",
    "ApprovalRequest",
    "ApprovalResponse",
    "ApprovalDecision",
    "ToolCallSchema",
    "IOSToolProvider",
    "IBrowserToolProvider",
    "ICommToolProvider",
    "IResearchToolProvider",
    "IVisionToolProvider",
    "ISecurityPolicyEngine",
    "IMemoryProvider",
    "IVoiceEngine",
    "SPECIALIST_DOMAINS",
    "get_specialist_boundaries",
    "is_path_authorized_for_specialist",
]
