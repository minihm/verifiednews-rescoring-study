#!/usr/bin/env python3
"""Figures for docs/WRITEUP.md. Computes every plotted number with the frozen analysis
(t1/analysis.py at tag freeze-v1), writes figures/figure_data.json, and renders 9 SVGs.

Style: house tokens by CSS variable name (with fallbacks for standalone viewing),
one hue, at most one emphasized mark (var(--accent)), mono axis labels, recessive grid,
one axis, selective direct labels, a native <title> hover on every data mark.

    PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python figures/make_figures.py
    PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python figures/make_figures.py --from-json   # re-render only
    PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python figures/make_figures.py --verify      # re-render and check, writes nothing

Each figure is written 3 times: figN_<name>.svg (the write-up export), .site.svg (640 wide, 13px text, same
geometry and marks) and .narrow.svg (320 wide, 13px text; shortened labels carry data-full, and labels that
do not fit move below the plot). Label widths are budgeted at 0.6em per character, 7.8px at 13px.
"""

import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

STUDY = Path(__file__).resolve().parent.parent
OUT = STUDY / "figures"
DATA = OUT / "figure_data.json"

BASE_SIZES = dict(text=12, tick=11, label=12, value=11)
VARIANT_SIZES = dict(text=13, tick=13, label=13, value=13)   # site and narrow: 13px everywhere
CHAR_W = 0.6   # mono advance per px of font size; 7.8px at 13px, as measured on the site

STYLE_TMPL = """<style>
  .ink {{ fill: var(--ink, #1f1f1f); }}
  .muted {{ fill: var(--ink-muted, #6b6b6b); }}
  .accent {{ fill: var(--accent, #8e3041); }}
  .linefill {{ fill: var(--line, #d4d4d4); }}
  .stroke-ink {{ stroke: var(--ink, #1f1f1f); }}
  .stroke-accent {{ stroke: var(--accent, #8e3041); }}
  .grid {{ stroke: var(--line, #d4d4d4); stroke-width: 1; }}
  .axis {{ stroke: var(--ink-muted, #6b6b6b); stroke-width: 1; }}
  text {{ font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: {text}px; }}
  .tick {{ font-size: {tick}px; }}
  .label {{ font-size: {label}px; }}
  .value {{ font-size: {value}px; }}
</style>"""


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def compute() -> dict:
    sys.path.insert(0, str(STUDY))
    import t1.analysis as A
    from t1.run_analysis import build
    recs = build()
    R = A.stratum_rates(recs)
    strata = []
    for key, name in (("V1", "V1 Verified"), ("V2_sonar", "V2 Corroborated, Sonar-checked"),
                      ("V2_mechanical", "V2 Corroborated, mechanical rule"), ("V4", "V4 Contested")):
        ci = R[key]["fpc_ci"] if key == "V4" else R[key]["ci"]
        resolved = sum(1 for r in recs if r["stratum"] == key and r["selected"] and A.outcome(key, r["label"]) in ("held", "not_held"))
        strata.append(dict(key=key, name=name, estimate=R[key]["estimate"], lo=ci[0], hi=min(ci[1], 1.0),
                           interval="FPC" if key == "V4" else "cluster bootstrap", resolved=resolved))
    ages = A.by_age(recs)
    def resolved_in(strata, lo, hi):
        return sum(1 for r in recs if r["stratum"] in strata and r["selected"] and A.age_days(r) is not None
                   and lo <= A.age_days(r) <= hi and A.outcome(r["stratum"], r["label"]) in ("held", "not_held"))
    age = [dict(band=b, n_valid_label=ages[("supported", b)]["n_adjudicated"], resolved=resolved_in(A.SUPPORTED, lo, hi),
                estimate=ages[("supported", b)]["estimate"], lo=ages[("supported", b)]["ci"][0], hi=ages[("supported", b)]["ci"][1])
           for lo, hi, b in A.AGE_BANDS]
    v4age = {b: ages[("V4", b)]["estimate"] for _, _, b in A.AGE_BANDS}
    v4 = [r for r in recs if r["stratum"] == "V4"]
    t_model, t_pa = A.failure_timing(v4, False)["shares"], A.failure_timing(v4, True)["shares"]
    held = R["V4"]["estimate"]
    over = 1 - held
    anatomy = dict(resolved=strata[3]["resolved"], held=held, overturned=over,
                   overturned_lo=1 - R["V4"]["fpc_ci"][1], overturned_hi=1 - R["V4"]["fpc_ci"][0],
                   week_one_model_dates=over * t_model.get("wrong_at_t0", 0), undated_model_dates=over * t_model.get("undated", 0),
                   superseded_model_dates=over * t_model.get("superseded", 0), week_one_with_page_age=over * t_pa.get("wrong_at_t0", 0))
    return dict(source="t1/analysis.py at tag freeze-v1; numbers identical to docs/RESULTS.md", strata=strata, age=age,
                v4_age=v4age, anatomy=anatomy)


def svg(w: int, h: int, title: str, desc: str, body: list[str], sizes: dict = BASE_SIZES) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t d">\n'
            f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>\n{STYLE_TMPL.format(**sizes)}\n' + "\n".join(body) + "\n</svg>\n")


def full(text: str) -> str:
    """Attribute marking a label shortened in the narrow variant; the verifier finds the full wording in a <title> or the caption."""
    return f' data-full="{escape(text)}"'


def xgrid(x0: int, x1: int, y0: int, y1: int, ticks=(0, 0.25, 0.5, 0.75, 1.0)) -> list[str]:
    out = []
    for t in ticks:
        x = x0 + t * (x1 - x0)
        out.append(f'<line class="grid" x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y1}"/>')
        out.append(f'<text class="tick muted" x="{x:.1f}" y="{y1 + 16}" text-anchor="middle">{int(t * 100)}%</text>')
    return out


FIG1_TITLE = "Hold-up of week-one verdicts by tier"
FIG1_DESC = "Dot-and-whisker chart. V1 98.6%, V2 Sonar-checked 94.8%, V2 mechanical 96.4%, V4 23.9%, with 95% intervals."
FIG1_AXIS = "share of week-one verdicts that held up at T1"
FIG1_SHORT = {"V1": "V1 Verified", "V2_sonar": "V2 Sonar-checked", "V2_mechanical": "V2 mechanical rule", "V4": "V4 Contested"}


def fig1_tip(s: dict) -> str:
    return f'{s["name"]}: {pct(s["estimate"])} held up (95% {s["interval"]} interval {pct(s["lo"])} to {pct(s["hi"])}; {s["resolved"]} resolved claims)'


def fig1(d: dict, W=780, H=250, x0=300, x1=750, sizes=BASE_SIZES) -> str:
    """Hold-up by stratum: horizontal dot-and-whisker, the 2 V2 rows adjacent, no emphasis."""
    top, row = 24, 44
    b = xgrid(x0, x1, top - 8, top + row * 4 - 8)
    for i, s in enumerate(d["strata"]):
        y = top + i * row + 12
        X = lambda v: x0 + v * (x1 - x0)
        b.append(f'<text class="label ink" x="{x0 - 14}" y="{y + 4}" text-anchor="end">{escape(s["name"])}</text>')
        b.append(f'<line class="stroke-ink" x1="{X(s["lo"]):.1f}" y1="{y}" x2="{X(s["hi"]):.1f}" y2="{y}" stroke-width="2" stroke-linecap="round"/>')
        b.append(f'<circle class="ink" cx="{X(s["estimate"]):.1f}" cy="{y}" r="5"><title>{escape(fig1_tip(s))}</title></circle>')
        lx, anchor = (X(s["hi"]) + 8, "start") if s["hi"] < 0.86 else (X(s["lo"]) - 8, "end")
        b.append(f'<text class="value muted" x="{lx:.1f}" y="{y + 4}" text-anchor="{anchor}">{pct(s["estimate"])} (n={s["resolved"]})</text>')
    b.append(f'<text class="tick muted" x="{(x0 + x1) / 2}" y="{H - 8}" text-anchor="middle">{FIG1_AXIS}</text>')
    return svg(W, H, FIG1_TITLE, FIG1_DESC, b, sizes)


def fig1_narrow(d: dict) -> str:
    """320 wide: each row's name and value sit on a line above its whisker; names shortened, full names in the mark titles."""
    W, x0, x1, top, row = 320, 20, 300, 18, 50
    X = lambda v: x0 + v * (x1 - x0)
    yg = top + row * 4
    b = []
    for t in (0, 0.25, 0.5, 0.75, 1.0):   # grid drawn only across the whisker band of each row, so it never runs through a name
        for i in range(4):
            y = top + i * row + 30
            b.append(f'<line class="grid" x1="{X(t):.1f}" y1="{y - 10}" x2="{X(t):.1f}" y2="{yg if i == 3 else y + 10}"/>')
        b.append(f'<text class="tick muted" x="{X(t):.1f}" y="{yg + 18}" text-anchor="middle">{int(t * 100)}%</text>')
    for i, s in enumerate(d["strata"]):
        yt = top + i * row + 16
        y = yt + 14
        b.append(f'<text class="label ink" x="{x0}" y="{yt}" text-anchor="start"{full(s["name"])}>{FIG1_SHORT[s["key"]]}</text>')
        b.append(f'<text class="value muted" x="{x1}" y="{yt}" text-anchor="end">{pct(s["estimate"])} (n={s["resolved"]})</text>')
        b.append(f'<line class="stroke-ink" x1="{X(s["lo"]):.1f}" y1="{y}" x2="{X(s["hi"]):.1f}" y2="{y}" stroke-width="2" stroke-linecap="round"/>')
        b.append(f'<circle class="ink" cx="{X(s["estimate"]):.1f}" cy="{y}" r="5"><title>{escape(fig1_tip(s))}</title></circle>')
    words = FIG1_AXIS.split(" ")
    lines = [" ".join(words[:4]), " ".join(words[4:])]   # wrapped, not shortened
    for j, ln in enumerate(lines):
        b.append(f'<text class="tick muted" x="{(x0 + x1) / 2}" y="{yg + 44 + 17 * j}" text-anchor="middle">{ln}</text>')
    return svg(W, yg + 44 + 17 * len(lines) + 8, FIG1_TITLE, FIG1_DESC, b, VARIANT_SIZES)


FIG2_TITLE = "Hold-up of V1 and V2 verdicts by age at T1"
FIG2_DESC = "Line with 95% intervals. 0 to 30 days 96.7%, 31 to 90 days 98.6%, over 90 days 92.8%."


def fig2_marks(d: dict, Y, xs: list[float]) -> list[str]:
    pts = " ".join(f"{x:.1f},{Y(a['estimate']):.1f}" for x, a in zip(xs, d["age"]))
    b = [f'<polyline points="{pts}" fill="none" class="stroke-ink" stroke-width="2"/>']
    for x, a in zip(xs, d["age"]):
        b.append(f'<line class="stroke-ink" x1="{x:.1f}" y1="{Y(a["lo"]):.1f}" x2="{x:.1f}" y2="{Y(min(a["hi"], 1)):.1f}" stroke-width="2" stroke-linecap="round"/>')
        tip = f'{a["band"]} days: {pct(a["estimate"])} held up (95% interval {pct(a["lo"])} to {pct(min(a["hi"], 1))}; {a["resolved"]} resolved claims)'
        b.append(f'<circle class="ink" cx="{x:.1f}" cy="{Y(a["estimate"]):.1f}" r="5"><title>{escape(tip)}</title></circle>')
    return b


def fig2(d: dict, W=560, H=300, left=70, right=520, sizes=BASE_SIZES, voff=18) -> str:
    """Hold-up of supported tiers by age band: 3 points joined by a line; the flat line is the finding."""
    y0, y1 = 24, 230
    Y = lambda v: y1 - v * (y1 - y0)
    b = []
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        b.append(f'<line class="grid" x1="{left}" y1="{Y(t):.1f}" x2="{right}" y2="{Y(t):.1f}"/>')
        b.append(f'<text class="tick muted" x="{left - 10}" y="{Y(t) + 4:.1f}" text-anchor="end">{int(t * 100)}%</text>')
    xs = [left + (right - left) * f for f in (1 / 6, 3 / 6, 5 / 6)]
    marks = fig2_marks(d, Y, xs)
    b.append(marks[0])
    for i, (x, a) in enumerate(zip(xs, d["age"])):
        b += marks[1 + 2 * i: 3 + 2 * i]
        b.append(f'<text class="tick muted" x="{x:.1f}" y="{y1 + 18}" text-anchor="middle">{a["band"]} days</text>')
        b.append(f'<text class="value muted" x="{x + 12:.1f}" y="{Y(a["estimate"]) + voff:.1f}" text-anchor="start">{pct(a["estimate"])} (n={a["resolved"]})</text>')
    b.append(f'<text class="tick muted" x="{(left + right) / 2}" y="{H - 10}" text-anchor="middle">age of the claim at T1</text>')
    return svg(W, H, FIG2_TITLE, FIG2_DESC, b, sizes)


def fig2_narrow(d: dict) -> str:
    """320 wide: band ticks drop "days" (moved to the axis title); value labels move below the plot, under their band."""
    W, left, right, y0, y1 = 320, 52, 304, 20, 196
    Y = lambda v: y1 - v * (y1 - y0)
    b = []
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        b.append(f'<line class="grid" x1="{left}" y1="{Y(t):.1f}" x2="{right}" y2="{Y(t):.1f}"/>')
        b.append(f'<text class="tick muted" x="{left - 10}" y="{Y(t) + 4:.1f}" text-anchor="end">{int(t * 100)}%</text>')
    xs = [left + (right - left) * f for f in (1 / 6, 3 / 6, 5 / 6)]
    b += fig2_marks(d, Y, xs)
    for x, a in zip(xs, d["age"]):
        b.append(f'<text class="tick muted" x="{x:.1f}" y="{y1 + 20}" text-anchor="middle"{full(a["band"] + " days")}>{a["band"]}</text>')
        b.append(f'<text class="value ink" x="{x:.1f}" y="{y1 + 44}" text-anchor="middle">{pct(a["estimate"])}</text>')
        b.append(f'<text class="value muted" x="{x:.1f}" y="{y1 + 61}" text-anchor="middle">n={a["resolved"]}</text>')
    b.append(f'<text class="tick muted" x="{(left + right) / 2}" y="{y1 + 88}" text-anchor="middle">age of the claim at T1, in days</text>')
    return svg(W, y1 + 100, FIG2_TITLE, FIG2_DESC, b, VARIANT_SIZES)


FIG3_TITLE = "Anatomy of week-one V4 Contested verdicts"


def fig3_segments(a: dict) -> list[tuple]:
    und = a["undated_model_dates"] + a["superseded_model_dates"]
    return [("held", a["held"], "muted", f"Denial held up: {pct(a['held'])}", f"held {pct(a['held'])}"),
            ("week_one", a["week_one_model_dates"], "accent", f"Overturned, contradicting evidence published within 7 days: {pct(a['week_one_model_dates'])}",
             f"overturned on week-one evidence {pct(a['week_one_model_dates'])}"),
            ("undated", und, "linefill", f"Overturned, no model-given date on the contradicting source: {pct(und)}", f"undated {pct(und)}")]


def fig3_bar(a: dict, X, x0: int, x1: int, y: int, bh: int) -> list[str]:
    b, cur = [f'<defs><clipPath id="barclip"><rect x="{x0}" y="{y}" width="{x1 - x0}" height="{bh}" rx="4"/></clipPath></defs>'], 0.0
    segs = fig3_segments(a)
    for i, (k, v, cls, tip, _) in enumerate(segs):
        xa, xb = X(cur) + (1 if i else 0), X(cur + v) - (1 if i < len(segs) - 1 else 0)   # 2px surface gap between segments
        b.append(f'<rect class="{cls}" x="{xa:.1f}" y="{y}" width="{max(xb - xa, 0):.1f}" height="{bh}" clip-path="url(#barclip)"><title>{escape(tip)}</title></rect>')
        cur += v
    return b


def fig3_desc(a: dict) -> str:
    return (f"Stacked bar of {a['resolved']} resolved V4 claims: held {pct(a['held'])}, overturned on week-one evidence {pct(a['week_one_model_dates'])}, "
            f"overturned without a model-given date {pct(a['undated_model_dates'] + a['superseded_model_dates'])}.")


def fig3(d: dict, W=720, x0=30, x1=690, sizes=BASE_SIZES, wrap=False) -> str:
    """Anatomy of single-denial V4 claims: one 100% bar; the emphasized segment is overturned on week-one evidence."""
    a = d["anatomy"]
    y, bh = 40, 34
    X = lambda v: x0 + v * (x1 - x0)
    b = fig3_bar(a, X, x0, x1, y, bh)
    xh, xw = X(a["held"]), X(a["held"] + a["week_one_model_dates"])
    b.append(f'<text class="value muted" x="{X(a["held"] / 2):.1f}" y="{y - 10}" text-anchor="middle">held {pct(a["held"])}</text>')
    b.append(f'<text class="label accent" x="{(xh + xw) / 2:.1f}" y="{y - 10}" text-anchor="middle" font-weight="600">'
             f'overturned on week-one evidence {pct(a["week_one_model_dates"])}</text>')
    b.append(f'<text class="value muted" x="{X(1):.1f}" y="{y - 10}" text-anchor="end">undated {pct(a["undated_model_dates"] + a["superseded_model_dates"])}</text>')
    # bracket over the whole overturned span, with its interval
    yb = y + bh + 14
    b.append(f'<path d="M{xh:.1f},{yb - 6} V{yb} H{X(1):.1f} V{yb - 6}" fill="none" class="stroke-ink" stroke-width="1.5"/>')
    note = [f'all overturned {pct(a["overturned"])} ', f'(95% interval {pct(a["overturned_lo"])} to {pct(a["overturned_hi"])}; 117 resolved claims)']
    lines = [n.strip() for n in note] if wrap else ["".join(note)]
    for j, ln in enumerate(lines):
        b.append(f'<text class="value muted" x="{(xh + X(1)) / 2:.1f}" y="{yb + 18 + 17 * j}" text-anchor="middle">{ln}</text>')
    yt = yb + 52 + 17 * (len(lines) - 1)
    b += [f'<text class="tick muted" x="{X(t):.1f}" y="{yt}" text-anchor="middle">{int(t * 100)}%</text>' for t in (0, 0.25, 0.5, 0.75, 1.0)]
    return svg(W, yt + 30, FIG3_TITLE, fig3_desc(a), b, sizes)


def fig3_narrow(d: dict) -> str:
    """320 wide: segment labels move to a key below the plot (the key swatches are not data marks); the bracket note wraps."""
    a = d["anatomy"]
    W, x0, x1, y, bh = 320, 16, 304, 16, 34
    X = lambda v: x0 + v * (x1 - x0)
    b = fig3_bar(a, X, x0, x1, y, bh)
    xh = X(a["held"])
    yb = y + bh + 14
    b.append(f'<path d="M{xh:.1f},{yb - 6} V{yb} H{X(1):.1f} V{yb - 6}" fill="none" class="stroke-ink" stroke-width="1.5"/>')
    note = [f'all overturned {pct(a["overturned"])}', f'95% interval {pct(a["overturned_lo"])} to {pct(a["overturned_hi"])}', "117 resolved claims"]
    for j, ln in enumerate(note):
        b.append(f'<text class="value muted" x="{(xh + X(1)) / 2:.1f}" y="{yb + 18 + 17 * j}" text-anchor="middle">{ln}</text>')
    yt = yb + 18 + 17 * len(note) + 14
    b += [f'<text class="tick muted" x="{X(t):.1f}" y="{yt}" text-anchor="middle">{int(t * 100)}%</text>' for t in (0, 0.25, 0.5, 0.75, 1.0)]
    yk = yt + 30
    for k, v, cls, tip, label in fig3_segments(a):
        words = label.split(" ")
        lines = [" ".join(words[:3]), " ".join(words[3:])] if k == "week_one" else [label]   # wrapped, not shortened
        b.append(f'<rect class="{cls}" x="{x0}" y="{yk - 11}" width="12" height="12" rx="2" data-legend="1" aria-hidden="true"/>')
        attrs = 'class="label accent" font-weight="600"' if k == "week_one" else 'class="value muted"'
        for j, ln in enumerate(lines):
            b.append(f'<text {attrs} x="{x0 + 20}" y="{yk + 17 * j}" text-anchor="start">{ln}</text>')
        yk += 17 * len(lines) + 8
    return svg(W, yk + 2, FIG3_TITLE, fig3_desc(a), b, VARIANT_SIZES)


FIGURES = {   # name -> (base, site, narrow)
    "fig1_holdup_by_tier": (fig1, lambda d: fig1(d, W=640, x0=280, x1=612, sizes=VARIANT_SIZES), fig1_narrow),
    "fig2_holdup_by_age": (fig2, lambda d: fig2(d, W=640, H=304, left=70, right=600, sizes=VARIANT_SIZES, voff=26), fig2_narrow),
    "fig3_v4_anatomy": (fig3, lambda d: fig3(d, W=640, x0=16, x1=624, sizes=VARIANT_SIZES, wrap=True), fig3_narrow),
}
VARIANT_WIDTH = {"site": 640, "narrow": 320}


CAPTIONS = """# Figure captions

**Figure 1. Hold-up of week-one verdicts by tier.** For each week-one tier, the share of verdicts that held up at T1, with 95% intervals.
- V1 to V2 use a cluster bootstrap. V4 uses a finite-population-corrected interval, because the sample covers 62% of that stratum.
- n is the number of resolved claims: adjudicated, with UNRESOLVABLE ones excluded.
- The 2 V2 rows sit side by side. The mechanical cluster rule and the individual Sonar check reach similar rates, and the difference (H2) is inconclusive at this n, since the study detects only gaps of about 13 points or more.

**Figure 2. Hold-up of V1 and V2 verdicts by age at T1.** Supported week-one tiers held up at roughly the same rate whether re-verified at 1 month or after 3: between 92.8% and 98.6% across the 3 age bands. That is the evidence against scheduled re-verification.
- Week-one V4 verdicts, not shown, stayed between 17.9% and 29.8% in every band.
- Rates and n are on resolved claims (29, 59 and 30 per band), excluding UNRESOLVABLE ones.
- Bars are 95% cluster-bootstrap intervals, clipped at 100%, because a hold-up rate cannot exceed 100%.

**Figure 3. Anatomy of a single-denial V4 verdict.** Every V4 claim was set by a single week-one Sonar denial; this bar covers the 117 resolved V4 claims in the sample.
- The emphasized segment marks the share overturned on evidence that already existed in week one: the earliest source contradicting the denial was published within 7 days of the claim. That share is **68.4%**, using only dates the adjudicator gave.
- With search-index page ages accepted as dates (amendment 3), every overturned V4 claim falls in this segment (76.1%), and none were overturned by later events.
- The bracket shows the overturned share as a whole, with its 95% interval.
- This V4-only split of failure timing is a cut of the pre-registered measure, which pools all strata (85.0% to 94.8% wrong-at-T0).
"""


def outputs(d: dict) -> dict:
    files = {}
    for name, (base, site, narrow) in FIGURES.items():
        files[f"{name}.svg"] = base(d)
        files[f"{name}.site.svg"] = site(d)
        files[f"{name}.narrow.svg"] = narrow(d)
    files["CAPTIONS.md"] = CAPTIONS
    return files


def check(fname: str, text: str) -> list[str]:
    """House conventions, plus the 7.8px-per-character label budget for the site and narrow variants."""
    import re
    import xml.etree.ElementTree as ET
    from xml.sax.saxutils import unescape
    ns = "{http://www.w3.org/2000/svg}"
    errs = []
    root = ET.fromstring(text)
    W = float(root.get("viewBox").split()[2])
    variant = fname.split(".")[1] if fname.count(".") == 2 else "base"
    if variant in VARIANT_WIDTH and W != VARIANT_WIDTH[variant]:
        errs.append(f"viewBox width {W}, expected {VARIANT_WIDTH[variant]}")
    if root.find(f"{ns}title") is None or root.find(f"{ns}desc") is None:
        errs.append("missing <title> or <desc>")
    style = root.find(f"{ns}style").text
    no_style = text.replace(style, "")
    if re.search(r"#[0-9a-fA-F]{3,6}\b", no_style) or "style=" in no_style or "font-family" in no_style:
        errs.append("color or font outside the token stylesheet")
    if re.findall(r"#[0-9a-fA-F]{3,6}\b", style) and not all(re.fullmatch(r"var\(--[a-z-]+, #[0-9a-f]{6}\)", m) for m in re.findall(r"var\([^)]*#[^)]*\)", style)):
        errs.append("hex in stylesheet outside a var() fallback")
    if any(f not in ("none",) for f in re.findall(r'\sfill="([^"]*)"', no_style)):
        errs.append("fill attribute other than none")
    sizes = {k: int(v) for k, v in re.findall(r"\.(tick|label|value) \{ font-size: (\d+)px", style)}
    sizes["text"] = int(re.search(r"text \{[^}]*font-size: (\d+)px", style).group(1))
    clip = {id(e) for c in root.iter(f"{ns}clipPath") for e in c}
    marks = [e for e in root.iter() if e.tag in (f"{ns}circle", f"{ns}rect") and not e.get("data-legend") and id(e) not in clip]
    for m in marks:
        if m.find(f"{ns}title") is None:
            errs.append(f"data mark without <title>: {m.tag[len(ns):]}")
    accents = [e for e in root.iter() if e.tag != f"{ns}text" and not e.get("data-legend") and "accent" in (e.get("class") or "")]
    caption = CAPTIONS.split("**Figure ")[int(fname[3])]
    if len(accents) > 1:
        errs.append(f"{len(accents)} accent marks")
    if accents and "emphasized" not in caption:
        errs.append("accent mark not named in the caption")
    titles = " ".join("".join(t.itertext()) for t in root.iter(f"{ns}title"))
    boxes = []
    for t in root.iter(f"{ns}text"):
        s = unescape("".join(t.itertext()))
        cls = (t.get("class") or "").split()
        fs = next((sizes[c] for c in cls if c in sizes), sizes["text"])
        if variant != "base" and fs != 13:
            errs.append(f"{fs}px text in a 13px variant: {s!r}")
        w, x, y = len(s) * CHAR_W * fs, float(t.get("x")), float(t.get("y"))
        x_l = {"start": x, "middle": x - w / 2, "end": x - w}[t.get("text-anchor", "start")]
        box = (x_l, y - 0.8 * fs, x_l + w, y + 0.2 * fs, s)
        if variant != "base" and (box[0] < 0 or box[2] > W):
            errs.append(f"label outside the viewBox at {CHAR_W * fs}px/char: {s!r} spans {box[0]:.1f} to {box[2]:.1f}")
        if variant != "base":
            for o in boxes:
                if box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3]:
                    errs.append(f"labels collide at {CHAR_W * fs}px/char: {s!r} and {o[4]!r}")
        boxes.append(box)
        if t.get("data-full") and unescape(t.get("data-full")) not in titles and unescape(t.get("data-full")) not in CAPTIONS:
            errs.append(f"shortened label {s!r}: full wording {t.get('data-full')!r} not in a <title> or the caption")
    return errs


def verify() -> int:
    """Re-render everything from figure_data.json, require byte-identical files on disk, then check every SVG."""
    d = json.loads(DATA.read_text())
    bad = 0
    for fname, text in outputs(d).items():
        disk = (OUT / fname).read_text() if (OUT / fname).exists() else None
        errs = [] if disk == text else ["file on disk differs from a re-render of figure_data.json"]
        if fname.endswith(".svg"):
            errs += check(fname, text)
        bad += bool(errs)
        print(("FAIL " if errs else "ok   ") + fname + "".join(f"\n     {e}" for e in errs))
    return 1 if bad else 0


def main() -> None:
    if "--verify" in sys.argv:
        sys.exit(verify())
    d = json.loads(DATA.read_text()) if "--from-json" in sys.argv else compute()
    DATA.write_text(json.dumps(d, indent=1))
    for fname, text in outputs(d).items():
        (OUT / fname).write_text(text)
    print("wrote", [p.name for p in sorted(OUT.glob("*")) if p.suffix in (".svg", ".json", ".md")])


if __name__ == "__main__":
    main()
