"""Presentation-only language policy. Execution text is never translated here."""
from dataclasses import dataclass
import re
from core.application_contracts import LanguageMode

LITERALS=re.compile(r'```[\s\S]*?```|`[^`]*`|"[^"\n]*"|\x27[^\x27\n]*\x27|https?://\S+|[A-Za-z]:[\\/][^\s]*|\b[\w.-]+\.(?:txt|pdf|docx|py|json|csv|exe)\b|\b[0-9a-fA-F]{16,}\b')
URDU_WORDS={'karo','karein','karain','hai','hain','mujhe','mera','meri','aap','yeh','ye','mein','ka','ki','ko','kholo','banao','parho','batao','nahi','theek','jawab','urdu','roman','zara'}
ENGLISH_WORDS={'please','open','create','read','file','folder','show','find','what','where','the','this','my','is','write','tell','document','hello','thanks'}


@dataclass(frozen=True)
class LanguageDecision:
    language: LanguageMode
    reason: str
    preserve_source: str | None=None


class LanguageResolver:
    def resolve(self,text,mode=LanguageMode.AUTO,*,detected=None,recent=None,habit=None,source=None):
        mode=LanguageMode(mode)
        # Quoted content is data, not an instruction to change the interface language.
        plain=LITERALS.sub(' ',text).casefold()
        if re.search(r'(?:respond|reply|answer|speak)\s+(?:to me\s+)?in\s+(?:roman\s+)?urdu|(?:roman\s+)?urdu\s+(?:mein|me)\s+(?:jawab|bolo)|اردو میں (?:جواب|بول)',plain):
            chosen=LanguageMode.ROMAN_URDU;reason='current_explicit_instruction'
        elif re.search(r'(?:respond|reply|answer|speak)\s+(?:to me\s+)?in\s+english|english\s+(?:mein|me)\s+(?:jawab|bolo)|انگریزی میں (?:جواب|بول)',plain):
            chosen=LanguageMode.ENGLISH;reason='current_explicit_instruction'
        elif mode!=LanguageMode.AUTO:chosen=mode;reason='explicit_setting'
        else:
            words=set(re.findall(r'[a-z]+',plain))
            urdu=len(re.findall(r'[\u0600-\u06ff]',plain))
            u=len(words & URDU_WORDS);e=len(words & ENGLISH_WORDS)
            if urdu>=2 or (u>=2 and u>=e) or detected=='ur':chosen=LanguageMode.ROMAN_URDU;reason='current_utterance'
            elif e>=2 or (detected=='en' and len(words)>=3):chosen=LanguageMode.ENGLISH;reason='current_utterance'
            elif recent in ('english','roman_urdu'):chosen=LanguageMode(recent);reason='recent_conversation'
            elif habit in ('english','roman_urdu'):chosen=LanguageMode(habit);reason='persistent_preference'
            elif source in ('en','ur'):chosen=LanguageMode.ENGLISH if source=='en' else LanguageMode.ROMAN_URDU;reason='source_language'
            else:chosen=LanguageMode.ENGLISH;reason='default'
        return LanguageDecision(chosen,reason,source if source in ('en','ur') else None)


# Reviewed paired status messages avoid model-generated claims, secrets or invented success.
MESSAGES={
    'PROCESSING':('I am processing your request.','Main aap ki darkhwast par kaam kar raha hoon.','میں آپ کی درخواست پر کام کر رہا ہوں۔'),
    'COMPLETED':('Your task completed successfully.','Aap ka kaam kamyabi se mukammal ho gaya.','آپ کا کام کامیابی سے مکمل ہو گیا۔'),
    'WAITING_FOR_APPROVAL':('This action needs explicit software approval. Speech cannot approve it.','Is kaam ke liye software mein wazeh ijazat dein. Bol kar ijazat nahi di ja sakti.','اس کام کے لیے سافٹ ویئر میں واضح اجازت دیں۔ بول کر اجازت نہیں دی جا سکتی۔'),
    'FAILED':('The task could not be completed. Please review its status.','Kaam mukammal nahi ho saka. Meherbani kar ke us ki halat dekhein.','کام مکمل نہیں ہو سکا۔ مہربانی کر کے اس کی حالت دیکھیں۔'),
    'DENIED':('The action was not authorized.','Is kaam ki ijazat nahi mili.','اس کام کی اجازت نہیں ملی۔'),
    'CANCELLED':('The task stopped at a safe checkpoint. Earlier completed actions may remain.','Kaam mehfooz marhalay par rok diya gaya. Pehle mukammal kaam baqi ho sakte hain.','کام محفوظ مرحلے پر روک دیا گیا۔ پہلے مکمل کام باقی ہو سکتے ہیں۔'),
    'PAUSED':('The task is paused.','Kaam filhal ruka hua hai.','کام فی الحال رکا ہوا ہے۔'),
}


@dataclass(frozen=True)
class ResponseText:
    visible: str
    speech: str
    language: LanguageMode


def status_response(state,language):
    values=MESSAGES.get(state,MESSAGES['PROCESSING'])
    language=LanguageMode(language)
    return ResponseText(values[0],values[0],language) if language==LanguageMode.ENGLISH else ResponseText(values[1],values[2],language)


def execution_text(raw):
    """Validate without case, punctuation, path, quote or script substitutions."""
    if type(raw) is not str or not raw.strip() or len(raw)>16000:raise ValueError('Empty or oversized transcript')
    return raw


def roman_transcript(text):
    """Display-only transliteration; preserve every Latin/literal byte.

    Urdu's unwritten vowels make deterministic transliteration approximate. This
    display is never substituted for raw semantic input or execution arguments.
    """
    words={'یہ':'yeh','ایک':'aik','ہے':'hai','ہیں':'hain','میں':'mein','میری':'meri','میرا':'mera',
           'فائل':'file','فولڈر':'folder','کھولو':'kholo','بناؤ':'banao','بنائیں':'banayein','پڑھو':'parho',
           'کو':'ko','کا':'ka','کی':'ki','کے':'ke','اور':'aur','مجھے':'mujhe','بتاؤ':'batao','کر':'kar','دو':'do',
           'آپ':'aap','نہیں':'nahi','کرو':'karo','کیا':'kya','براہ':'barah','کرم':'karam','حذف':'hazf'}
    chars=dict(zip('اآبپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھءیئے',
                   ['a','aa','b','p','t','t','s','j','ch','h','kh','d','d','z','r','r','z','zh','s','sh','s','z','t','z','a','gh','f','q','k','g','l','m','n','n','w','h','h','','y','y','e']))
    def convert(match):
        word=match.group()
        return words.get(word,''.join(chars.get(c,c) for c in word))
    result=[];last=0
    for literal in LITERALS.finditer(text):
        result.append(re.sub(r'[\u0621-\u06ff]+',convert,text[last:literal.start()]))
        result.append(literal.group());last=literal.end()
    result.append(re.sub(r'[\u0621-\u06ff]+',convert,text[last:]))
    return ''.join(result)
