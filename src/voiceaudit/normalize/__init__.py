"""Normalisation: make transcript text tolerant of ASR noise and Indian number
formats before extraction, without discarding the original (spans are reported
against the normalised turn text the detectors actually see)."""

from voiceaudit.normalize.numbers import (
    digit_runs,
    find_amounts,
    words_to_number,
)
from voiceaudit.normalize.text import normalize_text

__all__ = ["normalize_text", "words_to_number", "find_amounts", "digit_runs"]
