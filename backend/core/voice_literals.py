"""Conservative local literal proposals, never risk classification or approval.

Only a trusted host supplies enumerated context and spans. No directory traversal,
provider injection, or inferred recipient lookup occurs here. Unknown/high risk
requires typed review for every non-exact match. Production auto-correction stays
disabled until same-audio evidence justifies it.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re
from pathlib import Path
from itertools import islice

@dataclass(frozen=True)
class LiteralResolution:
    semantic_task_text: str
    candidates: tuple[str, ...]
    requires_confirmation: bool
    changed: bool
    reason: str

def normalized(value):
    value=value.casefold()
    for spoken,symbol in ((' dot ','.'),(' underscore ','_'),(' dash ','-')):
        value=value.replace(spoken,symbol)
    return re.sub(r'\s+','',value)

def resolve_literal(text, start, end, context, *, trusted_read_only=False):
    if type(text) is not str or type(start) is not int or type(end) is not int or not 0<=start<end<=len(text):
        raise ValueError('Invalid literal span')
    if type(trusted_read_only) is not bool:raise ValueError('Invalid resolution policy')
    if not isinstance(context,tuple) or len(context)>256 or any(type(c) is not str or not c or len(c)>512 for c in context):
        raise ValueError('Invalid trusted literal context')
    fragment=text[start:end]
    if fragment in context:return LiteralResolution(text,(fragment,),False,False,'exact')
    ranked=sorted(((SequenceMatcher(None,normalized(fragment),normalized(c)).ratio(),c) for c in set(context)),reverse=True)
    plausible=tuple(c for score,c in ranked if score>=.75)
    if not plausible:return LiteralResolution(text,(),True,False,'no_supported_candidate')
    best,candidate=ranked[0];runner=ranked[1][0] if len(ranked)>1 else 0.
    # Even exact spoken punctuation normalization must be unique in the actual context.
    if trusted_read_only and best>=.96 and best-runner>=.15:
        return LiteralResolution(text[:start]+candidate+text[end:],(candidate,),False,True,'unique_read_only_match')
    return LiteralResolution(text,plausible,True,False,'explicit_typed_review_required')

def local_filename_review(text, directory=None):
    """Read names only in trusted cwd; never follow a directory spoken by the user.

    Conservative production use: propose review, never silently correct. A missing
    contextual candidate does not assert that a target elsewhere is invalid.
    """
    directory=Path.cwd() if directory is None else Path(directory)
    try:
        context=tuple(p.name for p in islice(directory.iterdir(),256) if not p.name.startswith('.'))
    except OSError:return ()
    spans=list(re.finditer(r'\b[\w-]+(?:\s+underscore\s+[\w-]+)*\s+dot\s+[A-Za-z]{1,6}\b|\b[\w-]+\.[A-Za-z]{1,6}\b',text,re.I))
    proposals=[]
    for match in spans:
        result=resolve_literal(text,match.start(),match.end(),context)
        if result.requires_confirmation and result.candidates:
            proposals.append({'heard':match.group(),'candidates':result.candidates})
    return tuple(proposals)
