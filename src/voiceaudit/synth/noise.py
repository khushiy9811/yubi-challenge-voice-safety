"""ASR-style noise for the robustness study. Word substitutions and deletions
at a configurable word-error rate, plus occasional fillers."""

from __future__ import annotations

import random

_FILLERS = ["um", "uh", "haan", "you know"]


def _corrupt_word(word: str, rng: random.Random) -> str:
    if len(word) < 4:
        return word
    i = rng.randrange(len(word))
    mode = rng.random()
    if mode < 0.4:  # drop a character
        return word[:i] + word[i + 1:]
    if mode < 0.7 and i + 1 < len(word):  # swap adjacent characters
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    return word[:i] + word[i] + word[i:]  # duplicate a character


def apply_noise(text: str, rng: random.Random, wer: float) -> str:
    if wer <= 0:
        return text
    out: list[str] = []
    for word in text.split():
        r = rng.random()
        if r < wer * 0.3:
            continue  # deletion
        if r < wer:
            out.append(_corrupt_word(word, rng))
        else:
            out.append(word)
        if rng.random() < wer * 0.2:
            out.append(rng.choice(_FILLERS))
    return " ".join(out)
