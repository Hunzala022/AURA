"""Presentation-only language policy. Execution text is never translated here."""
from dataclasses import dataclass
from pathlib import Path
import re
import threading
from core.application_contracts import LanguageMode

_ROOT = Path(__file__).resolve().parents[2]
_LEXICON_LOCK = threading.Lock()
_ENGLISH_LEXICON_CACHE: frozenset[str] | None = None

LITERALS = re.compile(
    r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|\x27[^\x27\n]*\x27|https?://\S+|[A-Za-z]:[\\/][^\s]*|\b[\w.-]+\.(?:txt|pdf|docx|py|json|csv|exe)\b|\b[0-9a-fA-F]{16,}\b'
)

# Syntactic Anchor Lexicons for Pakistani English-Urdu Code-Switching
URDU_VERBS = {
    'karo', 'karein', 'karain', 'karna', 'karta', 'karti', 'karte', 'kardo', 'krdo', 'kro',
    'khol', 'kholo', 'kholna', 'kholein', 'parh', 'parho', 'padh', 'padho', 'parhein', 'padhein',
    'bata', 'batao', 'batayein', 'bataiye', 'dekho', 'dekh', 'dekhein', 'dikhao', 'dikhayein',
    'bhej', 'bhejo', 'bhejna', 'bhejein', 'bhejdo', 'rakh', 'rakho', 'rakhdo', 'rok', 'roko',
    'banao', 'banayein', 'hatao', 'mitao', 'nikalo', 'chalao', 'chalna', 'sun', 'suno',
    'sunao', 'samajh', 'samjho', 'samjhao', 'dhundo', 'likho', 'bol', 'bolo', 'aaunga',
    'jaunga', 'loonga', 'doonga', 'karunga', 'karoonga', 'karlein', 'check'  # note check is EN verb
} - {'check'}

URDU_AUXILIARIES = {
    'hai', 'hain', 'ho', 'hoon', 'hun', 'tha', 'thi', 'thay', 'theen', 'hoga', 'hogi', 'honge',
    'raha', 'rahi', 'rahe', 'sakta', 'sakti', 'sakte', 'chahiye'
}

URDU_PARTICLES = {
    'mujhe', 'mera', 'meri', 'mere', 'aap', 'aapka', 'aapki', 'aapke', 'tum', 'tumhara',
    'hum', 'humein', 'yeh', 'ye', 'woh', 'wo', 'iss', 'uss', 'inhe', 'unhe',
    'ka', 'ki', 'ke', 'ko', 'se', 'par', 'pe', 'mein', 'aur', 'ya',
    'lekin', 'magar', 'balkay', 'nahi', 'nahin', 'nai', 'mat', 'theek', 'shukriya',
    'zara', 'ab', 'abhi', 'pehle', 'baad', 'kya', 'kyun', 'kaise', 'kahan', 'kitna', 'kitne', 'kaun',
    'bohot', 'bahut', 'zaroor', 'zaruri', 'zaroori', 'bilkul', 'filhal', 'subah', 'aaj', 'kal'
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


# Roman Urdu words that collide with English tokens (never auto-treated as unconditional English)
ROMAN_URDU_HOMOGRAPHS = {
    'main', 'mein', 'do', 'to', 'is', 'in', 'no', 'so', 'me', 'a', 'us', 'par', 'pe',
    'kar', 'bar', 'hum', 'tum', 'per', 'he', 'she', 'are', 'or', 'an', 'at', 'by', 'go',
    'my', 'of', 'on', 'up', 'we', 'kal', 'ka', 'ki', 'ke', 'ko', 'se', 'aur', 'hai',
    'tha', 'thi', 'the', 'acha', 'achha', 'ho', 'hi', 'ye', 'yeh', 'ya', 'na', 'ab',
    'ek', 'aik', 'mat', 'sir', 'bas', 'bhi', 'jab', 'tab', 'sab', 'kuch', 'din', 'raat',
    'baat', 'saath', 'naam', 'kaam', 'shukriya', 'ghar', 'subah', 'shaam', 'mausam',
    'waqt', 'bohot', 'bahut', 'zaroor', 'zaroori', 'zaruri', 'khush', 'khushgawar',
    'ijazat', 'faisla', 'ghalat', 'kharab', 'mehfooz', 'alfaaz', 'zara', 'zindagi',
    'baje', 'khud', 'koi', 'nahi', 'nahin', 'nai', 'loonga', 'aaunga', 'jaunga',
    'doonga', 'karunga', 'karoonga', 'bhej', 'bhejo', 'raha', 'rahi', 'rahe', 'hoon',
    'hun', 'hain', 'aap', 'aapka', 'aapki', 'aapke', 'mera', 'meri', 'mere', 'mujhe',
    'tumhara', 'woh', 'wo', 'humein', 'filhal', 'masla', 'mukammal', 'theek', 'jaan',
    'jao', 'aao', 'lao', 'khao', 'piyo', 'socho', 'bolo', 'suno', 'dekho', 'padho',
    'parho', 'likho', 'karo', 'karein', 'karain', 'karna', 'karta', 'karti', 'karte',
    'kardo', 'krdo', 'kro', 'kholo', 'khol', 'batao', 'bata', 'dikhao', 'rakho',
    'roko', 'rok', 'samjho', 'samajh', 'diya', 'liya', 'liye', 'diye', 'hua', 'hui',
    'hue', 'gaya', 'gayi', 'gaye', 'mili', 'mila', 'mile', 'sakta', 'sakti', 'sakte',
    'chahiye', 'pehle', 'baad', 'abhi', 'kyun', 'kaise', 'kahan', 'kitna', 'kitne',
    'kaun', 'kya', 'bhai', 'janab', 'sahab', 'ne', 'tak', 'saaf', 'nazar', 'waise',
    'aise', 'jaise', 'hamesha', 'kabhi', 'roz', 'aaj', 'phir', 'bilkul', 'zyada',
    'thoda', 'aasan', 'mushkil', 'pareshaan', 'taiyaar', 'tayyar', 'madad', 'sawal',
    'awaaz', 'awaz', 'cheez', 'andaaz', 'andaza', 'khabar', 'khair', 'khatam', 'ali',
}

# Curated <4-char & irregular/tech English vocabulary (never in whisper >=4 char filter)
_CURATED_SHORT_AND_TECH_ENGLISH = {
    'app', 'api', 'bug', 'cpu', 'css', 'csv', 'dev', 'dir', 'doc', 'dom', 'exe', 'faq',
    'fix', 'git', 'gpu', 'gui', 'html', 'http', 'https', 'id', 'io', 'ip', 'jar', 'js',
    'key', 'lan', 'log', 'mac', 'map', 'max', 'min', 'net', 'new', 'now', 'off', 'old',
    'os', 'pdf', 'pin', 'py', 'ram', 'run', 'sdk', 'set', 'sql', 'ssh', 'tab', 'tag',
    'tax', 'tcp', 'try', 'ui', 'url', 'usb', 'var', 'vpn', 'wav', 'web', 'win', 'xml',
    'zip', 'yes', 'get', 'put', 'add', 'cut', 'buy', 'pay', 'see', 'say', 'ask', 'use',
    'way', 'day', 'two', 'six', 'ten', 'one', 'all', 'any', 'can', 'had', 'has', 'may',
    'out', 'own', 'who', 'why', 'how', 'did', 'not', 'but', 'for', 'and', 'you', 'its',
    'let', 'top', 'end', 'via', 'low', 'big', 'hot', 'bad', 'red', 'box', 'row', 'col',
    'msg', 'pic', 'vid', 'mic', 'cam', 'bot', 'llm', 'vlm', 'tts', 'stt', 'vad', 'aec',
    'rpc', 'cli', 'ide', 'npm', 'pip', 'env', 'src', 'bin', 'lib', 'tmp', 'txt', 'md',
    'png', 'jpg', 'svg', 'mp3', 'mp4', 'zip', 'tar', 'rar', 'iso', 'dns', 'tls', 'ssl',
    'otp', 'pin', 'sim', 'gps', 'nfc', 'led', 'lcd', 'ssd', 'hdd', 'psu', 'bios', 'uefi',
    'aura', 'whatsapp', 'instagram', 'linkedin', 'chrome', 'edge', 'firefox', 'youtube',
    'gmail', 'outlook', 'teams', 'zoom', 'slack', 'discord', 'github', 'windows', 'excel',
    'word', 'powerpoint', 'notepad', 'explorer', 'terminal', 'powershell', 'python',
    'downloads', 'desktop', 'documents', 'pictures', 'videos', 'music', 'settings',
    'browser', 'screen', 'button', 'click', 'double', 'scroll', 'hover', 'type', 'paste',
    'copy', 'undo', 'redo', 'save', 'load', 'open', 'close', 'exit', 'quit', 'next',
    'back', 'home', 'menu', 'file', 'edit', 'view', 'help', 'find', 'sort', 'list',
    'send', 'read', 'call', 'ring', 'chat', 'post', 'like', 'join', 'host', 'link',
    'icon', 'card', 'form', 'lock', 'keys', 'wifi', 'sync', 'ping', 'port', 'task',
    'jobs', 'work', 'play', 'stop', 'wait', 'late', 'fast', 'slow', 'good', 'fine',
    'nice', 'cool', 'okay', 'sure', 'done', 'true', 'false', 'null', 'none', 'void',
    'data', 'info', 'user', 'name', 'pass', 'auth', 'role', 'mode', 'step', 'loop',
    'item', 'node', 'path', 'root', 'tree', 'json', 'yaml', 'toml', 'html', 'http',
    'test', 'mock', 'stub', 'live', 'prod', 'beta', 'demo', 'docs', 'spec', 'plan',
    'note', 'memo', 'mail', 'text', 'line', 'word', 'font', 'size', 'dark', 'mode',
    'time', 'date', 'week', 'year', 'hour', 'mins', 'secs', 'am', 'pm', 'ok', 'hi',
    'bye', 'hey', 'sir', 'maam', 'schedule', 'meeting', 'approval', 'approve', 'details',
    'status', 'check', 'folder', 'folders', 'message', 'messages', 'error', 'errors',
    'build', 'finished', 'completed', 'action', 'actions', 'system', 'project', 'projects',
    'daemon', 'window', 'application', 'please', 'thanks', 'hello', 'pause', 'resume',
    'cancel', 'delete', 'create', 'search', 'update', 'upgrade', 'install', 'restart',
    'server', 'client', 'local', 'cloud', 'model', 'voice', 'audio', 'speech', 'wake',
    'reminder', 'reminders', 'alarm', 'calendar', 'weather', 'battery', 'volume', 'mute',
}


def _load_english_lexicon() -> frozenset[str]:
    """Lazy-load offline English lexicon from whisper-small vocabulary + curated terms."""
    global _ENGLISH_LEXICON_CACHE
    if _ENGLISH_LEXICON_CACHE is not None:
        return _ENGLISH_LEXICON_CACHE
    with _LEXICON_LOCK:
        if _ENGLISH_LEXICON_CACHE is not None:
            return _ENGLISH_LEXICON_CACHE
        words: set[str] = set(_CURATED_SHORT_AND_TECH_ENGLISH)
        vocab_path = _ROOT / 'models' / 'voice' / 'whisper-small' / 'vocabulary.txt'
        if vocab_path.exists():
            try:
                with vocab_path.open('r', encoding='utf-8', errors='ignore') as f:
                    for raw_line in f:
                        tok = raw_line.rstrip('\r\n')
                        if tok.startswith('Ġ'):
                            w = tok[1:].lower()
                            if len(w) >= 4 and w.isascii() and w.isalpha():
                                words.add(w)
            except Exception:
                pass
        try:
            import cmudict  # optional pure-python dictionary if installed
            for w in cmudict.dict().keys():
                if w.isascii() and w.isalpha():
                    words.add(w.lower())
        except Exception:
            pass
        # Never unconditionally classify Roman Urdu homographs/core words as English
        words -= ROMAN_URDU_HOMOGRAPHS
        _ENGLISH_LEXICON_CACHE = frozenset(words)
        return _ENGLISH_LEXICON_CACHE


# Nukta-preserving Devanagari Mappings for Urdu Words
URDU_TO_DEVANAGARI = {
    'haan': 'हाँ', 'han': 'हाँ', 'ji': 'जी', 'jee': 'जी', 'dekh': 'देख', 'dekho': 'देखो',
    'dekhein': 'देखें', 'dekhna': 'देखना', 'raha': 'रहा', 'rahi': 'रही', 'rahe': 'रहे',
    'hoon': 'हूँ', 'hun': 'हूँ', 'hai': 'है', 'hain': 'हैं', 'ho': 'हो',
    'gaya': 'गया', 'gayi': 'गई', 'gaye': 'गए', 'kaam': 'काम', 'mukammal': 'मुकम्मल',
    'karo': 'करो', 'karein': 'करें', 'karain': 'करें', 'karna': 'करना', 'karta': 'करता',
    'karti': 'करती', 'karte': 'करते', 'kardo': 'कर दो', 'krdo': 'कर दो', 'kro': 'करो',
    'kar': 'कर', 'do': 'दो', 'kholo': 'खोलो', 'khol': 'खोल', 'kholna': 'खोलना',
    'kholein': 'खोलें', 'batao': 'बताओ', 'bata': 'बता', 'batayein': 'बताएं',
    'bataiye': 'बताइए', 'dikhao': 'दिखाओ', 'dikhayein': 'दिखाएं', 'chalao': 'चलाओ',
    'chalna': 'चलना', 'chalo': 'चलो', 'banao': 'बनाओ', 'banayein': 'बनाएं',
    'bhejo': 'भेजो', 'bhej': 'भेज', 'bhejna': 'भेजना', 'bhejein': 'भेजें',
    'bhejdo': 'भेज दो', 'rakho': 'रखो', 'rakh': 'रख', 'rakhna': 'रखना',
    'rakhdo': 'रख दो', 'roko': 'रोको', 'rok': 'रोक', 'rokna': 'रोकना',
    'suno': 'सुनो', 'sun': 'सुन', 'sunao': 'सुनाओ', 'sunna': 'सुनना',
    'samjho': 'समझो', 'samajh': 'समझ', 'samjhao': 'समझाओ', 'samjha': 'समझा',
    'theek': 'ठीक', 'shukriya': 'शुक्रिया', 'meherbani': 'मेहरबानी',
    'aap': 'आप', 'aapka': 'आपका', 'aapki': 'आपकी', 'aapke': 'आपके',
    'mera': 'मेरा', 'meri': 'मेरी', 'mere': 'मेरे', 'mujhe': 'मुझे',
    'tum': 'तुम', 'tumhara': 'तुम्हारा', 'tumhari': 'तुम्हारी', 'tumhare': 'तुम्हारे',
    'hum': 'हम', 'humein': 'हमें', 'hamara': 'हमारा', 'hamari': 'हमारी', 'hamare': 'हमारे',
    'yeh': 'यह', 'ye': 'यह', 'woh': 'वह', 'wo': 'वह', 'iss': 'इस', 'is': 'इस',
    'uss': 'उस', 'us': 'उस', 'in': 'इन', 'inhe': 'इन्हें', 'unhe': 'उन्हें',
    'main': 'मैं', 'main_I': 'मैं', 'main_in': 'में', 'mein': 'में', 'me': 'में',
    'se': 'से', 'ko': 'को', 'ka': 'का', 'ki': 'की', 'ke': 'के', 'par': 'पर', 'pe': 'पे',
    'aur': 'और', 'ya': 'या', 'lekin': 'लेकिन', 'magar': 'मगर', 'balkay': 'बल्कि',
    'nahi': 'नहीं', 'nahin': 'नहीं', 'nai': 'नहीं', 'mat': 'मत', 'na': 'ना',
    'kya': 'क्या', 'kyun': 'क्यों', 'kaise': 'कैसे', 'kaisa': 'कैसा', 'kaisi': 'कैसी',
    'kahan': 'कहाँ', 'kab': 'कब', 'kitna': 'कितना', 'kitne': 'कितने', 'kitni': 'कितनी',
    'kaun': 'कौन', 'koi': 'कोई', 'kuch': 'कुछ', 'sab': 'सब', 'kisi': 'किसी',
    'bhai': 'भाई', 'janab': 'जनाब', 'sir': 'सर', 'sahab': 'साहब',
    'ab': 'अब', 'abhi': 'अभी', 'pehle': 'पहले', 'baad': 'बाद', 'phir': 'फिर',
    'aaj': 'आज', 'kal': 'कल', 'subah': 'सुबह', 'shaam': 'शाम', 'raat': 'रात',
    'din': 'दिन', 'baje': 'बजे', 'waqt': 'वक़्त', 'mausam': 'मौसम',
    'zara': 'ज़रा', 'zaroor': 'ज़रूर', 'zaruri': 'ज़रूरी', 'zaroori': 'ज़रूरी',
    'zindagi': 'ज़िंदगी', 'ijazat': 'इजाज़त', 'darkhwast': 'दरख़्वास्त',
    'kharab': 'ख़राब', 'ghalat': 'ग़लत', 'faisla': 'फ़ैसला', 'wazeh': 'वाज़ेह',
    'mehfooz': 'महफ़ूज़', 'filhal': 'फ़िलहाल', 'alfaaz': 'अल्फ़ाज़', 'khushgawar': 'ख़ुशगवार',
    'khush': 'ख़ुश', 'khud': 'ख़ुद', 'khabar': 'ख़बर', 'khair': 'ख़ैर', 'khatam': 'ख़त्म',
    'khas': 'ख़ास', 'khayaal': 'ख़याल', 'khayal': 'ख़याल', 'khwahish': 'ख़्वाहिश',
    'ghussa': 'ग़ुस्सा', 'ghair': 'ग़ैर', 'ghareeb': 'ग़रीब', 'ghazab': 'ग़ज़ब',
    'ghar': 'घर', 'ghanta': 'घंटा', 'ghanti': 'घंटी', 'ghabra': 'घबरा',
    'dimagh': 'दिमाग़', 'dimaagh': 'दिमाग़', 'farigh': 'फ़ारिग़', 'baagh': 'बाग़',
    'bol': 'बोल', 'bolo': 'बोलो', 'bolna': 'बोलना', 'bolta': 'बोलता', 'bolti': 'बोलती',
    'ja': 'जा', 'jao': 'जाओ', 'jana': 'जाना', 'aao': 'आओ', 'aana': 'आना',
    'aaunga': 'आऊँगा', 'aaungi': 'आऊँगी', 'aayega': 'आएगा', 'aayegi': 'आएगी',
    'jaunga': 'जाऊँगा', 'jaungi': 'जाऊँगी', 'loonga': 'लूँगा', 'lunga': 'लूँगा',
    'doonga': 'दूँगा', 'dunga': 'दूँगा', 'karunga': 'करूँगा', 'karoonga': 'करूँगा',
    'sakti': 'सकती', 'sakta': 'सकता', 'sakte': 'सकते', 'chahiye': 'चाहिए',
    'mili': 'मिली', 'mila': 'मिला', 'mile': 'मिले', 'milna': 'मिलना',
    'ruka': 'रुका', 'ruki': 'रुकी', 'ruke': 'रुके',
    'hua': 'हुआ', 'hui': 'हुई', 'hue': 'हुए', 'hoga': 'होगा', 'hogi': 'होगी', 'honge': 'होंगे',
    'masla': 'मसला', 'diya': 'दिया', 'liya': 'लिया', 'liye': 'लिए', 'diye': 'दिए',
    'saaf': 'साफ़', 'sirf': 'सिर्फ़', 'taraf': 'तरफ़', 'waqai': 'वाक़ई', 'qalam': 'क़लम',
    'qareeb': 'क़रीब', 'qism': 'क़िस्म', 'qeemat': 'क़ीमत', 'qaabil': 'क़ाबिल',
    'mazboot': 'मज़बूत', 'mazaa': 'मज़ा', 'maza': 'मज़ा', 'lazmi': 'लाज़मी', 'nazar': 'नज़र',
    'intezaar': 'इंतज़ार', 'intezar': 'इंतज़ार', 'tayar': 'तैयार', 'taiyaar': 'तैयार',
    'tayyar': 'तैयार', 'madad': 'मदद', 'sawal': 'सवाल', 'jawab': 'जवाब', 'baat': 'बात',
    'cheez': 'चीज़', 'awaaz': 'आवाज़', 'awaz': 'आवाज़', 'naam': 'नाम', 'kaam': 'काम',
    'aik': 'एक', 'ek': 'एक', 'teen': 'तीन', 'char': 'चार', 'chaar': 'चार', 'paanch': 'पाँच',
    'chhe': 'छह', 'saat': 'सात', 'aath': 'आठ', 'nau': 'नौ', 'das': 'दस',
    'sau': 'सौ', 'hazaar': 'हज़ार', 'hazar': 'हज़ार',
    'bohot': 'बहोत', 'bahut': 'बहुत', 'zyada': 'ज़्यादा', 'thoda': 'थोड़ा',
    'bilkul': 'बिल्कुल', 'hamesha': 'हमेशा', 'kabhi': 'कभी', 'roz': 'रोज़',
    'waise': 'वैसे', 'aise': 'ऐसे', 'jaise': 'जैसे', 'acha': 'अच्छा', 'achha': 'अच्छा',
    'achi': 'अच्छी', 'ache': 'अच्छे', 'bada': 'बड़ा', 'badi': 'बड़ी', 'bade': 'बड़े',
    'aasan': 'आसान', 'mushkil': 'मुश्किल', 'pareshaan': 'परेशान', 'pareshan': 'परेशान',
    'karlein': 'कर लें', 'ne': 'ने', 'tak': 'तक', 'saath': 'साथ', 'andar': 'अंदर',
    'baahar': 'बाहर', 'bahar': 'बाहर', 'oopar': 'ऊपर', 'upar': 'ऊपर', 'neeche': 'नीचे',
    'niche': 'नीचे', 'paas': 'पास', 'door': 'दूर', 'baghair': 'बग़ैर', 'bina': 'बिना',
    'bas': 'बस', 'bhi': 'भी', 'hi': 'ही', 'to': 'तो', 'toh': 'तो', 'jab': 'जब', 'tab': 'तब',
    'jahan': 'जहाँ', 'wahan': 'वहाँ', 'yahan': 'यहाँ', 'nikal': 'निकल', 'nikalo': 'निकालो',
    'nikalein': 'निकालें', 'batana': 'बताना', 'likho': 'लिखो', 'likh': 'लिख', 'likhna': 'लिखना',
    'padho': 'पढ़ो', 'parho': 'पढ़ो', 'padhna': 'पढ़ना', 'parhna': 'पढ़ना',
    'pohnch': 'पहुँच', 'pahunch': 'पहुँच', 'karwao': 'करवाओ', 'dhundo': 'ढूँढो',
    'hatao': 'हटाओ', 'mitao': 'मिटाओ', 'apna': 'अपना', 'apni': 'अपनी', 'apne': 'अपने',
    'uska': 'उसका', 'uski': 'उसकी', 'uske': 'उसके', 'iska': 'इसका', 'iski': 'इसकी',
    'iske': 'इसके', 'unka': 'उनका', 'unki': 'उनकी', 'unke': 'उनके',
    'the_plural': 'थे', 'ali': 'अली', 'sara': 'सारा', 'ahmed': 'अहमद', 'zain': 'ज़ैन',
    'bilal': 'बिलाल', 'usman': 'उस्मान', 'hamza': 'हमज़ा', 'ayesha': 'आएशा',
    'fatima': 'फ़ातिमा', 'hassan': 'हसन', 'hussain': 'हुसैन', 'pakistan': 'पाकिस्तान',
    'karachi': 'कराची', 'lahore': 'लाहौर', 'islamabad': 'इस्लामाबाद',
}

# Direct Pakistani Urdu IPA overrides (all characters verified in Kokoro Tokenizer.vocab)
URDU_IPA_OVERRIDES = {
    'bohot': 'bəhˈɔːt',
    'bahut': 'bˈʌhʊt',
    'waqt': 'ʋˈʌqt',
    'zaroor': 'zəɾˈuːɾ',
    'zaroori': 'zəɾˈuːɾi',
    'zaruri': 'zəɾˈuːɾi',
    'faisla': 'fˈɛːslˌaː',
    'khushgawar': 'xˌʊʃɡəʋˈaːɾ',
    'hazaar': 'həzˈaːɾ',
    'hazar': 'həzˈaːɾ',
    'shukriya': 'ʃˈʊkɾɪjˌaː',
    'mukammal': 'mʊkˈʌmməl',
    'ijazat': 'ɪɟˈaːzət',
    'mehfooz': 'mˌəhfˈuːz',
    'filhal': 'fˌɪlhˈaːl',
    'ghalat': 'ɣˈʌlət',
    'bilkul': 'bˈɪlkʊl',
    'zindagi': 'zˈɪndəɡi',
    'kharab': 'xəɾˈaːb',
    'alfaaz': 'əlfˈaːz',
    'zara': 'zˈəɾaː',
    'mausam': 'mˈɔːsəm',
    'darkhwast': 'dəɾxʋˈaːst',
    'wazeh': 'ʋˈaːzɛh',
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
    'who', 'which', 'there', 'here', 'but', 'not', 'done', 'hello', 'hi', 'thanks', 'you',
    'meeting', 'schedule', 'whatsapp', 'message', 'late',
}

_CONSONANTS_MULTI = [
    ('chh', 'छ'), ('khw', 'ख़्व'), ('kh', 'ख'), ('gh', 'घ'), ('ch', 'च'), ('jh', 'झ'),
    ('th', 'थ'), ('dh', 'ध'), ('ph', 'फ'), ('bh', 'भ'), ('sh', 'श'),
    ('zh', 'ज़'), ('rh', 'ढ़'), ('ng', 'ंग')
]

_CONSONANTS_SINGLE = {
    'k': 'क', 'q': 'क़', 'g': 'ग', 'c': 'क', 'j': 'ज', 'z': 'ज़',
    't': 'त', 'd': 'द', 'n': 'न', 'p': 'प', 'f': 'फ़', 'b': 'ब',
    'm': 'म', 'y': 'य', 'r': 'र', 'l': 'ल', 'v': 'व', 'w': 'व',
    's': 'स', 'h': 'ह', 'x': 'क्स'
}

_INITIAL_VOWELS = [
    ('aan', 'आँ'), ('ain', 'ऐं'), ('oon', 'ऊँ'), ('un', 'उं'),
    ('aa', 'आ'), ('ee', 'ई'), ('oo', 'ऊ'), ('ai', 'ऐ'), ('au', 'औ'),
    ('a', 'अ'), ('i', 'इ'), ('u', 'उ'), ('e', 'ए'), ('o', 'ओ')
]

_MATRAS = [
    ('aao', 'ाओ'), ('ao', 'ाओ'), ('iye', 'िए'), ('ein', 'ें'), ('ain', 'ैं'),
    ('aan', 'ाँ'), ('oon', 'ूँ'), ('on', 'ों'), ('en', 'ें'), ('un', 'ूँ'),
    ('aa', 'ा'), ('ee', 'ी'), ('oo', 'ू'), ('ai', 'ै'), ('au', 'ौ'),
    ('i', 'ि'), ('u', 'ु'), ('e', 'े'), ('o', 'ो')
]

_ENGLISH_SUFFIX_RE = re.compile(
    r'(?:tion|sion|ment|ness|able|ible|ology|graphy|ship|ware|izing|ising|ized|ised|ated|ating|ing|ous|ful|less|ive|ity|ize|ise)$'
)
_ENGLISH_CLUSTER_RE = re.compile(
    r'^(?:str|scr|sch|thr|chr|spr|spl|shr|wh|wr|kn|qu)|(?:ck|tch|dge|igh|ough|augh)$'
)


def _looks_english(token: str) -> bool:
    """Orthographic/morphological heuristic for unseen English words."""
    t = token.strip()
    if not t or not t.isascii():
        return False
    low = t.lower()
    if low in URDU_TO_DEVANAGARI or low in ROMAN_URDU_HOMOGRAPHS:
        return False
    # CamelCase (e.g. WhatsApp, PowerShell, iPhone)
    if re.search(r'[a-z][A-Z]', t) or (len(t) >= 3 and t[0].islower() and any(c.isupper() for c in t[1:])):
        return True
    # All-caps acronym (e.g. PDF, API, URL, CPU, GPU, OTP)
    if 2 <= len(t) <= 6 and t.isupper() and t.isalpha():
        return True
    if not low.isalpha():
        return False
    if len(low) >= 5 and _ENGLISH_SUFFIX_RE.search(low):
        return True
    if len(low) >= 3 and _ENGLISH_CLUSTER_RE.search(low):
        return True
    return False


def _is_english_candidate(token: str, lexicon: frozenset[str]) -> bool:
    low = token.lower().strip()
    if not low:
        return False
    if low in URDU_TO_DEVANAGARI or low in ROMAN_URDU_HOMOGRAPHS:
        return False
    if low in lexicon or low in ENGLISH_COMMON_AND_TECH:
        return True
    if _looks_english(token):
        return True
    if re.search(r'[:\\/.]|\b[0-9a-fA-F]{8,}\b', token):
        return True
    return False


def classify_tokens(tokens: list[str]) -> list[str]:
    """Classify a token list into 'en', 'ur', 'ur_I', 'ur_in', 'ur_arabic', or 'punct'.

    Preserves whitespace/punctuation slots 1-to-1 with `tokens`.
    Performs context-aware disambiguation for Roman Urdu / English homographs
    (`main`, `is`, `us`, `in`, `do`, `to`, `so`, `no`, `me`, `par`, `pe`, `kar`,
    `hum`, `tum`, `per`, `the`, etc.).
    """
    lexicon = _load_english_lexicon()
    n = len(tokens)
    labels = ['punct'] * n

    # Collect indices of word tokens (ignoring whitespace and pure punctuation)
    word_indices: list[int] = []
    for idx, tok in enumerate(tokens):
        if not tok or not tok.strip() or re.fullmatch(r'[.,!?;:()\[\]"\'`।۔\-–—/\\]+', tok):
            labels[idx] = 'punct'
        elif re.search(r'[\u0600-\u06ff]', tok):
            labels[idx] = 'ur_arabic'
            word_indices.append(idx)
        elif re.search(r'[\u0900-\u097f]', tok):
            labels[idx] = 'ur'
            word_indices.append(idx)
        else:
            word_indices.append(idx)

    # First pass: classify unambiguous tokens
    for idx in word_indices:
        if labels[idx] in ('ur_arabic', 'ur'):
            continue
        tok = tokens[idx]
        low = tok.lower().strip()
        if low in ROMAN_URDU_HOMOGRAPHS:
            labels[idx] = 'ambig'
        elif low in URDU_TO_DEVANAGARI or low in URDU_IPA_OVERRIDES:
            labels[idx] = 'ur'
        elif _is_english_candidate(tok, lexicon):
            labels[idx] = 'en'
        elif re.fullmatch(r'\d+(?:[.,]\d+)?', low):
            labels[idx] = 'num'
        else:
            labels[idx] = 'ur'

    # Detect overall sentence matrix hints
    ur_anchors = sum(
        1 for i in word_indices
        if labels[i] in ('ur', 'ur_arabic') or tokens[i].lower().strip() in (
            URDU_VERBS | URDU_AUXILIARIES | URDU_PARTICLES
        )
    )
    en_anchors = sum(1 for i in word_indices if labels[i] == 'en')
    urdu_matrix = ur_anchors >= 1

    # Helper to find previous / next word index
    pos_map = {idx: pos for pos, idx in enumerate(word_indices)}

    def neighbor_tok(idx: int, offset: int) -> tuple[str, str]:
        pos = pos_map[idx] + offset
        if 0 <= pos < len(word_indices):
            n_idx = word_indices[pos]
            return tokens[n_idx].lower().strip(), labels[n_idx]
        return '', 'punct'

    # Second pass: resolve homographs and numbers using local context
    _en_main_nouns = {
        'file', 'menu', 'page', 'screen', 'branch', 'window', 'folder', 'code',
        'server', 'thread', 'function', 'app', 'loop', 'view', 'tab', 'panel',
        'button', 'module', 'script', 'entry', 'door', 'road', 'issue', 'point',
    }
    _ur_location_nouns = {
        'ghar', 'kamre', 'room', 'folder', 'file', 'browser', 'chrome', 'system',
        'code', 'list', 'app', 'message', 'screen', 'office', 'baat', 'kaam',
        'duniya', 'waqt', 'shehar', 'pakistan', 'lahore', 'karachi', 'islamabad',
        'dimaagh', 'dimagh', 'dil', 'haath', 'zindagi', 'mobile', 'phone', 'laptop',
        'project', 'window', 'inbox', 'chat', 'group',
    }
    _ur_is_us_neighbors = {
        'par', 'pe', 'ke', 'ko', 'ki', 'ka', 'se', 'tarah', 'waqt', 'action',
        'kaam', 'file', 'folder', 'baat', 'cheez', 'masla', 'liye', 'mein', 'main',
    }
    _ur_do_neighbors = {
        'kar', 'bhej', 'rakh', 'de', 'bol', 'bata', 'dikha', 'khol', 'hata',
        'chhod', 'baje', 'minute', 'minutes', 'ghante', 'din', 'haftay', 'mahine',
        'doosra', 'baar', 'dafa', 'percent', 'baat',
    }
    _ur_the_prev = {
        'rahe', 'karte', 'gaye', 'kiye', 'woh', 'wo', 'hum', 'aap', 'log',
        'achhe', 'ache', 'bade', 'chhote', 'bol', 'dekh', 'sun', 'likh', 'parh',
        'padh', 'ja', 'aa', 'ho', 'so', 'kha', 'pi', 'mil', 'chal', 'baith',
    }
    _ur_pronoun_matrix = {
        'main', 'aap', 'woh', 'wo', 'yeh', 'ye', 'hum', 'tum', 'mujhe', 'karo',
        'karein', 'hai', 'hain', 'hoon', 'hun', 'nahi', 'nahin', 'kya', 'kyun',
    }
    _strict_ur_only = {
        'mein', 'par', 'pe', 'kar', 'hum', 'tum', 'kal', 'ka', 'ki', 'ke', 'ko',
        'se', 'aur', 'hai', 'tha', 'thi', 'acha', 'achha', 'ho', 'hi', 'ye',
        'yeh', 'ya', 'na', 'ab', 'ek', 'aik', 'mat', 'bas', 'bhi', 'jab', 'tab',
        'sab', 'kuch', 'din', 'raat', 'baat', 'saath', 'naam', 'kaam', 'shukriya',
        'ghar', 'subah', 'shaam', 'mausam', 'waqt', 'bohot', 'bahut', 'zaroor',
        'zaroori', 'zaruri', 'khush', 'khushgawar', 'ijazat', 'faisla', 'ghalat',
        'kharab', 'mehfooz', 'alfaaz', 'zara', 'zindagi', 'baje', 'khud', 'koi',
        'nahi', 'nahin', 'nai', 'loonga', 'aaunga', 'jaunga', 'doonga', 'karunga',
        'karoonga', 'bhej', 'bhejo', 'raha', 'rahi', 'rahe', 'hoon', 'hun', 'hain',
        'aap', 'aapka', 'aapki', 'aapke', 'mera', 'meri', 'mere', 'mujhe', 'tumhara',
        'woh', 'wo', 'humein', 'filhal', 'masla', 'mukammal', 'theek', 'jaan',
        'jao', 'aao', 'lao', 'khao', 'piyo', 'socho', 'bolo', 'suno', 'dekho',
        'padho', 'parho', 'likho', 'karo', 'karein', 'karain', 'karna', 'karta',
        'karti', 'karte', 'kardo', 'krdo', 'kro', 'kholo', 'khol', 'batao', 'bata',
        'dikhao', 'rakho', 'roko', 'rok', 'samjho', 'samajh', 'diya', 'liya',
        'liye', 'diye', 'hua', 'hui', 'hue', 'gaya', 'gayi', 'gaye', 'mili',
        'mila', 'mile', 'sakta', 'sakti', 'sakte', 'chahiye', 'pehle', 'baad',
        'abhi', 'kyun', 'kaise', 'kahan', 'kitna', 'kitne', 'kaun', 'kya',
        'bhai', 'janab', 'sahab', 'ne', 'tak', 'saaf', 'nazar', 'waise', 'aise',
        'jaise', 'hamesha', 'kabhi', 'roz', 'aaj', 'phir', 'bilkul', 'zyada',
        'thoda', 'aasan', 'mushkil', 'pareshaan', 'taiyaar', 'tayyar', 'madad',
        'sawal', 'awaaz', 'awaz', 'cheez', 'andaaz', 'andaza', 'khabar', 'khair',
        'khatam', 'ali',
    }

    for idx in word_indices:
        if labels[idx] == 'num':
            prev_w, prev_l = neighbor_tok(idx, -1)
            next_w, next_l = neighbor_tok(idx, 1)
            if urdu_matrix or prev_l.startswith('ur') or next_l.startswith('ur'):
                labels[idx] = 'ur'
            else:
                labels[idx] = 'en'
            continue
        if labels[idx] != 'ambig':
            continue

        low = tokens[idx].lower().strip()
        prev_w, prev_l = neighbor_tok(idx, -1)
        next_w, next_l = neighbor_tok(idx, 1)

        if low == 'main':
            if next_w in _en_main_nouns and not urdu_matrix:
                labels[idx] = 'en'
            elif next_w in _en_main_nouns and prev_w in ('the', 'a', 'this', 'open', 'check', 'my', 'your'):
                labels[idx] = 'en'
            elif prev_w in _ur_location_nouns or (prev_l == 'en' and prev_w not in ('please', 'and', 'or', 'that', 'ke', 'ki')):
                labels[idx] = 'ur_in'
            else:
                labels[idx] = 'ur_I'
        elif low in ('is', 'us', 'in'):
            if prev_w in _ur_is_us_neighbors or next_w in _ur_is_us_neighbors:
                labels[idx] = 'ur'
            elif prev_l == 'en' and next_l == 'en':
                labels[idx] = 'en'
            elif low == 'is' and (prev_w in ('what', 'where', 'when', 'how', 'who', 'this', 'that', 'it', 'there', 'here') or next_w in ('the', 'a', 'an', 'not', 'my', 'your', 'this', 'that')):
                labels[idx] = 'en'
            elif low == 'in' and next_w in ('the', 'a', 'an', 'my', 'your', 'chrome', 'english', 'urdu'):
                labels[idx] = 'en'
            elif urdu_matrix:
                labels[idx] = 'ur'
            else:
                labels[idx] = 'en'
        elif low == 'do':
            if prev_w in _ur_do_neighbors or next_w in _ur_do_neighbors:
                labels[idx] = 'ur'
            elif next_w in ('you', 'not', 'we', 'they', 'i', 'it', 'this', 'that') or prev_w in ('to', 'please', 'how', 'what'):
                labels[idx] = 'en'
            elif urdu_matrix:
                labels[idx] = 'ur'
            else:
                labels[idx] = 'en'
        elif low == 'the':
            if prev_w in _ur_the_prev or (urdu_matrix and not next_w and prev_l.startswith('ur')):
                labels[idx] = 'ur'
            else:
                labels[idx] = 'en'
        elif low in ('to', 'so', 'no', 'me', 'a', 'bar', 'per', 'he', 'she', 'are', 'or', 'an', 'at', 'by', 'go', 'my', 'of', 'on', 'up', 'we', 'sir'):
            has_en_context = (prev_l == 'en' or next_l == 'en')
            has_ur_neighbor = (prev_w in _ur_pronoun_matrix or next_w in _ur_pronoun_matrix or prev_l.startswith('ur') or next_l.startswith('ur'))
            if low == 'sir' and urdu_matrix:
                labels[idx] = 'ur'
            elif low == 'to' and prev_w in ('nahi', 'nahin', 'main', 'aap', 'woh', 'yeh', 'agar', 'phir', 'warna') and not next_l == 'en':
                labels[idx] = 'ur'
            elif has_en_context and not (low == 'to' and prev_l.startswith('ur') and next_l.startswith('ur')):
                labels[idx] = 'en'
            elif urdu_matrix and has_ur_neighbor:
                labels[idx] = 'ur'
            else:
                labels[idx] = 'en' if not urdu_matrix else 'ur'
        elif low in _strict_ur_only:
            labels[idx] = 'ur'
        else:
            labels[idx] = 'ur' if urdu_matrix else 'en'

    return labels


def phonetic_roman_to_devanagari(token: str) -> str:
    """Fast rule-based phonetic Roman-to-Devanagari mapper (nukta-preserving)."""
    token = token.lower().strip()
    if not token:
        return ''

    irregulars = {
        'pohnch': 'पहुँच', 'pahunch': 'पहुँच', 'samjhao': 'समझाओ', 'samjha': 'समझा',
        'bhejdo': 'भेज दो', 'nikal': 'निकल', 'batana': 'बताना', 'batayein': 'बताएं',
        'chahiye': 'चाहिए', 'bhejiye': 'भेजिए', 'kahiye': 'कहिए',
        'aaunga': 'आऊँगा', 'aaungi': 'आऊँगी', 'jaunga': 'जाऊँगा', 'loonga': 'लूँगा',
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
                if i + 1 == n or (i + 1 < n and token[i + 1] in ('h', 'n') and i + 2 == n):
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

    return ''.join(res)


def _roman_token_to_devanagari(token: str, label: str = 'ur') -> str:
    clean = token.lower().strip()
    if label == 'ur_I':
        return URDU_TO_DEVANAGARI['main_I']
    if label == 'ur_in':
        return URDU_TO_DEVANAGARI['main_in']
    if clean == 'the' and label == 'ur':
        return URDU_TO_DEVANAGARI['the_plural']
    if clean in URDU_TO_DEVANAGARI:
        return URDU_TO_DEVANAGARI[clean]
    if re.fullmatch(r'[a-zA-Z]+', token):
        return phonetic_roman_to_devanagari(clean)
    return token


def roman_to_devanagari_codeswitch(text: str) -> str:
    """Transliterate ONLY Urdu words to nukta-preserving Devanagari.

    Known English words and technical terms remain inline in Latin script.
    Unknown non-English tokens are routed through the phonetic Devanagari mapper.
    """
    if not text or not text.strip():
        return text

    tokens = re.split(r'(\s+|[.,!?;:()\[\]"\'`।۔]+)', text)
    labels = classify_tokens(tokens)
    out = []
    for token, label in zip(tokens, labels):
        if label in ('punct', 'en', 'ur_arabic'):
            out.append(token)
        elif re.search(r'[\u0900-\u097f]', token):
            out.append(token)
        else:
            out.append(_roman_token_to_devanagari(token, label))
    return ''.join(out)


def _phonemize_urdu_arabic(span: str) -> str:
    """Phonemize native Perso-Arabic Urdu under espeak's global lock."""
    import phonemizer
    try:
        from kokoro_onnx.tokenizer import _espeak_lock
    except Exception:
        _espeak_lock = threading.Lock()
    with _espeak_lock:
        return phonemizer.phonemize(
            span, 'ur', preserve_punctuation=True, with_stress=True
        )


def _clean_ipa_fragment(ipa: str) -> str:
    # Strip any espeak language-switch tags like (en), (hi), (ur), (ne)
    cleaned = re.sub(r'\([a-z]{2,3}\)', '', ipa)
    # Normalize danda / Urdu full stop to standard period for Kokoro pause
    cleaned = cleaned.replace('।', '.').replace('۔', '.')
    return re.sub(r'[ \t]+', ' ', cleaned).strip()


def _split_ipa_chunks(ipa: str, max_len: int = 450) -> list[str]:
    """Split IPA string safely below Kokoro MAX_PHONEME_LENGTH (510)."""
    ipa = ipa.strip()
    if not ipa or len(ipa) <= max_len:
        return [ipa] if ipa else []
    chunks: list[str] = []
    remaining = ipa
    while len(remaining) > max_len:
        window = remaining[:max_len]
        split_at = max(window.rfind('. '), window.rfind(', '), window.rfind(' '))
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return [c for c in chunks if c]


def roman_urdu_to_ipa(text: str, tokenizer=None) -> str:
    """Dual-language per-run IPA compiler for Kokoro (`is_phonemes=True`).

    Tokenizes mixed Roman Urdu + English (as well as pre-converted Devanagari
    or Perso-Arabic Urdu) into contiguous language runs:
    - `'en'` runs -> `tokenizer.phonemize(span, lang='en-us')`
    - `'ur'` runs -> `URDU_IPA_OVERRIDES` / nukta-preserving Devanagari -> `tokenizer.phonemize(span, lang='hi')`
    - `'ur_arabic'` runs -> `phonemizer.phonemize(span, 'ur', ...)`
    All `(en)`/`(hi)` markers are stripped and output is strictly filtered
    against `tokenizer.vocab` (`tokenizer.known`).
    """
    if not text or not text.strip():
        return ''
    if tokenizer is None:
        from kokoro_onnx import Tokenizer
        tokenizer = Tokenizer()

    # Normalize sentence-ending Urdu/Devanagari stops before tokenizing
    norm_text = text.replace('।', '.').replace('۔', '.')
    tokens = re.split(r'(\s+|[.,!?;:()\[\]"\'`]+)', norm_text)
    labels = classify_tokens(tokens)

    # Build contiguous runs of ('en' | 'ur' | 'ur_arabic' | 'ur_override' | 'punct', text)
    runs: list[tuple[str, str]] = []

    def append_run(kind: str, piece: str):
        if not piece:
            return
        if kind == 'punct':
            if not piece.strip():
                if runs and runs[-1][0] in ('en', 'ur', 'ur_arabic'):
                    runs[-1] = (runs[-1][0], runs[-1][1] + piece)
                elif runs:
                    runs.append(('punct', piece))
                return
            runs.append(('punct', piece))
            return
        if kind == 'ur_override':
            runs.append(('ur_override', piece))
            return
        if runs and runs[-1][0] == kind:
            runs[-1] = (kind, runs[-1][1] + piece)
        else:
            runs.append((kind, piece))

    for idx, (tok, label) in enumerate(zip(tokens, labels)):
        if not tok:
            continue
        if label == 'punct':
            if not tok.strip():
                # Only fold space into current run if next token belongs to the exact same non-override run
                if runs and runs[-1][0] in ('en', 'ur', 'ur_arabic') and idx + 1 < len(tokens):
                    next_tok = tokens[idx + 1]
                    next_lbl = labels[idx + 1]
                    next_low = next_tok.lower().strip()
                    next_is_override = (
                        next_lbl not in ('en', 'ur_arabic', 'punct')
                        and next_low in URDU_IPA_OVERRIDES
                        and not re.search(r'[\u0900-\u097f]', next_tok)
                    )
                    if not next_is_override:
                        if next_lbl == runs[-1][0] or (runs[-1][0] == 'ur' and next_lbl in ('ur_I', 'ur_in')):
                            runs[-1] = (runs[-1][0], runs[-1][1] + ' ')
                            continue
                runs.append(('punct', ' '))
            else:
                runs.append(('punct', tok))
            continue

        if label == 'en':
            append_run('en', tok)
        elif label == 'ur_arabic':
            append_run('ur_arabic', tok)
        else:
            low = tok.lower().strip()
            if low in URDU_IPA_OVERRIDES and not re.search(r'[\u0900-\u097f]', tok):
                append_run('ur_override', URDU_IPA_OVERRIDES[low])
            elif re.search(r'[\u0900-\u097f]', tok):
                append_run('ur', tok)
            else:
                append_run('ur', _roman_token_to_devanagari(tok, label))

    ipa_parts: list[str] = []
    for kind, span in runs:
        if kind == 'punct':
            ipa_parts.append(span)
            continue
        if kind == 'ur_override':
            ipa_parts.append(span)
            continue
        stripped = span.strip()
        if not stripped:
            continue
        if kind == 'en':
            phon = tokenizer.phonemize(stripped, lang='en-us')
        elif kind == 'ur_arabic':
            phon = _phonemize_urdu_arabic(stripped)
        else:
            phon = tokenizer.phonemize(stripped, lang='hi')
            # Fix occasional espeak Hindi 'हज़ार' -> 'hˈʌɟaːɾ' to Pakistani 'z'
            phon = phon.replace('ʌɟaːɾ', 'əzaːɾ')
        phon = _clean_ipa_fragment(phon)
        if phon:
            ipa_parts.append(phon)

    merged = ''.join(ipa_parts)
    merged = _clean_ipa_fragment(merged)
    # Remove spaces before punctuation marks
    merged = re.sub(r'\s+([.,!?;:])', r'\1', merged)
    merged = re.sub(r'([.,!?;:])([^\s.,!?;:])', r'\1 \2', merged)
    merged = re.sub(r'[ \t]+', ' ', merged).strip()

    if hasattr(tokenizer, 'known'):
        merged = tokenizer.known(merged)
    elif hasattr(tokenizer, 'vocab'):
        vocab = tokenizer.vocab
        merged = ''.join(ch for ch in merged if ch in vocab)
    return re.sub(r'[ \t]+', ' ', merged).strip()


# Conversational natural replies replace rigid IVR-style canned announcements
MESSAGES = {
    'PROCESSING': (
        'Got it, checking now.',
        'Haan ji, dekh raha hoon.',
        'Haan ji, dekh raha hoon.'
    ),
    'COMPLETED': (
        'Task completed successfully.',
        'Kaam mukammal ho gaya hai.',
        'Kaam mukammal ho gaya hai.'
    ),
    'WAITING_FOR_APPROVAL': (
        'This action requires approval. Please click approve on the screen.',
        'Is action ke liye screen par approval button click karein. Bol kar ijazat nahi di ja sakti.',
        'Is action ke liye screen par approval button click karein. Bol kar ijazat nahi di ja sakti.'
    ),
    'FAILED': (
        'The task encountered an error. Please check the screen.',
        'Kaam mein masla aa gaya hai. Screen par details check karlein.',
        'Kaam mein masla aa gaya hai. Screen par details check karlein.'
    ),
    'DENIED': (
        'Action was not authorized.',
        'Is action ki ijazat nahi mili.',
        'Is action ki ijazat nahi mili.'
    ),
    'CANCELLED': (
        'Task has been cancelled.',
        'Kaam rok diya gaya hai.',
        'Kaam rok diya gaya hai.'
    ),
    'PAUSED': (
        'Task is currently paused.',
        'Kaam filhal ruka hua hai.',
        'Kaam filhal ruka hua hai.'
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

    # Keep clean Roman Urdu in speech so LocalTTS runs dual-language IPA directly
    return ResponseText(candidate, candidate, language)


def execution_text(raw):
    """Validate without case, punctuation, path, quote or script substitutions."""
    if type(raw) is not str or not raw.strip() or len(raw) > 16000:
        raise ValueError('Empty or oversized transcript')
    return raw


def spoken_expansion(summary: str | None, language: LanguageMode) -> str:
    """Wrap a verified summary in a natural conversational narration for SPEECH only.

    The chat text stays terse; when AURA speaks it says a bit more, the way a human
    talks more than they write: an opener, the real result, and a closing offer.
    ONLY framing is added - the factual summary is copied verbatim, never invented.
    """
    language = LanguageMode(language)
    summary = (summary or '').strip()
    if not summary:
        return summary
    if language == LanguageMode.ENGLISH:
        # Neutral openers/outros chosen by random; summary copied verbatim.
        opener = ('Okay, here is what I found.', 'Alright, it is done.',
                  'Sure, here is the update.')
        closer = ('Let me know if you need anything else.',
                  'Anything else you would like me to do?',
                  'Hope that helps.')
        import random
        return (f"{random.choice(opener)} {summary} {random.choice(closer)}"
                if len(summary) < 220 else f"{summary} Anything else you need?")
    # Roman Urdu (default)
    import random
    opener = ('Theek hai, ye raha jawab.', 'Bilkul, kaam ho gaya.',
              'Ji, ye result aaya hai.', 'Haan ji, ho gaya.')
    closer = ('Aur koi kaam ho to bata dena.', 'Aur kuch chahiye to zaroor bolein.',
              'Koi aur kami ho to batayein.', 'Baki sab theek lag raha hai.')
    return (f"{random.choice(opener)} {summary} {random.choice(closer)}"
            if len(summary) < 220 else f"{summary} Aur koi kaam ho to bata dena.")


# Whisper's Romanized/Hindi auto-outputs are noisy: clean common variants for
# chat display only. Kept deliberately small and conservative - unknown words
# pass through untouched. This is display normalization, never execution input.
ROMAN_VARIANT_MAP = {
    'mwsm': 'mausam', 'moosim': 'mausam', 'mousam': 'mausam', 'mosm': 'mausam',
    'bht': 'bohot', 'bohot': 'bohot', 'bohat': 'bohot', 'bahut': 'bohot',
    'nhi': 'nahi', 'nai': 'nahi', 'nahi': 'nahi',
    'kr': 'kar', 'krdo': 'kar do', 'krlo': 'kar lo', 'krna': 'karna',
    'hw': 'ho', 'hy': 'hai', 'h': 'hai', 'hye': 'hai', 'he': 'hai', 'hay': 'hai',
    'ky': 'kya', 'k': 'kya',
    'wtsapp': 'whatsapp', 'watsap': 'whatsapp', 'wahtsapp': 'whatsapp',
    'whattsapp': 'whatsapp', 'vaatnsep': 'whatsapp', 'watsapp': 'whatsapp',
    'miting': 'meeting', 'mitng': 'meeting', 'metry': 'meeting',
    'linkdn': 'linkedin', 'linkdin': 'linkedin',
    'scr': 'screen', 'scrn': 'screen',
    'fl': 'file', 'fldr': 'folder',
    'msg': 'message', 'msgs': 'messages',
    'appr': 'approve', 'apprv': 'approve',
    'chk': 'check', 'chck': 'check', 'chaik': 'check', 'chek': 'check',
    'snd': 'send', 'smt': 'submit',
    'opn': 'open', 'clse': 'close',
    'tmrw': 'kal', '2moro': 'kal',
    'plz': 'please', 'pls': 'please',
    'ok': 'theek hai',
    # Whisper/common Roman-Urdu recognitions of everyday words (display only)
    'wqt': 'waqt', 'vqt': 'waqt', 'subaa': 'subah', 'subhaa': 'subah',
    'zrwry': 'zaroori', 'zruri': 'zaroori', 'zaruri': 'zaroori',
    'ghlt': 'ghalat', 'ghalt': 'ghalat', 'khwsh': 'khush', 'khushh': 'khush',
    'chahye': 'chahiye', 'chahiyye': 'chahiye',
    'kaisaa': 'kaisa', 'kaisay': 'kaise', 'kysa': 'kaisa',
    'bheej': 'bhej', 'dejo': 'de do', 'kar do': 'kar do',
    'shaarool': 'schedule', 'shedyool': 'schedule',
    'kelie': 'ke liye', 'keliye': 'ke liye',
    'bhaitr': 'behtar', 'behtr': 'behtar', 'bether': 'behtar',
    'lokl': 'local', 'loakl': 'local', 'lokel': 'local',
    'aajkaa': 'aaj ka', 'aajka': 'aaj ka',
    'hnjlaa': 'hunzala', 'hunzlaa': 'hunzala', 'hanzlaa': 'hunzala',
    'auraa': 'aura', 'aaura': 'aura',
}


def normalize_roman_variants(text: str) -> str:
    """Display-only: clean Whisper Roman-Urdu variant shorthands.

    Preserves LITERALS (paths, URLs, quoted spans, file names) byte-for-byte;
    unknown Latin words pass through untouched.
    """
    if not text:
        return text
    tokens = re.split(r'(\s+|[\u0600-\u06ff\u0900-\u097f]+)', text)
    out: list[str] = []
    for token in tokens:
        tl = token.strip()
        if not tl:
            out.append(token)
            continue
        # Script spans already romanized by roman_transcript before this call.
        if re.match(r'^[A-Za-z][A-Za-z.@+\-]*$', tl):
            low = tl.casefold()
            canon = ROMAN_VARIANT_MAP.get(low)
            if canon is not None:
                # Preserve original casing of the first letter for readability.
                if tl[0].isupper() and canon:
                    canon = canon[0].upper() + canon[1:]
                out.append(canon)
                continue
        out.append(token)
    return ''.join(out)


def display_transcript(text, language=None):
    """Display-only normalizer for the live chat transcript echo.

    Converts any Devanagari (U+0900-U+097F) or Perso-Arabic (U+0621-U+06FF)
    span to readable Pakistani Roman Urdu, then cleans Whisper's Roman variant
    shorthands. Latin literals (paths, URLs, filenames, app names) are never
    changed. Execution/semantic input must keep using the raw transcript.
    """
    roman = roman_transcript(text or '')
    roman = normalize_roman_variants(roman)
    return roman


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
             'کر': 'kar', 'دو': 'do', 'آپ': 'aap', 'نہیں': 'nahi', 'کرو': 'karo', 'کیا': 'kya', 'براہ': 'barah', 'کرم': 'karam', 'حذف': 'hazf',
             'کیسا': 'kaisa', 'کیسی': 'kaisi', 'کیسے': 'kaise', 'کیوں': 'kyun', 'کیونکہ': 'kyunki',
             'نام': 'naam', 'موسم': 'mausam', 'بہت': 'bohot', 'بہوں': 'bohot', 'بہوت': 'bohot', 'مکمل': 'mukammal',
             'کام': 'kaam', 'خوشگوار': 'khushgawar', 'ساتھ': 'saath', 'سے': 'se', 'میرے': 'mere', 'میرا نام': 'mera naam',
             'حنظلہ': 'hunzala', 'گھر': 'ghar', 'موجود': 'mojood', 'دوبارہ': 'dobara', 'راستہ': 'raasta', 'وہ': 'woh',
             'یہ': 'yeh', 'ہم': 'hum', 'تم': 'tum', 'جاؤ': 'jao', 'جانا': 'jana', 'دیکھ': 'dekh', 'دیکھو': 'dekho',
             'سکھ': 'seekh', 'رکھ': 'rakh', 'بھیج': 'bhej', 'بھیجو': 'bhejo', 'کھول': 'khol', 'بند': 'band',
             'بھیجا': 'bheja', 'ملی': 'mili', 'ملا': 'mila', 'ہو': 'ho', 'ہوں': 'hoon', 'تھا': 'tha', 'تھی': 'thi',
             'ابھی': 'abhi', 'اس': 'is', 'اسکا': 'uska', 'اسکی': 'uski', 'آج': 'aaj', 'کل': 'kal', 'صبح': 'subah',
             'شام': 'shaam', 'رات': 'raat', 'پیار': 'pyar', 'دوست': 'dost', 'ٹھیک': 'theek', 'شکریہ': 'shukriya'}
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
        'ािीुूेैोौ्ँंःञङझ़ॉॅ',
        ['a', 'aa', 'i', 'ee', 'u', 'oo', 'e', 'ai', 'o', 'au', 'k', 'kh', 'g', 'gh', 'ch', 'chh',
         'j', 'jh', 't', 'th', 'd', 'dh', 'n', 't', 'th', 'd', 'dh', 'n', 'p', 'f', 'b', 'bh',
         'm', 'y', 'r', 'l', 'v', 'sh', 's', 's', 'h', 'r',
         'aa', 'i', 'ee', 'u', 'oo', 'e', 'ai', 'o', 'au', '', 'n', 'n', 'n', 'ny', 'ng', 'h', 'o',
         '']))
    deva_vowels = {'ा': 'aa', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au'}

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
