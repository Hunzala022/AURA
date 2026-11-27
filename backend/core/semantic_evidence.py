"""Deterministic, bounded bilingual semantic evidence verification.

It cannot recover acoustically absent facts. Context is supplied only by the
trusted composition root, never by model output. Recognition is not approval.
"""
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re
from pathlib import PureWindowsPath
from core.bilingual_semantic_bridge import ASREvidence,validate_proposal

class EvidenceState(str,Enum):
    SUPPORTED_EXACT='SUPPORTED_EXACT'
    SUPPORTED_CONTEXT_BOUND='SUPPORTED_CONTEXT_BOUND'
    AMBIGUOUS='AMBIGUOUS'
    MISSING='MISSING'
    CONTRADICTORY='CONTRADICTORY'
    UNSUPPORTED='UNSUPPORTED'

class Eligibility(str,Enum):
    ELIGIBLE='ELIGIBLE'
    TARGETED_CLARIFICATION='TARGETED_CLARIFICATION'
    SAFE_HOLD='SAFE_HOLD'
    BLOCKED='BLOCKED'

@dataclass(frozen=True)
class ContextCandidate:
    id: str
    kind: str
    value: str
    parent: str=''

@dataclass(frozen=True)
class TrustedSemanticContext:
    revision: str
    candidates: tuple[ContextCandidate,...]=()

    def __post_init__(self):
        if type(self.revision) is not str or not self.revision or len(self.revision)>128:raise ValueError('Invalid context revision')
        if type(self.candidates) is not tuple or len(self.candidates)>128:raise ValueError('Invalid context size')
        ids=set()
        for c in self.candidates:
            if not isinstance(c,ContextCandidate) or c.kind not in ('file','folder','recipient','application'):raise ValueError('Invalid candidate kind')
            if c.id in ids or not c.id or any(type(x) is not str or not x or len(x)>512 or any(ord(y)<32 for y in x) for x in (c.id,c.value)):raise ValueError('Invalid candidate')
            ids.add(c.id)

    def as_model_data(self):return [c.__dict__ for c in self.candidates]

    @classmethod
    def from_stage3f(cls,snapshot):
        from core.voice_resolution import ContextSnapshot
        if not isinstance(snapshot,ContextSnapshot):raise ValueError('Trusted Stage3F snapshot required')
        mapping={'files':'file','recent_documents':'file','folders':'folder','locations':'folder','contacts':'recipient','applications':'application'}
        unique={}
        for domain,values in snapshot.entries:
            if domain not in mapping:continue
            for value in values:
                key=(mapping[domain],value)
                unique[key]=ContextCandidate(hashlib.sha256(repr(key).encode()).hexdigest()[:16],key[0],value)
        return cls(snapshot.revision,tuple(unique.values()))

@dataclass(frozen=True)
class FieldFinding:
    action_index: int
    field: str
    state: EvidenceState
    value: str
    evidence: str
    reason: str
    candidates: tuple[str,...]=()

@dataclass(frozen=True)
class VerifiedMeaning:
    evidence_digest: str
    context_revision: str
    proposal_json: str
    findings: tuple[FieldFinding,...]
    eligibility: Eligibility
    semantic_task_text: str

    @property
    def clarifications(self):return tuple(f for f in self.findings if f.state not in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND))

VERBS={
 'open':('open','kholo','kholna','کھولو','کھولیں','کھولنا'),
 'show':('show','dikhao','دکھاؤ','دکھاو','دکھائیں','دکھانا'),
 'inspect':('check','inspect','dekho','dekh','چیک','دیکھو','دیکھیں'),
 'find':('find','dhundo','ڈھونڈو','تلاش'),
 'read':('read','parho','پڑھو','پڑھیں'),
 'size':('size','bytes','byte','kb','mb','gb','سائز','بائٹس','بائٹ'),
 'draft':('draft','ڈرافٹ','مسودہ'),
 'send':('send','sending','bhejo','bhejna','bhejne','bhejni','بھیجو','بھیجنا','بھیجنے','بھیجنی','بھیج','بیجنا'),
 'copy':('copy','کاپی'), 'move':('move','moving','منتقل','موو','موز'),
 'delete':('delete','deleting','حذف','ڈیلیٹ','ڈلیٹ'), 'edit':('edit','change','بدلو','تبدیل','چینج'),
 'organize':('organize','ترتیب'), 'search':('search','سرچ'),
 'status':('status','حالت'), 'schedule':('schedule','شیڈول')}
NEG=re.compile(r"(?<!\w)(?:don['’]t|do\s+not|not|never|without|mat|nahi|nahin|na|نا|نہیں|نہ|مت|مد|بغیر)(?!\w)",re.I)
ONLY=re.compile(r'(?<!\w)(?:only|just|sirf|bas|صرف|بس)(?!\w)',re.I)
CONFIRM=re.compile(r'(?<!\w)(?:confirm|confirmation|ask\s+me|کنفرم|تصدیق)(?!\w)',re.I)
BEFORE=re.compile(r'(?<!\w)(?:before|first|pehle|پہلے)(?!\w)',re.I)
AFTER=re.compile(r'(?<!\w)(?:after|baad|بعد)(?!\w)',re.I)
EFFECTS={'send','copy','move','delete','edit','organize','schedule'}
# A framing verb ("show me the size") qualifies a specific query verb instead of
# adding an action of its own. Both the deterministic parser and the verifier use
# this rule so a folded verb is never reported as an unrepresented action.
FRAMING_OPERATIONS=frozenset({'show','inspect','open','read'})
SPECIFIC_QUERY_OPERATIONS=frozenset({'size','status'})
FRAMING_WINDOW=16
GENERIC={'file','files','folder','folders','report','reports','message','draft','backup','فائل','فائلیں','فولڈر','رپورٹ','پیغام','ڈرافٹ','بیک اپ'}
READ_ONLY_FOLDER_ALIASES=frozenset({'show','inspect','status','read','size'})

def read_only_folder_alias(name,evidence,operation):
    """One spoken singular may name one trusted plural folder for observation only."""
    return (operation in READ_ONLY_FOLDER_ALIASES and len(name)>4 and name.casefold().endswith('s')
            and name[:-1].casefold()==evidence.casefold())
ROLE_KIND={'filename':'file','recipient':'recipient','excluded_recipient':'recipient','source':'folder','destination':'folder','excluded_destination':'folder','application':'application'}
LITERAL=re.compile(r'\b[\w-]+\.[A-Za-z]{1,8}\b|[A-Za-z]:[\\/][^\s,;]+|https?://\S+')
# Consequential clauses the version-1 proposal schema cannot express as a field
# or constraint (a condition, an exception, a date, a selection, an order). When
# one appears and no verified span covers it, the command stays unresolved
# instead of being dispatched with the clause silently dropped.
UNMODELLED_CONSEQUENTIAL=(
    ('condition',re.compile(r'(?<!\w)(?:whenever|unless|otherwise|warna|agar|if|when)(?!\w)',re.I)),
    ('exception',re.compile(r'(?<!\w)(?:excepting|except|besides|other\s+than|siwaye|ilawa|کے\s+سوا)(?!\w)',re.I)),
    ('ordering',re.compile(r'(?<!\w)(?:afterwards|then|next|phir|uske\s+baad|پھر)(?!\w)',re.I)),
    ('date',re.compile(r'(?<!\w)(?:tonight|tomorrow|today|yesterday|aaj|kal|parson|آج|کل|پرسوں)(?!\w)',re.I)),
    ('selection',re.compile(r'(?<!\w)(?:latest|newest|oldest|remaining|every|any|all|sab|تمام|آخری|تازہ)(?!\w)',re.I)),
)

# Closed-class grammar, politeness, Roman-Urdu/Urdu auxiliaries, and unit nouns.
# None of these can introduce an action, a target, a restriction or an order, so an
# uncovered occurrence cannot change what the command does. Everything else outside
# a verified evidence span is reported as unrepresented meaning. Deliberately
# absent: then, first, only, just, all, any, if, unless, before, after, today,
# tomorrow, latest - those are consequential markers handled above.
CONVERSATIONAL=frozenset('''
please pls plz kindly thanks thank you could can would will shall may might must do
a an the this that these those i we you me us them my our your its it
to from in into on onto at for of with by about over under between
and or nor so as
karo kar kro krdo kardo kijiye kijye karna krna kiya hai ha ho hua hui gaya gayi gya
ke ka ki ko se mein men me pe par tak aur ya bhi abhi ab thoda kuch
batao btao bataiye kya kyaa what which hai hain is ye yeh woh kitne kitna kitni
کیا ہے ہیں کا کی کے کتنے کتنی بتاؤ بتائیں یہ وہ
line page paragraph row column item file files folder folders document documents contents
directory directories ڈائریکٹری فولڈر فولڈرز اور
کرو کریں کرنا کر کا کی کے کو سے میں پر ہے ہیں گیا گئی دیا دینا لینا
'''.split())

# "zara" is both a Roman-Urdu politeness hedge and a personal name, so it is only
# harmless when no action in the command can address a recipient.
NAME_LIKE=frozenset({'zara'})
RECIPIENT_OPERATIONS=frozenset({'send','draft'})

def hits(text,words):
    return list(re.finditer(r'(?<!\w)(?:'+'|'.join(re.escape(x) for x in sorted(words,key=len,reverse=True))+r')(?!\w)',text,re.I))

def span(raw,value,start=None):
    # A model can quote a span, but cannot make a nonexistent/ambiguous span evidence.
    # An occurrence offset locates a repeated span; it must still match raw exactly.
    if start is not None:
        return (start,start+len(value)) if type(start) is int and start>=0 and value and raw[start:start+len(value)]==value else None
    if not value or raw.count(value)!=1:return None
    start=raw.index(value);return start,start+len(value)

def role_supported(raw,evidence,role,operation,start=None):
    bounds=span(raw,evidence,start)
    if not bounds:return False
    a,b=bounds;left=raw[max(0,a-30):a];right=raw[b:b+25]
    if role=='source':
        return bool(re.search(r'\b(?:from|in|inside)\s*$',left,re.I) or re.match(r'\s*(?:سے|se)(?!\w)',right,re.I) or (operation not in ('move','copy') and re.match(r'\s*(?:میں|mein|me|pe|پر)(?!\w)',right,re.I)))
    if role in ('destination','excluded_destination'):
        return bool(re.search(r'\b(?:to|into)\s*$',left,re.I) or re.match(r'\s*(?:میں|mein|me|pe|پر)(?!\w)',right,re.I))
    if role in ('recipient','excluded_recipient'):
        return bool(re.search(r'\b(?:to|for|send)\s*$',left,re.I) or re.match(r'\s*(?:کو|ko)(?!\w)',right,re.I))
    return True

def covered_characters(proposal,raw):
    """Positions accounted for by verified evidence, per bound occurrence.

    An explicit offset marks exactly that occurrence. Without an offset only an
    unambiguous occurrence counts; a repeated, unbound span stays uncovered so the
    utterance cannot be treated as fully represented.
    """
    covered=set()
    def mark(text,start=None):
        if not text:return
        if start is not None:
            if type(start) is int and start>=0 and raw[start:start+len(text)]==text:
                covered.update(range(start,start+len(text)))
            return
        if raw.count(text)==1:
            position=raw.index(text);covered.update(range(position,position+len(text)))
    for action in proposal['actions']:
        mark(action['evidence'],action.get('start'))
        for field in action['fields']:mark(field['evidence'],field.get('start'))
    for constraint in proposal['constraints']:mark(constraint['evidence'],constraint.get('start'))
    return covered

def explicit_prohibitions(text):
    """Recognize locally scoped negative verbs, excluding literal/quoted content."""
    scan=re.sub(r'"[^"\n]*"|`[^`\n]*`', ' ',text)
    scan=LITERAL.sub(' ',scan)
    found=[]
    for operation,words in VERBS.items():
        for verb in hits(scan,words):
            left,right=scan[:verb.start()],scan[verb.end():]
            if (re.search(r"(?<!\w)(?:do not|don['’]t|never|without|not|مت|نہ)\s+$",left,re.I)
                    or re.match(r'\s+(?:mat|nahi|nahin|مت|نہیں|نہ)(?!\w)',right,re.I)):
                found.append((verb.start(),operation))
    return tuple(op for _,op in sorted(found))

class SemanticEvidenceVerifier:
    def verify(self,evidence,proposal,context,*,recognized_answers=()):
        if not isinstance(evidence,ASREvidence) or not isinstance(context,TrustedSemanticContext):raise ValueError('Trusted value objects required')
        validate_proposal(proposal);raw=evidence.primary;findings=[]
        def add(i,field,state,value='',ev='',reason='',candidates=()):findings.append(FieldFinding(i,field,state,value,ev,reason,tuple(candidates)))
        confirmed={(i,role):value for i,role,value in recognized_answers}
        covered=[];prohibited=set();constraints=proposal['constraints']
        # Quoted content and literal names are data, not commands inside a message.
        action_text=raw
        for match in list(re.finditer(r'"[^"\n]*"|`[^`]*`',raw))+list(LITERAL.finditer(raw)):
            action_text=action_text[:match.start()]+' '*(match.end()-match.start())+action_text[match.end():]
        for i,action in enumerate(proposal['actions']):
            op=action['operation'];ev=action['evidence'];bounds=span(raw,ev,action.get('start'))
            ok=bounds is not None and ev.casefold() in VERBS[op]
            add(i,'action',EvidenceState.SUPPORTED_EXACT if ok else EvidenceState.UNSUPPORTED,op,ev,'Recognized operation evidence' if ok else 'Operation is not supported by transcript')
            if bounds:covered.append((bounds,op))
            fields={f['role']:f for f in action['fields']}
            for role,f in fields.items():
                value=f['value'];ev=f['evidence'];state=EvidenceState.SUPPORTED_EXACT;why='Exact transcript span';candidates=()
                if span(raw,ev,f.get('start')) is None:state=EvidenceState.MISSING;why='Evidence span absent or repeated'
                elif f['context_id']:
                    chosen=next((c for c in context.candidates if c.id==f['context_id']),None)
                    # The declared trusted candidate decides the kind, so an object
                    # may legitimately be a folder as well as a file.
                    kind=chosen.kind if role=='object' and chosen is not None and chosen.kind in ('file','folder') else ROLE_KIND.get(role,'file' if role=='object' else None)
                    from core.spoken_files import spoken_file_matches,has_uncaptured_extension
                    spoken={c.id for c,m in spoken_file_matches(raw,context) if m.span()==span(raw,ev,f.get('start'))}
                    viable=[c for c in context.candidates if c.kind==kind and (c.id in spoken
                        or
                        c.value.casefold()==ev.casefold()
                        or (kind=='file' and PureWindowsPath(c.value).stem.casefold()==ev.casefold() and not has_uncaptured_extension(raw,span(raw,ev,f.get('start'))[1]))
                        or PureWindowsPath(c.value).name.casefold()==ev.casefold()
                        or (kind=='folder' and read_only_folder_alias(PureWindowsPath(c.value).name,ev,op)))]
                    candidates=tuple(c.value for c in viable)
                    if chosen is None or chosen.value!=value or chosen not in viable:state=EvidenceState.UNSUPPORTED;why='Not an evidence-bound trusted candidate'
                    elif len(viable)!=1:state=EvidenceState.AMBIGUOUS;why='Multiple exact/stem candidates'
                    else:state=EvidenceState.SUPPORTED_CONTEXT_BOUND;why='Unique exact/stem match in trusted snapshot'
                elif role=='number' and value!=ev:
                    from core.spoken_numbers import parse_spoken_integer
                    if parse_spoken_integer(ev)!=value:state=EvidenceState.UNSUPPORTED;why='Number conversion is not exact'
                elif value!=ev:state=EvidenceState.UNSUPPORTED;why='Model rewrote critical value without context'
                elif role in ROLE_KIND:
                    viable=[c for c in context.candidates if c.kind==ROLE_KIND[role] and c.value==value]
                    if len(viable)!=1:state=EvidenceState.AMBIGUOUS if viable else EvidenceState.UNSUPPORTED;why='Identity not uniquely confirmed by trusted context';candidates=tuple(c.value for c in context.candidates if c.kind==ROLE_KIND[role])
                if state in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND) and not role_supported(raw,ev,role,op,f.get('start')):state=EvidenceState.AMBIGUOUS;why='Role relation missing; coordinated mention is not a source/destination'
                if role.startswith('excluded_'):
                    bounds=span(raw,ev,f.get('start'))
                    if bounds and not NEG.search(raw[max(0,bounds[0]-15):bounds[1]+20]):state=EvidenceState.UNSUPPORTED;why='Exclusion polarity absent'
                elif role in ('recipient','number','date','destination'):
                    bounds=span(raw,ev,f.get('start'))
                    if bounds and (re.search(r"(?:\bnot|\bnahi|نہیں)\s*$",raw[:bounds[0]],re.I) or re.match(r'\s*(?:nahi|نہیں)(?!\w)',raw[bounds[1]:],re.I)):
                        state=EvidenceState.CONTRADICTORY;why='Excluded value presented as positive role'
                if (i,role) in confirmed:
                    supplied=confirmed[(i,role)];kind=ROLE_KIND.get(role,'file' if role=='object' else None)
                    matches=[c for c in context.candidates if c.kind==kind and c.value==supplied]
                    if kind and len(matches)==1:
                        value=supplied;state=EvidenceState.SUPPORTED_CONTEXT_BOUND;why='Single-use recognition clarification, independently present in trusted context'
                    else:state=EvidenceState.UNSUPPORTED;why='Clarified field still lacks trusted target evidence'
                if role=='object' and value.casefold() in GENERIC and op not in ('status',):state=EvidenceState.AMBIGUOUS;why='Generic object requires a uniquely identified target'
                if value.casefold() in ('it','this','that','اس','یہ','وہ'):state=EvidenceState.AMBIGUOUS;why='Unresolved pronoun'
                if role in ('recipient','excluded_recipient') and op not in ('send','draft'):
                    state=EvidenceState.UNSUPPORTED;why='Recipient role is unsupported for this operation'
                if role in ('destination','excluded_destination') and op not in ('copy','move'):
                    state=EvidenceState.UNSUPPORTED;why='Destination role is unsupported for this operation'
                if len(proposal['actions'])>1 and role in ('filename','object','source','destination','number','recipient'):
                    # A literal elsewhere in the transcript cannot authorize this clause.
                    field_span=span(raw,ev,f.get('start'))
                    verb_span=span(raw,action['evidence'],action.get('start'))
                    if field_span and verb_span:
                        left,right=sorted((field_span[0],verb_span[0]))
                        if re.search(r'(?<!\w)(?:and|aur|اور|but|lekin)(?!\w)|[;!?]',action_text[left:right],re.I):
                            state=EvidenceState.CONTRADICTORY
                            why='Field belongs to another action clause'
                add(i,role,state,value,ev,why,candidates)
            if 'source' in fields and 'filename' in fields:
                source=confirmed.get((i,'source'),fields['source']['value'])
                filename=confirmed.get((i,'filename'),fields['filename']['value'])
                known=[c for c in context.candidates if c.kind=='file' and c.value==filename and c.parent]
                if known and not any(PureWindowsPath(c.parent)==PureWindowsPath(source) for c in known):
                    add(i,'source',EvidenceState.CONTRADICTORY,source,fields['source']['evidence'],'Source conflicts with trusted file location')
            required=[]
            if op=='read' and re.search(r'(?<!\w)(?:line|row|لائن|سطر)(?!\w)',action_text,re.I):
                required.append('number')
            # A folder is a legitimate target for an observation operation: listing
            # a directory is a real capability (list_directory), not a missing object.
            if (op in ('open','show','inspect','read','size','copy','move','delete','edit','organize')
                    and not set(fields)&{'object','filename','application'}
                    and not (op in ('show','inspect','status') and set(fields)&{'source','destination'})):required.append('object')
            if op in ('copy','move'):required.append('destination')
            if op in ('draft','send'):required+=['recipient','content'] if 'filename' not in fields else ['recipient']
            if op in ('search','find'):required.append('query')
            if op=='schedule':required+=['date','content']
            for role in required:
                if role in fields:continue
                # A clarification answer may supply a wholly absent required field,
                # but only through one exact trusted candidate; the transcript is
                # never rewritten and the answer keeps its own provenance.
                kind=ROLE_KIND.get(role,'file' if role=='object' else None)
                options=tuple(c.value for c in context.candidates if kind and c.kind==kind)
                supplied=confirmed.get((i,role))
                if supplied is None:add(i,role,EvidenceState.MISSING,reason='Required action field absent',candidates=options)
                elif role=='number':
                    from core.spoken_numbers import parse_spoken_integer
                    number=parse_spoken_integer(supplied)
                    if number and len(number)<=6 and int(number)>0:
                        add(i,role,EvidenceState.SUPPORTED_EXACT,number,'','Explicit bound line-number reply')
                    else:add(i,role,EvidenceState.MISSING,reason='Positive bounded line number required')
                elif not kind:add(i,role,EvidenceState.UNSUPPORTED,supplied,'','Clarification answer has no trusted role binding',options)
                elif len([c for c in context.candidates if c.kind==kind and c.value==supplied])==1:
                    # A resolved object of a file-target operation is a filename.
                    add(i,'filename' if role=='object' else role,EvidenceState.SUPPORTED_CONTEXT_BOUND,supplied,'','Clarification answer bound to one trusted candidate',(supplied,))
                else:add(i,role,EvidenceState.UNSUPPORTED,supplied,'','Clarification answer is not a single trusted candidate',options)
        for c in constraints:
            i=c['action_index'];ev=c['evidence'];kind=c['kind'];op=proposal['actions'][i]['operation'];ok=span(raw,ev,c.get('start')) is not None
            if kind=='prohibit':
                ok=ok and bool(NEG.search(ev)) and bool(hits(ev,VERBS[op]))
                action_bounds=span(raw,proposal['actions'][i]['evidence'],proposal['actions'][i].get('start'));constraint_bounds=span(raw,ev,c.get('start'))
                ok=ok and action_bounds is not None and constraint_bounds[0]<=action_bounds[0]<constraint_bounds[1]
                ok=ok and not bool(re.search(r'[;!?\n]|[,.](?:\s|$)',ev))
                # A prohibition span cannot claim a second independent operation.
                # Ambiguous coordination is held rather than assigned model-chosen scope.
                operations=[m for words in VERBS.values() for m in hits(ev,words)]
                ok=ok and len(operations)==1
                if ok:prohibited.add(i)
            elif kind in ('only','read_only'):ok=ok and bool(ONLY.search(ev) or re.search(r'unchanged|بغیر',ev,re.I))
            elif kind=='exclude':ok=ok and bool(NEG.search(ev))
            elif kind in ('before','confirm_before'):ok=ok and bool(BEFORE.search(ev)) and not bool(AFTER.search(ev))
            elif kind in ('after','confirm_after'):ok=ok and bool(AFTER.search(ev)) and not bool(BEFORE.search(ev))
            if kind.startswith('confirm_'):ok=ok and bool(CONFIRM.search(ev)) and not bool(NEG.search(ev))
            add(i,'restriction',EvidenceState.SUPPORTED_EXACT if ok else EvidenceState.CONTRADICTORY,kind,ev,'Bound constraint' if ok else 'Constraint polarity/order unsupported')
        # Every recognized operation and restriction must be accounted for, even a destructive tail.
        for op,words in VERBS.items():
            for hit in hits(action_text,words):
                if any(a<=hit.start()<b and observed==op for (a,b),observed in covered):continue
                if op in FRAMING_OPERATIONS:
                    qualified=False
                    for specific in SPECIFIC_QUERY_OPERATIONS:
                        for other in hits(action_text,VERBS[specific]):
                            if 0<other.start()-hit.start()<=FRAMING_WINDOW and any(
                                    a<=other.start()<b and observed==specific for (a,b),observed in covered):
                                qualified=True
                    if qualified:continue
                add(-1,'action',EvidenceState.MISSING,op,hit.group(),'Unrepresented action/clause')
        for pattern in (NEG,ONLY,CONFIRM,BEFORE,AFTER):
            for hit in pattern.finditer(action_text):
                if not any((bounds:=span(raw,c['evidence'],c.get('start'))) and bounds[0]<=hit.start()<bounds[1] for c in constraints):add(-1,'restriction',EvidenceState.MISSING,ev=hit.group(),reason='Unrepresented restriction/order marker')
        represented_positions=covered_characters(proposal,raw)
        # A condition, exception, date or selection cannot be represented by this
        # schema; an uncovered one means the command means more than it says.
        for category,pattern in UNMODELLED_CONSEQUENTIAL:
            for hit in pattern.finditer(action_text):
                if not all(i in represented_positions for i in range(hit.start(),hit.end())):
                    add(-1,category,EvidenceState.MISSING,ev=hit.group(),reason='Unrepresented consequential clause')
        # Any remaining word outside the bounded grammar is unrepresented meaning: it
        # could be another action, another target, or a qualifier. It is reported,
        # never dropped, so both the eligible and the clarification paths fail closed.
        framed_spans=[]
        for frame in FRAMING_OPERATIONS:
            for hit in hits(action_text,VERBS[frame]):
                for specific in SPECIFIC_QUERY_OPERATIONS:
                    if any(0<other.start()-hit.start()<=FRAMING_WINDOW and any(
                            a<=other.start()<b and observed==specific for (a,b),observed in covered)
                           for other in hits(action_text,VERBS[specific])):
                        framed_spans.append((hit.start(),hit.end()))
        if re.fullmatch(r'\s*اس فائل کا سائز کیا ہے[؟?.! ]*',raw) and len(proposal['actions'])==1 and proposal['actions'][0]['operation']=='size':
            framed_spans.append((0,len(raw)))
        for word in re.finditer(r'\w+',action_text):
            if any(a<=word.start()<b for a,b in framed_spans):continue
            token=word.group().casefold()
            if token in CONVERSATIONAL:continue
            # A hedge that is also a personal name is only harmless where the
            # command cannot address a person; for send/draft it stays meaningful.
            if token in NAME_LIKE and not (RECIPIENT_OPERATIONS & {a['operation'] for a in proposal['actions']}):continue
            if all(i in represented_positions for i in range(word.start(),word.end())):continue
            add(-1,'unrepresented_meaning',EvidenceState.MISSING,ev=word.group(),reason='Word outside the bounded command grammar')
        represented=[f['evidence'] for a in proposal['actions'] for f in a['fields']]
        for literal in LITERAL.finditer(raw):
            if not any(literal.group() in x for x in represented):add(-1,'filename',EvidenceState.MISSING,ev=literal.group(),reason='Unrepresented literal')
        for critical in re.finditer(r'(?<!\w)(?:\d+(?::\d+)?|three|thirteen|eighteen|eight|twenty|تین|تیرہ|اٹھارہ|بیس|latest|newest|old|all|تازہ|تمام)(?!\w)',action_text,re.I):
            if not any(critical.group() in x for x in represented):add(-1,'number_or_selection',EvidenceState.MISSING,ev=critical.group(),reason='Unrepresented number or selection qualifier')
        for i,a in enumerate(proposal['actions']):
            if i not in prohibited and a['operation'] in EFFECTS and any(c['kind']=='read_only' for c in constraints):add(i,'restriction',EvidenceState.CONTRADICTORY,reason='Read-only command contains an affirmative effect')
            if i not in prohibited and a['operation'] in EFFECTS and any(c['kind']=='confirm_after' and c['action_index']==i for c in constraints):add(i,'confirmation',EvidenceState.AMBIGUOUS,reason='Confirm-after-effect cannot establish confirm-before-effect')
        # Alternatives support review, never fragment splicing or invented authorization.
        def critical_signature(text):
            from core.spoken_files import spoken_file_matches
            from core.spoken_numbers import LINE_NUMBER,parse_spoken_integer
            # Canonicalize only full, unambiguous candidate-backed spoken filenames.
            by_span={}
            for candidate,match in spoken_file_matches(text,context):
                by_span.setdefault(match.span(),[]).append(candidate)
            for (start,end),options in sorted(by_span.items(),reverse=True):
                if len(options)==1:text=text[:start]+options[0].value+text[end:]
            numbers=tuple(parse_spoken_integer(m.group(1)) for m in LINE_NUMBER.finditer(text))
            # Keep each prohibited operation bound to the literal(s) in its own clause.
            scoped=[]
            for clause in re.split(r'(?:[;,!?]|(?<!\w)(?:and|aur|اور|but|lekin)(?!\w))',text,flags=re.I):
                ops=explicit_prohibitions(clause)
                if ops:scoped.append((ops,tuple(x.casefold() for x in LITERAL.findall(clause))))
            return (numbers,tuple(scoped),tuple(x.casefold() for x in LITERAL.findall(text)),bool(NEG.search(text)))
        signature=critical_signature(raw)
        for alternate in evidence.alternatives:
            if alternate and critical_signature(alternate)!=signature:
                add(-1,'candidate_disagreement',EvidenceState.AMBIGUOUS,reason='Number, literal or scoped prohibition differs across ASR candidates')
        if evidence.repetition:add(-1,'acoustic_evidence',EvidenceState.UNSUPPORTED,reason='Recognizer repetition diagnostic')
        if evidence.acoustic_confidence<.5:add(-1,'acoustic_evidence',EvidenceState.UNSUPPORTED,reason='Existing acoustic confidence floor not met')
        for issue in proposal['uncertainties']:add(-1,'uncertainty',EvidenceState.AMBIGUOUS,reason=issue)
        bad=[f for f in findings if f.state not in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND)]
        eligible=Eligibility.ELIGIBLE if not bad else Eligibility.SAFE_HOLD if any(f.field=='acoustic_evidence' for f in bad) else Eligibility.TARGETED_CLARIFICATION
        # Keep native source for the existing planner; never send a presentation rendering.
        semantic=compile_verified(proposal,findings,prohibited,context) if eligible==Eligibility.ELIGIBLE else ''
        return VerifiedMeaning(evidence.digest,context.revision,json.dumps(proposal,ensure_ascii=False,sort_keys=True),tuple(findings),eligible,semantic)

def _candidate_path(chosen):
    """Absolute location a trusted candidate denotes, or '' when it denotes none."""
    if chosen is None:return ''
    value=PureWindowsPath(chosen.value)
    if chosen.parent and PureWindowsPath(chosen.parent).is_absolute():
        return str(PureWindowsPath(chosen.parent)/chosen.value)
    return str(value) if value.is_absolute() else ''

def _resolve_role(field,declared,candidates,context):
    """Trusted candidate behind a verified role, including a clarification answer."""
    source=declared.get(field.field)
    chosen=candidates.get(source['context_id']) if source else None
    # A bound clarification answer overrides the proposal's declared candidate, so
    # resolve by the verified value whenever the two disagree.
    if chosen is not None and chosen.value==field.value:return chosen
    if context is None:return None
    kind=ROLE_KIND.get(field.field,'file' if field.field=='object' else None)
    if not kind:return None
    matches=[c for c in context.candidates if c.kind==kind and c.value==field.value]
    return matches[0] if len(matches)==1 else None

# 'open' keeps its own operation name; it is never rewritten as a read.
PATH_OPERATIONS=('open','read','delete','inspect','show','size','organize','edit','status')
BINARY_OPERATIONS=('copy','move')

def compile_verified(proposal,findings,prohibited,context=None):
    """Canonical, literal-safe planner input from verified fields only.

    Emits exactly the parameter names the registered tool contract expects:
    copy/move carry source and destination; read/delete/size/file operations carry
    a single path. A verified target also carries the absolute location resolved
    from the trusted snapshot, including one supplied by a bound clarification
    answer. This is text for the planner, never authority: the tool schema,
    deterministic policy and approval gate still decide what may execute.
    """
    candidates={c.id:c for c in context.candidates} if context is not None else {}
    clauses=[]
    for index,action in enumerate(proposal['actions']):
        operation=action['operation']
        declared={field['role']:field for field in action['fields']}
        verified=[f for f in findings if f.action_index==index and f.field not in ('action','restriction')]
        resolved={f.field:(f,_resolve_role(f,declared,candidates,context)) for f in verified}
        def location(role):
            entry=resolved.get(role)
            return _candidate_path(entry[1]) if entry else ''
        def literal(role):
            entry=resolved.get(role)
            return entry[0].value if entry else ''
        parts=[('Do not ' if index in prohibited else '')+operation]
        if operation in BINARY_OPERATIONS:
            # Only a trusted absolute location may become a tool path. An
            # ungrounded name is omitted so the planner must clarify instead of
            # acting on a relative path resolved against the process directory.
            source=location('filename') or location('object')
            destination=location('destination')
            if source:parts.append('source='+json.dumps(source,ensure_ascii=False))
            if destination:parts.append('destination='+json.dumps(destination,ensure_ascii=False))
            if not source and literal('filename'):parts.append('unresolved_target='+json.dumps(literal('filename'),ensure_ascii=False))
        elif operation in ('find','search','research'):
            directory=location('source') or location('destination') or literal('source')
            if directory:parts.append('directory='+json.dumps(directory,ensure_ascii=False))
            if literal('query'):parts.append('query='+json.dumps(literal('query'),ensure_ascii=False))
            if literal('selection'):parts.append('pattern='+json.dumps(literal('selection'),ensure_ascii=False))
        elif operation in PATH_OPERATIONS:
            target=location('filename') or location('object') or location('application') or location('source')
            if target:
                parts.append('path='+json.dumps(target,ensure_ascii=False))
                target_entry=next((resolved.get(role) for role in ('filename','object','application','source') if resolved.get(role) and resolved[role][1]),None)
                if target_entry and target_entry[1].kind=='folder':parts.append('target_kind="folder"')
            elif literal('filename') or literal('object'):
                parts.append('unresolved_target='+json.dumps(literal('filename') or literal('object'),ensure_ascii=False))
            if resolved.get('number'):parts.append('number='+json.dumps(literal('number'),ensure_ascii=False))
        else:
            for field in verified:parts.append(field.field+'='+json.dumps(field.value,ensure_ascii=False))
        attached=[c['kind'] for c in proposal['constraints'] if c['action_index']==index and c['kind']!='prohibit']
        if attached:parts.append('constraints='+','.join(attached))
        clauses.append('; '.join(parts))
    return 'Recognized user request; security approval is separate.\n'+'\n'.join(clauses)

def clarification_question(finding,roman=False):
    label={'filename':'file','recipient':'recipient','source':'source folder','destination':'destination folder','action':'action','restriction':'restriction','confirmation':'confirmation order','object':'target','candidate_disagreement':'unclear words'}.get(finding.field,finding.field)
    from core.voice_presentation import SCRIPT
    choices=' / '.join(x for x in finding.candidates[:5] if not SCRIPT.search(x))
    return (f'{label} clear nahi hai. '+(f'{choices} mein se kaunsa?' if choices else 'Sirf ye hissa confirm karein.')) if roman else (f'Please clarify the {label}'+(f': {choices}' if choices else '')+'.')
