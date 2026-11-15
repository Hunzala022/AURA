"""Authoritative, reusable spoken evidence normalization and semantic agreement.

Used by both the attended interactive harness and the authoritative session boundary.
Neither a caller-supplied value, a reference answer, nor automated confirmation
may silently override contradictory speech under this agreement policy.
"""
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Any, Dict, List, Optional, Sequence, Tuple
import math

from core.bilingual_patterns import bounded_proposal
from core.bilingual_semantic_bridge import ASREvidence
from core.semantic_evidence import ContextCandidate, Eligibility, EvidenceState, SemanticEvidenceVerifier, TrustedSemanticContext
from core.spoken_files import spoken_filename_pattern
from core.spoken_numbers import LINE_NUMBER, parse_spoken_integer, strip_fillers


# Exact ASR transliterations usable only as a secondary reading of a number
# that already parsed independently. The session requires explicit confirmation.
CONFIRMATION_ONLY_NUMBER_ALIASES = {'ٹھرٹین': '13'}


def verified_semantic_contract(text: str, context: Optional[TrustedSemanticContext]) -> Optional[Tuple[Any, ...]]:
    """Derive agreement from verified interpretations against the same trusted context.

    Compares:
    - operations sequence
    - resolved identities and roles
    - scope/restrictions and constraints
    - exact missing-field requirements
    - overall eligibility

    Fails closed (returns None) if context is missing, text is invalid, proposal is missing,
    or if unsupported/unrepresented/contradictory consequential content exists.
    """
    if not text or not isinstance(text, str) or context is None:
        return None

    ev = ASREvidence(text)
    prop = bounded_proposal(ev, context)
    if not prop or not prop.get('actions'):
        return None

    meaning = SemanticEvidenceVerifier().verify(ev, prop, context)
    if meaning.eligibility not in (Eligibility.ELIGIBLE, Eligibility.TARGETED_CLARIFICATION):
        return None

    for f in meaning.findings:
        if f.state in (EvidenceState.UNSUPPORTED, EvidenceState.CONTRADICTORY) or f.action_index < 0:
            return None

    ops = tuple(a.get('operation', '') for a in prop.get('actions', []))
    targets = tuple(sorted(
        (f.action_index, f.field, f.value)
        for f in meaning.findings
        if f.state in (EvidenceState.SUPPORTED_EXACT, EvidenceState.SUPPORTED_CONTEXT_BOUND)
        and f.field not in ('action', 'restriction')
    ))
    missing_fields = tuple(sorted(
        (f.action_index, f.field)
        for f in meaning.findings
        if f.state == EvidenceState.MISSING
    ))
    constraints = tuple(sorted(
        (c.get('kind', ''), c.get('action_index', -1))
        for c in prop.get('constraints', [])
    ))
    return (meaning.eligibility, ops, targets, missing_fields, constraints)


def offered_line_read(evidence, context):
    """Offer a complete recorded alternative for explicit recognition confirmation."""
    if evidence.repetition or evidence.acoustic_confidence < 0.5 or not evidence.audio_sha256:
        return None
    def split_command(text):
        parts = text.strip().rstrip('.?!؟').casefold().split(maxsplit=1)
        return tuple(parts) if len(parts) == 2 else ('', '')
    primary_verb, tail = split_command(evidence.primary)
    # Only an unrecognized single word at the beginning may differ. Never
    # reinterpret an understood command, a negation, or a consequential tail.
    if (len(primary_verb) != 4 or not primary_verb.isascii() or not primary_verb.isalpha()
            or sum(left != right for left, right in zip(primary_verb, 'read')) != 1):
        return None
    if bounded_proposal(ASREvidence(evidence.primary), context) is not None:
        return None
    alternatives = {a.strip() for a in evidence.alternatives if a.strip() != evidence.primary.strip()}
    if len(alternatives) != 1:
        return None
    candidate = alternatives.pop()
    if len(candidate) > 256 or split_command(candidate) != ('read', tail):
        return None
    contract = verified_semantic_contract(candidate, context)
    if not contract:
        return None
    eligibility, operations, targets, missing, constraints = contract
    if (eligibility != Eligibility.TARGETED_CLARIFICATION or operations != ('read',)
            or missing != ((0, 'number'),) or constraints or len(targets) != 1):
        return None
    index, role, filename = targets[0]
    if index != 0 or role != 'filename' or tail not in {
            'a line of ' + filename.casefold(), 'the line of ' + filename.casefold()}:
        return None
    if sum(c.kind == 'file' and c.value.casefold() == filename.casefold() for c in context.candidates) != 1:
        return None
    return candidate


def resolve_spoken_field(field: str, text: str, candidates: Sequence[str] = ()) -> Optional[str]:
    """Parse and normalize a spoken utterance into its canonical field value.

    Returns None if the utterance does not resolve to an unambiguous valid value.
    """
    if not text or not isinstance(text, str):
        return None

    value = text.strip().rstrip('.?!؟').strip()
    if not value:
        return None

    if value.casefold() == 'cancel':
        return 'cancel'

    # Number fields (e.g. '0:number', 'number')
    if field.endswith(':number') or field == 'number':
        cleaned = strip_fillers(value)
        labeled = LINE_NUMBER.fullmatch(cleaned) or LINE_NUMBER.fullmatch(value)
        raw_num = labeled.group(1) if labeled else cleaned
        parsed = parse_spoken_integer(raw_num)
        if parsed and int(parsed) > 0:
            return parsed
        return None

    # Corrected intent with offered choices
    if field == 'corrected_intent':
        if not candidates:
            return value
        matches = []
        for choice in candidates:
            if choice.casefold() == value.casefold():
                matches.append(choice)
                continue
            for split in range(1, len(choice)):
                if choice[split - 1] != ' ' or not value.casefold().startswith(choice[:split].casefold()):
                    continue
                pattern = spoken_filename_pattern(choice[split:])
                if pattern and pattern.fullmatch(value[split:]):
                    matches.append(choice)
                    break
        return matches[0] if len(matches) == 1 else None

    # Specific candidate list (e.g. filename, folder, recipient, app)
    if candidates:
        matches = []
        for cand in candidates:
            name = PureWindowsPath(cand).name
            pattern = spoken_filename_pattern(cand)
            if (name.casefold() == value.casefold() or cand.casefold() == value.casefold()
                    or (pattern and pattern.fullmatch(value))):
                matches.append(cand)
        return matches[0] if len(matches) == 1 else None

    return value


def validate_spoken_reply_agreement(
    field: str,
    raw: str,
    diagnostics: Dict[str, Any],
    *,
    candidates: Sequence[str] = (),
    context: Optional[TrustedSemanticContext] = None,
    submitted_value: Optional[str] = None
) -> Tuple[Optional[str], Optional[str]]:
    """Strictly validate spoken reply agreement across raw text, alternatives, and submitted value.

    Returns:
        (canonical_value, None) on complete agreement.
        (None, error_reason) on disagreement or failure.
    """
    if not raw or not isinstance(raw, str) or not raw.strip():
        return None, "empty_raw_spoken_text"

    if bool(diagnostics.get('repetition', False)):
        return None, "repetition_detected"

    alternatives = diagnostics.get('alternatives', ())

    # Case A: Free-form intent correction
    if field == 'corrected_intent' and not candidates:
        if alternatives:
            if context is None:
                return None, "missing_context_for_intent_contract"

        if context is not None:
            contract_raw = verified_semantic_contract(raw, context)
            if contract_raw is None:
                return None, "unsupported_or_invalid_raw_contract"

            # If a submitted value is provided, it must produce the exact same verified contract
            if submitted_value is not None:
                contract_sub = verified_semantic_contract(submitted_value, context)
                if contract_sub is None or contract_sub != contract_raw:
                    return None, f"submitted_value_contract_mismatch: raw='{raw}', submitted='{submitted_value}'"

            # Every usable alternative must produce the exact same verified contract
            for other in alternatives:
                alt_text = other[1] if isinstance(other, (list, tuple)) and len(other) > 1 else str(other)
                if alt_text == raw:
                    continue
                contract_alt = verified_semantic_contract(alt_text, context)
                if contract_alt is None or contract_alt != contract_raw:
                    return None, f"competing_alternative_contract_disagreement: raw='{raw}', alt='{alt_text}'"

            return (submitted_value or raw.strip()), None

        # When context is None and no alternatives:
        if submitted_value is not None:
            norm_raw = raw.strip().rstrip('.?!؟').strip().casefold()
            norm_sub = str(submitted_value).strip().rstrip('.?!؟').strip().casefold()
            if norm_sub != norm_raw:
                return None, f"submitted_value_mismatch_without_context: raw='{raw}', submitted='{submitted_value}'"

        return (submitted_value or raw.strip()), None

    # Case B: Field answers (numbers, candidate filenames, folders, etc.)
    primary_res = resolve_spoken_field(field, raw, candidates=candidates)
    if primary_res is None:
        return None, f"unresolvable_raw_spoken_value: '{raw}' for field '{field}'"

    # If a submitted value is provided, it must match the resolved spoken value
    if submitted_value is not None:
        canonical_sub = resolve_spoken_field(field, str(submitted_value), candidates=candidates) or str(submitted_value)
        if canonical_sub != primary_res and str(submitted_value) != primary_res:
            return None, f"submitted_value_contradicts_speech: submitted='{submitted_value}', spoken='{primary_res}'"

    # Every usable alternative must resolve to the identical canonical value
    for other in alternatives:
        alt_text = other[1] if isinstance(other, (list, tuple)) and len(other) > 1 else str(other)
        if alt_text == raw:
            continue
        alt_res = resolve_spoken_field(field, alt_text, candidates=candidates)
        confidence = diagnostics.get('confidence')
        if (alt_res is None and (field == 'number' or field.endswith(':number'))
                and type(confidence) in (float, int) and 0 <= confidence < 0.5
                and isinstance(other, (list, tuple)) and len(other) >= 2
                and other[0] == 'ur' and isinstance(alt_text, str)):
            alt_res = CONFIRMATION_ONLY_NUMBER_ALIASES.get(alt_text.strip().rstrip('.?!؟').strip())
        if alt_res is None or alt_res != primary_res:
            return None, f"competing_alternative_disagreement: primary='{primary_res}', alt='{alt_text}' -> '{alt_res}'"

    return primary_res, None
