#!/usr/bin/env bash
# P5 finalize. Runs the gates, then creates the two-commit freeze:
#   X = code freeze; Y = X with the submission hash written in.
# A commit cannot contain its own hash, which is why X and Y both exist.
# The candidate submits Y. Run from the repo root.
set -euo pipefail

PY="${PY:-.venv/Scripts/python}"
[ -x "$PY" ] || PY="python"

echo "== deadline check =="; "$PY" scripts/deadline.py

echo "== lint + type + tests =="
"$PY" -m ruff check src tests
"$PY" -m mypy src/voiceaudit/monitors src/voiceaudit/verdict src/voiceaudit/privacy
"$PY" -m pytest -q -m "not slow" \
  --cov=voiceaudit.monitors --cov=voiceaudit.verdict --cov=voiceaudit.privacy \
  --cov=voiceaudit.detectors.pii --cov=voiceaudit.detectors.validators \
  --cov=voiceaudit.detectors.facts --cov-fail-under=85 tests
"$PY" scripts/check_submission.py

echo "== regenerate reports =="
"$PY" -m voiceaudit.cli demo --profile demo --out reports

echo "== INV-06 artefact grep over reports/ =="
# A full identifier is a standalone 12-16 digit run (word boundaries both sides),
# which excludes long decimal tails in floats. The committed reports must contain
# none.
if grep -Eqo '\b[0-9]{12,16}\b' reports/summary.json reports/summary.md; then
  echo "FAIL: a standalone long digit run appears in the reports" >&2; exit 1
fi

git add -A
git commit -m "final: code freeze"
X=$(git rev-parse HEAD)
echo "code-freeze SHA X = $X"

# Write X into SUBMISSION.md and make the hash-recording commit Y.
sed -i "s|^\*\*Target Commit Hash:\*\* .*|**Target Commit Hash:** ${X}  (code freeze; the next commit only fills in this line)|" SUBMISSION.md
git add SUBMISSION.md
git commit -m "docs: record submission hash"
Y=$(git rev-parse HEAD)
git tag -f submission "$Y"
echo
echo "Submission commit Y = $Y"
echo "Push (as khushiy9811) then verify:"
echo "  git push -u origin main && git push origin submission"
echo "  git ls-remote origin main   # must equal $Y"
