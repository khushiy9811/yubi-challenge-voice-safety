"""Light, deterministic text normalisation.

Keep this reversible in spirit: we lowercase, fold unicode, collapse
whitespace, drop a small set of fillers, and join single-letter ASR spellings
("a a d h a a r" -> "aadhaar"). We do *not* stem or paraphrase; detectors rely
on the surface form.
"""

from __future__ import annotations

import re
import unicodedata

# Fillers that ASR commonly inserts and that never carry policy meaning.
_FILLERS = {"um", "umm", "uh", "uhh", "hmm", "haan", "haa", "actually", "like", "you know"}

_WS = re.compile(r"\s+")
# A run of 3+ single letters separated by spaces -> a spelled-out word.
_SPELLED = re.compile(r"\b(?:[a-z] ){2,}[a-z]\b")


def _join_spelled(match: re.Match[str]) -> str:
    return match.group(0).replace(" ", "")


def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.lower()
    # Join spelled-out letter runs before we touch word boundaries.
    text = _SPELLED.sub(_join_spelled, text)
    tokens = _WS.sub(" ", text).strip().split(" ")
    kept = [t for t in tokens if t and t not in _FILLERS]
    return " ".join(kept)
