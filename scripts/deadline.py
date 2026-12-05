"""Deadline clock for the Yubi challenge submission.

Pure standard library so it behaves the same on Linux, macOS and Windows
(BSD `date` has no `-d`, so shelling out to `date` is not portable). All
times are evaluated in Asia/Kolkata via `zoneinfo`.

Usage:
    python scripts/deadline.py            # human-readable status
    python scripts/deadline.py --guard    # exit non-zero once commits must stop
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

# From CLAUDE.md §12.2. These are the fixed contest boundaries.
CUTOFF = datetime(2026, 12, 6, 17, 0, tzinfo=IST)   # nothing may be pushed after this
FREEZE = datetime(2026, 12, 6, 16, 30, tzinfo=IST)  # no feature work after this
GUARD = datetime(2026, 12, 6, 16, 55, tzinfo=IST)   # pre-commit hook blocks commits after this


def _fmt(delta_seconds: float) -> str:
    sign = "-" if delta_seconds < 0 else ""
    s = int(abs(delta_seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{sign}{h:d}h{m:02d}m{s:02d}s"


def status(now: datetime | None = None) -> int:
    now = now or datetime.now(IST)
    print(f"now (IST):    {now:%Y-%m-%d %H:%M:%S %Z}")
    print(f"freeze:       {FREEZE:%Y-%m-%d %H:%M} IST  (no feature work after)  in {_fmt((FREEZE - now).total_seconds())}")
    print(f"guard:        {GUARD:%Y-%m-%d %H:%M} IST  (commits blocked after)   in {_fmt((GUARD - now).total_seconds())}")
    print(f"hard cutoff:  {CUTOFF:%Y-%m-%d %H:%M} IST  (nothing pushed after)    in {_fmt((CUTOFF - now).total_seconds())}")
    if now >= CUTOFF:
        print("STATE: PAST CUTOFF")
        return 3
    if now >= GUARD:
        print("STATE: PAST GUARD (commits blocked)")
        return 2
    if now >= FREEZE:
        print("STATE: PAST FREEZE (stabilise only, no new features)")
        return 1
    print("STATE: OK")
    return 0


def guard(now: datetime | None = None) -> int:
    """Exit non-zero once we are past the guard time, so the pre-commit hook fails."""
    now = now or datetime.now(IST)
    if now >= GUARD:
        print(
            f"deadline guard: it is {now:%H:%M} IST, past the {GUARD:%H:%M} commit guard; "
            "refusing to commit.",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guard", action="store_true", help="exit non-zero after the commit guard time")
    args = parser.parse_args(argv)
    if args.guard:
        return guard()
    return status()


if __name__ == "__main__":
    raise SystemExit(main())
