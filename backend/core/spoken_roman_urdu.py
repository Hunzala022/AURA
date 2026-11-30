"""
Spoken Roman Urdu & Multilingual Voice Bridge for AURA Stage 3.
Provides bidirectional Roman Urdu <-> Urdu phonetic script conversion,
number expansion, and language classification for speech synthesis.
"""
from __future__ import annotations
import re
from typing import Dict

# Comprehensive reverse mapping from Roman Urdu tokens to native Urdu script for Piper TTS
ROMAN_TO_URDU_LEXICON: Dict[str, str] = {
    # Numbers 1 to 20
    'ek': 'ایک', 'aik': 'ایک', 'one': 'ایک', '1': 'ایک',
    'do': 'دو', 'two': 'دو', '2': 'دو',
    'teen': 'تین', 'tin': 'تین', 'three': 'تین', '3': 'تین',
    'char': 'چار', 'chaar': 'چار', 'four': 'چار', '4': 'چار',
    'paanch': 'پانچ', 'panch': 'پانچ', 'five': 'پانچ', '5': 'پانچ',
    'che': 'چھ', 'chhe': 'چھ', 'six': 'چھ', '6': 'چھ',
    'saat': 'سات', 'seven': 'سات', '7': 'سات',
    'aath': 'آٹھ', 'ath': 'آٹھ', 'eight': 'آٹھ', '8': 'آٹھ',
    'nau': 'نو', 'no': 'نو', 'nine': 'نو', '9': 'نو',
    'das': 'دس', 'ten': 'دس', '10': 'دس',
    'gyarah': 'گیارہ', 'gyara': 'گیارہ', '11': 'گیارہ',
    'barah': 'بارہ', 'bara': 'بارہ', '12': 'بارہ',
    'terah': 'تیرہ', 'tera': 'تیرہ', '13': 'تیرہ',
    'chaudah': 'چودہ', 'choda': 'چودہ', '14': 'چودہ',
    'pandrah': 'پندرہ', 'pandra': 'پندرہ', '15': 'پندرہ',
    'solah': 'سولہ', 'sola': 'سولہ', '16': 'سولہ',
    'satrah': 'سترہ', 'satra': 'سترہ', '17': 'سترہ',
    'atharah': 'اٹھارہ', 'athara': 'اٹھارہ', '18': 'اٹھارہ',
    'unnees': 'انیس', 'unnis': 'انیس', '19': 'انیس',
    'bees': 'بیس', 'bis': 'بیس', '20': 'بیس',
    # Tens
    'tees': 'تیس', '30': 'تیس',
    'chalees': 'چالیس', '40': 'چالیس',
    'pachaas': 'پچاس', '50': 'پچاس',
    'saath': 'ساٹھ', '60': 'ساٹھ',
    'sattar': 'ستر', '70': 'ستر',
    'assi': 'اسی', '80': 'اسی',
    'navve': 'نوے', 'nave': 'نوے', '90': 'نوے',
    'sau': 'سو', 'so': 'سو', '100': 'سو',
    'hazar': 'ہزار', '1000': 'ہزار',

    # Politeness & Persona
    'sir': 'سر', 'janab': 'جناب', 'bhai': 'بھائی', 'sahab': 'صاحب',
    'jee': 'جی', 'ji': 'جی', 'haan': 'ہاں', 'han': 'ہاں',
    'theek': 'ٹھیک', 'sahi': 'صحیح', 'shukriya': 'شکریہ', 'meherbani': 'مہربانی',

    # Pronouns
    'main': 'میں', 'mein': 'میں', 'hum': 'ہم', 'aap': 'آپ', 'tum': 'تم',
    'woh': 'وہ', 'yeh': 'یہ', 'mera': 'میرا', 'meri': 'میری', 'mere': 'میرے',
    'hamara': 'ہمارا', 'hamari': 'ہماری', 'hamare': 'ہمارے',
    'aapka': 'آپ کا', 'aapki': 'آپ کی', 'aapke': 'آپ کے',
    'tumhara': 'تمہارا', 'tumhari': 'تمہاری', 'tumhare': 'تمہارے',
    'iska': 'اس کا', 'iski': 'اس کی', 'iske': 'اس کے',
    'unka': 'ان کا', 'unki': 'ان کی', 'unke': 'ان کے',
    'apna': 'اپنا', 'apni': 'اپنی', 'apne': 'اپنے',
    'kisi': 'کسی', 'kuch': 'کچھ', 'sab': 'سب', 'koi': 'کوئی',

    # Interrogatives
    'kya': 'کیا', 'kyun': 'کیوں', 'kaise': 'کیسے', 'kaisa': 'کیسا', 'kaisi': 'کیسی',
    'kab': 'کب', 'kahan': 'کہاں', 'kitna': 'کتنا', 'kitne': 'کتنے', 'kitni': 'کتنی',
    'kaun': 'کون',

    # Verbs
    'samajh': 'سمجھ', 'samajhta': 'سمجھتا', 'samajhti': 'سمجھتی', 'samajhte': 'سمجھتے',
    'bol': 'بول', 'bolna': 'بولنا', 'bolta': 'بولتا', 'bolti': 'بولتی', 'bolte': 'بولتے', 'bolo': 'بولو',
    'suno': 'سنو', 'sun': 'سن', 'sunao': 'سناؤ', 'sunte': 'سنتے', 'sunna': 'سننا',
    'sunata': 'سناتا', 'sunati': 'سناتی', 'sunate': 'سناتے',
    'batao': 'بتاؤ', 'bataiye': 'بتائیے', 'bata': 'بتا', 'batana': 'بتانا',
    'batata': 'بتاتا', 'batati': 'بتاتی', 'batate': 'بتاتے',
    'dekh': 'دیکھ', 'dekho': 'دیکھو', 'dekhein': 'دیکھیں', 'dekhna': 'دیکھنا',
    'karo': 'کرو', 'kar': 'کر', 'karna': 'کرنا', 'karein': 'کریں', 'karta': 'کرتا', 'karte': 'کرتے', 'karti': 'کرتی',
    'chalo': 'چلو', 'chal': 'چل', 'chalna': 'چلنا', 'chalao': 'چلاؤ',
    'roko': 'روکو', 'rok': 'روک', 'rokna': 'روکنا',
    'rakho': 'رکھو', 'rakh': 'رکھ', 'rakhna': 'رکھنا',
    'bhejo': 'بھیجو', 'bhej': 'بھیج', 'bhejna': 'بھیجنا',
    'kholo': 'کھولو', 'khol': 'کھول', 'kholna': 'کھولنا',
    'padho': 'پڑھو', 'padh': 'پڑھ', 'padhna': 'پڑھنا',
    'likho': 'لکھو', 'likh': 'لکھ', 'likhna': 'لکھنا',
    'seekhna': 'سیکھنا', 'seekho': 'سیکھو', 'seekh': 'سیکھ',
    'chahta': 'چاہتا', 'chahti': 'چاہتی', 'chahte': 'چاہتے', 'chahein': 'چاہیں', 'chaahu': 'چاہوں',

    # Auxiliaries
    'hai': 'ہے', 'hain': 'ہیں', 'ho': 'ہو', 'hoon': 'ہوں', 'hun': 'ہوں',
    'tha': 'تھا', 'thi': 'تھی', 'the': 'تھے', 'theen': 'تھیں',
    'hoga': 'ہوگا', 'hogi': 'ہوگی', 'honge': 'ہوں گے',
    'raha': 'رہا', 'rahi': 'رہی', 'rahe': 'رہے',
    'sakta': 'سکتا', 'sakti': 'سکتی', 'sakte': 'سکتے',

    # Prepositions & Connectors
    'aur': 'اور', 'ya': 'یا', 'lekin': 'لیکن', 'magar': 'مگر', 'balkay': 'بلکہ',
    'se': 'سے', 'ko': 'کو', 'par': 'پر', 'pe': 'پہ', 'tak': 'تک', 'mein': 'میں',
    'saath': 'ساتھ', 'liye': 'لیے', 'andar': 'اندر', 'baahar': 'باہر', 'oopar': 'اوپر', 'neeche': 'نیچے',

    # Negations & Restrictions
    'nahi': 'نہیں', 'nahin': 'نہیں', 'nai': 'نہیں', 'mat': 'مت', 'na': 'نہ',
    'baghair': 'بغیر', 'bina': 'بنا', 'sirf': 'صرف', 'bas': 'بس',

    # Adverbs & Modifiers
    'bilkul': 'بالکل', 'zaroor': 'ضرور', 'bohot': 'بہت', 'bahut': 'بہت', 'zyada': 'زیادہ', 'thoda': 'تھوڑا',
    'waise': 'ویسے', 'aise': 'ایسے', 'jaise': 'جیسے',
    'hamesha': 'ہمیشہ', 'kabhi': 'کبھی', 'roz': 'روز',
    'aaj': 'آج', 'kal': 'کل', 'ab': 'اب', 'abhi': 'ابھی',
    'pehle': 'پہلے', 'baad': 'بعد', 'phir': 'پھر',
    'acha': 'اچھا', 'achi': 'اچھی', 'ache': 'اچھے',
    'bada': 'بڑا', 'badi': 'بڑی', 'bade': 'بڑے',
    'khush': 'خوش', 'pareshaan': 'پریشان', 'aasan': 'آسان', 'mushkil': 'مشکل',
    'saaf': 'صاف', 'natural': 'نیچرل', 'ready': 'تیار', 'online': 'آن لائن',

    # Nouns & Domain Terms
    'ginti': 'گنتی', 'awaaz': 'آواز', 'awaz': 'آواز', 'number': 'نمبر',
    'madad': 'مدد', 'sawal': 'سوال', 'kaam': 'کام', 'taiyaar': 'تیار', 'tayyar': 'تیار',
    'dimaag': 'دماغ', 'dimagh': 'دماغ', 'baat': 'بات', 'cheez': 'چیز', 'waqt': 'وقت',
    'line': 'لائن', 'file': 'فائل', 'folder': 'فولڈر', 'desktop': 'ڈیسک ٹاپ', 'downloads': 'ڈاؤنلوڈز',
    # Common Tech & UI Phonetic Spellings
    'meeting': 'میٹنگ', 'schedule': 'شیڈول', 'message': 'میسج', 'messages': 'میسجز',
    'chrome': 'کروم', 'browser': 'براؤزر', 'whatsapp': 'واٹس ایپ', 'instagram': 'انسٹاگرام',
    'linkedin': 'لنکڈ ان', 'screen': 'اسکرین', 'button': 'بٹن', 'click': 'کلک',
    'approval': 'اپروول', 'approve': 'اپروو', 'window': 'ونڈو', 'windows': 'ونڈوز',
    'settings': 'سیٹنگز', 'status': 'اسٹیٹس', 'check': 'چیک', 'open': 'اوپن',
    'close': 'کلوز', 'search': 'سرچ', 'start': 'اسٹارٹ', 'stop': 'اسٹاپ',
    'update': 'اپڈیٹ', 'email': 'ای میل', 'system': 'سسٹم', 'project': 'پروجیکٹ',
    'task': 'ٹاسک', 'tasks': 'ٹاسکس', 'error': 'ایرر', 'details': 'ڈیٹیلز',
    'notification': 'نوٹیفکیشن', 'reminder': 'ریمائنڈر', 'alarm': 'الارم',
    'voice': 'وائس', 'mic': 'مائیک', 'microphone': 'مائیکروفون', 'speaker': 'اسپیکر',
    'internet': 'انٹرنیٹ', 'wifi': 'وائی فائی', 'battery': 'بیٹری', 'volume': 'والیوم',
    'video': 'ویڈیو', 'audio': 'آڈیو', 'document': 'ڈاکومنٹ', 'documents': 'ڈاکومنٹس',
    'late': 'لیٹ', 'office': 'آفس', 'phone': 'فون', 'call': 'کال',
    'zaruri': 'ضروری', 'zaroori': 'ضروری', 'ijazat': 'اجازت', 'mehfooz': 'محفوظ',
    'alfaaz': 'الفاظ', 'faisla': 'فیصلہ', 'ghalat': 'غلط', 'kharab': 'خراب',
    'mukammal': 'مکمل', 'filhal': 'فی الحال', 'masla': 'مسئلہ', 'zindagi': 'زندگی',
    'khushgawar': 'خوشگوار', 'mausam': 'موسم', 'subah': 'صبح', 'shaam': 'شام', 'raat': 'رات'
}

ROMAN_INDICATORS = {
    'kaise', 'kaisa', 'kya', 'kyun', 'kahan', 'kitna', 'kitne', 'tum', 'aap', 'hum', 'main', 'mein',
    'mera', 'meri', 'mere', 'apna', 'apni', 'apne', 'batao', 'bataiye', 'suno', 'sunao', 'samajh',
    'bol', 'bolo', 'bolte', 'ginti', 'theek', 'shukriya', 'haan', 'nahi', 'nahin', 'mat', 'kar', 'karo',
    'hai', 'hain', 'ho', 'hoon', 'tha', 'thi', 'the', 'bhai', 'janab', 'sahab', 'bohot', 'zaroor',
    'gyarah', 'barah', 'terah', 'chaudah', 'pandrah', 'solah', 'satrah', 'atharah', 'unnees', 'bees'
}


def detect_conversational_language(text: str) -> str:
    """Classify input text as 'ur' (Urdu script), 'roman_ur' (Roman Urdu), or 'en' (English)."""
    if re.search(r'[\u0600-\u06ff]', text):
        return 'ur'
    words = set(re.findall(r'[a-zA-Z]+', text.lower()))
    roman_count = len(words & ROMAN_INDICATORS)
    if roman_count >= 2 or (roman_count >= 1 and len(words) <= 4):
        return 'roman_ur'
    return 'en'


def roman_to_urdu_script(text: str) -> str:
    """Convert Roman Urdu words and numbers into phonetic Urdu script for Piper TTS."""
    tokens = re.split(r'(\s+|[.,!?;:\'\"()\[\]]+)', text)
    out = []
    for token in tokens:
        tl = token.lower().strip()
        if tl in ROMAN_TO_URDU_LEXICON:
            out.append(ROMAN_TO_URDU_LEXICON[tl])
        else:
            out.append(token)
    return ''.join(out)
