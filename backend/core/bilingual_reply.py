"""Replies from trusted terminal state, never from ASR claims of success.

The bounded fallback is intentionally modest: it reports verified state without
inventing tool details. Native speech and Latin display remain separate values.
"""
from dataclasses import dataclass
import re
from core.application_contracts import LanguageMode
from core.voice_presentation import SCRIPT

@dataclass(frozen=True)
class ReplyFacts:
    task_id: str
    state: str
    success: bool
    literals: tuple[str,...]=()

    def __post_init__(self):
        if self.state not in ('COMPLETED','FAILED','DENIED','WAITING_FOR_APPROVAL','CLARIFICATION','PROCESSING'):raise ValueError('Untrusted reply state')
        if type(self.success) is not bool or (self.success and self.state!='COMPLETED'):raise ValueError('Unverified success')
        if type(self.literals) is not tuple or len(self.literals)>12 or any(type(x) is not str or not x or len(x)>256 or SCRIPT.search(x) for x in self.literals):raise ValueError('Invalid visible literals')

@dataclass(frozen=True)
class BilingualReply:
    display_text: str
    speech_text: str
    language: str
    source: str
    generated_accepted: bool

FRAMES={
 'COMPLETED':('The task completed successfully.','Kaam mukammal ho gaya hai.','کام مکمل ہو گیا ہے۔'),
 'FAILED':('The task could not be completed.','Kaam mukammal nahi ho saka.','کام مکمل نہیں ہو سکا۔'),
 'DENIED':('The action was not performed.','Ye action nahi kiya gaya.','یہ ایکشن نہیں کیا گیا۔'),
 'WAITING_FOR_APPROVAL':('Software approval is required before continuing.','Aage barhne se pehle software approval chahiye.','آگے بڑھنے سے پہلے سافٹ ویئر اپروول چاہیے۔'),
 'CLARIFICATION':('Please clarify the uncertain field before continuing.','Aage barhne se pehle unclear hissa confirm karein.','آگے بڑھنے سے پہلے غیر واضح حصہ واضح کریں۔'),
 'PROCESSING':('I am checking that.','Check kar raha hun.','چیک کر رہا ہوں۔')}

class BilingualReplyRenderer:
    def render(self,facts,language):
        if not isinstance(facts,ReplyFacts):raise ValueError('Verified reply facts required')
        mode=LanguageMode(language)
        if mode==LanguageMode.AUTO:raise ValueError('Resolve AUTO through LanguagePolicy first')
        state=facts.state if facts.success or facts.state!='COMPLETED' else 'FAILED'
        english,roman,native=FRAMES[state]
        suffix=(' '+ '; '.join(facts.literals)) if facts.literals else ''
        if mode==LanguageMode.ENGLISH:return BilingualReply(english+suffix,english+suffix,mode.value,'verified_state_frame',False)
        return BilingualReply(roman+suffix,native+suffix,mode.value,'verified_state_frame',False)

class LocalReplySpeaker:
    """Existing local TTS/output contracts; cancellation never cancels a task."""
    def __init__(self,tts,output):self.tts=tts;self.output=output;self.cancelled=set()
    def stop(self,stream_id):
        self.cancelled.add(stream_id);self.output.stop(stream_id)
    def speak(self,reply,persona,stream_id):
        if not isinstance(reply,BilingualReply):raise ValueError('Reply required')
        for chunk in self.tts.synthesize(reply.speech_text,reply.language,persona,stream_id):
            if stream_id in self.cancelled:return False
            self.output.play(chunk)
        return stream_id not in self.cancelled

class PolicyReplyComposer:
    """Uses the existing language policy without giving it execution authority."""
    def __init__(self,policy=None,renderer=None):
        from core.language_policy import LanguagePolicy
        self.policy=policy or LanguagePolicy()
        self.renderer=renderer or BilingualReplyRenderer()
    def compose(self,facts,utterance,mode,**trusted_language_context):
        decision=self.policy.resolve(utterance,mode,**trusted_language_context)
        reply=self.renderer.render(facts,decision.assistant_response_language.value)
        return reply,decision
