"""Hardware-independent extension contracts; no devices or voice engines loaded."""
from dataclasses import dataclass
from typing import Iterator, Protocol
from core.application_contracts import LanguageMode, VoicePersona

@dataclass(frozen=True)
class AudioFormat:
    sample_rate: int = 16000
    channels: int = 1
    sample_width_bytes: int = 2

    def __post_init__(self):
        if self.sample_rate <= 0 or self.channels not in (1, 2) or self.sample_width_bytes != 2:
            raise ValueError('Signed little-endian PCM16, positive rate, mono/stereo required')

@dataclass(frozen=True)
class AudioChunk:
    stream_id: str
    sequence: int
    pcm: bytes
    format: AudioFormat
    final: bool = False

    def __post_init__(self):
        if not self.stream_id or self.sequence < 0 or not isinstance(self.pcm, bytes):
            raise ValueError('Invalid audio chunk identity or payload')
        if len(self.pcm) % (self.format.channels * self.format.sample_width_bytes):
            raise ValueError('Incomplete PCM frame')

class AudioInputProvider(Protocol):
    def capture(self, stream_id: str) -> Iterator[AudioChunk]: ...
    def stop(self, stream_id: str) -> None: ...

class AudioOutputProvider(Protocol):
    def play(self, chunk: AudioChunk) -> None: ...
    def stop(self, stream_id: str) -> None: ...

class TTSProvider(Protocol):
    def synthesize(self, text: str, language: LanguageMode, voice: VoicePersona,
                   stream_id: str) -> Iterator[AudioChunk]: ...

@dataclass(frozen=True)
class DeviceStatus:
    connected: bool = False
    authenticated: bool = False
    healthy: bool = False
    device_id: str | None = None

class DeviceStatusProvider(Protocol):
    def status(self) -> DeviceStatus: ...

class NoCompanionProvider:
    """Hardware absence is normal. Does not probe or connect to anything."""
    def status(self) -> DeviceStatus:
        return DeviceStatus()

@dataclass(frozen=True)
class HardwareAuthenticationResponse:
    session_id: str
    challenge_id: str
    device_id: str
    authenticated: bool
    proof: bytes

class CompanionTransport(Protocol):
    """Future authenticated local transport. A response alone grants no approval."""
    def authenticate(self, challenge_id: str) -> HardwareAuthenticationResponse: ...
    def send(self, session_id: str, payload: bytes) -> None: ...
    def close(self) -> None: ...
