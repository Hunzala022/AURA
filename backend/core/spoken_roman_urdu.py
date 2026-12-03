"""
Spoken Roman Urdu & Multilingual Voice Bridge for AURA Stage 3.
Provides bidirectional Roman Urdu <-> Urdu phonetic script conversion,
number expansion, and language classification for speech synthesis.

Phase 1C: expanded lexicon + homograph disambiguation so mixed Roman Urdu /
English technical speech flows through ONE native Piper ur_PK voice (no jarring
mid-sentence timbre switch). English technical spans (app names, UI terms) are
mapped to phonetic Urdu spellings so Piper pronounces them naturally.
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
    'lakh': 'لاکھ', 'crore': 'کروڑ', 'karod': 'کروڑ',
    'adha': 'آدھا', 'poua': 'پاؤ', 'pav': 'پاؤ',
    'ikais': 'اکیس', 'ikki': 'اکیس', '21': 'اکیس',
    'bais': 'بائیس', '22': 'بائیس',
    'teis': 'تئیس', '23': 'تئیس',
    'chaubis': 'چوبیس', '24': 'چوبیس',
    'pachis': 'پچیس', '25': 'پچیس',
    'chabbis': 'چھببیس', '26': 'چھببیس',
    'sattais': 'ستائیس', '27': 'ستائیس',
    'athais': 'اٹھائیس', '28': 'اٹھائیس',
    'untis': 'انتیس', '29': 'انتیس',
    'ikhtees': 'اکتیس', '31': 'اکتیس',
    'batees': 'بتیس', '32': 'بتیس',
    'taintees': 'تینتیس', '33': 'تینتیس',
    'chauntees': 'چونتیس', '34': 'چونتیس',
    'paintis': 'پینتیس', '35': 'پینتیس',
    'chhatis': 'چھتیس', '36': 'چھتیس',
    'saintis': 'سینتیس', '37': 'سینتیس',
    'adthees': 'اڑتیس', '38': 'اڑتیس',
    'untalees': 'انتالیس', '39': 'انتالیس',
    'ikhtalis': 'اکتالیس', '41': 'اکتالیس',
    'bayalis': 'بیالیس', '42': 'بیالیس',
    'tantalis': 'تینتالیس', '43': 'تینتالیس',
    'chaualis': 'چوالیس', '44': 'چوالیس',
    'paintalis': 'پینتالیس', '45': 'پینتالیس',
    'chiyalis': 'چھیالیس', '46': 'چھیالیس',
    'saintalis': 'سینتالیس', '47': 'سینتالیس',
    'adhtalis': 'اڑتالیس', '48': 'اڑتالیس',
    'unchas': 'انچاس', '49': 'انچاس',
    'pachas': 'پچاس', '50': 'پچاس',
    'ikvan': 'اکاون', '51': 'اکاون',
    'bavan': 'باون', '52': 'باون',
    'tirpan': 'ترپن', '53': 'ترپن',
    'chauvan': 'چون', '54': 'چون',
    'pachpan': 'پچپن', '55': 'پچپن',
    'chappan': 'چھپن', '56': 'چھپن',
    'sattavan': 'ستاون', '57': 'ستاون',
    'atthavan': 'اٹھاون', '58': 'اٹھاون',
    'unsath': 'انسٹھ', '59': 'انسٹھ',
    'sath': 'ساٹھ', '60': 'ساٹھ',
    'iksath': 'اکسٹھ', '61': 'اکسٹھ',
    'baisath': 'باسٹھ', '62': 'باسٹھ',
    'tirsath': 'ترسٹھ', '63': 'ترسٹھ',
    'chausath': 'چونسٹھ', '64': 'چونسٹھ',
    'painsath': 'پینسٹھ', '65': 'پینسٹھ',
    'chiyasath': 'چھیاسٹھ', '66': 'چھیاسٹھ',
    'sarsath': 'سڑسٹھ', '67': 'سڑسٹھ',
    'adsath': 'اڑسٹھ', '68': 'اڑسٹھ',
    'unhattar': 'انہتر', '69': 'انہتر',
    'sattar': 'ستر', '70': 'ستر',
    'ikhattar': 'اکہتر', '71': 'اکہتر',
    'bahattar': 'بہتر', '72': 'بہتر',
    'tihattar': 'تہتر', '73': 'تہتر',
    'chauhattar': 'چوہتر', '74': 'چوہتر',
    'pachhattar': 'پچہتر', '75': 'پچہتر',
    'chihattar': 'چھہتر', '76': 'چھہتر',
    'sathattar': 'ستہتر', '77': 'ستہتر',
    'adhattar': 'اٹھہتر', '78': 'اٹھہتر',
    'unasi': 'اناسی', '79': 'اناسی',
    'assi': 'اسی', '80': 'اسی',
    'ikyasi': 'اکیاسی', '81': 'اکیاسی',
    'byasi': 'بیاسی', '82': 'بیاسی',
    'tirasi': 'تراسی', '83': 'تراسی',
    'chaurasi': 'چوراسی', '84': 'چوراسی',
    'pachasi': 'پچاسی', '85': 'پچاسی',
    'chiyasi': 'چھیاسی', '86': 'چھیاسی',
    'sattasi': 'ستاسی', '87': 'ستاسی',
    'atthasi': 'اٹھاسی', '88': 'اٹھاسی',
    'navasi': 'نواسی', '89': 'نواسی',
    'navve': 'نوے', 'nave': 'نوے', '90': 'نوے',
    'ikyanve': 'اکانوے', '91': 'اکانوے',
    'banve': 'بانوے', '92': 'بانوے',
    'tiranve': 'ترانوے', '93': 'ترانوے',
    'chauranve': 'چورانوے', '94': 'چورانوے',
    'pachanve': 'پچانوے', '95': 'پچانوے',
    'chiyanve': 'چھیانوے', '96': 'چھیانوے',
    'sattanve': 'ستانوے', '97': 'ستانوے',
    'atthanve': 'اٹھانوے', '98': 'اٹھانوے',
    'ninyanve': 'ننانوے', '99': 'ننانوے',

    # Politeness & Persona
    'sir': 'سر', 'janab': 'جناب', 'bhai': 'بھائی', 'sahab': 'صاحب',
    'jee': 'جی', 'ji': 'جی', 'haan': 'ہاں', 'han': 'ہاں',
    'theek': 'ٹھیک', 'sahi': 'صحیح', 'shukriya': 'شکریہ', 'meherbani': 'مہربانی',
    'maaf': 'معاف', 'kijiye': 'کیجیے', 'kijye': 'کیجیے', 'salam': 'سلام', 'salaam': 'سلام',
    'adaab': 'آداب', 'khuda': 'خدا', 'hafiz': 'حافظ',

    # Pronouns
    'main': 'میں', 'mein': 'میں', 'hum': 'ہم', 'aap': 'آپ', 'tum': 'تم',
    'woh': 'وہ', 'wo': 'وہ', 'yeh': 'یہ', 'ye': 'یہ', 'jo': 'جو', 'jis': 'جس', 'us': 'اس',
    'mera': 'میرا', 'meri': 'میری', 'mere': 'میرے',
    'hamara': 'ہمارا', 'hamari': 'ہماری', 'hamare': 'ہمارے',
    'aapka': 'آپ کا', 'aapki': 'آپ کی', 'aapke': 'آپ کے',
    'tumhara': 'تمہارا', 'tumhari': 'تمہاری', 'tumhare': 'تمہارے',
    'iska': 'اس کا', 'iski': 'اس کی', 'iske': 'اس کے',
    'unka': 'ان کا', 'unki': 'ان کی', 'unke': 'ان کے',
    'apna': 'اپنا', 'apni': 'اپنی', 'apne': 'اپنے',
    'kisi': 'کسی', 'kuch': 'کچھ', 'sab': 'سب', 'koi': 'کوئی',
    'mujhe': 'مجھے', 'mujh': 'مجھ', 'humein': 'ہمیں', 'humko': 'ہم کو',
    'tumhe': 'تمہیں', 'tumko': 'تم کو', 'unhe': 'انہیں', 'inhe': 'انہیں',
    'yehi': 'یہی', 'wahi': 'وہی', 'jahan': 'جہاں', 'yahan': 'یہاں', 'wahan': 'وہاں',

    # Interrogatives
    'kya': 'کیا', 'kyun': 'کیوں', 'kyu': 'کیوں', 'kaise': 'کیسے', 'kaisa': 'کیسا', 'kaisi': 'کیسی',
    'kab': 'کب', 'kahan': 'کہاں', 'kitna': 'کتنا', 'kitne': 'کتنے', 'kitni': 'کتنی',
    'kaun': 'کون', 'kis': 'کس', 'kisko': 'کس کو', 'kaunsa': 'کونسا', 'kitna': 'کتنا',
    'kyaa': 'کیا', 'kyunke': 'کیونکہ', 'kyunki': 'کیونکہ', 'kion': 'کیوں',

    # Verbs
    'samajh': 'سمجھ', 'samajhta': 'سمجھتا', 'samajhti': 'سمجھتی', 'samajhte': 'سمجھتے',
    'samjho': 'سمجھو', 'samjhao': 'سمجھاؤ', 'samajhna': 'سمجھنا', 'samajh gaya': 'سمجھ گیا',
    'bol': 'بول', 'bolna': 'بولنا', 'bolta': 'بولتا', 'bolti': 'بولتی', 'bolte': 'بولتے', 'bolo': 'بولو',
    'suno': 'سنو', 'sun': 'سن', 'sunao': 'سناؤ', 'sunte': 'سنتے', 'sunna': 'سننا',
    'sunata': 'سناتا', 'sunati': 'سناتی', 'sunate': 'سناتے',
    'batao': 'بتاؤ', 'bataiye': 'بتائیے', 'bata': 'بتا', 'batana': 'بتانا',
    'batata': 'بتاتا', 'batati': 'بتاتی', 'batate': 'بتاتے', 'bata dena': 'بتا دینا',
    'dekh': 'دیکھ', 'dekho': 'دیکھو', 'dekhein': 'دیکھیں', 'dekhna': 'دیکھنا',
    'dikhao': 'دکھاؤ', 'dikhayein': 'دکھائیں', 'dikha': 'دکھا',
    'karo': 'کرو', 'kar': 'کر', 'karna': 'کرنا', 'karein': 'کریں', 'karta': 'کرتا', 'karte': 'کرتے', 'karti': 'کرتی',
    'kardo': 'کر دو', 'kar do': 'کر دو', 'karlo': 'کر لو', 'kar le': 'کر لے', 'karo ge': 'کرو گے', 'karoge': 'کرو گے',
    'kijye': 'کیجیے', 'karega': 'کرے گا', 'karegi': 'کرے گی', 'karenge': 'کریں گے',
    'chalo': 'چلو', 'chal': 'چل', 'chalna': 'چلنا', 'chalao': 'چلاؤ', 'chalein': 'چلیں',
    'roko': 'روکو', 'rok': 'روک', 'rokna': 'روکنا',
    'rakho': 'رکھو', 'rakh': 'رکھ', 'rakhna': 'رکھنا', 'rakhdo': 'رکھ دو',
    'bhejo': 'بھیجو', 'bhej': 'بھیج', 'bhejna': 'بھیجنا', 'bhejdo': 'بھیج دو', 'bhej de': 'بھیج دے',
    'kholo': 'کھولو', 'khol': 'کھول', 'kholna': 'کھولنا', 'khulo': 'کھولو', 'kholo ge': 'کھولو گے',
    'padho': 'پڑھو', 'padh': 'پڑھ', 'padhna': 'پڑھنا', 'parho': 'پڑھو', 'parh': 'پڑھ', 'parhna': 'پڑھنا',
    'likho': 'لکھو', 'likh': 'لکھ', 'likhna': 'لکھنا', 'likhdo': 'لکھ دو',
    'seekhna': 'سیکھنا', 'seekho': 'سیکھو', 'seekh': 'سیکھ',
    'chahta': 'چاہتا', 'chahti': 'چاہتی', 'chahte': 'چاہتے', 'chahein': 'چاہیں', 'chaahu': 'چاہوں',
    'chahiye': 'چاہیے', 'chahye': 'چاہیے', 'chahie': 'چاہیے',
    'dhoondo': 'ڈھونڈو', 'dhundho': 'ڈھونڈو', 'dhoondh': 'ڈھونڈ', 'dhoondna': 'ڈھونڈنا',
    'nikalo': 'نکالو', 'nikal': 'نکال', 'nikalna': 'نکالنا', 'nikal kar': 'نکال کر',
    'hatao': 'ہٹاؤ', 'hata': 'ہٹا', 'hatana': 'ہٹانا', 'mita': 'مٹا', 'mitao': 'مٹاؤ',
    'jao': 'جاؤ', 'ja': 'جا', 'jana': 'جانا', 'jata': 'جاتا', 'jati': 'جاتی', 'jate': 'جاتے',
    'aao': 'آؤ', 'aana': 'آنا', 'ata': 'آتا', 'aati': 'آتی', 'aate': 'آتے', 'aaiye': 'آئیے',
    'ao': 'آؤ', 'aa': 'آ', 'aayega': 'آئے گا', 'aayegi': 'آئے گی', 'aayenge': 'آئیں گے',
    'raho': 'رہو', 'rah': 'رہ', 'rahna': 'رہنا', 'rhta': 'رہتا', 'rehta': 'رہتا',
    'khao': 'کھاؤ', 'kha': 'کھا', 'khana': 'کھانا', 'piyo': 'پیو', 'pi': 'پی', 'pina': 'پینا',
    'so': 'سو', 'sona': 'سونا', 'sota': 'سوتا',
    'bana': 'بنا', 'banao': 'بناؤ', 'banana': 'بنانا', 'banayein': 'بنائیں',
    'nach': 'ناچ', 'nachna': 'ناچنا', 'ga': 'گا', 'gao': 'گاؤ', 'gana': 'گانا',
    'awaaz': 'آواز', 'awaz': 'آواز', 'boliye': 'بولیے', 'bataie': 'بتائیے',

    # Auxiliaries
    'hai': 'ہے', 'hain': 'ہیں', 'ho': 'ہو', 'hoon': 'ہوں', 'hun': 'ہوں',
    'tha': 'تھا', 'thi': 'تھی', 'the': 'تھے', 'theen': 'تھیں',
    'hoga': 'ہوگا', 'hogi': 'ہوگی', 'honge': 'ہوں گے', 'hoga to': 'ہوگا',
    'raha': 'رہا', 'rahi': 'رہی', 'rahe': 'رہے',
    'sakta': 'سکتا', 'sakti': 'سکتی', 'sakte': 'سکتے', 'sakta hai': 'سکتا ہے', 'sakti hai': 'سکتی ہے',
    'chuka': 'چکا', 'chuki': 'چکی', 'chuke': 'چکے', 'liya': 'لیا', 'li': 'لی', 'liye': 'لیے',
    'diya': 'دیا', 'di': 'دی', 'diye': 'دیے', 'kiya': 'کیا', 'ki': 'کی', 'kiye': 'کیے',
    'gaya': 'گیا', 'gayi': 'گئی', 'gaye': 'گئے', 'gai': 'گئی',
    'raha hai': 'رہا ہے', 'rahi hai': 'رہی ہے',

    # Prepositions & Connectors
    'aur': 'اور', 'ya': 'یا', 'lekin': 'لیکن', 'magar': 'مگر', 'balkay': 'بلکہ',
    'se': 'سے', 'ko': 'کو', 'par': 'پر', 'pe': 'پہ', 'tak': 'تک', 'mein': 'میں',
    'saath': 'ساتھ', 'liye': 'لیے', 'andar': 'اندر', 'baahar': 'باہر', 'oopar': 'اوپر', 'neeche': 'نیچے',
    'age': 'آگے', 'peeche': 'پیچھے', 'paas': 'پاس', 'darmiyan': 'درمیان',
    'bina': 'بنا', 'baghair': 'بغیر', 'siwaye': 'سوائے', 'jab': 'جب', 'to': 'تو', 'phir': 'پھر',
    'warna': 'ورنہ', 'isliye': 'اس لیے', 'tab': 'تب', 'ke baad': 'کے بعد', 'ke pehle': 'سے پہلے',

    # Negations & Restrictions
    'nahi': 'نہیں', 'nahin': 'نہیں', 'nai': 'نہیں', 'mat': 'مت', 'na': 'نہ',
    'baghair': 'بغیر', 'bina': 'بنا', 'sirf': 'صرف', 'bas': 'بس', 'kabhi nahi': 'کبھی نہیں',

    # Adverbs & Modifiers
    'bilkul': 'بالکل', 'zaroor': 'ضرور', 'bohot': 'بہت', 'bahut': 'بہت', 'bohat': 'بہت', 'zyada': 'زیادہ', 'kam': 'کم', 'thoda': 'تھوڑا', 'thori': 'تھوڑی', 'zara': 'ذرا',
    'waise': 'ویسے', 'aise': 'ایسے', 'jaise': 'جیسے',
    'hamesha': 'ہمیشہ', 'kabhi': 'کبھی', 'roz': 'روز', 'har': 'ہر', 'din': 'دن',
    'aaj': 'آج', 'kal': 'کل', 'ab': 'اب', 'abhi': 'ابھی',
    'pehle': 'پہلے', 'baad': 'بعد', 'phir': 'پھر', 'abhi abhi': 'ابھی ابھی',
    'acha': 'اچھا', 'achi': 'اچھی', 'ache': 'اچھے', 'aacha': 'اچھا',
    'bada': 'بڑا', 'badi': 'بڑی', 'bade': 'بڑے',
    'khush': 'خوش', 'pareshaan': 'پریشان', 'aasan': 'آسان', 'mushkil': 'مشکل',
    'saaf': 'صاف', 'jaldi': 'جلدی', 'dheere': 'دھیرے', 'dheema': 'دھیما', 'tez': 'تیز',
    'natural': 'نیچرل', 'ready': 'تیار', 'online': 'آن لائن', 'offline': 'آف لائن',
    'sabse': 'سب سے', 'beshak': 'بیشک', 'shayad': 'شاید', 'tabiyat': 'طبیعت', 'fayda': 'فائدہ', 'nuksan': 'نقصان',

    # Nouns & Domain Terms
    'ginti': 'گنتی', 'awaaz': 'آواز', 'awaz': 'آواز', 'number': 'نمبر',
    'madad': 'مدد', 'sawal': 'سوال', 'jawab': 'جواب', 'kaam': 'کام', 'taiyaar': 'تیار', 'tayyar': 'تیار',
    'dimaag': 'دماغ', 'dimagh': 'دماغ', 'baat': 'بات', 'cheez': 'چیز', 'waqt': 'وقت',
    'line': 'لائن', 'file': 'فائل', 'files': 'فائلیں', 'folder': 'فولڈر', 'folders': 'فولڈرز', 'desktop': 'ڈیسک ٹاپ', 'downloads': 'ڈاؤنلوڈز',
    'zindagi': 'زندگی', 'dunya': 'دنیا', 'kamra': 'کمرہ', 'ghar': 'گھر', 'darwaza': 'دروازہ', 'gate': 'گیٹ',
    'mobile': 'موبائل', 'phone': 'فون', 'fone': 'فون', 'computer': 'کمپیوٹر', 'laptop': 'لیپ ٹاپ', 'keyboard': 'کی بورڈ',
    'battery': 'بیٹری', 'charge': 'چارج', 'volume': 'والیوم', 'wifi': 'وائی فائی', 'wi-fi': 'وائی فائی',
    'internet': 'انٹرنیٹ', 'network': 'نیٹ ورک', 'signal': 'سگنل', 'meeting': 'میٹنگ', 'schedule': 'شیڈول',
    'message': 'میسج', 'messages': 'میسجز', 'sms': 'ایس ایم ایس', 'call': 'کال', 'ring': 'رنگ',
    'email': 'ای میل', 'mail': 'میل', 'inbox': 'ان باکس', 'sent': 'سنٹ', 'draft': 'ڈرافٹ',
    'profile': 'پروفائل', 'account': 'اکاؤنٹ', 'password': 'پاس ورڈ', 'username': 'یوزر نیم', 'login': 'لاگ ان', 'logout': 'لاگ آؤٹ', 'sign in': 'سائن ان',
    'photo': 'فوٹو', 'photos': 'فوٹوز', 'picture': 'پکچر', 'video': 'ویڈیو', 'audio': 'آڈیو', 'song': 'گانا', 'music': 'میوزک',
    'document': 'ڈاکومنٹ', 'documents': 'ڈاکومنٹس', 'report': 'رپورٹ', 'page': 'صفحہ', 'pages': 'صفحات', 'article': 'آرٹیکل',
    'news': 'نیوز', 'weather': 'موسم', 'temperature': 'درجہ حرارت', 'rain': 'بارش', 'barish': 'بارش', 'sun': 'سورج',
    'time': 'وقت', 'ghanta': 'گھنٹہ', 'minute': 'منٹ', 'second': 'سیکنڈ', 'saal': 'سال', 'mahina': 'ماہ', 'hafte': 'ہفتہ',
    'shukar': 'شکر', 'qismat': 'قسمت', 'khusi': 'خوشی', 'gham': 'غم', 'pyar': 'پیار', 'dosti': 'دوستی', 'dost': 'دوست',
    'rishta': 'رشتہ', 'khana': 'کھانا', 'paani': 'پانی', 'chai': 'چائے', 'chaay': 'چائے', 'roti': 'روٹی',
    'kitab': 'کتاب', 'qalam': 'قلم', 'school': 'اسکول', 'college': 'کالج', 'university': 'یونیورسٹی', 'class': 'کلاس',
    'doctor': 'ڈاکٹر', 'dawa': 'دوا', 'dasht': 'دشت', 'sheher': 'شہر', 'gaon': 'گاؤں', 'rood': 'سڑک', 'sarak': 'سڑک',
    'market': 'مارکیٹ', 'dukaan': 'دکان', 'paise': 'پیسے', 'paisa': 'پیسہ', 'rupaya': 'روپیہ', 'taka': 'ٹکہ',
    'jama': 'جمع', 'ghata': 'گھٹا', 'faisla': 'فیصلہ', 'masla': 'مسئلہ', 'hal': 'حل', 'jawab': 'جواب',
    'safari': 'سفاری', 'gold': 'سونے', 'chandi': 'چاندی', 'zaat': 'ذات', 'ism': 'نام', 'naam': 'نام',
    'kitaab': 'کتاب', 'waada': 'وعدہ', 'wada': 'وعدہ', 'sach': 'سچ', 'jhut': 'جھوٹ', 'jhoot': 'جھوٹ',

    # Common Tech & UI Phonetic Spellings
    'meeting': 'میٹنگ', 'schedule': 'شیڈول', 'message': 'میسج', 'messages': 'میسجز',
    'chrome': 'کروم', 'browser': 'براؤزر', 'whatsapp': 'واٹس ایپ', 'whatsapp web': 'واٹس ایپ ویب',
    'instagram': 'انسٹاگرام', 'facebook': 'فیس بک', 'youtube': 'یوٹیوب', 'twitter': 'ٹوئٹر', 'x': 'ایکس',
    'linkedin': 'لنکڈ ان', 'gmail': 'جی میل', 'google': 'گوگل', 'maps': 'میپس', 'youtube': 'یوٹیوب',
    'github': 'گٹ ہب', 'stackoverflow': 'اسٹیک اوور فلو', 'reddit': 'ریڈٹ', 'snapchat': 'اسنیپ چیٹ', 'tiktok': 'ٹک ٹاک',
    'screen': 'اسکرین', 'button': 'بٹن', 'click': 'کلک', 'double click': 'ڈبل کلک', 'right click': 'رائٹ کلک',
    'approval': 'اپروول', 'approve': 'اپروو', 'approve kar do': 'اپروو کر دو', 'window': 'ونڈو', 'windows': 'ونڈوز',
    'settings': 'سیٹنگز', 'status': 'اسٹیٹس', 'check': 'چیک', 'open': 'اوپن', 'close': 'کلوز', 'cancel': 'کینسل',
    'ok': 'اوکے', 'okay': 'اوکے', 'yes': 'ہاں', 'no': 'نہیں', 'submit': 'سبمٹ', 'save': 'سیو', 'delete': 'ڈیلیٹ',
    'download': 'ڈاؤن لوڈ', 'uploads': 'اپ لوڈ', 'refresh': 'رفریش', 'reload': 'ری لوڈ', 'back': 'بیک', 'next': 'نیکسٹ',
    'search': 'سرچ', 'start': 'اسٹارٹ', 'stop': 'اسٹاپ', 'pause': 'پاز', 'play': 'پلے', 'record': 'ریکارڈ',
    'update': 'اپڈیٹ', 'updates': 'اپڈیٹس', 'error': 'ایرر', 'details': 'ڈیٹیلز', 'info': 'انفو', 'help': 'ہیلپ',
    'notification': 'نوٹیفکیشن', 'reminder': 'ریمائنڈر', 'alarm': 'الارم', 'timer': 'ٹائمر', 'stopwatch': 'اسٹاپ واچ',
    'voice': 'وائس', 'mic': 'مائیک', 'microphone': 'مائیکروفون', 'speaker': 'اسپیکر', 'headphone': 'ہیڈ فون', 'earphone': 'ایئر فون',
    'camera': 'کیمرہ', 'flash': 'فلیش', 'torch': 'ٹارچ', 'gps': 'جی پی ایس', 'bluetooth': 'بلیو ٹوتھ',
    'off': 'آف', 'on': 'آن', 'brightness': 'برائٹنس', 'theme': 'تھیم', 'mode': 'موڈ', 'dark': 'ڈارک', 'light': 'لائٹ',
    'password': 'پاس ورڈ', 'pin': 'پن', 'otp': 'او ٹی پی', 'verify': 'ورفائی', 'verified': 'ورفائیڈ',
    'video': 'ویڈیو', 'audio': 'آڈیو', 'document': 'ڈاکومنٹ', 'documents': 'ڈاکومنٹس', 'presentation': 'پریزنٹیشن',
    'spreadsheet': 'اسپریڈ شیٹ', 'pdf': 'پی ڈی ایف', 'zip': 'زپ', 'folder name': 'فولڈر کا نام', 'path': 'پاتھ',
    'browser': 'براؤزر', 'tab': 'ٹیب', 'tabs': 'ٹیبز', 'history': 'ہسٹری', 'bookmark': 'بک مارک', 'bookmarks': 'بک مارکس',
    'address': 'ایڈریس', 'url': 'یو آر ایل', 'link': 'لنک', 'links': 'لنکس', 'share': 'شئیر', 'forward': 'فارورڈ',
    'late': 'لیٹ', 'office': 'آفس', 'phone': 'فون', 'call': 'کال',
    'zaruri': 'ضروری', 'zaroori': 'ضروری', 'ijazat': 'اجازت', 'mehfooz': 'محفوظ',
    'alfaaz': 'الفاظ', 'faisla': 'فیصلہ', 'ghalat': 'غلط', 'kharab': 'خراب',
    'mukammal': 'مکمل', 'filhal': 'فی الحال', 'masla': 'مسئلہ', 'zindagi': 'زندگی',
    'khushgawar': 'خوشگوار', 'mausam': 'موسم', 'subah': 'صبح', 'shaam': 'شام', 'raat': 'رات',
    'results': 'نتائج', 'result': 'نتیجہ', 'success': 'کامیابی', 'kamyaab': 'کامیاب', 'failure': 'ناکامی',
}

# English tech words that follow the homograph 'main' -> treat as English "main"
_ENGLISH_TECH_NOUNS = {
    'file', 'folder', 'project', 'window', 'screen', 'profile', 'menu', 'page',
    'branch', 'view', 'app', 'mode', 'net', 'thread', 'task', 'account',
    'server', 'tab', 'list', 'heading', 'title', 'database', 'directory',
}

# Homographs: same Roman spelling, different Urdu reading depending on context.
# 'main' = میں (I) normally; English "main" (main file) = مین
_HOMOGRAPH_MAIN_ENGLISH = _ENGLISH_TECH_NOUNS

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


def _resolve_homographs(tokens: list[str]) -> list[str]:
    """Context-aware homograph resolution for Roman-Urdu pronunciation."""
    out = list(tokens)
    for i, tok in enumerate(out):
        tl = tok.lower().strip(' .,!?;:\'"()[]')
        if tl == 'main':
            # English "main" before a tech noun (main file) vs Urdu میں (I).
            nxt = None
            for j in range(i + 1, min(i + 3, len(out))):
                cand = out[j].lower().strip(' .,!?;:\'"()[]')
                if cand:
                    nxt = cand
                    break
            if nxt and nxt in _HOMOGRAPH_MAIN_ENGLISH:
                out[i] = 'مین'
        elif tl == 'par' and re.fullmatch(r'[A-Za-z]+', tok):
            # default پر (on) - English "par" is rare in this domain
            out[i] = 'پر'
        elif tl == 'is' and re.fullmatch(r'[A-Za-z]+', tok):
            # اس (this) - English copula "is" followed by English adjective is
            # rare in Roman-Urdu commands; default to اس.
            out[i] = 'اس'
    return out


def roman_to_urdu_script(text: str) -> str:
    """Convert Roman Urdu words and numbers into phonetic Urdu script for Piper TTS."""
    tokens = re.split(r'(\s+|[.,!?;:\'\"()\[\]]+)', text)
    tokens = _resolve_homographs(tokens)
    out = []
    for token in tokens:
        tl = token.lower().strip()
        if tl in ROMAN_TO_URDU_LEXICON:
            out.append(ROMAN_TO_URDU_LEXICON[tl])
        else:
            out.append(token)
    return ''.join(out)
