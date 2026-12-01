"""Version-1 local application DTOs; implemented by core.application.ApplicationService."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol, TYPE_CHECKING
import time
if TYPE_CHECKING:
    from core.approval import ApprovalRequest, ApprovalResponse
from uuid import uuid4

class HardwareMode(str, Enum):
    SOFTWARE_ONLY = 'software_only'
    OPTIONAL_COMPANION = 'optional_companion'

class LanguageMode(str, Enum):
    ENGLISH = 'english'
    ROMAN_URDU = 'roman_urdu'
    AUTO = 'auto'

class VoicePersona(str, Enum):
    FEMALE = 'female'
    MALE = 'male'

@dataclass(frozen=True)
class Settings:
    version: int = 1
    hardware_mode: HardwareMode = HardwareMode.SOFTWARE_ONLY
    language: LanguageMode = LanguageMode.AUTO
    voice: VoicePersona = VoicePersona.FEMALE
    speech_enabled: bool = False
    approval_behavior: str = 'explicit_confirmation'
    approval_timeout_seconds: int = 300
    input_device: int | None = None
    output_device: int | None = None
    push_to_talk: bool = True
    speech_acknowledgement: bool = True
    # Opt-in hands-free conversation: when enabled (explicitly by the user in
    # settings), AURA automatically re-opens the microphone after it finishes
    # speaking, so a conversation flows without re-pressing push-to-talk.
    # The mic is NEVER opened while this is off, and closing AURA (or muting)
    # always stops listening. Default OFF preserves the privacy invariant.
    continuous_voice: bool = False
    wake_word_enabled: bool = False
    aec_enabled: bool = True
    barge_in_enabled: bool = True
    proactive_companion_enabled: bool = False
    proactive_screen_context_consent: bool = False

    def __post_init__(self):
        if type(self.version) is not int or self.version != 1:
            raise ValueError('Unsupported settings version')
        if not isinstance(self.hardware_mode, HardwareMode) or not isinstance(self.language, LanguageMode) or not isinstance(self.voice, VoicePersona):
            raise ValueError('Use supported settings enum values')
        if type(self.speech_enabled) is not bool:
            raise ValueError('speech_enabled must be boolean')
        if self.approval_behavior != 'explicit_confirmation':
            raise ValueError('Explicit software confirmation is required')
        if type(self.approval_timeout_seconds) is not int or not 1 <= self.approval_timeout_seconds <= 300:
            raise ValueError('Approval timeout must be 1..300 seconds')
        for device in (self.input_device,self.output_device):
            if device is not None and (type(device) is not int or not 0<=device<=1024):raise ValueError('Invalid audio device')
        if type(self.push_to_talk) is not bool:
            raise ValueError('push_to_talk must be boolean')
        if type(self.speech_acknowledgement) is not bool:raise ValueError('Invalid acknowledgement setting')
        if type(self.continuous_voice) is not bool:raise ValueError('continuous_voice must be boolean')
        for flag_name in (
            'wake_word_enabled',
            'aec_enabled',
            'barge_in_enabled',
            'proactive_companion_enabled',
            'proactive_screen_context_consent',
        ):
            if type(getattr(self, flag_name)) is not bool:
                raise ValueError(f'{flag_name} must be boolean')
        if not self.push_to_talk and not (self.wake_word_enabled or self.continuous_voice or self.barge_in_enabled):
            raise ValueError('push_to_talk=False requires wake_word_enabled, continuous_voice, or barge_in_enabled')

class EventKind(str, Enum):
    TASK_STATE = 'task.state'
    APPROVAL_REQUEST = 'approval.request'
    APPROVAL_RESULT = 'approval.result'
    TOOL_EXECUTION = 'tool.execution'
    VERIFICATION = 'tool.verification'
    ERROR = 'task.error'
    SPEECH_STATE = 'speech.state'
    AGENT_STATUS = 'agent.status'
    VOICE_TRANSCRIPT = 'voice.transcript'

@dataclass(frozen=True)
class ApplicationEvent:
    task_id: str
    sequence: int
    kind: EventKind
    state: str
    step: int | None = None
    tool: str | None = None
    agent: str | None = None
    approval_id: str | None = None
    version: int = 1
    voice_session_id: str | None = None
    stream_id: str | None = None
    text: str | None = None
    timestamp: float = field(default_factory=time.time)

    def __post_init__(self):
        # Frozen/dataclass-friendly timestamp: guarantee a numeric epoch even
        # when callers construct events from keyword args on older call sites.
        if not isinstance(self.timestamp, (int, float)):
            object.__setattr__(self, 'timestamp', time.time())

class DisplayOutputProvider(Protocol):
    """Trusted local observer. Events omit tool parameters and memory contents."""
    def publish(self, event: ApplicationEvent) -> None: ...

@dataclass(frozen=True)
class TaskRequest:
    text: str
    request_id: str
    version: int = 1

    def __post_init__(self):
        if (type(self.version) is not int or self.version != 1 or type(self.text) is not str or
            not self.text.strip() or len(self.text)>16000 or type(self.request_id) is not str or
            not 1 <= len(self.request_id) <= 128 or not all(c.isalnum() or c in '-_.' for c in self.request_id)):
            raise ValueError('Version-1 nonempty task request required')

    @classmethod
    def create(cls, text: str):
        return cls(text, str(uuid4()))

@dataclass(frozen=True)
class TaskStatus:
    task_id: str
    state: str
    success: bool = False
    version: int = 1
    client_request_id: str = ''
    current_step: int | None = None
    approval_id: str | None = None
    error_code: str | None = None
    result_status: str | None = None

class ApplicationBackend(Protocol):
    """Local host API; JSON ingress is validated by ApplicationAPI."""
    def submit_task(self, request: TaskRequest) -> TaskStatus: ...
    def task_status(self, task_id: str) -> TaskStatus: ...
    def cancel_task(self, task_id: str) -> TaskStatus: ...
    def pause_task(self, task_id: str) -> TaskStatus: ...
    def resume_task(self, task_id: str) -> TaskStatus: ...
    def pending_approval(self, task_id: str) -> 'ApprovalRequest | None': ...
    def submit_approval(self, task_id: str, response: 'ApprovalResponse') -> bool: ...
    def get_settings(self) -> Settings: ...
    def update_settings(self, settings: Settings) -> Settings: ...
    def history(self, limit: int = 20) -> tuple[TaskStatus, ...]: ...
