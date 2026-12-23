"""
PhysioLens — Session Report Generator
=======================================
Turns one recorded session (see core/session_recorder.py) into a
single self-contained HTML report: inline CSS and inline SVG
sparklines, no external assets, opens in any browser offline.

The report carries the same honesty rules as the identity card:
it is a self-awareness summary, not a medical reading, and the
scientific-basis section cites the published research the
methods come from.
"""

import html
import os

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS_DIR = os.path.join(_BASE, "data", "reports")

_REFERENCES = [
    "Verkruysse, W., Svaasand, L. O., & Nelson, J. S. (2008). Remote "
    "plethysmographic imaging using ambient light. Optics Express, "
    "16(26), 21434–21445. https://doi.org/10.1364/OE.16.021434",
    "Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2010). Non-contact, "
    "automated cardiac pulse measurements using video imaging and "
    "blind source separation. Optics Express, 18(10), 10762–10774. "
    "https://doi.org/10.1364/OE.18.010762",
    "Poh, M.-Z., McDuff, D. J., & Picard, R. W. (2011). Advancements "
    "in noncontact, multiparameter physiological measurements using "
    "a webcam. IEEE Transactions on Biomedical Engineering, 58(1), "
    "7–11. https://doi.org/10.1109/TBME.2010.2086456",
    "Soukupová, T., & Čech, J. (2016). Real-Time Eye Blink Detection "
    "using Facial Landmarks. 21st Computer Vision Winter Workshop.",
    "Dinges, D. F., Mallis, M. M., Maislin, G., & Powell, J. W. IV "
    "(1998). Evaluation of Techniques for Ocular Measurement as an "
    "Index of Fatigue and the Basis for Alertness Management. NHTSA "
    "Final Report DOT HS 808 762 (PERCLOS definition: Wierwille et "
    "al., 1994).",
]


def _sparkline(samples, field, w=560, h=90, color="#00e0a8"):
    """Inline SVG polyline of one metric over the session."""
    pts = [(s["t"], s[field]) for s in samples if s.get(field) is not None]
    if len(pts) < 2:
        return "<p class='muted'>Not enough data.</p>"
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 == x0:
        x1 = x0 + 1
    if y1 == y0:
        y1 = y0 + 1
    pad = (y1 - y0) * 0.1
    y0, y1 = y0 - pad, y1 + pad
    coords = " ".join(
        f"{(x - x0) / (x1 - x0) * w:.1f},{h - (y - y0) / (y1 - y0) * h:.1f}"
        for x, y in pts
    )
    return (f"<svg width='{w}' height='{h}' viewBox='0 0 {w} {h}' "
            f"preserveAspectRatio='none'>"
            f"<polyline points='{coords}' fill='none' stroke='{color}' "
            f"stroke-width='1.6'/></svg>")


def _stat_row(label, st, unit):
    def fmt(v):
        return "—" if v is None else f"{v:g}"
    return (f"<tr><td>{label}</td><td>{fmt(st['avg'])}{unit}</td>"
            f"<td>{fmt(st['min'])}{unit}</td><td>{fmt(st['max'])}{unit}</td></tr>")


def generate_report(session: dict, out_dir: str = None) -> str:
    """
    session: the dict written by SessionRecorder (summary+samples).
    Returns the path of the generated HTML file.
    """
    out_dir = out_dir or REPORTS_DIR
    os.makedirs(out_dir, exist_ok=True)
    sm = session["summary"]
    samples = session["samples"]
    owner = html.escape(str(sm.get("owner", "guest")))
    refs = "".join(f"<li>{html.escape(r)}</li>" for r in _REFERENCES)

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>PhysioLens Session Report — {html.escape(sm['session_id'])}</title>
<style>
 body {{ background:#0b0f14; color:#e7edf5; font-family:'Segoe UI',Arial,sans-serif;
        margin:0; padding:32px; }}
 .wrap {{ max-width:760px; margin:0 auto; }}
 h1 {{ color:#00e0a8; margin-bottom:2px; }}
 h2 {{ color:#7d8ba0; font-size:15px; text-transform:uppercase;
       letter-spacing:.08em; margin-top:34px; }}
 .muted {{ color:#7d8ba0; }}
 table {{ border-collapse:collapse; width:100%; margin-top:10px; }}
 td, th {{ border:1px solid #232c38; padding:8px 10px; text-align:left; }}
 th {{ background:#141a22; color:#7d8ba0; }}
 .card {{ background:#141a22; border:1px solid #232c38; border-radius:10px;
         padding:16px 18px; margin-top:14px; }}
 svg {{ background:#0b0f14; border:1px solid #232c38; border-radius:6px;
       max-width:100%; }}
 li {{ margin-bottom:6px; color:#aeb9c8; font-size:13.5px; }}
 .foot {{ margin-top:36px; border-top:1px solid #232c38; padding-top:12px;
         color:#7d8ba0; font-size:13px; }}
</style></head><body><div class="wrap">
<h1>PhysioLens — Session Report</h1>
<p class="muted">Session {html.escape(sm['session_id'])} · {html.escape(sm['started_at'])}
 · Owner: {owner} · Duration: {sm['duration_sec']:g} s · {sm['samples']} samples</p>

<h2>Summary</h2>
<table>
<tr><th>Metric</th><th>Average</th><th>Min</th><th>Max</th></tr>
{_stat_row("Heart rate", sm["bpm"], " BPM")}
{_stat_row("Stress (SDNN)", sm["sdnn"], " ms")}
{_stat_row("Respiratory rate", sm["resp_rate"], " /min")}
{_stat_row("Blink rate", sm["blink_rate"], " /min")}
{_stat_row("PERCLOS (eye closure)", sm["perclos"], "")}
{_stat_row("Signal quality (SQI)", sm["sqi"], "")}
</table>

<h2>Heart rate over time</h2>
<div class="card">{_sparkline(samples, "bpm")}</div>

<h2>Respiratory rate over time</h2>
<div class="card">{_sparkline(samples, "resp_rate", color="#f5b942")}</div>

<h2>How these numbers are measured</h2>
<div class="card">
<p>PhysioLens uses remote photoplethysmography (rPPG): blood volume
changes with each heartbeat subtly modulate the green light reflected
from the skin, which a normal webcam can measure across the forehead
and cheeks. Stress is estimated from heart-rate variability (SDNN),
attention from blink rate, fatigue from the Eye Aspect Ratio and
PERCLOS, and breathing from the slow modulation of the same signal.</p>
</div>

<h2>Scientific basis</h2>
<ol>{refs}</ol>

<p class="foot">For fun and self-awareness only — not a medical device,
diagnosis, or reading. Generated locally on-device by PhysioLens.</p>
</div></body></html>"""

    path = os.path.join(
        out_dir, f"report-{sm['session_id']}-{sm.get('owner', 'guest')}.html")
    with open(path, "w") as f:
        f.write(doc)
    return path
