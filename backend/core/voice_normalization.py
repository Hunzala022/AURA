"""Bounded presentation/input assessment; never policy or approval authority.

Generated paraphrases are proposals. Exact fields alone cannot prove scope or
meaning: only a small, explicit spelling-equivalence set permits automatic use.
"""
from dataclasses import dataclass
import re

NON_LATIN_SCRIPT=re.compile(r'[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\u0900-\u097f\ufb50-\ufdff\ufe70-\ufeff]')
FIELD=re.compile(r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|\bhttps?://\S+|\b[\w.+-]+@[\w.-]+\.[A-Za-z]+|[A-Za-z]:[\\/][^\n,;]+|\b[\w-]+\.[A-Za-z][A-Za-z0-9]{0,8}\b|\b\d+(?:[.:/+-]\d+)*\b|\b[A-Z][\w-]*\b')
NEGATION=re.compile(r"\b(?:mat|nahi|nahin|nai|don't|do\s+not|never|without|not|only)\b|نہیں|نہ|مت|مد",re.I)
RECIPIENT=re.compile(r'\b(?:to|for)\s+([A-Za-z][\w-]*)|\b([A-Za-z][\w-]*)\s+ko\b',re.I)
NUMBER=re.compile(r'\d+(?:[.:/+-]\d+)*|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|hundred|thousand|bees|barah|terah)\b',re.I)
SPELLING={'kro':'karo','krdo':'kar do','mjy':'mujhe','btao':'batao','bhejdo':'bhej do'}

@dataclass(frozen=True)
class Assessment:
    raw_stt_text: str
    semantic_task_text: str
    display_text: str
    speech_text: str
    requires_review: bool
    review_reason: str | None

def protected(text):
    spans=[(m.start(),m.end()) for m in FIELD.finditer(text)]
    spans.extend((m.start(),m.end()) for m in NUMBER.finditer(text))
    spans.extend((m.start(i),m.end(i)) for m in RECIPIENT.finditer(text) for i in (1,2) if m.group(i))
    # Preserve exact substrings, order and multiplicity, including duplicate names.
    return tuple(text[a:b] for a,b in sorted(set(spans)))

def canonical(text):
    spans=[(m.start(),m.end()) for m in FIELD.finditer(text)]
    spans.extend((m.start(),m.end()) for m in NUMBER.finditer(text))
    spans.extend((m.start(i),m.end(i)) for m in RECIPIENT.finditer(text) for i in (1,2) if m.group(i))
    return re.sub(r'\b\w+\b',lambda m: m.group() if any(a<=m.start()<b for a,b in spans)
                  else SPELLING.get(m.group().casefold(),m.group()),text)

def field_reason(raw,proposed):
    if NUMBER.findall(raw)!=NUMBER.findall(proposed):return 'number_ambiguity'
    if RECIPIENT.findall(raw)!=RECIPIENT.findall(proposed):return 'recipient_ambiguity'
    if re.findall(r'\b[\w-]+\.[A-Za-z0-9]+\b',raw)!=re.findall(r'\b[\w-]+\.[A-Za-z0-9]+\b',proposed):return 'critical_filename_uncertainty'
    return 'critical_literal_uncertainty'

def assess_candidate(raw, candidate):
    """Validate structured local-model proposals without trusting self-confidence."""
    if type(raw) is not str or not raw.strip() or len(raw)>4000:raise ValueError('Invalid source text')
    def review(reason):
        shown=raw if not NON_LATIN_SCRIPT.search(raw) else 'Alfaaz clear nahi hue. Command Roman Urdu ya English mein confirm karein.'
        return Assessment(raw,raw,shown,'',True,reason)
    if type(candidate) is not dict or set(candidate)!={'intent_text','protected_literals','negation','uncertain_spans'}:
        return review('semantic_mismatch')
    proposed=candidate['intent_text']
    if type(proposed) is not str or not proposed.strip() or len(proposed)>4000:return review('semantic_mismatch')
    if type(candidate['uncertain_spans']) is not list or candidate['uncertain_spans']:return review('semantic_mismatch')
    fields=protected(raw)
    if candidate['protected_literals']!=list(fields) or protected(proposed)!=fields:return review(field_reason(raw,proposed))
    negatives=[m.group() for m in NEGATION.finditer(raw)]
    if candidate['negation']!=negatives or [m.group() for m in NEGATION.finditer(proposed)]!=negatives:
        return review('negation_ambiguity')
    if NON_LATIN_SCRIPT.search(proposed):return review('semantic_mismatch')
    # Keeping the word 'not' is insufficient if moved to a different clause.
    if canonical(raw)!=canonical(proposed):return review('semantic_mismatch')
    return Assessment(raw,proposed,proposed,'',False,None)
