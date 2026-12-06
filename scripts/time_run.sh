#!/usr/bin/env bash
# Time `make run` (Docker build + run) and assert it finishes under 180 s.
set -euo pipefail

limit="${1:-180}"
start=$(date +%s)
make run
elapsed=$(( $(date +%s) - start ))
echo "make run took ${elapsed}s (limit ${limit}s)"
if [ "$elapsed" -gt "$limit" ]; then
  echo "FAIL: exceeded ${limit}s budget" >&2
  exit 1
fi
echo "OK: within budget"
