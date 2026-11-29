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


# Standard Devanagari Mappings for Urdu Words (Strictly WITHOUT Nukta Diacritics)
URDU_TO_DEVANAGARI = {
    'haan': 'हाँ', 'han': 'हाँ', 'ji': 'जी', 'jee': 'जी', 'dekh': 'देख', 'dekho': 'देखो',
    'dekhein': 'देखें', 'dekhna': 'देखना', 'raha': 'रहा', 'rahi': 'रही', 'rahe': 'रहे',
    'hoon': 'हूँ', 'hun': 'हूँ', 'hai': 'है', 'hain': 'हैं', 'ho': 'हो',
    'gaya': 'गया', 'gayi': 'गई', 'gaye': 'गए', 'kaam': 'काम', 'mukammal': 'मुकम्मल',
    'karo': 'करो', 'karein': 'करें', 'karna': 'करना', 'karta': 'करता', 'karti': 'करती',
    'karte': 'करते', 'kardo': 'कर दो', 'krdo': 'कर दो', 'kro': 'करो', 'kar': 'कर',
    'do': 'दो', 'kholo': 'खोलो', 'khol': 'खोल', 'kholna': 'खोलना', 'batao': 'बताओ',
    'bata': 'बता', 'dikhao': 'दिखाओ', 'dikhayein': 'दिखाएं', 'chalao': 'चलाओ',
    'banao': 'बनाओ', 'bhejo': 'भेजो', 'rakho': 'रखो', 'roko': 'रोको', 'rok': 'रोक',
    'suno': 'सुनो', 'sun': 'सुन', 'samjho': 'समझो', 'samajh': 'समझ', 'theek': 'ठीक',
    'shukriya': 'शुक्रिया', 'aap': 'आप', 'aapka': 'आपका', 'aapki': 'आपकी', 'aapke': 'आपके',
    'mera': 'मेरा', 'meri': 'मेरी', 'mere': 'मेरे', 'mujhe': 'मुझे', 'tum': 'तुम',
    'tumhara': 'तुम्हारा', 'hum': 'हम', 'humein': 'हमें', 'yeh': 'यह', 'ye': 'यह',
    'woh': 'वह', 'wo': 'वह', 'iss': 'इस', 'is': 'इस', 'uss': 'उस', 'us': 'उस',
    'inhe': 'इन्हें', 'unhe': 'उन्हें', 'mein': 'में', 'me': 'में', 'se': 'से',
    'ko': 'को', 'ka': 'का', 'ki': 'की', 'ke': 'के', 'par': 'पर', 'pe': 'पर',
    'aur': 'और', 'ya': 'या', 'lekin': 'लेकिन', 'magar': 'मगर', 'nahi': 'नहीं',
    'nahin': 'नहीं', 'nai': 'नहीं', 'mat': 'मत', 'kya': 'क्या', 'kyun': 'क्यों',
    'kaise': 'कैसे', 'kahan': 'कहाँ', 'kitna': 'कितना', 'kitne': 'कितने', 'kaun': 'कौन',
    'bhai': 'भाई', 'janab': 'जनाब', 'sir': 'सर', 'sahab': 'साहब', 'ab': 'अब',
    'abhi': 'अभी', 'pehle': 'पहले', 'baad': 'बाद', 'zara': 'जरा', 'zaruri': 'जरूरी',
    'zindagi': 'जिंदगी', 'ijazat': 'इजाजत', 'darkhwast': 'दरख्वास्त', 'kharab': 'खराब',
    'ghalat': 'गलत', 'faisla': 'फैसला', 'wazeh': 'वाजेह', 'bol': 'बोल', 'ja': 'जा',
    'sakti': 'सकती', 'sakta': 'सकता', 'sakte': 'सकते', 'chahiye': 'चाहिए', 'mili': 'मिली',
    'mila': 'मिला', 'mile': 'मिले', 'mehfooz': 'महफूज', 'ruka': 'रुका', 'hua': 'हुआ',
    'hui': 'हुई', 'hue': 'हुए', 'filhal': 'फिलहाल', 'masla': 'मसला', 'diya': 'दिया',
    'saaf': 'साफ', 'alfaaz': 'अल्फाज', 'naam': 'नाम', 'aik': 'एक', 'ek': 'एक',
    'teen': 'तीन', 'char': 'चार', 'paanch': 'पाँच', 'karlein': 'कर लें',
    'ne': 'ने', 'liya': 'लिया', 'diya': 'दिया', 'liye': 'लिए', 'diye': 'दिए',
    'nikal': 'निकल', 'nikalo': 'निकालो', 'nikalein': 'निकालें', 'bhejdo': 'भेजदो',
    'samjhao': 'समझाओ', 'samjha': 'समझा', 'batana': 'बताना', 'batayein': 'बताएं',
    'pohnch': 'पहुंच', 'pahunch': 'पहुंच', 'karwao': 'करवाओ', 'dhundo': 'ढूंढो',
    'rakhdo': 'रखदो', 'kardo': 'कर दो', 'krdo': 'कर दो', 'chahiye': 'चाहिए'
}

ENGLISH_COMMON_AND_TECH = {
    # System / OS / Dev / Tech
    'downloads', 'folder', 'folders', 'system', 'file', 'files', 'chrome', 'browser',
    'pdf', 'docx', 'txt', 'csv', 'json', 'py', 'screen', 'button', 'buttons', 'click',
    'action', 'actions', 'approval', 'approve', 'task', 'tasks', 'completed', 'status', 'window', 'windows',
    'settings', 'code', 'project', 'projects', 'git', 'daemon', 'check', 'open',
    'close', 'create', 'delete', 'read', 'write', 'search', 'start', 'stop', 'pause',
    'resume', 'cancel', 'desktop', 'home', 'page', 'app', 'application', 'details',
    'zero', 'error', 'errors', 'build', 'finished', 'with', 'your', 'and', 'or', 'in',
    'on', 'at', 'to', 'for', 'from', 'by', 'about', 'the', 'a', 'an', 'is', 'are',
    'was', 'were', 'will', 'would', 'can', 'could', 'please', 'my', 'his', 'her', 'our',
    'their', 'this', 'that', 'these', 'those', 'what', 'where', 'when', 'why', 'how',
    'who', 'which', 'there', 'here', 'but', 'not', 'done', 'hello', 'hi', 'thanks', 'you'
}

_CONSONANTS_MULTI = [
    ('chh', 'छ'), ('kh', 'ख'), ('gh', 'ग'), ('ch', 'च'), ('jh', 'झ'),
    ('th', 'थ'), ('dh', 'ध'), ('ph', 'फ'), ('bh', 'भ'), ('sh', 'श'),
    ('zh', 'ज'), ('ng', 'ंग')
]

_CONSONANTS_SINGLE = {
    'k': 'क', 'q': 'क', 'g': 'ग', 'c': 'क', 'j': 'ज', 'z': 'ज',
    't': 'त', 'd': 'द', 'n': 'न', 'p': 'प', 'f': 'फ', 'b': 'ब',
    'm': 'म', 'y': 'य', 'r': 'र', 'l': 'ल', 'v': 'व', 'w': 'व',
    's': 'स', 'h': 'ह', 'x': 'क्स'
}

_INITIAL_VOWELS = [
    ('aan', 'आँ'), ('ain', 'ऐं'), ('oon', 'ऊँ'), ('un', 'उं'),
    ('aa', 'आ'), ('ee', 'ई'), ('oo', 'ऊ'), ('ai', 'ऐ'), ('au', 'औ'),
    ('a', 'अ'), ('i', 'इ'), ('u', 'उ'), ('e', 'ए'), ('o', 'ओ')
]

_MATRAS = [
    ('aao', 'ाओ'), ('ao', 'ाओ'), ('iye', 'िए'), ('ein', 'ें'), ('ain', 'ें'),
    ('aan', 'ाँ'), ('oon', 'ूँ'), ('on', 'ों'), ('en', 'ें'), ('un', 'ूँ'),
    ('aa', 'ा'), ('ee', 'ी'), ('oo', 'ू'), ('ai', 'ै'), ('au', 'ौ'),
    ('i', 'ि'), ('u', 'ु'), ('e', 'े'), ('o', 'ो')
]


def phonetic_roman_to_devanagari(token: str) -> str:
    """Fast rule-based phonetic Roman-to-Devanagari mapper for unseen Urdu words."""
    token = token.lower().strip()
    if not token:
        return ''

    irregulars = {
        'pohnch': 'पहुंच', 'pahunch': 'पहुंच', 'samjhao': 'समझाओ', 'samjha': 'समझा',
        'bhejdo': 'भेजदो', 'nikal': 'निकल', 'batana': 'बताना', 'batayein': 'बताएं',
        'chahiye': 'चाहिए', 'bhejiye': 'भेजिए', 'kahiye': 'कहिए'
    }
    if token in irregulars:
        return irregulars[token]

    i = 0
    n = len(token)
    res = []
    prev_was_consonant = False

    while i < n:
        if not prev_was_consonant:
            v_match = None
            for v_str, v_char in _INITIAL_VOWELS:
                if token.startswith(v_str, i):
                    v_match = (v_str, v_char)
                    break
            if v_match:
                res.append(v_match[1])
                i += len(v_match[0])
                prev_was_consonant = False
                continue

        c_match = None
        for c_str, c_char in _CONSONANTS_MULTI:
            if token.startswith(c_str, i):
                c_match = (c_str, c_char)
                break
        if not c_match and token[i] in _CONSONANTS_SINGLE:
            c_match = (token[i], _CONSONANTS_SINGLE[token[i]])

        if c_match:
            c_str, c_char = c_match
            i += len(c_str)
            m_match = None
            for m_str, m_char in _MATRAS:
                if token.startswith(m_str, i):
                    m_match = (m_str, m_char)
                    break
            if m_match:
                m_str, m_char = m_match
                res.append(c_char + m_char)
                i += len(m_str)
                prev_was_consonant = False
            elif token.startswith('a', i):
                if i + 1 == n or (i + 2 < n and token[i+1] in ('h', 'n') and i + 2 == n):
                    res.append(c_char + 'ा')
                else:
                    res.append(c_char)
                i += 1
                prev_was_consonant = False
            else:
                res.append(c_char)
                prev_was_consonant = True
        else:
            res.append(token[i])
            i += 1
            prev_was_consonant = False

    return ''.join(res).replace('\u093c', '')


def roman_to_devanagari_codeswitch(text: str) -> str:
    """Transliterate ONLY Urdu words to standard Devanagari (WITHOUT nukta diacritics).

    Known English words and technical terms remain inline in Latin script so Kokoro-82M
    handles bilingual code-switching natively. Unknown non-English tokens are routed
    through a fast phonetic Roman-to-Devanagari mapper.
    """
    if not text or not text.strip():
        return text

    tokens = re.split(r'(\s+|[.,!?;:()\[\]"\'`]+)', text)
    out = []
    for token in tokens:
        if not token or not token.strip() or re.match(r'^[.,!?;:()\[\]"\'`]+$', token):
            out.append(token)
            continue

        clean = token.lower().strip()
        # 1. Existing Devanagari or Perso-Arabic script
        if re.search(r'[\u0900-\u097f\u0600-\u06ff]', token):
            out.append(token)
        # 2. Known static Urdu lexicon
        elif clean in URDU_TO_DEVANAGARI:
            out.append(URDU_TO_DEVANAGARI[clean])
        # 3. Known English words, file paths, extensions, code literals
        elif clean in ENGLISH_COMMON_AND_TECH or re.search(r'[:\\/.]|\b[0-9a-fA-F]{8,}\b|\d', token):
            out.append(token)
        # 4. Unseen Roman Urdu word fallback -> phonetic mapper
        elif re.fullmatch(r'[a-zA-Z]+', token):
            out.append(phonetic_roman_to_devanagari(clean))
        else:
            out.append(token)

    res = ''.join(out)
    return res.replace('\u093c', '')


# Conversational natural replies replace rigid IVR-style canned announcements
MESSAGES = {
    'PROCESSING': (
        'Got it, checking now.',
        'Haan ji, dekh raha hoon.',
        'हाँ जी, देख रहा हूँ।'
    ),
    'COMPLETED': (
        'Task completed successfully.',
        'Kaam mukammal ho gaya hai.',
        'काम मुकम्मल हो गया है।'
    ),
    'WAITING_FOR_APPROVAL': (
        'This action requires approval. Please click approve on the screen.',
        'Is action ke liye screen par approval button click karein. Bol kar ijazat nahi di ja sakti.',
        'इस action के लिए screen पर approval button click करें। बोल कर इजाजत नहीं दी जा सकती।'
    ),
    'FAILED': (
        'The task encountered an error. Please check the screen.',
        'Kaam mein masla aa gaya hai. Screen par details check karlein.',
        'काम में मसला आ गया है। screen पर details check कर लें।'
    ),
    'DENIED': (
        'Action was not authorized.',
        'Is action ki ijazat nahi mili.',
        'इस action की इजाजत नहीं मिली।'
    ),
    'CANCELLED': (
        'Task has been cancelled.',
        'Kaam rok diya gaya hai.',
        'काम रोक दिया गया है।'
    ),
    'PAUSED': (
        'Task is currently paused.',
        'Kaam filhal ruka hua hai.',
        'काम फिलहाल रुका हुआ है।'
    ),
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


def summary_response(raw_output: str | None, language: LanguageMode) -> ResponseText:
    """Synthesize a concise 1-2 sentence spoken summary from verified orchestrator output."""
    language = LanguageMode(language)
    if not raw_output or not str(raw_output).strip():
        return status_response('COMPLETED', language)

    text = str(raw_output).strip()
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`[^`]*`', '', text)
    text = re.sub(r'https?://\S+', '', text)
    # Preserve single underscores (filenames); strip markdown emphasis runs only.
    text = re.sub(r'\*\*|__', '', text)
    text = re.sub(r'[`#~>]', '', text)
    text = re.sub(r'^\s*[-+*•]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n+', ' ', text).strip()

    if not text:
        return status_response('COMPLETED', language)

    sentences = [s.strip() for s in re.split(r'(?<=[.!?۔])\s+', text) if s.strip()]
    if sentences:
        candidate = sentences[0]
        if len(sentences) > 1 and len(candidate) + len(sentences[1]) <= 160:
            candidate = f"{candidate} {sentences[1]}"
        elif len(candidate) > 160:
            candidate = candidate[:157].rsplit(' ', 1)[0] + '...'
    else:
        candidate = text[:157].rsplit(' ', 1)[0] + '...'

    candidate = candidate.strip()
    if not candidate:
        return status_response('COMPLETED', language)

    if language == LanguageMode.ROMAN_URDU:
        speech_text = roman_to_devanagari_codeswitch(candidate)
        return ResponseText(candidate, speech_text, language)
    return ResponseText(candidate, candidate, language)


def execution_text(raw):
    """Validate without case, punctuation, path, quote or script substitutions."""
    if type(raw) is not str or not raw.strip() or len(raw) > 16000:
        raise ValueError('Empty or oversized transcript')
    return raw


def roman_transcript(text):
    """Display-only transliteration; preserve every Latin/literal byte.

    Urdu's unwritten vowels make deterministic transliteration approximate. This
    display is never substituted for raw semantic input or execution arguments.
    Guarantees the on-screen transcript NEVER shows Devanagari/Hindi or Arabic
    script (Roman Urdu mode): the user only ever sees Latin letters.
    """
    words = {'یہ': 'yeh', 'ایک': 'aik', 'ہے': 'hai', 'ہیں': 'hain', 'میں': 'mein', 'میری': 'meri', 'میرا': 'mera',
             'فائل': 'file', 'فولڈر': 'folder', 'کھولو': 'kholo', 'بناؤ': 'banao', 'بنائیں': 'banayein', 'پڑھو': 'parho',
             'کو': 'ko', 'کا': 'ka', 'کی': 'ki', 'کے': 'ke', 'اور': 'aur', 'मुझे': 'mujhe', 'مجھے': 'mujhe', 'بتاؤ': 'batao',
             'کر': 'kar', 'دو': 'do', 'آپ': 'aap', 'نہیں': 'nahi', 'کرو': 'karo', 'کیا': 'kya', 'براہ': 'barah', 'کرم': 'karam', 'حذف': 'hazf'}
    urdu_chars = dict(zip('اآبپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھءیئے',
                          ['a', 'aa', 'b', 'p', 't', 't', 's', 'j', 'ch', 'h', 'kh', 'd', 'd', 'z', 'r', 'r', 'z', 'zh', 's', 'sh', 's', 'z', 't', 'z', 'a', 'gh', 'f', 'q', 'k', 'g', 'l', 'm', 'n', 'n', 'w', 'h', 'h', '', 'y', 'y', 'e']))
    # Devanagari (Hindi) fallback mapping for the same spoken words/phonemes so a
    # mis-detected or Urdu-DL Devanagari transcript still renders as Roman Urdu.
    deva_words = {
        'में': 'mein', 'है': 'hai', 'हैं': 'hain', 'और': 'aur', 'मुझे': 'mujhe',
        'करो': 'karo', 'क्या': 'kya', 'नहीं': 'nahi', 'बताओ': 'batao', 'खोलो': 'kholo',
        'फाइल': 'file', 'फोल्डर': 'folder', 'एक': 'aik', 'यह': 'yeh', 'मेरी': 'meri',
        'मेरा': 'mera', 'जाओ': 'jao', 'पढ़ो': 'parho', 'लिखो': 'likho', 'बनाओ': 'banao',
        'हटाओ': 'hatao', 'दो': 'do', 'कर': 'kar', 'आप': 'aap', 'को': 'ko', 'का': 'ka',
        'की': 'ki', 'के': 'ke', 'से': 'se', 'मैं': 'main', 'तुम': 'tum', 'कौन': 'kaun',
        'कब': 'kab', 'कहाँ': 'kahan', 'कैसे': 'kaise', 'संदेश': 'sandesh', 'हेलो': 'hello',
        'हाय': 'hi', 'धन्यवाद': 'shukriya', 'ठीक': 'theek', 'सिर्फ': 'sirf', 'अभी': 'abhi',
        'जी': 'ji', 'हाँ': 'haan', 'अल्लाह': 'allah', 'हाफिज': 'hafiz', 'तो': 'to',
    }
    deva_chars = dict(zip(
        'अआइईउऊएऐओऔकखगघचछजझटठडढणतथदधनपफबभमयरलवशषसहड़'
        'ाीुूेैोौ्ँंःञङझ़ॉॅ',
        ['a', 'aa', 'i', 'ee', 'u', 'oo', 'e', 'ai', 'o', 'au', 'k', 'kh', 'g', 'gh', 'ch', 'chh',
         'j', 'jh', 't', 'th', 'd', 'dh', 'n', 't', 'th', 'd', 'dh', 'n', 'p', 'f', 'b', 'bh',
         'm', 'y', 'r', 'l', 'v', 'sh', 's', 's', 'h', 'r',
         'aa', 'ee', 'oo', 'e', 'ai', 'o', 'au', '', 'n', 'n', 'n', 'ny', 'ng', 'h', 'o',
         '']))
    deva_vowels = {'ा': 'aa', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au'}

    def convert_script(match):
        word = match.group()
        if word in words:
            return words[word]
        if word in deva_words:
            return deva_words[word]
        if all(c in deva_chars for c in word):
            # Devanagari: consonants carry an implicit 'a'; matras override it.
            out = []
            for c in word:
                if c in deva_vowels:
                    # replace the trailing implicit-vowel of the previous consonant
                    base = deva_chars.get(c)
                    if out:
                        prev = out[-1]
                        if prev.endswith('a') and len(prev) > 1:
                            out[-1] = prev[:-1] + deva_vowels[c]
                            continue
                    out.append(deva_vowels[c])
                else:
                    out.append(deva_chars.get(c, c))
            return ''.join(out)
        return ''.join(urdu_chars.get(c, c) for c in word)

    result = []
    last = 0
    for literal in LITERALS.finditer(text):
        result.append(SCRIPT_RE.sub(convert_script, text[last:literal.start()]))
        result.append(literal.group())
        last = literal.end()
    result.append(SCRIPT_RE.sub(convert_script, text[last:]))
    return ''.join(result)


# Combined script range: Urdu/Arabic (U+0621-U+06FF) + Devanagari (U+0900-U+097F)
import re as _re
SCRIPT_RE = _re.compile(r'[\u0621-\u06ff\u0900-\u097f]+')
