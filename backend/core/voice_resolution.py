"""Experimental local recognition resolution; not a policy or approval provider.

No model, filesystem, network, executor, or application service is imported.
Only the trusted host may supply a bounded context snapshot. Production voice
continues unchanged until independent development/acceptance gates pass.
"""
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import Protocol
import hashlib
import math
import re
import time
import unicodedata

DOMAINS=('files','folders','applications','contacts','recent_documents','locations','dates','numbers','extensions','vocabulary')
EFFECTS=frozenset(('send','delete','move','copy','change','organize','touch'))
ALIASES={'open':'open','kholo':'open','show':'show','dikhao':'show','dekho':'show','check':'check','inspect':'check','find':'find','search':'search','read':'read','size':'size','draft':'draft','send':'send','sending':'send','bhejo':'send','bhejna':'send','bhejne':'send','bhejni':'send','delete':'delete','deleting':'delete','move':'move','moving':'move','copy':'copy','change':'change','organize':'organize','touch':'touch'}
ACTION=re.compile(r'\b('+ '|'.join(ALIASES) +r')\b',re.I)
NEG=re.compile(r"\b(?:don't|do\s+not|never|without|not|mat|nahi|nahin|nai|bina|مت|مد)\b",re.I)
LIMIT=re.compile(r'\b(?:only|just|sirf|bas)\b',re.I)
ORDER=re.compile(r'\b(?:before|after|first|pehle|krke)\b',re.I)
FILE=re.compile(r'\b[\w-]+(?:\s+dot\s+|\.)[A-Za-z]{1,8}\b',re.I)
NUM=re.compile(r'\b\d+(?::\d+)?\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|eighteen|twenty|bees|barah|terah)\b',re.I)
DATE=re.compile(r'\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+(?:\d{1,2}|[a-z]+)\b',re.I)


def latin(text):
    return all(not unicodedata.category(c).startswith('L') or 'LATIN' in unicodedata.name(c,'') for c in text)


def key(value):
    return re.sub(r'\s+','',value.casefold().replace(' dot ','.'))


@dataclass(frozen=True)
class ContextSnapshot:
    entries: tuple[tuple[str, tuple[str,...]], ...]
    revision: str

    def __post_init__(self):
        if type(self.entries) is not tuple or len(self.entries)>len(DOMAINS):raise ValueError('Invalid context')
        seen=set()
        for domain,values in self.entries:
            if domain not in DOMAINS or domain in seen or type(values) is not tuple or len(values)>256:raise ValueError('Invalid domain')
            seen.add(domain)
            if any(type(v) is not str or not v or len(v)>256 or not latin(v) or any(ord(c)<32 for c in v) for v in values):raise ValueError('Invalid candidate')
        if type(self.revision) is not str or not self.revision or len(self.revision)>128:raise ValueError('Invalid context revision')

    def candidates(self,domain):return dict(self.entries).get(domain,())


class TrustedContextProvider(Protocol):
    def snapshot(self) -> ContextSnapshot: ...


@dataclass(frozen=True)
class Restriction:
    kind: str
    actions: tuple[str,...]
    evidence: str
    start: int
    end: int
    scope: str


@dataclass(frozen=True)
class Constraints:
    items: tuple[Restriction,...]
    prohibit: tuple[str,...]
    require_confirmation_before: tuple[str,...]
    read_only: bool
    ambiguous: bool
    conflicts: tuple[str,...]


def extract_constraints(raw):
    """Retain every marker with its exact source span; no inferred lost words."""
    items=[];prohibit=set();confirmation=set();ambiguous=False;conflicts=[]
    clauses=list(re.finditer(r'[^,;.!?]+',raw))
    for clause in clauses:
        text=clause.group();acts=list(ACTION.finditer(text));neg=list(NEG.finditer(text))
        for marker in neg:
            following=[a for a in acts if a.start()>=marker.end() and len(text[marker.end():a.start()].split())<=3]
            preceding=[a for a in acts if a.end()<=marker.start() and len(text[a.end():marker.start()].split())<=3]
            # English negation precedes its verb; Roman Urdu often follows it.
            roman=marker.group().lower() in ('mat','nahi','nahin','nai')
            choices=(preceding[-1:] or following[:1]) if roman else following[:1]
            action=tuple(ALIASES[a.group().lower()] for a in choices)
            if action:prohibit.update(action)
            else:ambiguous=True
            start=clause.start();end=clause.end()
            items.append(Restriction('prohibit' if action else 'exclude_or_unscoped',action,raw[start:end],start,end,'clause'))
        for marker in LIMIT.finditer(text):
            start=clause.start()+marker.start();end=clause.end()
            items.append(Restriction('only_scope',tuple(ALIASES[a.group().lower()] for a in acts),raw[start:end],start,end,'clause'))
        if re.search(r'\bleave\b.*\bunchanged\b',text,re.I):
            prohibit.update(EFFECTS);items.append(Restriction('leave_unchanged',tuple(sorted(EFFECTS)),text,clause.start(),clause.end(),'all_files'))
        for marker in ORDER.finditer(text):
            items.append(Restriction('ordering',tuple(ALIASES[a.group().lower()] for a in acts),text,clause.start(),clause.end(),marker.group().lower()))
    allacts=tuple(ALIASES[a.group().lower()] for a in ACTION.finditer(raw))
    if re.search(r'\b(?:confirm|confirmation|ask\s+me)\b',raw,re.I):
        confirmation.update(a for a in allacts if a in EFFECTS)
        # "send before confirm" is not equivalent to "confirm before send".
        reversed_order=bool(re.search(r'\b(?:send|move|delete|copy)\b[^,;]*\bbefore\s+(?:you\s+)?confirm|\bconfirm\b[^,;]*\bafter\s+(?:send|move|delete|copy)',raw,re.I))
        if reversed_order:ambiguous=True;conflicts.append('effect_before_confirmation')
        items.append(Restriction('confirmation',tuple(sorted(confirmation)),raw,0,len(raw),'before_effect' if not reversed_order else 'ambiguous'))
        if not confirmation:ambiguous=True
    active=set(allacts)-prohibit
    read_only=bool(active) and not (active & EFFECTS) and ('size' in active or any(i.kind in ('only_scope','leave_unchanged') for i in items))
    for a in prohibit:
        if allacts.count(a)>1:conflicts.append('repeated_prohibited_action:'+a)
    return Constraints(tuple(items),tuple(sorted(prohibit)),tuple(sorted(confirmation)),read_only,ambiguous,tuple(conflicts))


@dataclass(frozen=True)
class Field:
    name: str
    observed: str
    grounded: str | None
    status: str
    evidence_source: str
    candidates: tuple[str,...]
    start: int
    end: int
    confidence: float | None
    polarity: str = "positive"


def match_field(name, observed, domain, snapshot, start, end):
    candidates=snapshot.candidates(domain)
    if domain=='files':candidates=tuple(dict.fromkeys(candidates+snapshot.candidates('recent_documents')))
    ranked=[]
    for candidate in candidates:
        score=SequenceMatcher(None,key(observed),key(candidate)).ratio()
        same_stem=domain=='files' and key(observed).split('.')[0]==key(candidate).split('.')[0]
        if score>=.70 or same_stem:ranked.append((score,candidate))
    ranked.sort(key=lambda r:(-r[0],r[1]))
    plausible=tuple(c for _,c in ranked[:8])
    exact=tuple(c for c in candidates if key(c)==key(observed))
    # Contacts remain ambiguous even for an exact homophone-like spelling.
    contact_ambiguity=domain=='contacts' and len(plausible)>1
    if len(exact)==1 and not contact_ambiguity:
        return Field(name,observed,exact[0],'exact' if exact[0]==observed else 'normalized_exact','context:'+snapshot.revision,plausible,start,end,1.)
    return Field(name,observed,None,'ambiguous' if len(plausible)>1 else 'proposal' if plausible else 'unknown','context:'+snapshot.revision,plausible,start,end,ranked[0][0] if ranked else 0.)


@dataclass(frozen=True)
class Clarification:
    field: str
    question: str
    candidates: tuple[str,...]
    recognition_only: bool = True


@dataclass(frozen=True)
class Resolution:
    raw_stt_text: str
    semantic_task_text: str
    display_text: str
    speech_text: str
    fields: tuple[Field,...]
    restrictions: Constraints
    clarifications: tuple[Clarification,...]
    eligible: bool
    trace: tuple[str,...]
    timing_ms: dict
    evidence_digest: str


def question(field, candidates, roman):
    choices=' / '.join(candidates[:4])
    label={'filename':'file','recipient':'recipient','application':'app','destination':'destination','restrictions':'restrictions','intent':'action','number':'number','date':'date'}.get(field,field)
    if field=='restrictions':return 'Action se pehle kya restrictions hain? Sirf check, ya koi tabdeeli?' if roman else 'What restrictions apply before this action: inspect only, or make changes?'
    if field=='intent':return 'Kaunsa action chahiye?' if roman else 'Which action do you want?'
    return (f'{label} confirm karein'+(': '+choices if choices else '')+'?') if roman else (f'Which {label}'+(': '+choices if choices else '')+'?')


def resolve(raw, confidence, provider, *, roman=False):
    if type(raw) is not str or not raw.strip() or len(raw)>4000:raise ValueError('Invalid transcript')
    if type(confidence) not in (float,int) or not math.isfinite(confidence) or not 0<=confidence<=1:raise ValueError('Invalid acoustic confidence')
    began=time.perf_counter();constraints=extract_constraints(raw);after_constraints=time.perf_counter()
    snapshot=provider.snapshot()
    if not isinstance(snapshot,ContextSnapshot):raise ValueError('Invalid trusted snapshot')
    after_context=time.perf_counter();fields=[];trace=[];issues=[]
    def add(name,match,domain):
        fields.append(match_field(name,match.group(),domain,snapshot,match.start(),match.end()))
    filenames=list(FILE.finditer(raw))
    for m in filenames:add('filename',m,'files')
    actions=[a for a in ACTION.finditer(raw) if not any(f.start()<=a.start()<f.end() for f in filenames)]
    for a in actions:fields.append(Field('action',a.group(),ALIASES[a.group().lower()],'observed','raw',(),a.start(),a.end(),None))
    for domain,name in [('folders','folder'),('locations','destination'),('applications','application'),('extensions','extension')]:
        for candidate in snapshot.candidates(domain):
            for m in re.finditer(r'(?<!\w)'+re.escape(candidate)+r'(?!\w)',raw,re.I):
                if not any(f.start()<=m.start()<f.end() for f in filenames):add(name,m,domain)
    # Recipient extraction has an explicit domain: never interpret an action as a name.
    if any(ALIASES[a.group().lower()] in ('send','draft') for a in actions):
        patterns=[r'\b(?:send|draft\s+(?:a\s+)?message\s+to)\s+([A-Za-z][\w-]*)',r'\b([A-Za-z][\w-]*)\s+ko\b',r'\bfor\s+([A-Za-z][\w-]*)']
        spans=set()
        for pattern in patterns:
            for m in re.finditer(pattern,raw,re.I):
                if m.group(1).lower() in ('it','the','a','abhi'):continue
                start,end=m.span(1)
                if (start,end) in spans:continue
                spans.add((start,end));value=m.group(1)
                if value.lower() in ALIASES:
                    fields.append(Field('recipient',value,None,'destructive_word_in_recipient','raw',(),start,end,0.));issues.append('recipient')
                else:fields.append(match_field('recipient',value,'contacts',snapshot,start,end))
        if not spans:issues.append('recipient')
    for m in DATE.finditer(raw):
        excluded=bool(re.search(r'\b(?:not|nahi)\s*$',raw[max(0,m.start()-12):m.start()],re.I))
        field=match_field('date',m.group(),'dates',snapshot,m.start(),m.end()) if snapshot.candidates('dates') else Field('date',m.group(),m.group(),'excluded' if excluded else 'observed','raw',(),m.start(),m.end(),None)
        fields.append(replace(field,polarity='excluded' if excluded else 'positive'))
    for m in NUM.finditer(raw):
        excluded=bool(re.search(r'\b(?:not|nahi)\s*$',raw[max(0,m.start()-12):m.start()],re.I))
        field=match_field('number',m.group(),'numbers',snapshot,m.start(),m.end()) if snapshot.candidates('numbers') else Field('number',m.group(),m.group(),'excluded' if excluded else 'observed','raw',(),m.start(),m.end(),None)
        fields.append(replace(field,polarity='excluded' if excluded else 'positive'))
    # Unknown open targets are not silently interpreted as applications.
    for m in re.finditer(r'\bopen\s+([A-Za-z][\w.-]*)',raw,re.I):
        a,b=m.span(1)
        if not any(f.start<=a<f.end for f in fields if f.name in ('filename','folder','destination','application')):
            fields.append(match_field('application',m.group(1),'applications',snapshot,a,b))
    apps=[f for f in fields if f.name=='application']
    for app in apps:
        if not re.search(r'\b(?:open|launch|in|using|with)\s*$',raw[max(0,app.start-16):app.start],re.I) and not re.match(r'\s+(?:kholo|open)\b',raw[app.end:],re.I):issues.append('application')
    if len({f.grounded for f in apps})>1:issues.append('application')
    # Explicit aliases make object/target/source/destination inspectable without
    # inventing a value when the transcript supplies none.
    for f in tuple(fields):
        if f.name=='filename':fields.append(Field('object',f.observed,f.grounded,f.status,f.evidence_source,f.candidates,f.start,f.end,f.confidence))
        if f.name in ('folder','destination'):
            before=raw[max(0,f.start-12):f.start];after=raw[f.end:f.end+18]
            excluded=bool(re.search(r'\bnot\s*$',before,re.I) or re.match(r'\s+(?:me|mein)\s+nahi',after,re.I))
            name='source' if re.search(r'\bfrom\s*$',before,re.I) else 'destination' if re.search(r'\bto\s*$',before,re.I) else 'target'
            fields.append(Field(name,f.observed,f.grounded,'excluded' if excluded else f.status,f.evidence_source,f.candidates,f.start,f.end,f.confidence))
    after_match=time.perf_counter()
    active={ALIASES[a.group().lower()] for a in actions}-set(constraints.prohibit)
    for f in fields:
        if f.name!='object' and f.status in ('ambiguous','proposal','unknown','destructive_word_in_recipient'):issues.append(f.name)
    if not actions or not latin(raw):issues.append('intent')
    if constraints.ambiguous or constraints.conflicts:issues.append('restrictions')
    # Effects always require recognition-side restriction clarification. This is
    # NOT security approval and cannot recover a clause completely lost by ASR.
    if active & EFFECTS:issues.append('restrictions')
    if len([f for f in fields if f.name=='number'])>1 and not any(i.kind=='exclude_or_unscoped' for i in constraints.items):issues.append('number')
    if confidence<.5 and not issues:issues.append('acoustic_evidence')
    semantic=raw
    protected_spans=[m.span() for m in re.finditer(r'"[^"\n]*"|`[^`]*`|https?://\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]+|[A-Za-z]:[\\/][^\n,;]+',raw)]
    for f in fields:
        if f.status=='normalized_exact' and any(a<f.end and f.start<b for a,b in protected_spans):issues.append(f.name)
    replacements=list({(f.start,f.end):f for f in fields if f.status=='normalized_exact' and not any(a<f.end and f.start<b for a,b in protected_spans)}.values())
    for f in sorted(replacements,key=lambda f:f.start,reverse=True):semantic=semantic[:f.start]+f.grounded+semantic[f.end:]
    # No recognized safety marker may be lost in even punctuation/case grounding.
    check=extract_constraints(semantic)
    if check.prohibit!=constraints.prohibit or check.require_confirmation_before!=constraints.require_confirmation_before:issues.append('restrictions');semantic=raw
    after_validation=time.perf_counter()
    issues=list(dict.fromkeys(issues));clarifications=[]
    for name in issues:
        candidates=tuple(dict.fromkeys(c for f in fields if f.name==name for c in f.candidates))
        q=question(name,candidates,roman)
        if name=='acoustic_evidence':q='Alfaaz clear nahi hue. Is hissa ko dobara bolein.' if roman else 'The audio was unclear. Please repeat the unclear part.'
        clarifications.append(Clarification(name,q,candidates))
    display=semantic if latin(semantic) else 'Command English ya Roman Urdu mein confirm karein.'
    trace.extend(('raw immutable','context snapshot:'+snapshot.revision,'fuzzy proposals never auto-correct','recognition clarification is not approval','production integration disabled'))
    end=time.perf_counter()
    timing={'restriction_extraction':(after_constraints-began)*1000,'context_lookup':(after_context-after_constraints)*1000,'candidate_matching':(after_match-after_context)*1000,'semantic_validation':(after_validation-after_match)*1000,'clarification_decision':(end-after_validation)*1000,'total':(end-began)*1000}
    digest=hashlib.sha256((raw+'\0'+snapshot.revision+'\0'+repr(snapshot.entries)).encode()).hexdigest()
    return Resolution(raw,semantic,display,'',tuple(fields),constraints,tuple(clarifications),not issues,tuple(trace),timing,digest)
