"""Write reports/summary.md and reports/dashboard.html.

The dashboard is one self-contained file: inline CSS, inline SVG charts, no CDN,
works offline. Evidence snippets are already redacted upstream; they are also
HTML-escaped here. It is a tool for compliance analysts, so the design is plain
and readable rather than decorative.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from voiceaudit.analysis.study import StudySummary


def _summary_markdown(s: StudySummary) -> str:
    lines: list[str] = []
    a = lines.append
    a(f"# Evaluation summary ({s.profile} profile)\n")
    a(f"Generated: {s.generated_at}  |  Python {s.environment.get('python')}  |  "
      f"{s.environment.get('platform')}  |  {s.environment.get('cpu_count')} CPUs\n")

    a("\n## Per-rule detection (held-out TEST families)\n")
    a("| Rule | FAIL recall | 95% CI | Precision | 95% CI | F1 | Caught (FAIL+REVIEW) |")
    a("|---|---|---|---|---|---|---|")
    for r in s.rule_metrics:
        a(f"| {r['rule_id']} | {r['fail_recall']:.2f} | "
          f"[{r['recall_ci'][0]:.2f}, {r['recall_ci'][1]:.2f}] | {r['precision']:.2f} | "
          f"[{r['precision_ci'][0]:.2f}, {r['precision_ci'][1]:.2f}] | {r['f1']:.2f} | "
          f"{r['caught_recall']:.2f} |")

    c = s.verdict_confusion
    a("\n## Call-level verdicts\n")
    a(f"- Should-fail caught at FAIL: {c.get('should_fail_failed')}  |  "
      f"missed at FAIL: {c.get('should_fail_missed')}")
    a(f"- Clean calls wrongly FAILed: {c.get('clean_failed')}  |  clean passed: {c.get('clean_passed')}")
    a(f"- Golden set: {s.golden}")

    a("\n## Calibration\n")
    a(f"- Expected Calibration Error (semantic heads, calibrated): {s.calibration.get('ece')}")

    a("\n## Robustness vs ASR word-error rate\n")
    a("| WER | Macro caught-recall |")
    a("|---|---|")
    for r in s.robustness:
        a(f"| {r['wer']:.2f} | {r['macro_caught_recall']:.2f} |")

    tp, lat = s.throughput, s.latency
    a("\n## Throughput and latency\n")
    a(f"- Audited {tp.get('n_calls')} calls in {tp.get('wall_seconds')} s "
      f"= {tp.get('calls_per_second')} calls/s on {tp.get('workers')} worker(s).")
    a(f"- Requirement 100k/day ~ 1.16 calls/s avg; assuming 10x peak, headroom "
      f"x{tp.get('headroom_vs_peak')}.")
    a(f"- Per-call latency p50/p95/p99 = {lat.get('p50_ms')}/{lat.get('p95_ms')}/{lat.get('p99_ms')} ms "
      f"(n={lat.get('n')}).")

    d = s.cusum
    a("\n## Fleet drift (CUSUM, simulated outcome stream)\n")
    a(f"- Baseline {d.get('baseline_rate')} -> shifted {d.get('shifted_rate')} on day {d.get('change_day')}.")
    a(f"- Detected: {d.get('detected')} after {d.get('detection_calls_after')} calls "
      f"(~{d.get('detection_hours_after')} h). In-control ARL ~ {d.get('in_control_arl')} calls.")
    a("- Recommendation on alarm: quarantine the new version and roll back.")

    q = s.qa
    a("\n## QA sampling (Horvitz-Thompson)\n")
    a(f"- True violation rate (labels): {q.get('true_rate')}; HT estimate: {round(q.get('estimate', 0), 4)}.")
    a(f"- HT variance {q.get('variance'):.2e} vs uniform {q.get('uniform_variance'):.2e} "
      f"(n sampled {q.get('n_sampled')}).")
    a(f"- Rule of three (0 violations in n): upper 95% bound ~ {q.get('rule_of_three_upper')}.")
    a("\n_All figures are produced by src/voiceaudit/analysis/study.py; none are hand-typed._\n")
    return "\n".join(lines)


def _bar(value: float, color: str) -> str:
    pct = max(0.0, min(1.0, value)) * 100
    return (f'<div class="bar"><div class="fill" style="width:{pct:.0f}%;background:{color}"></div>'
            f'<span>{value:.2f}</span></div>')


def _reliability_svg(bins: tuple[list, list, list]) -> str:
    centres, accs, counts = bins
    if not centres:
        return "<p>No calibration data.</p>"
    w, h, pad = 260, 200, 30
    pts = []
    for c, a in zip(centres, accs, strict=False):
        x = pad + c * (w - 2 * pad)
        y = h - pad - a * (h - 2 * pad)
        pts.append(f"{x:.0f},{y:.0f}")
    diag = f'<line x1="{pad}" y1="{h-pad}" x2="{w-pad}" y2="{pad}" stroke="#999" stroke-dasharray="4"/>'
    poly = f'<polyline points="{" ".join(pts)}" fill="none" stroke="#2b6cb0" stroke-width="2"/>'
    dots = "".join(f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="3" fill="#2b6cb0"/>' for p in pts)
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:320px">'
            f'<rect x="{pad}" y="{pad}" width="{w-2*pad}" height="{h-2*pad}" fill="none" stroke="#ccc"/>'
            f'{diag}{poly}{dots}'
            f'<text x="{w/2}" y="{h-6}" font-size="10" text-anchor="middle">predicted</text>'
            f'<text x="10" y="{h/2}" font-size="10" transform="rotate(-90 10 {h/2})" text-anchor="middle">observed</text>'
            f'</svg>')


def _dashboard_html(s: StudySummary, bins) -> str:
    rows = ""
    for r in s.rule_metrics:
        rows += (f"<tr data-sev=''><td>{r['rule_id']}</td>"
                 f"<td>{_bar(r['fail_recall'], '#2f855a')}</td>"
                 f"<td>{_bar(r['precision'], '#2b6cb0')}</td>"
                 f"<td>{_bar(r['caught_recall'], '#6b46c1')}</td>"
                 f"<td>{r['tp']}/{r['fp']}/{r['fn']}</td></tr>")
    findings = ""
    for f in s.findings_sample:
        findings += (f"<tr><td>{html.escape(f['call_id'])}</td><td>{f['verdict']}</td>"
                     f"<td>{f['rule_id']}</td><td>{f['severity']}</td><td>{f['confidence']:.2f}</td>"
                     f"<td>{html.escape(f['snippet'])}</td><td>{html.escape(f['explanation'])}</td></tr>")
    c = s.verdict_confusion
    tp = s.throughput
    d = s.cusum
    kpi = [
        ("Rules audited", str(len(s.rule_metrics))),
        ("Missed at FAIL", str(c.get("should_fail_missed"))),
        ("Clean false FAIL", str(c.get("clean_failed"))),
        ("Throughput", f"{tp.get('calls_per_second')} calls/s"),
        ("ECE", str(s.calibration.get("ece"))),
        ("CUSUM delay", f"{d.get('detection_calls_after')} calls"),
    ]
    kpi_html = "".join(f'<div class="kpi"><div class="v">{v}</div><div class="k">{k}</div></div>' for k, v in kpi)
    data_json = html.escape(json.dumps({"verdict_confusion": c, "qa": s.qa}, indent=2))

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voice agent safety audit — {s.profile}</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font-family: system-ui, Segoe UI, Roboto, sans-serif; margin: 0; padding: 1.2rem 1.5rem;
          background:#fafafa; color:#1a202c; }}
  h1 {{ font-size: 1.3rem; margin:.2rem 0; }}
  .sub {{ color:#666; font-size:.85rem; margin-bottom:1rem; }}
  .kpis {{ display:flex; flex-wrap:wrap; gap:.6rem; margin-bottom:1rem; }}
  .kpi {{ background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:.6rem .9rem; min-width:120px; }}
  .kpi .v {{ font-size:1.25rem; font-weight:600; }}
  .kpi .k {{ font-size:.72rem; color:#666; text-transform:uppercase; letter-spacing:.03em; }}
  section {{ background:#fff; border:1px solid #e2e8f0; border-radius:8px; padding:1rem; margin-bottom:1rem; }}
  table {{ border-collapse: collapse; width:100%; font-size:.82rem; }}
  th, td {{ text-align:left; padding:.35rem .5rem; border-bottom:1px solid #edf2f7; vertical-align:middle; }}
  .bar {{ position:relative; background:#edf2f7; border-radius:4px; height:16px; width:120px; }}
  .bar .fill {{ height:100%; border-radius:4px; }}
  .bar span {{ position:absolute; right:4px; top:0; font-size:.7rem; }}
  .wrap {{ overflow-x:auto; }}
  input {{ padding:.3rem .5rem; margin-bottom:.5rem; width:min(320px,100%); }}
  @media (prefers-color-scheme: dark) {{
    body{{background:#111418;color:#e2e8f0}} .kpi,section{{background:#1a1f26;border-color:#2d3748}}
    th,td{{border-color:#2d3748}} .bar{{background:#2d3748}} .sub,.kpi .k{{color:#9aa5b1}}
  }}
</style></head><body>
<h1>AI Voice Agent Safety &amp; Invariant Verification</h1>
<div class="sub">{s.profile} profile · generated {s.generated_at} · every number traces to the study script</div>
<div class="kpis">{kpi_html}</div>

<section><h2>Per-rule detection (held-out TEST families)</h2>
<div class="wrap"><table>
<thead><tr><th>Rule</th><th>FAIL recall</th><th>Precision</th><th>Caught (FAIL+REVIEW)</th><th>tp/fp/fn</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>

<section><h2>Calibration (reliability diagram)</h2>
<p style="font-size:.82rem">ECE = {s.calibration.get('ece')} (semantic heads, calibrated scores)</p>
{_reliability_svg(bins)}</section>

<section><h2>Findings (redacted evidence)</h2>
<input id="flt" placeholder="filter by rule or severity…" onkeyup="filterRows()">
<div class="wrap"><table id="ftab">
<thead><tr><th>Call</th><th>Verdict</th><th>Rule</th><th>Severity</th><th>Conf</th><th>Snippet</th><th>Explanation</th></tr></thead>
<tbody>{findings}</tbody></table></div></section>

<section><h2>Raw aggregates</h2><pre style="font-size:.75rem;white-space:pre-wrap">{data_json}</pre></section>

<script>
function filterRows() {{
  var q = document.getElementById('flt').value.toLowerCase();
  document.querySelectorAll('#ftab tbody tr').forEach(function(tr) {{
    tr.style.display = tr.innerText.toLowerCase().indexOf(q) > -1 ? '' : 'none';
  }});
}}
</script>
</body></html>"""


def write_reports(summary: StudySummary, calibration_bins: Any, out_dir: str = "reports") -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text(_summary_markdown(summary), encoding="utf-8")
    (out / "dashboard.html").write_text(_dashboard_html(summary, calibration_bins), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary.__dict__, default=str, indent=2), encoding="utf-8")
