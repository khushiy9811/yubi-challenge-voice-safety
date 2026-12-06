"""End-to-end pipeline for `make run` / the Docker CMD.

1. Generate the seeded sample (committed-style demo input).
2. Train + calibrate detectors on TRAIN families, select thresholds on VAL.
3. Audit the held-out TEST set plus a 10k-call fleet slice.
4. Print the metrics table and write reports/.

Target: under 3 minutes cold.
"""

from __future__ import annotations

import time

from voiceaudit.cli import main


def run() -> int:
    t0 = time.perf_counter()
    main(["synth", "--out", "data/sample/calls.jsonl", "--n", "60", "--split", "test", "--seed", "5"])
    rc = main(["demo", "--profile", "demo", "--out", "reports"])
    print(f"pipeline wall time: {time.perf_counter() - t0:.1f}s")
    return rc


if __name__ == "__main__":
    raise SystemExit(run())
