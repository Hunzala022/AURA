"""
A.U.R.A. 1.0 Data Transfer Objects & Schema Contracts
Pydantic V2 definitions shared across all 13 specialist areas.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    PLANNING = "PLANNING"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    PAUSED = "PAUSED"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    DENIED = "DENIED"


class EventKind(str, Enum):
    TASK_STATE = "task_state"
    STEP_START = "step_start"
    STEP_COMPLETE = "step_complete"
    APPROVAL_REQUIRED = "approval_required"
    OUTPUT_CHUNK = "output_chunk"
    ERROR = "error"
    HEALTH = "health"


class ApprovalDecision(str, Enum):
    APPROVED = "APPROVED"
    DENIED = "DENIED"


class HardwareMode(str, Enum):
    LOCAL_CPU = "local_cpu"
    LOCAL_CUDA = "local_cuda"
    HYBRID = "hybrid"


class LanguageMode(str, Enum):
    ENGLISH = "en"
    ROMAN_URDU = "ur_roman"
    BILINGUAL_AUTO = "auto"


class VoicePersona(str, Enum):
    NATURAL = "natural"
    FAST = "fast"
    CONCISE = "concise"


class ToolCallSchema(BaseModel):
    name: str = Field(..., description="Canonical tool identifier")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Validated parameters")
    agent: Optional[str] = Field(None, description="Assigned specialist agent")
    risk_level: Optional[str] = Field("LOW", description="Evaluated risk: LOW, HIGH, BLOCKED")


class TaskRequest(BaseModel):
    prompt: str = Field(..., min_length=1, description="Raw user prompt or transcript")
    language: LanguageMode = Field(default=LanguageMode.BILINGUAL_AUTO)
    client_id: Optional[str] = Field(None, description="Originating client session")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TaskStatus(BaseModel):
    id: str
    request_id: str
    state: TaskState
    step_count: int = 0
    total_steps: int = 0
    current_step_description: Optional[str] = None
    approval_id: Optional[str] = None
    action_digest: Optional[str] = None
    result_status: Optional[str] = None
    output_text: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class ApprovalRequest(BaseModel):
    id: str
    task_id: str
    action_name: str
    parameters: Dict[str, Any]
    action_digest: str
    description: str
    created_at: float


class ApprovalResponse(BaseModel):
    approval_id: str
    decision: ApprovalDecision
    operator_note: Optional[str] = None


class ApplicationEvent(BaseModel):
    task_id: str
    sequence: int
    kind: EventKind
    payload: Any
    timestamp: Optional[float] = None


class Settings(BaseModel):
    language_mode: LanguageMode = LanguageMode.BILINGUAL_AUTO
    voice_persona: VoicePersona = VoicePersona.NATURAL
    hardware_mode: HardwareMode = HardwareMode.LOCAL_CUDA
    tts_enabled: bool = True
    vram_budget_mb: int = 5324  # 5.2 GB hard cap on RTX 3060
    fast_path_enabled: bool = True
