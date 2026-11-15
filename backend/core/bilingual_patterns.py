"""Bounded evidence-first proposal construction, not benchmark answer repair.

Known lexical command forms avoid a slow generative pass. A verified targeted
clarification is kept when the proposal accounts for the whole transcript;
anything unresolved still reaches the same verifier or local Qwen. No
permissions are constructed.
"""
import json,re,time
from pathlib import PureWindowsPath
from core.semantic_evidence import (VERBS,NEG,ONLY,CONFIRM,BEFORE,AFTER,LITERAL,
    hits,role_supported,SemanticEvidenceVerifier,Eligibility,EvidenceState,covered_characters,
    FRAMING_OPERATIONS,SPECIFIC_QUERY_OPERATIONS,read_only_folder_alias)
from core.bilingual_semantic_bridge import LocalSemanticInterpreter

def bounded_proposal(evidence,context):
    raw=evidence.primary;protected=list(LITERAL.finditer(raw))+list(re.finditer(r'"[^"\n]*"|`[^`]*`',raw))
    quoted=[x for x in protected if x.group()[:1] in ('"','`')]
    # Explicit conjunctions separate independently complete clauses. Never split
    # quoted/literal content; incomplete/anaphoric clauses stay on model review.
    joins=[m for m in re.finditer(r'(?<!\w)(?:and|aur|اور)(?!\w)',raw,re.I)
           if not any(x.start()<=m.start()<x.end() for x in protected)]
    if 0<len(joins)<6:
        bounds=[0]+[m.end() for m in joins];ends=[m.start() for m in joins]+[len(raw)]
        combined={'version':1,'actions':[],'constraints':[],'uncertainties':[]}
        for left,right in zip(bounds,ends):
            from dataclasses import replace
            part=bounded_proposal(replace(evidence,primary=raw[left:right].strip()),context)
            if not part or len(part['actions'])!=1:break
            offset=len(combined['actions']);combined['actions'].extend(part['actions'])
            combined['constraints'].extend({**c,'action_index':c['action_index']+offset} for c in part['constraints'])
        else:
            if len(combined['actions'])<=6 and all(a['operation'] not in ('open','draft','schedule') for a in combined['actions']):return combined
    observed=[]
    for op,words in VERBS.items():
        for m in hits(raw,words):
            if not any(x.start()<=m.start()<x.end() for x in protected):observed.append((m.start(),op,m))
    observed.sort()
    if not observed or len(observed)>6:return None
    # "show me the size of X" / "open X and show its size" express one inspection,
    # not two actions. A generic framing verb directly qualifying a specific query
    # verb is folded into it; anything else keeps its own action.
    generic=FRAMING_OPERATIONS;specific=SPECIFIC_QUERY_OPERATIONS
    folded=[]
    for position,operation,hit in observed:
        if operation in generic:
            following=[item for item in observed if item[0]>position and item[0]-position<=16]
            if following and following[0][1] in specific:continue
        folded.append((position,operation,hit))
    observed=folded
    fields=[]
    def free(m):return not any(x.start()<=m.start()<x.end() for x in quoted)
    for c in context.candidates:
        matches=[m for m in re.finditer(r'(?<!\w)'+re.escape(c.value)+r'(?!\w)',raw) if free(m)]
        if not matches:
            # A trusted absolute path is spoken as its own name ("Downloads"), never
            # as the full path. Bind the unique spoken basename; the verifier still
            # decides whether that candidate is unique and evidence-backed.
            base=PureWindowsPath(c.value).name
            if base and base!=c.value:
                spoken=[m for m in re.finditer(r'(?<!\w)'+re.escape(base)+r'(?!\w)',raw,re.I) if free(m)]
                if not spoken and c.kind=='folder' and all(op in ('show','inspect','status','read','size') for _,op,_ in observed):
                    alias=base[:-1]
                    if read_only_folder_alias(base,alias,observed[0][1]):
                        spoken=[m for m in re.finditer(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',raw,re.I) if free(m)]
                if len(spoken)==1:fields.append((c,spoken[0]))
                continue
        if len(matches)==1:fields.append((c,matches[0]))
    from core.spoken_files import spoken_file_matches,has_uncaptured_extension
    fields.extend(spoken_file_matches(raw,context))
    # A bare stem names the same object; the verifier still decides unique vs ambiguous.
    exact={c.id for c,_ in fields};occupied=[(m.start(),m.end()) for c,m in fields];stems={}
    def inside_bound(m):return any(a<m.end() and m.start()<b for a,b in occupied)
    for c in context.candidates:
        if c.kind!='file' or c.id in exact:continue
        stem=PureWindowsPath(c.value).stem
        if len(stem)<3:continue
        found=[m for m in re.finditer(r'(?<!\w)'+re.escape(stem)+r'(?!\w)',raw,re.I) if free(m) and not inside_bound(m) and not has_uncaptured_extension(raw,m.end()) and not any(x.start()<=m.start()<x.end() for x in protected)]
        if len(found)==1:stems.setdefault(found[0].start(),(found[0],[]))[1].append(c)
    for _, (match,group) in sorted(stems.items()):fields.append((group[0],match))
    # Two trusted files may share a name or stem. Keep one binding per role kind and
    # span so the verifier reports the ambiguity instead of a duplicate-role parse
    # failure; the choice is never made here.
    unique=[];seen=set()
    for candidate,match in fields:
        key=(candidate.kind,match.start())
        if key in seen:continue
        seen.add(key);unique.append((candidate,match))
    fields=unique
    filenames=[(c,m) for c,m in fields if c.kind=='file']
    # More than one distinct object mention requires explicit per-action interpretation.
    if len({m.start() for c,m in filenames})>1:return None
    actions=[];constraints=[]
    for i,(_,op,verb) in enumerate(observed):
        fs=[]
        for c,m in fields:
            role={'file':'filename','recipient':'recipient','application':'application'}.get(c.kind)
            if c.kind=='recipient' and op not in ('send','draft'):continue
            if c.kind=='folder':
                if op in ('copy','move') and role_supported(raw,m.group(),'destination',op):role='destination'
                elif role_supported(raw,m.group(),'source',op):role='source'
                elif op in ('show','inspect','status','read','size'):role='object'
                else:role='source'
            if role:fs.append({'role':role,'value':c.value,'evidence':m.group(),'context_id':c.id})
        # Unknown exact filenames are retained as unknown, never fuzzy repaired.
        for m in LITERAL.finditer(raw):
            if not any(f['evidence']==m.group() for f in fs):fs.append({'role':'filename','value':m.group(),'evidence':m.group(),'context_id':''})
        if op in ('send','draft'):
            quotes=list(re.finditer(r'"[^"\n]*"',raw))
            if len(quotes)==1:fs.append({'role':'content','value':quotes[0].group(),'evidence':quotes[0].group(),'context_id':''})
        # "read line 13" names a specific position: bind the exact numeral as a
        # verified number role instead of leaving it unrepresented. The bounded
        # window is taken from the neighbouring verbs, as the constraint builder does.
        left=observed[i-1][2].end() if i else 0;right=observed[i+1][2].start() if i+1<len(observed) else len(raw)
        window=raw[left:right]
        from core.spoken_numbers import LINE_NUMBER
        line=LINE_NUMBER.search(window)
        if line and op in ('read','inspect','show','size','edit') and not any(f['role']=='number' for f in fs):
            from core.spoken_numbers import parse_spoken_integer
            fs.append({'role':'number','value':parse_spoken_integer(line.group(1)) or line.group(1),'evidence':line.group(1),'context_id':''})
        if len({f['role'] for f in fs})!=len(fs):return None
        actions.append({'operation':op,'evidence':verb.group(),'fields':fs})
        # A bounded clause around the action, excluding other command verbs.
        left=observed[i-1][2].end() if i else 0;right=observed[i+1][2].start() if i+1<len(observed) else len(raw)
        clause=raw[left:right].strip(' ,;.!?')
        if NEG.search(clause):constraints.append({'kind':'prohibit','action_index':i,'evidence':clause})
        if ONLY.search(clause):constraints.append({'kind':'only','action_index':i,'evidence':clause})
        if CONFIRM.search(clause):
            kind='confirm_before' if BEFORE.search(clause) else 'confirm_after' if AFTER.search(clause) else None
            if kind:constraints.append({'kind':kind,'action_index':i,'evidence':clause})
    return {'version':1,'actions':actions,'constraints':constraints,'uncertainties':[]}

# Only these roles can be settled by an answer taken from the trusted snapshot.
# Identity, polarity and scope are never repaired by preserving a proposal.
CLARIFIABLE_ROLES=frozenset({'object','filename','recipient','source','destination','application','number'})

# Completeness is decided by the verifier, which reports every word outside its
# bounded grammar as unrepresented meaning. Keeping one implementation avoids a
# second, weaker policy drifting away from the evidence checks.

def preservable_clarification(meaning,raw):
    """Keep a verified clarification proposal; never keep a partial interpretation.

    The verifier stays authoritative for eligibility. This decides only whether
    a TARGETED_CLARIFICATION is one contained field-level gap in an otherwise
    complete command, or an unresolved interpretation for the local fallback.
    """
    if meaning.eligibility!=Eligibility.TARGETED_CLARIFICATION:return False
    open_findings=[f for f in meaning.findings if f.state not in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND)]
    if not open_findings:return False
    for finding in open_findings:
        # Unrepresented action/restriction/literal/acoustic evidence carries index -1.
        if finding.action_index<0 or finding.field not in CLARIFIABLE_ROLES:return False
        if finding.state==EvidenceState.MISSING:
            # A wholly absent required field that trusted context can answer; a
            # claimed value is never repaired here.
            if finding.value or finding.evidence or (not finding.candidates and finding.field!='number'):return False
        elif finding.state==EvidenceState.AMBIGUOUS:
            # Only a choice drawn from the trusted snapshot is resolvable by answering.
            if not finding.candidates:return False
        elif finding.state==EvidenceState.UNSUPPORTED:
            if finding.reason!='Identity not uniquely confirmed by trusted context' or not finding.candidates:return False
        else:return False
    return True

class EvidenceFirstInterpreter:
    def __init__(self,local=None):
        if local is None:
            from core.compact_semantic_interpreter import CompactSemanticInterpreter
            local=CompactSemanticInterpreter()
        self.local=local
    def propose(self,evidence,context):
        start=time.perf_counter();proposal=bounded_proposal(evidence,context)
        if proposal is not None:
            result=SemanticEvidenceVerifier().verify(evidence,proposal,context)
            if result.eligibility==Eligibility.ELIGIBLE:
                return proposal,{'interpretation_seconds':time.perf_counter()-start,'path':'bounded_bilingual_evidence','schema_version':1}
            if preservable_clarification(result,evidence.primary):
                # The existing session reverifies this and issues the clarification.
                return proposal,{'interpretation_seconds':time.perf_counter()-start,'path':'bounded_bilingual_evidence_clarification','clarification_required':True,'schema_version':1}
        return self.local.propose(evidence,context)
