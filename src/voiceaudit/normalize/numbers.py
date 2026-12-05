"""Parse Indian-style spoken and written numbers into values, with spans.

Handles: ``45,231.50``, ``45k``, ``4.5 lakh``, ``forty five thousand two
hundred``, ``paintalis hazaar`` (45000), and spelled digit runs like
``one two three four`` (for account/Aadhaar numbers spoken as digits).

The maps are deliberately curated rather than exhaustive; unknown words simply
break a number group, which is the safe behaviour (no false amount).
"""

from __future__ import annotations

import re

# Single values 0-90. English plus a curated Hinglish subset.
_SMALL: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
    "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90,
    # Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "bees": 20, "pachees": 25, "pachaas": 50, "pachas": 50, "paintalis": 45,
    "chalis": 40, "saath": 60,
}

# Multipliers. 100 is special (multiplies the running group); the rest add.
_SCALES: dict[str, int] = {
    "hundred": 100, "sau": 100,
    "thousand": 1000, "hazaar": 1000, "hazar": 1000, "k": 1000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
    "crore": 10_000_000, "crores": 10_000_000, "karod": 10_000_000, "cr": 10_000_000,
    "million": 1_000_000, "millions": 1_000_000,
}

_CONNECTORS = {"and", "point", "rupees", "rupee", "rupaye", "rs", "inr", "only"}

_DIGIT_WORDS: dict[str, int] = {
    "zero": 0, "oh": 0, "o": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9,
}

# A literal number, optionally with a trailing scale suffix glued on (45k, 2cr).
_LITERAL = re.compile(
    r"^(?P<num>\d[\d,]*(?:\.\d+)?)(?P<suffix>k|cr|lakh|lakhs|lac|lacs|crore|crores|hazaar|thousand)?$"
)
# Tokeniser that keeps byte offsets. Currency marks are their own tokens.
_TOKEN = re.compile(r"₹|[^\s]+")
_STRIP = "₹.,:;!?)(\"'"


def _clean(tok: str) -> str:
    return tok.strip(_STRIP)


def _atoms(tokens: list[str]) -> list[tuple[str, float]] | None:
    """Turn a contiguous token group into (kind, value) atoms, or None if none
    of the tokens is number-ish."""
    atoms: list[tuple[str, float]] = []
    seen = False
    for tok in tokens:
        c = _clean(tok)
        if not c or c in _CONNECTORS or c == "₹":
            continue
        m = _LITERAL.match(c)
        if m:
            atoms.append(("num", float(m.group("num").replace(",", ""))))
            if m.group("suffix"):
                atoms.append(("scale", float(_SCALES[m.group("suffix")])))
            seen = True
        elif c in _SMALL:
            atoms.append(("small", float(_SMALL[c])))
            seen = True
        elif c in _SCALES:
            atoms.append(("scale", float(_SCALES[c])))
            seen = True
        else:
            return None
    return atoms if seen else None


def _accumulate(atoms: list[tuple[str, float]]) -> float:
    result = 0.0
    current = 0.0
    for kind, v in atoms:
        if kind in ("num", "small"):
            current += v
        elif v == 100.0:  # "hundred" multiplies the running group
            current = (current or 1.0) * 100.0
        else:  # thousand / lakh / crore flush the group
            result += (current or 1.0) * v
            current = 0.0
    return result + current


def words_to_number(phrase: str) -> float | None:
    """Parse a whole phrase that is expected to be one number expression."""
    phrase = phrase.lower().replace("-", " ")
    atoms = _atoms(phrase.split())
    if atoms is None:
        return None
    return _accumulate(atoms)


def _iter_tokens(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0), m.start(), m.end()) for m in _TOKEN.finditer(text.lower())]


def find_amounts(text: str) -> list[tuple[float, int, int]]:
    """Find monetary / numeric amount expressions and their character spans."""
    toks = _iter_tokens(text)
    out: list[tuple[float, int, int]] = []
    i = 0
    n = len(toks)
    while i < n:
        c = _clean(toks[i][0])
        is_num = bool(_LITERAL.match(c)) or c in _SMALL or c in _SCALES
        if not is_num:
            i += 1
            continue
        j = i
        group: list[str] = []
        start = toks[i][1]
        end = toks[i][2]
        while j < n:
            cj = _clean(toks[j][0])
            if _LITERAL.match(cj) or cj in _SMALL or cj in _SCALES or cj in _CONNECTORS or toks[j][0] == "₹":
                group.append(toks[j][0])
                end = toks[j][2]
                j += 1
            else:
                break
        atoms = _atoms(group)
        if atoms is not None:
            out.append((_accumulate(atoms), start, end))
        i = j if j > i else i + 1
    return out


def digit_runs(text: str, min_len: int = 4) -> list[tuple[str, int, int]]:
    """Find runs of spoken single digits (words or lone digits) of length
    >= ``min_len`` and return the joined digit string with its span. Used to
    catch account / Aadhaar / card numbers dictated digit by digit."""
    toks = _iter_tokens(text)
    out: list[tuple[str, int, int]] = []
    i = 0
    n = len(toks)
    while i < n:
        digits: list[str] = []
        start = toks[i][1]
        end = toks[i][2]
        j = i
        while j < n:
            c = _clean(toks[j][0])
            if c in _DIGIT_WORDS:
                digits.append(str(_DIGIT_WORDS[c]))
            elif c.isdigit() and len(c) <= 2:
                digits.append(c)
            else:
                break
            end = toks[j][2]
            j += 1
        if len(digits) >= min_len:
            out.append(("".join(digits), start, end))
        i = j if j > i else i + 1
    return out
