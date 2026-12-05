"""Synthetic call generation: a scenario grammar producing labelled calls with
held-out paraphrase families and adversarial hard negatives (CLAUDE.md §5.9).
Labels come from injection metadata, never from detector output."""

from voiceaudit.synth.families import Split, family_split
from voiceaudit.synth.generator import GenConfig, generate_dataset

__all__ = ["generate_dataset", "GenConfig", "Split", "family_split"]
