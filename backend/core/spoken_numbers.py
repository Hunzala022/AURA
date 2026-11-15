"""Bounded English and Urdu number grammar; never guesses acoustically missing digits."""
import re
ONES=('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen').split()
TENS=('twenty thirty forty fifty sixty seventy eighty ninety').split()
# Only exact forms are recognized. Outside this bounded vocabulary the field stays unresolved.
URDU = dict(zip("صفر ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس بیس".split(), range(21)))
URDU.update({'اکیس':21,'تیس':30,'چالیس':40,'پچاس':50,'ساٹھ':60,'ستر':70,'اسی':80,'نوے':90,'ننانوے':99,
             'ون':1,'تھرٹین':13,'نائنٹی نائن':99,'ek':1,'do':2,'teen':3,'terah':13,'bees':20})
FILLERS = frozenset({'oh', 'ah', 'um', 'uh', 'اوہ', 'آہ', 'او'})

def strip_fillers(text):
    words = text.strip().split()
    while words and words[0].casefold() in FILLERS:
        words.pop(0)
    while words and words[-1].casefold() in FILLERS:
        words.pop()
    return ' '.join(words)

def parse_spoken_integer(text):
    import unicodedata
    if not isinstance(text, str):
        return None
    cleaned = strip_fillers(text.strip().rstrip('.?!؟').strip()).casefold()
    if not cleaned:
        return None
    if cleaned in URDU:
        return str(URDU[cleaned])
    if cleaned.isdecimal() and len(cleaned) <= 6:
        return ''.join(str(unicodedata.decimal(c)) for c in cleaned)
    words = re.sub(r'[- ]+', ' ', cleaned).split()
    if len(words) == 1 and words[0] in ONES:
        return str(ONES.index(words[0]))
    if 1 <= len(words) <= 2 and words[0] in TENS:
        base = (TENS.index(words[0]) + 2) * 10
        if len(words) == 1:
            return str(base)
        if words[1] in ONES[1:10]:
            return str(base + ONES.index(words[1]))
    return None
PATTERN=r'(?:'+ '|'.join(TENS)+r')(?:[ -](?:'+ '|'.join(ONES[1:10])+r'))?|(?:'+ '|'.join(reversed(ONES))+r')'

PATTERN += '|(?:'+ '|'.join(re.escape(w) for w in sorted(URDU,key=len,reverse=True))+')'
LINE_NUMBER = re.compile(r'(?<!\w)(?:(?:oh|ah|um|uh|اوہ|آہ|او)\s+)?(?:line|lines|row|page|سطر|لائن|صفحہ)\s+('+PATTERN+r'|\d{1,6})(?![\w-])',re.I)
