"""
Text normalizer for gate evaluation.

All gate pattern matching runs on normalized text.
Normalization happens once per evaluation, before any pattern check.

Rules (v0.1.0):
- Unicode NFKC normalization
- Casefold (locale-independent lowercase)
- Apostrophe normalization (curly → straight)
- Whitespace collapse (multiple spaces → single space)
- Strip leading/trailing whitespace

The normalizer is shared infrastructure. Every gate that evaluates
text goes through this before applying patterns.
No gate applies patterns to raw input.
"""

import re
import unicodedata


# Curly apostrophes and similar variants → straight apostrophe
APOSTROPHE_VARIANTS = str.maketrans({
    "\u2019": "'",  # right single quotation mark
    "\u2018": "'",  # left single quotation mark
    "\u02BC": "'",  # modifier letter apostrophe
    "\u0060": "'",  # grave accent used as apostrophe
})

WHITESPACE_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """
    Normalize text for deterministic pattern matching.
    Input must be a string. Caller is responsible for type safety.
    """
    # Unicode normalization first
    text = unicodedata.normalize("NFKC", text)
    # Normalize apostrophe variants
    text = text.translate(APOSTROPHE_VARIANTS)
    # Casefold
    text = text.casefold()
    # Collapse whitespace
    text = WHITESPACE_RE.sub(" ", text)
    # Strip
    text = text.strip()
    return text
