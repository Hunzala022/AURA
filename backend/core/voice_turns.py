"""Experimental conservative turn policy. Silence is not semantic completeness."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class TurnDecision:
    endpoint: bool
    requires_clarification: bool
    reason: str

class ConservativeTurn:
    def __init__(self,language='auto'):
        if language not in ('en','ur','auto'):raise ValueError('Unsupported language')
        self.language=language;self.voiced=0.;self.silence=0.;self.elapsed=0.
        self.last_partial=None;self.stable=0

    def partial(self,text,*,complete=False):
        if type(text) is not str or type(complete) is not bool:raise ValueError('Invalid partial')
        self.stable=self.stable+1 if text and text==self.last_partial else 0
        self.last_partial=text
        # Optional completeness can delay, but cannot override minimum silence.
        self.complete=complete

    def feed(self,probability,seconds):
        if not math.isfinite(probability) or not 0<=probability<=1 or not math.isfinite(seconds) or not 0<seconds<=.1:
            raise ValueError('Invalid VAD frame')
        self.elapsed+=seconds
        if probability>=.5:self.voiced+=seconds;self.silence=0.
        else:self.silence+=seconds
        if self.voiced<.3:return TurnDecision(False,False,'minimum_voice_not_reached')
        # Longer Urdu/AUTO grace handles hesitation, at a measurable latency cost.
        minimum={'en':1.4,'ur':2.6,'auto':2.8}[self.language]
        if self.silence<minimum:return TurnDecision(False,False,'waiting_for_silence')
        if self.stable>=2 and getattr(self,'complete',False):return TurnDecision(True,False,'stable_complete_after_silence')
        if self.silence>=3.2:return TurnDecision(True,True,'endpoint_without_semantic_completion')
        return TurnDecision(False,False,'waiting_for_stability_or_explicit_release')
