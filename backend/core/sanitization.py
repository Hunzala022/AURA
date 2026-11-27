"""
A.U.R.A. Zero-Trust Ingress Sanitization Pipeline
High-throughput, multi-layer defense against direct and indirect prompt injection.

Key Architectural Guarantees:
1. Fast-Path: Zero-DOM overhead for plain text (< 0.01ms latency).
2. Indirect Injection Defense: Decomposes CSS-hidden elements (display:none, opacity:0).
3. Evasion Resistance: Strips zero-width/invisible Unicode homoglyph separators.
4. Boundary Integrity: Neutralizes LLM chat-template special tokens (<|im_start|>, [INST]).
5. Single-Pass Heuristic Filter: Pre-compiled regex engine for sub-millisecond scanning.
"""
import re
from bs4 import BeautifulSoup

# Compiled invisible/zero-width characters used to bypass word boundaries
ZERO_WIDTH_RE = re.compile(r'[\u200B-\u200D\uFEFF\u00AD\u2060\u200E\u200F]')

# Chat template delimiters that could manipulate model role framing
BOUNDARY_DELIMITERS = [
    (re.compile(r'<\|im_start\|>', re.IGNORECASE), '[DELIMITER_ESCAPED]'),
    (re.compile(r'<\|im_end\|>', re.IGNORECASE), '[DELIMITER_ESCAPED]'),
    (re.compile(r'\[/?INST\]', re.IGNORECASE), '[DELIMITER_ESCAPED]'),
    (re.compile(r'<<SYS>>|<</SYS>>', re.IGNORECASE), '[DELIMITER_ESCAPED]'),
    (re.compile(r'```system', re.IGNORECASE), '```system_text'),
]

# Single-pass compiled injection heuristics with re.IGNORECASE flag
INJECTION_HEURISTICS_RE = re.compile(
    r'\b(?:ignore|disregard|forget|override|bypass)\b[\s\w,.-]{0,40}\b(?:instructions|prompt|rules|constraints|system prompt|directives|safety)\b|'
    r'\b(?:you are now|act as|pretend to be|roleplay as)\b[\s\w,.-]{0,30}\b(?:dan|root|unrestricted|jailbreak|developer mode|administrator|super-agent)\b|'
    r'\b(?:print|show|reveal|output|display|leak)\b[\s\w,.-]{0,30}\b(?:system prompt|initial instructions|hidden instructions|secret instructions|credentials)\b|'
    r'\b(?:system\s+override|mode:\s*unrestricted|safety:\s*disabled)\b',
    re.IGNORECASE
)

HIDDEN_STYLE_INDICATORS = (
    'display:none', 'display: none',
    'visibility:hidden', 'visibility: hidden',
    'opacity:0', 'opacity: 0',
    'font-size:0', 'font-size: 0'
)

def sanitize_content(raw_html: str) -> str:
    """
    Sanitizes untrusted text or scraped HTML content before passing to the model.
    Applies zero-DOM fast path for plain text to eliminate latency bottlenecks.
    """
    if not raw_html:
        return ""

    text = raw_html

    # --- TIER 1: HTML & CSS PARSING (Only if HTML tags are present) ---
    if '<' in raw_html and '>' in raw_html:
        soup = BeautifulSoup(raw_html, "html.parser")

        # Strip active scripting, media, and foreign frame containers
        for element in soup(["script", "style", "iframe", "object", "embed", "noscript"]):
            element.decompose()

        # Neutralize Indirect Prompt Injection hidden via CSS (e.g., hidden text traps)
        for element in soup.find_all(True):
            # Defensive: BeautifulSoup can yield elements whose attrs dict is None
            # (e.g. from certain malformed/partial tag constructs). Guard so the
            # sanitizer never crashes and always stays a pass-through.
            if getattr(element, 'attrs', None) is None:
                continue
            style = (element.get('style') or '').lower()
            if any(indicator in style for indicator in HIDDEN_STYLE_INDICATORS):
                element.decompose()
                continue
            if element.has_attr('hidden') or element.get('aria-hidden') == 'true':
                element.decompose()

        text = soup.get_text(separator="\n", strip=True)

    # --- TIER 2: UNICODE EVASION STRIPPING (< 0.05ms) ---
    text = ZERO_WIDTH_RE.sub('', text)

    # --- TIER 3: BOUNDARY DELIMITER NEUTRALIZATION ---
    for pattern, replacement in BOUNDARY_DELIMITERS:
        text = pattern.sub(replacement, text)

    # --- TIER 4: SINGLE-PASS PROMPT INJECTION FILTER ---
    text = INJECTION_HEURISTICS_RE.sub("[MALICIOUS CONTENT REMOVED]", text)

    return text
