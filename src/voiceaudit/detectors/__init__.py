"""Detectors turn normalised text into typed events.

Deterministic detectors (pii, facts, timing/tool) have confidence 1.0. Semantic
detectors (lexicon, classifier) carry a calibrated score. They are combined in a
cascade by the extractor (CLAUDE.md §5.6).
"""
