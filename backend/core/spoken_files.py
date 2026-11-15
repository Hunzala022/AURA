"""Exact spoken file syntax. Match a trusted stem and all extension letters."""
import re
from pathlib import PureWindowsPath

LETTERS = {
    'c': 'سی', 's': 'ایس', 'v': 'وی', 't': 'ٹی', 'x': 'ایکس',
    'p': 'پی', 'd': 'ڈی', 'f': 'ایف', 'z': 'زیڈ', 'i': 'آئی',
}

def spoken_filename_pattern(value):
    name = PureWindowsPath(value).name
    stem, dot, ext = name.rpartition('.')
    if not dot or not stem or not re.fullmatch(r'[A-Za-z]{1,8}', ext):
        return None
    spellings = [re.escape(ext), r'\s+'.join(map(re.escape, ext))]
    if all(letter in LETTERS for letter in ext.lower()):
        spellings.append(r'\s+'.join(LETTERS[letter] for letter in ext.lower()))
    return re.compile(r'(?<![\w./\\])' + re.escape(stem) +
                      r'\s+(?:dot|ڈاٹ)\s+(?:' + '|'.join(spellings) +
                      r')(?![\w/\\])', re.I)

def spoken_file_matches(text, context):
    protected = list(re.finditer(r'"[^"\n]*"|[^ \n]*://\S+|\x60[^\x60\n]*\x60', text))
    for candidate in context.candidates:
        if candidate.kind != 'file':
            continue
        pattern = spoken_filename_pattern(candidate.value)
        if pattern:
            for match in pattern.finditer(text):
                if not any(p.start() < match.end() and match.start() < p.end() for p in protected):
                    yield candidate, match

def has_uncaptured_extension(text,end):
    """A bare stem cannot ground a name when an explicit extension follows."""
    return bool(re.match(r'\s+(?:dot|ڈاٹ)(?!\w)',text[end:],re.I))
