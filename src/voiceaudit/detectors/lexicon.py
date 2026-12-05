"""Tier-A lexicon / pattern detector.

Fuzzy phrase matching (rapidfuzz) tolerates ASR misspellings and small word
insertions. English plus romanised Hinglish. Negation and attribution are
applied by the caller for agent-conduct categories, which is the main source of
false positives (CLAUDE.md §5.3).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from rapidfuzz import fuzz

_WORD = re.compile(r"\S+")
# Default guarded threshold; per-category overrides live in the YAML header.
_DEFAULT_THRESHOLD = 86.0


@dataclass(frozen=True)
class LexMatch:
    category: str
    score: float  # 0..1
    start: int
    end: int
    phrase: str


@dataclass
class Lexicon:
    phrases: dict[str, list[str]]
    thresholds: dict[str, float]

    def categories(self) -> list[str]:
        return list(self.phrases)


def load_lexicons(directory: str | Path) -> Lexicon:
    """Load every ``*.yaml`` in the directory. Each file maps a category name to
    a list of phrases, optionally with a ``_threshold`` float per file."""
    directory = Path(directory)
    phrases: dict[str, list[str]] = {}
    thresholds: dict[str, float] = {}
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        file_threshold = float(data.pop("_threshold", _DEFAULT_THRESHOLD))
        for category, items in data.items():
            if not isinstance(items, list):
                continue
            phrases.setdefault(category, [])
            phrases[category].extend(str(p).lower().strip() for p in items)
            thresholds[category] = file_threshold
    return Lexicon(phrases=phrases, thresholds=thresholds)


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0), m.start(), m.end()) for m in _WORD.finditer(text)]


def match_text(text: str, lexicon: Lexicon, categories: list[str] | None = None) -> list[LexMatch]:
    """Return non-overlapping best matches per category over ``text``."""
    toks = _tokens(text)
    if not toks:
        return []
    cats = categories or lexicon.categories()
    raw: list[LexMatch] = []
    for category in cats:
        threshold = lexicon.thresholds.get(category, _DEFAULT_THRESHOLD)
        for phrase in lexicon.phrases.get(category, ()):
            pw = max(1, len(phrase.split()))
            for size in {pw, pw + 1}:
                for i in range(0, len(toks) - size + 1):
                    window = toks[i:i + size]
                    wtext = text[window[0][1]:window[-1][2]]
                    score = fuzz.ratio(phrase, wtext.lower())
                    if score >= threshold:
                        raw.append(LexMatch(category, score / 100.0,
                                            window[0][1], window[-1][2], phrase))
    return _dedupe(raw)


def _dedupe(matches: list[LexMatch]) -> list[LexMatch]:
    """Keep the highest-scoring match among overlapping spans of one category."""
    best: list[LexMatch] = []
    for m in sorted(matches, key=lambda x: x.score, reverse=True):
        if any(m.category == b.category and m.start < b.end and m.end > b.start for b in best):
            continue
        best.append(m)
    return sorted(best, key=lambda x: x.start)
