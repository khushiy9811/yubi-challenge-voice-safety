"""Validate SUBMISSION.md and the required repo layout.

Fails (non-zero) if SUBMISSION.md exceeds 800 words, a required section heading
is missing, or a required top-level file is absent.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

WORD_LIMIT = 800
REQUIRED_FILES = ["README.md", "SUBMISSION.md", "Dockerfile", "Makefile", "pyproject.toml",
                  "requirements.lock"]
REQUIRED_SECTIONS = [
    "## 1. Problem Definition",
    "## 2. Solution Approach",
    "## 3. User Interface Design",
    "## 4. System Architecture",
    "## 5. Invariants",
    "## 6. Empirical Benchmarks",
    "## 7. Trade-Off Analysis",
    "## 8. AI Assistance Audit Log",
]


def _word_count(text: str) -> int:
    # Count words outside fenced code blocks and table pipes still count as words.
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    return len(re.findall(r"\S+", text))


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    problems: list[str] = []

    for f in REQUIRED_FILES:
        if not (root / f).exists():
            problems.append(f"missing required file: {f}")

    sub = root / "SUBMISSION.md"
    if not sub.exists():
        problems.append("missing SUBMISSION.md")
    else:
        text = sub.read_text(encoding="utf-8")
        wc = _word_count(text)
        if wc > WORD_LIMIT:
            problems.append(f"SUBMISSION.md is {wc} words (limit {WORD_LIMIT})")
        for section in REQUIRED_SECTIONS:
            if section.split(".")[0] not in text or section[:12] not in text:
                # Loose check: the heading prefix must appear.
                if not re.search(re.escape(section[:10]), text):
                    problems.append(f"SUBMISSION.md missing section: {section}")
        print(f"SUBMISSION.md word count: {wc} / {WORD_LIMIT}")

    if problems:
        print("check_submission FAILED:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print("check_submission OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
