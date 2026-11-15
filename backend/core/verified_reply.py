"""Truthful task-specific replies from verified facts only.

Deterministic composition: every sentence is built from fields the backend
actually verified (operation, target, destination, recipient, terminal state).
A literal is copied, never paraphrased; success is only stated when the backend
reported COMPLETED; Roman Urdu display text is validated to be Latin-only.
"""
from dataclasses import dataclass
from core.bilingual_semantic_bridge import OPERATIONS
from core.voice_presentation import SCRIPT

STATES=('COMPLETED','FAILED','DENIED','WAITING_FOR_APPROVAL','CLARIFICATION','PROCESSING')

@dataclass(frozen=True)
class TaskFacts:
    state: str
    operation: str=''
    target: str=''
    destination: str=''
    recipient: str=''

    def __post_init__(self):
        if self.state not in STATES:raise ValueError('Unknown terminal state')
        if self.operation and self.operation not in OPERATIONS:raise ValueError('Unknown operation')
        for name in ('target','destination','recipient'):
            value=getattr(self,name)
            if type(value) is not str or len(value)>256:raise ValueError('Invalid reply literal')
            if value and SCRIPT.search(value):raise ValueError('Non-Latin literal in structured fact')
        if self.state=='COMPLETED' and not self.operation:raise ValueError('Completion needs a verified operation')

def _roman(facts):
    op=facts.operation;target=facts.target or 'File'
    if facts.state=='WAITING_FOR_APPROVAL':
        return 'Is action ke liye software approval chahiye. Maine abhi action perform nahi kiya.'
    if facts.state=='DENIED':
        return 'Ye action perform nahi kiya gaya.'
    if facts.state=='CLARIFICATION':
        return 'Aage barhne se pehle ek hissa confirm karna hai.'
    if facts.state=='PROCESSING':
        return 'Main check kar raha hun.'
    if facts.state=='FAILED':
        return f'{target} par kaam mukammal nahi ho saka.' if facts.target else 'Kaam mukammal nahi ho saka.'
    if op=='open':return f'{target} open ho gayi hai.'
    if op in ('read','show','inspect','size'):return f'{target} check kar li gayi hai.'
    if op=='copy':
        return (f'{target} {facts.destination} folder mein copy ho gayi hai.' if facts.destination
                else f'{target} copy ho gayi hai.')
    if op=='move':
        return (f'{target} {facts.destination} mein move ho gayi hai.' if facts.destination
                else f'{target} move ho gayi hai.')
    if op=='delete':return f'{target} delete kar di gayi hai.'
    if op=='send':
        return (f'{facts.recipient} ko message send ho gaya hai.' if facts.recipient else 'Message send ho gaya hai.')
    if op=='draft':return 'Draft tayyar hai. Message abhi send nahi hua.'
    if op=='find' or op=='search':return 'Talash mukammal ho gayi hai.'
    if op=='schedule':return 'Schedule tayyar hai.'
    return 'Kaam mukammal ho gaya hai.'

def _native(facts):
    op=facts.operation;target=facts.target or 'فائل'
    if facts.state=='WAITING_FOR_APPROVAL':return 'اس عمل کے لیے سافٹ ویئر منظوری چاہیے۔ میں نے ابھی عمل نہیں کیا۔'
    if facts.state=='DENIED':return 'یہ عمل نہیں کیا گیا۔'
    if facts.state=='CLARIFICATION':return 'آگے بڑھنے سے پہلے ایک حصہ واضح کرنا ہے۔'
    if facts.state=='PROCESSING':return 'میں چیک کر رہا ہوں۔'
    if facts.state=='FAILED':return f'{target} پر کام مکمل نہیں ہو سکا۔'
    if op=='open':return f'{target} کھول دی گئی ہے۔'
    if op in ('read','show','inspect','size'):return f'{target} چیک کر لی گئی ہے۔'
    if op=='copy':
        return (f'{target} {facts.destination} فولڈر میں کاپی ہو گئی ہے۔' if facts.destination
                else f'{target} کاپی ہو گئی ہے۔')
    if op=='move':return (f'{target} {facts.destination} میں منتقل ہو گئی ہے۔' if facts.destination
                          else f'{target} منتقل ہو گئی ہے۔')
    if op=='delete':return f'{target} ڈیلیٹ کر دی گئی ہے۔'
    if op=='send':return ('پیغام بھیج دیا گیا ہے۔' if not facts.recipient else f'{facts.recipient} کو پیغام بھیج دیا گیا ہے۔')
    if op=='draft':return 'ڈرافٹ تیار ہے۔ پیغام ابھی نہیں بھیجا گیا۔'
    return 'کام مکمل ہو گیا۔'

def _english(facts):
    op=facts.operation;target=facts.target or 'The file'
    if facts.state=='WAITING_FOR_APPROVAL':return 'Software approval is required. No action was performed yet.'
    if facts.state=='DENIED':return 'The action was not performed.'
    if facts.state=='CLARIFICATION':return 'One part of the command needs confirmation first.'
    if facts.state=='PROCESSING':return 'Checking now.'
    if facts.state=='FAILED':return f'The task did not complete for {facts.target}.' if facts.target else 'The task did not complete.'
    if op=='open':return f'{target} is open.'
    if op in ('read','show','inspect','size'):return f'{target} was inspected.'
    if op=='copy':
        return (f'{target} was copied to {facts.destination}.' if facts.destination else f'{target} was copied.')
    if op=='move':return (f'{target} was moved to {facts.destination}.' if facts.destination else f'{target} was moved.')
    if op=='delete':return f'{target} was deleted.'
    if op=='send':return ('The message was sent.' if not facts.recipient else f'The message was sent to {facts.recipient}.')
    if op=='draft':return 'The draft is ready. It was not sent.'
    return 'The task completed.'

def compose(facts):
    """Return {roman, native, english}; Roman text is validated Latin-only."""
    if not isinstance(facts,TaskFacts):raise ValueError('Verified task facts required')
    roman=_roman(facts)
    if SCRIPT.search(roman):raise ValueError('Roman Urdu display must stay Latin script')
    return {'roman':roman,'native':_native(facts),'english':_english(facts),'state':facts.state,
            'operation':facts.operation,'source':'verified_task_facts','invented_literals':False}
