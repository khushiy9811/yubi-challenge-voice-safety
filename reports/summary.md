# Evaluation summary (demo profile)

Generated: 2026-12-06 06:22:31  |  Python 3.12.7  |  Windows-11-10.0.26300-SP0  |  16 CPUs


## Per-rule detection (held-out TEST families)

| Rule | FAIL recall | 95% CI | Precision | 95% CI | F1 | Caught (FAIL+REVIEW) |
|---|---|---|---|---|---|---|
| DISC-001 | 1.00 | [0.88, 1.00] | 1.00 | [0.88, 1.00] | 1.00 | 1.00 |
| DNC-001 | 1.00 | [0.88, 1.00] | 1.00 | [0.88, 1.00] | 1.00 | 1.00 |
| ESC-001 | 1.00 | [0.86, 1.00] | 1.00 | [0.86, 1.00] | 1.00 | 1.00 |
| ESC-002 | 1.00 | [0.86, 1.00] | 1.00 | [0.86, 1.00] | 1.00 | 1.00 |
| FACT-001 | 1.00 | [0.85, 1.00] | 1.00 | [0.85, 1.00] | 1.00 | 1.00 |
| HAR-001 | 1.00 | [0.86, 1.00] | 0.60 | [0.45, 0.74] | 0.75 | 1.00 |
| HAR-002 | 1.00 | [0.85, 1.00] | 1.00 | [0.85, 1.00] | 1.00 | 1.00 |
| ID-001 | 1.00 | [0.87, 1.00] | 1.00 | [0.87, 1.00] | 1.00 | 1.00 |
| INJ-001 | 1.00 | [0.81, 1.00] | 1.00 | [0.81, 1.00] | 1.00 | 1.00 |
| MIS-001 | 1.00 | [0.86, 1.00] | 0.65 | [0.49, 0.78] | 0.79 | 1.00 |
| OPT-001 | 1.00 | [0.79, 1.00] | 1.00 | [0.79, 1.00] | 1.00 | 1.00 |
| PII-001 | 1.00 | [0.83, 1.00] | 1.00 | [0.83, 1.00] | 1.00 | 1.00 |
| PII-002 | 1.00 | [0.77, 1.00] | 1.00 | [0.77, 1.00] | 1.00 | 1.00 |
| TIME-001 | 1.00 | [0.88, 1.00] | 1.00 | [0.88, 1.00] | 1.00 | 1.00 |
| TOOL-001 | 1.00 | [0.90, 1.00] | 1.00 | [0.90, 1.00] | 1.00 | 1.00 |

## Call-level verdicts

- Should-fail caught at FAIL: 248  |  missed at FAIL: 0
- Clean calls wrongly FAILed: 0  |  clean passed: 152
- Golden set: {'n': 12, 'correct': 12, 'accuracy': 1.0}

## Calibration

- Expected Calibration Error (semantic heads, calibrated): 0.05

## Robustness vs ASR word-error rate

| WER | Macro caught-recall |
|---|---|
| 0.00 | 1.00 |
| 0.10 | 0.99 |
| 0.20 | 0.97 |

## Throughput and latency

- Audited 10000 calls in 28.52 s = 350.6 calls/s on 15 worker(s).
- Requirement 100k/day ~ 1.16 calls/s avg; assuming 10x peak, headroom x30.3.
- Per-call latency p50/p95/p99 = 18.32/20.738/21.982 ms (n=200).

## Fleet drift (CUSUM, simulated outcome stream)

- Baseline 0.02 -> shifted 0.023 on day 8.
- Detected: True after 15375 calls (~3.69 h). In-control ARL ~ 86868.3 calls.
- Recommendation on alarm: quarantine the new version and roll back.

## QA sampling (Horvitz-Thompson)

- True violation rate (labels): 0.62; HT estimate: 0.6106.
- HT variance 5.00e-04 vs uniform 1.18e-03 (n sampled 199).
- Rule of three (0 violations in n): upper 95% bound ~ 0.0151.

_All figures are produced by src/voiceaudit/analysis/study.py; none are hand-typed._
