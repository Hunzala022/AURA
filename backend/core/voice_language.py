"""Presentation-only language policy. Execution text is never translated here."""
from dataclasses import dataclass
import re
from core.application_contracts import LanguageMode

LITERALS = re.compile(
    r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|\x27[^\x27\n]*\x27|https?://\S+|[A-Za-z]:[\\/][^\s]*|\b[\w.-]+\.(?:txt|pdf|docx|py|json|csv|exe)\b|\b[0-9a-fA-F]{16,}\b'
)

# Syntactic Anchor Lexicons for Pakistani English-Urdu Code-Switching
URDU_VERBS = {
    'karo', 'karein', 'karain', 'karna', 'karta', 'karti', 'karte', 'kardo', 'krdo', 'kro',
    'khol', 'kholo', 'kholna', 'kholein', 'parh', 'parho', 'padh', 'padho', 'parhein', 'padhein',
    'bata', 'batao', 'batayein', 'bataiye', 'dekho', 'dekh', 'dekhein', 'dikhao', 'dikhayein',
    'bhej', 'bhejo', 'bhejna', 'bhejein', 'rakh', 'rakho', 'rok', 'roko', 'banao', 'banayein',
    'hatao', 'mitao', 'nikalo', 'chalao', 'chalna', 'sun', 'suno', 'sunao', 'samajh', 'samjho'
}

URDU_AUXILIARIES = {
    'hai', 'hain', 'ho', 'hoon', 'hun', 'tha', 'thi', 'thay', 'theen', 'hoga', 'hogi', 'honge',
    'raha', 'rahi', 'rahe', 'sakta', 'sakti', 'sakte', 'chahiye'
}

URDU_PARTICLES = {
    'mujhe', 'mera', 'meri', 'mere', 'aap', 'aapka', 'aapki', 'aapke', 'tum', 'tumhara',
    'hum', 'humein', 'yeh', 'ye', 'woh', 'wo', 'iss', 'uss', 'inhe', 'unhe',
    'ka', 'ki', 'ke', 'ko', 'se', 'par', 'pe', 'mein', 'aur', 'ya',
    'lekin', 'magar', 'balkay', 'nahi', 'nahin', 'nai', 'mat', 'theek', 'shukriya',
    'zara', 'ab', 'abhi', 'pehle', 'baad', 'kya', 'kyun', 'kaise', 'kahan', 'kitna', 'kitne', 'kaun'
}

ENGLISH_GRAMMAR = {
    'is', 'are', 'am', 'was', 'were', 'will', 'would', 'can', 'could', 'should', 'must',
    'do', 'does', 'did', 'please', 'what', 'where', 'when', 'why', 'how', 'who', 'which',
    'there', 'here', 'this', 'that', 'these', 'those', 'my', 'your', 'his', 'her', 'our', 'their',
    'the', 'a', 'an'
}

ENGLISH_WORDS = {
    'please', 'open', 'create', 'read', 'file', 'folder', 'show', 'find', 'what', 'where',
    'the', 'this', 'my', 'is', 'write', 'tell', 'document', 'hello', 'thanks', 'check',
    'delete', 'move', 'copy', 'search', 'status', 'start', 'stop', 'project', 'main', 'code'
}


@dataclass(frozen=True)
class LanguageDecision:
    language: LanguageMode
    reason: str
    preserve_source: str | None = None


class LanguageResolver:
    def resolve(self, text, mode=LanguageMode.AUTO, *, detected=None, recent=None, habit=None, source=None):
        mode = LanguageMode(mode)
        # Quoted content & literals are data, not instructions to change interface language
        plain = LITERALS.sub(' ', text).casefold()

        # 1. Explicit user direct instruction
        if re.search(r'(?:respond|reply|answer|speak)\s+(?:to me\s+)?in\s+(?:roman\s+)?urdu|(?:roman\s+)?urdu\s+(?:mein|me)\s+(?:jawab|bolo)|اردو میں (?:جواب|بول)', plain):
            chosen = LanguageMode.ROMAN_URDU
            reason = 'current_explicit_instruction'
        elif re.search(r'(?:respond|reply|answer|speak)\s+(?:to me\s+)?in\s+english|english\s+(?:mein|me)\s+(?:jawab|bolo)|انگریزی میں (?:جواب|بول)', plain):
            chosen = LanguageMode.ENGLISH
            reason = 'current_explicit_instruction'
        elif mode != LanguageMode.AUTO:
            chosen = mode
            reason = 'explicit_setting'
        else:
            # 2. Native Urdu Script Detection
            urdu_script_chars = len(re.findall(r'[\u0600-\u06ff]', plain))
            if urdu_script_chars >= 2 or detected == 'ur':
                chosen = LanguageMode.ROMAN_URDU
                reason = 'current_utterance_script'
            else:
                # 3. Punctuation-agnostic Matrix Language Frame Classifier
                clean_text = re.sub(r'[^\w\s]', ' ', plain)
                words = [w for w in clean_text.split() if w]
                word_set = set(words)

                urdu_v = len(word_set & URDU_VERBS)
                urdu_aux = len(word_set & URDU_AUXILIARIES)
                urdu_p = len(word_set & URDU_PARTICLES)

                # Context-aware homograph disambiguation:
                # 'the' is English article unless paired with an Urdu verb/particle
                if 'the' in word_set and any(w in word_set for w in ('rahe', 'gaye', 'kiye', 'karte', 'woh', 'achhe')):
                    urdu_aux += 1

                # 'main' is English adjective (main file) unless paired with Urdu copula/verb/pronoun
                if 'main' in word_set and any(w in word_set for w in ('hoon', 'hun', 'kar', 'raha', 'mujhe', 'aap', 'se', 'ne', 'kaam')):
                    urdu_p += 1

                eng_g = len(word_set & ENGLISH_GRAMMAR)
                eng_w = len(word_set & ENGLISH_WORDS)

                total_urdu = urdu_v + urdu_aux + urdu_p
                total_eng = eng_g + eng_w

                # Rule A (Matrix Language Anchor): If an Urdu verb is present,
                # the sentence grammar is Urdu (e.g. "Downloads folder check karo")
                if urdu_v >= 1 or (urdu_aux >= 1 and total_urdu >= total_eng):
                    chosen = LanguageMode.ROMAN_URDU
                    reason = 'matrix_language_verb_anchor'
                # Rule B: Strong Urdu particles presence
                elif total_urdu >= 2 and total_urdu >= total_eng:
                    chosen = LanguageMode.ROMAN_URDU
                    reason = 'roman_urdu_grammar'
                # Rule C: Pure English grammar frame without Urdu anchors
                elif total_eng >= 1 and total_urdu == 0:
                    chosen = LanguageMode.ENGLISH
                    reason = 'english_syntactic_frame'
                # Rule D: Whisper detected hint
                elif detected == 'en' and len(words) >= 2 and total_urdu == 0:
                    chosen = LanguageMode.ENGLISH
                    reason = 'stt_detected_english'
                # Rule E: Conversation history and user habit
                elif recent in ('english', 'roman_urdu'):
                    chosen = LanguageMode(recent)
                    reason = 'recent_conversation'
                elif habit in ('english', 'roman_urdu'):
                    chosen = LanguageMode(habit)
                    reason = 'persistent_preference'
                elif source in ('en', 'ur'):
                    chosen = LanguageMode.ENGLISH if source == 'en' else LanguageMode.ROMAN_URDU
                    reason = 'source_language'
                else:
                    chosen = LanguageMode.ENGLISH
                    reason = 'default'

        return LanguageDecision(chosen, reason, source if source in ('en', 'ur') else None)


# Reviewed paired status messages avoid model-generated claims, secrets or invented success.
MESSAGES = {
    'PROCESSING': ('I am processing your request.', 'Main aap ki darkhwast par kaam kar raha hoon.', 'میں آپ کی درخواست پر کام کر رہا ہوں۔'),
    'COMPLETED': ('Your task completed successfully.', 'Aap ka kaam kamyabi se mukammal ho gaya.', 'آپ کا کام کامیابی سے مکمل ہو گیا۔'),
    'WAITING_FOR_APPROVAL': ('This action needs explicit software approval. Speech cannot approve it.', 'Is kaam ke liye software mein wazeh ijazat dein. Bol kar ijazat nahi di ja sakti.', 'اس کام کے لیے سافٹ ویئر میں واضح اجازت دیں۔ بول کر اجازت نہیں دی جا سکتی۔'),
    'FAILED': ('The task could not be completed. Please review its status.', 'Kaam mukammal nahi ho saka. Meherbani kar ke us ki halat dekhein.', 'کام مکمل نہیں ہو سکا۔ مہربانی کر کے اس کی حالت دیکھیں۔'),
    'DENIED': ('The action was not authorized.', 'Is kaam ki ijazat nahi mili.', 'اس کام کی اجازت نہیں ملی۔'),
    'CANCELLED': ('The task stopped at a safe checkpoint. Earlier completed actions may remain.', 'Kaam mehfooz marhalay par rok diya gaya. Pehle mukammal kaam baqi ho sakte hain.', 'کام محفوظ مرحلے پر روک دیا گیا۔ پہلے مکمل kaam baqi ho sakte hain.'),
    'PAUSED': ('The task is paused.', 'Kaam filhal ruka hua hai.', 'کام فی الحال رکا ہوا ہے۔'),
}


@dataclass(frozen=True)
class ResponseText:
    visible: str
    speech: str
    language: LanguageMode


def status_response(state, language):
    values = MESSAGES.get(state, MESSAGES['PROCESSING'])
    language = LanguageMode(language)
    return ResponseText(values[0], values[0], language) if language == LanguageMode.ENGLISH else ResponseText(values[1], values[2], language)


def execution_text(raw):
    """Validate without case, punctuation, path, quote or script substitutions."""
    if type(raw) is not str or not raw.strip() or len(raw) > 16000:
        raise ValueError('Empty or oversized transcript')
    return raw


def roman_transcript(text):
    """Display-only transliteration; preserve every Latin/literal byte.

    Urdu's unwritten vowels make deterministic transliteration approximate. This
    display is never substituted for raw semantic input or execution arguments.
    """
    words = {'یہ': 'yeh', 'ایک': 'aik', 'ہے': 'hai', 'ہیں': 'hain', 'میں': 'mein', 'میری': 'meri', 'میرا': 'mera',
             'فائل': 'file', 'فولڈر': 'folder', 'کھولو': 'kholo', 'بناؤ': 'banao', 'بنائیں': 'banayein', 'پڑھو': 'parho',
             'کو': 'ko', 'کا': 'ka', 'کی': 'ki', 'کے': 'ke', 'اور': 'aur', 'मुझे': 'mujhe', 'مجھے': 'mujhe', 'بتاؤ': 'batao',
             'کر': 'kar', 'دو': 'do', 'آپ': 'aap', 'نہیں': 'nahi', 'کرو': 'karo', 'کیا': 'kya', 'براہ': 'barah', 'کرم': 'karam', 'حذف': 'hazf'}
    chars = dict(zip('اآبپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھءیئے',
                     ['a', 'aa', 'b', 'p', 't', 't', 's', 'j', 'ch', 'h', 'kh', 'd', 'd', 'z', 'r', 'r', 'z', 'zh', 's', 'sh', 's', 'z', 't', 'z', 'a', 'gh', 'f', 'q', 'k', 'g', 'l', 'm', 'n', 'n', 'w', 'h', 'h', '', 'y', 'y', 'e']))

    def convert(match):
        word = match.group()
        return words.get(word, ''.join(chars.get(c, c) for c in word))

    result = []
    last = 0
    for literal in LITERALS.finditer(text):
        result.append(re.sub(r'[\u0621-\u06ff]+', convert, text[last:literal.start()]))
        result.append(literal.group())
        last = literal.end()
    result.append(re.sub(r'[\u0621-\u06ff]+', convert, text[last:]))
    return ''.join(result)
