"""voiceaudit: safety and invariant auditing for autonomous voice agents.

The package is organised as a pipeline of pure stages (CLAUDE.md §5.2):

    ingest -> normalize -> extract -> monitors / detectors -> verdict -> privacy -> sinks

Each stage is independently testable. Determinism and fail-closed behaviour are
system invariants proven by the suite in tests/invariants.
"""

__version__ = "0.1.0"
