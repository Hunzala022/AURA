"""Presentation Layer v1 for A.U.R.A.

Enforces:
1. Critical literal immutability (names, filenames, folders, URLs, numbers, dates never translated).
2. Visible Roman Urdu Latin-only representation (zero Urdu-script leakage in product UI).
3. Canonical Roman Urdu orthography (main, nahi, karna, karo, kar do, pehle, sirf, mat, batao, dekho, pohanch, mein).
4. Dual-representation TTS integration (hidden Urdu script for local Urdu speech synthesis, Latin Roman Urdu for visible UI).
5. Clean en-US English output style.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

from core.language_policy import LanguageMode, TargetLanguage

# Arabic, Urdu, Persian, Devanagari Unicode ranges
NON_LATIN_SCRIPT_REGEX = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\u0900-\u097F\uFB50-\uFDFF\uFE70-\uFEFF]"
)

# Immutable critical literal tokens: filenames, extensions, paths, URLs, apps, proper nouns, versions
CRITICAL_LITERAL_REGEX = re.compile(
    r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|\x27[^\x27\n]*\x27|https?://\S+|[A-Za-z]:[\\/][^\s]*|'
    r'\b[\w.-]+\.(?:txt|pdf|docx|py|json|csv|zip|exe|pxt|png|jpg)\b|\b(?:version\s+\d+|v\d+)\b|'
    r'\b(?:Chrome|Edge|Browser|WhatsApp|Slack|Teams)\b|\b(?:Desktop|Downloads|Documents)\b|'
    r'\b(?:Sarah|Sara|Ali|Craig)\b|\b\d+(?:\.\d+)?\b'
)

# Standard canonical Roman Urdu dictionary mappings
CANONICAL_ROMAN_URDU_REPLACEMENTS = [
    # Informal shorthand -> Canonical form
    (r"\bmhnt\b", "mehnat"),
    (r"\bnzr\b", "nazar"),
    (r"\bzbrdst\b", "zabardast"),
    (r"\bkrna\b", "karna"),
    (r"\bkro\b", "karo"),
    (r"\bkrdo\b", "kar do"),
    (r"\bkar\s+do\b", "kar do"),
    (r"\bbtao\b", "batao"),
    (r"\bbtati\b", "batati"),
    (r"\bdkho\b", "dekho"),
    (r"\bphly\b", "pehle"),
    (r"\bpehle\b", "pehle"),
    (r"\bnai\b", "nahi"),
    (r"\bnhe\b", "nahi"),
    (r"\bnahin\b", "nahi"),
    (r"\bsrf\b", "sirf"),
    (r"\bbs\b", "bas"),
    (r"\bme\b", "mein"),
    (r"\bmai\b", "main"),
    (r"\bhoon\b", "hun"),
    (r"\bpaonch\b", "pohanch"),
    (r"\bponch\b", "pohanch"),
]

# Basic Urdu to Roman Urdu phonetic mapping for display fallback
URDU_TO_ROMAN_DICT = {
    "یہ": "yeh", "ایک": "aik", "ہے": "hai", "ہیں": "hain", "میں": "mein", "میری": "meri", "میرا": "mera",
    "فائل": "file", "فولڈر": "folder", "کھولو": "kholo", "بناؤ": "banao", "بنائیں": "banayein", "پڑھو": "parho",
    "کو": "ko", "کا": "ka", "کی": "ki", "کے": "ke", "اور": "aur", "مجھے": "mujhe", "بتاؤ": "batao", "کر": "kar",
    "دو": "do", "آپ": "aap", "نہیں": "nahi", "کرو": "karo", "کیا": "kya", "براہ": "barah", "کرم": "karam",
    "حذف": "delete", "بھیجو": "bhejo", "بھیجنا": "bhejna", "پیغام": "paigham", "لکھو": "likho",
}

# Roman Urdu to Urdu script mapping for hidden TTS synthesis
ROMAN_TO_URDU_TTS_DICT = {
    "yeh": "یہ", "aik": "ایک", "hai": "ہے", "hain": "ہیں", "mein": "میں", "meri": "میری", "mera": "میرا",
    "kholo": "کھولو", "banao": "بناؤ", "parho": "پڑھو", "ko": "کو", "ka": "کا", "ki": "کی", "ke": "کے",
    "aur": "اور", "mujhe": "مجھے", "batao": "بتاؤ", "kar": "کر", "do": "دو", "aap": "آپ", "nahi": "نہیں",
    "karo": "کرو", "bhejo": "بھیجو", "bhejna": "بھیجنا", "likho": "لکھو", "pehle": "پہلے", "sirf": "صرف",
    "mat": "مت", "dekho": "دیکھو", "shukriya": "شکریہ", "theek": "ٹھیک", "main": "میں", "hun": "ہوں"
}


@dataclass(frozen=True)
class RenderedPresentation:
    visible_text: str
    speech_text: str
    language: TargetLanguage
    zero_urdu_script_leakage: bool
    literals_preserved: bool
    is_tts_hidden_script: bool = False
    presentation_failed: bool = False
    reason: str = "rendered"


class PresentationLayer:
    """Formats and isolates visible text and local spoken speech across English and Roman Urdu."""

    def __init__(self, renderer=None):
        # Optional trusted local renderer. Failure is explicit, never lossy deletion.
        self.renderer = renderer

    def mask_literals(self, text: str) -> Tuple[str, Dict[str, str]]:
        """Extract and mask exact critical literals so they cannot be translated or modified."""
        if "__AURA_LITERAL_" in text:
            raise ValueError("Reserved presentation placeholder")
        mapping = {}
        counter = 0

        def repl(match):
            nonlocal counter
            key = f"__AURA_LITERAL_{counter}__"
            mapping[key] = match.group(0)
            counter += 1
            return key

        from core.voice_presentation import protect
        masked, original = protect(text)
        for old_key, value in original.items():
            key = f"__AURA_LITERAL_{counter}__"
            mapping[key] = value
            masked = masked.replace(old_key, key)
            counter += 1
        # Numbers and capitalized proper nouns also remain exact.
        masked = re.sub(r"\b(?:[A-Z][A-Za-z_-]*|[0-9]+(?:\.[0-9]+)?)\b", repl, masked)
        # Validate restoration against source occurrence order, not mask-pass order.
        mapping = {key: mapping[key] for key in re.findall(r"__AURA_LITERAL_[0-9]+__", masked)}
        return masked, mapping

    def unmask_literals(self, text: str, mapping: Dict[str, str]) -> str:
        """Restore exact literal bytes verbatim."""
        if re.findall(r"__AURA_LITERAL_[0-9]+__", text) != list(mapping):
            raise ValueError("Literal omission, duplication or reordering")
        for key, value in mapping.items():
            text = text.replace(key, value)
        return text

    def convert_urdu_script_to_roman(self, text: str) -> str:
        """Only complete known-token conversion is permitted; unknown content fails."""
        tokens = re.findall(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]+", text)
        if any(token not in URDU_TO_ROMAN_DICT for token in tokens):
            if self.renderer is not None:
                result = self.renderer.render(text)
                if result.rendered and not NON_LATIN_SCRIPT_REGEX.search(result.display_text):
                    return result.display_text
            raise ValueError("Complete semantic presentation unavailable")
        converted = re.sub(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]+", lambda m: URDU_TO_ROMAN_DICT[m.group()], text)
        if NON_LATIN_SCRIPT_REGEX.search(converted):
            raise ValueError("Unsupported display script")
        return converted

    def apply_canonical_roman_urdu(self, text: str) -> str:
        """Normalize informal Roman Urdu texting variants to natural, clean canonical forms."""
        for pattern, replacement in CANONICAL_ROMAN_URDU_REPLACEMENTS:
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        return text

    def render_visible_roman_urdu(self, text: str) -> str:
        """Latin content is byte-preserved; non-Latin conversion must be complete."""
        if not NON_LATIN_SCRIPT_REGEX.search(text):
            return text
        masked, mapping = self.mask_literals(text)
        rendered = self.unmask_literals(self.convert_urdu_script_to_roman(masked), mapping)
        if NON_LATIN_SCRIPT_REGEX.search(rendered):
            raise ValueError("Protected literal incompatible with Latin display")
        if any(rendered.count(value) != text.count(value) for value in mapping.values()):
            raise ValueError("Literal changed during presentation")
        return rendered

    def render_visible_english(self, text: str) -> str:
        if NON_LATIN_SCRIPT_REGEX.search(text):
            raise ValueError("English response translation unavailable")
        return text

    def generate_tts_speech_text(self, visible_text: str, language: TargetLanguage) -> Tuple[str, bool]:
        """Generate speech text for local TTS engines.

        For Roman Urdu, if a local Urdu TTS engine requires Arabic/Urdu script for natural pronunciation,
        we can synthesize a hidden Urdu script payload without ever altering visible text.
        """
        if language == TargetLanguage.ENGLISH:
            return visible_text, False

        # Roman Urdu mode:
        # Check if local Urdu TTS requires Urdu script representation for phonetics
        masked, mapping = self.mask_literals(visible_text)
        words = masked.split()
        urdu_words = []
        converted_count = 0
        for w in words:
            clean_w = w.lower().strip(".,!?:;")
            if clean_w in ROMAN_TO_URDU_TTS_DICT:
                urdu_words.append(ROMAN_TO_URDU_TTS_DICT[clean_w])
                converted_count += 1
            else:
                urdu_words.append(w)

        tts_script = " ".join(urdu_words)
        tts_script = self.unmask_literals(tts_script, mapping)

        if converted_count >= 2:
            return tts_script, True
        return visible_text, False

    def render(self, raw_content: str, language: TargetLanguage) -> RenderedPresentation:
        """Render dual representation: visible product text + TTS spoken payload."""
        # Check literal presence in raw content
        original_literals = set(CRITICAL_LITERAL_REGEX.findall(raw_content))

        try:
            if language == TargetLanguage.ROMAN_URDU:
                visible = self.render_visible_roman_urdu(raw_content)
            else:
                visible = self.render_visible_english(raw_content)
        except ValueError as error:
            # This is an error message, not an incomplete paraphrase of the response.
            literals = [x for x in original_literals if not NON_LATIN_SCRIPT_REGEX.search(x)]
            visible = "I could not render the complete response reliably. Please review the response before proceeding."
            if literals:
                visible += " Referenced literals: " + "; ".join(sorted(literals))
            return RenderedPresentation(visible, "", language, True,
                                        all(x in visible for x in original_literals), False, True, str(error))

        # Verify zero script leakage
        leakage = bool(NON_LATIN_SCRIPT_REGEX.search(visible))
        zero_leakage = not leakage

        # Verify literal preservation
        rendered_literals = set(CRITICAL_LITERAL_REGEX.findall(visible))
        # Exact match or subset match for strings
        literals_preserved = True
        for lit in original_literals:
            # If literal was a simple word/number/path, ensure it is still in visible
            if lit.strip() and lit not in visible:
                literals_preserved = False
                break

        try:
            speech_text, is_hidden = self.generate_tts_speech_text(visible, language)
        except ValueError:
            return RenderedPresentation(visible, "", language, zero_leakage, literals_preserved, False, True, "Speech preparation rejected reserved literal")

        return RenderedPresentation(
            visible_text=visible,
            speech_text=speech_text,
            language=language,
            zero_urdu_script_leakage=zero_leakage,
            literals_preserved=literals_preserved,
            is_tts_hidden_script=is_hidden,
        )
