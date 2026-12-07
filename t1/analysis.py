"""Frozen analysis for the study (docs/FREEZE.md). Pure functions over per-claim records.

Per-claim record fields used:
  claim_id, stratum (V1 | V2_sonar | V2_mechanical | V4), cluster_id, extracted_at (ISO),
  agrees (bool, T1 Sonar against the week-one stance), selected (bool, adjudicated),
  label (TRUE | PARTLY | FALSE | UNRESOLVABLE | None), malformed (bool),
  citations (resolved by t1/dates.py: stance, date_resolved, date_source), submitted_at (ISO, adjudication),
  srq (dict: composite, coverage_volume, factuality, bias_diversity, independence) for H4.

Estimator (two-phase, inverse-probability weighting):
  every disagreement is adjudicated; a seeded share of the agreements is adjudicated.
  `selected` means adjudicated with a valid label. Within each (stratum, agreement) cell, each labeled claim
  carries weight |cell| / |labeled in cell|; all other claims carry weight 0. Disagreements therefore weigh 1
  unless some failed to get a valid label, in which case the cell's weight is spread over the labeled ones
  (missing at random within the cell). Missing claims are counted and reported, never imputed.
Hold-up outcome by stratum:
  V1, V2_sonar, V2_mechanical: TRUE -> held; PARTLY, FALSE -> not held (primary). Secondary: TRUE, PARTLY -> held.
  V4: FALSE, PARTLY -> held (the denial had substance); TRUE -> not held.
  UNRESOLVABLE -> unresolved, excluded from rates and reported separately.
Intervals: cluster bootstrap within stratum (clusters resampled with replacement), B = 2000,
  percentile 95%, seed 20261017. V4 additionally uses a finite-population-corrected normal
  interval (bootstrap SE times sqrt(1 - n/N), N = 241), which its decision rule uses.
"""

import math
import random
from collections import defaultdict
from datetime import datetime

STRATA = ("V1", "V2_sonar", "V2_mechanical", "V4")
SUPPORTED = ("V1", "V2_sonar", "V2_mechanical")
POP_N = {"V1": 1967, "V2_sonar": 2101, "V2_mechanical": 11246, "V4": 241}
B = 2000
SEED = 20261017
AGE_BANDS = ((0, 30, "0-30"), (31, 90, "31-90"), (91, 10_000, "over 90"))
WRONG_AT_T0_DAYS = 7


def outcome(stratum: str, label: str | None, secondary: bool = False) -> str | None:
    if label is None:
        return None
    if label == "UNRESOLVABLE":
        return "unresolved"
    if stratum == "V4":
        return "not_held" if label == "TRUE" else "held"
    if label == "TRUE" or (secondary and label == "PARTLY"):
        return "held"
    return "not_held"


def weights(records: list[dict]) -> dict:
    """claim_id -> design weight."""
    w = {}
    for s in STRATA:
        rs = [r for r in records if r["stratum"] == s]
        for cell in (True, False):
            members = [r for r in rs if r["agrees"] == cell]
            labeled = [r for r in members if r["selected"]]
            wc = len(members) / len(labeled) if labeled else 0.0
            for r in members:
                w[r["claim_id"]] = wc if r["selected"] else 0.0
    return w


def rate(rows: list[dict], w: dict, secondary: bool = False) -> float | None:
    held = notheld = 0.0
    for r in rows:
        o = outcome(r["stratum"], r.get("label"), secondary)
        if o == "held":
            held += w[r["claim_id"]]
        elif o == "not_held":
            notheld += w[r["claim_id"]]
    return held / (held + notheld) if held + notheld > 0 else None


def _boot(rows: list[dict], w: dict, stat, rng: random.Random) -> list[float]:
    """Cluster bootstrap within stratum. stat(rows) -> float or None."""
    by_s = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_s[r["stratum"]][r["cluster_id"]].append(r)
    out = []
    for _ in range(B):
        sample = []
        for s, clusters in by_s.items():
            keys = list(clusters)
            for _k in range(len(keys)):
                sample.extend(clusters[keys[rng.randrange(len(keys))]])
        v = stat(sample)
        if v is not None:
            out.append(v)
    return out


def _pct(vals: list[float]) -> tuple[float | None, float | None]:
    if len(vals) < 20:
        return None, None
    v = sorted(vals)
    return v[int(0.025 * (len(v) - 1))], v[int(0.975 * (len(v) - 1))]


def _sd(vals: list[float]) -> float | None:
    if len(vals) < 2:
        return None
    m = sum(vals) / len(vals)
    return math.sqrt(sum((x - m) ** 2 for x in vals) / (len(vals) - 1))


def stratum_rates(records: list[dict], secondary: bool = False) -> dict:
    w = weights(records)
    rng = random.Random(SEED)
    res = {}
    for s in STRATA:
        rows = [r for r in records if r["stratum"] == s]
        est = rate(rows, w, secondary)
        boots = _boot(rows, w, lambda x: rate(x, w, secondary), rng)
        lo, hi = _pct(boots)
        sd = _sd(boots)
        fpc = math.sqrt(1 - len(rows) / POP_N[s]) if POP_N[s] > len(rows) else 0.0
        res[s] = dict(n=len(rows), estimate=est, ci=(lo, hi), boot_sd=sd,
                      fpc_ci=((est - 1.96 * sd * fpc, est + 1.96 * sd * fpc) if est is not None and sd is not None else (None, None)),
                      adjudicated=sum(1 for r in rows if r["selected"]),
                      unresolved=sum(1 for r in rows if r["selected"] and r.get("label") == "UNRESOLVABLE"),
                      partly=sum(1 for r in rows if r["selected"] and r.get("label") == "PARTLY"),
                      malformed=sum(1 for r in rows if r["selected"] and r.get("malformed")))
    return res


def difference(records: list[dict], a: str, b: str) -> dict:
    """rate(a) - rate(b), cluster bootstrap within each stratum."""
    w = weights(records)
    rng = random.Random(SEED + 1)
    rows = [r for r in records if r["stratum"] in (a, b)]
    def stat(x):
        ra = rate([r for r in x if r["stratum"] == a], w)
        rb = rate([r for r in x if r["stratum"] == b], w)
        return None if ra is None or rb is None else ra - rb
    est = stat(rows)
    lo, hi = _pct(_boot(rows, w, stat, rng))
    return dict(a=a, b=b, estimate=est, ci=(lo, hi))


def decide_difference(d: dict, supported_if_positive: bool = True) -> str:
    lo, hi = d["ci"]
    if lo is None:
        return "inconclusive (too few resolved claims)"
    if (lo > 0) == supported_if_positive and (lo > 0 or hi < 0):
        return "supported"
    if lo > 0 or hi < 0:
        return "falsified"
    return "inconclusive at this n"


def h3(rates: dict) -> str:
    lo, hi = rates["V4"]["fpc_ci"]
    if lo is None:
        return "inconclusive (too few resolved claims)"
    if hi < 0.5:
        return "supported"
    if lo > 0.5:
        return "falsified"
    return "inconclusive at this n"


def weighted_auc(rows: list[dict], w: dict, key: str) -> float | None:
    """Weighted Mann-Whitney AUC of srq[key] for held (positive) against not held, ties counted half."""
    pos = [(r["srq"][key], w[r["claim_id"]]) for r in rows if outcome(r["stratum"], r.get("label")) == "held" and r["srq"].get(key) is not None]
    neg = [(r["srq"][key], w[r["claim_id"]]) for r in rows if outcome(r["stratum"], r.get("label")) == "not_held" and r["srq"].get(key) is not None]
    wp, wn = sum(x[1] for x in pos), sum(x[1] for x in neg)
    if wp == 0 or wn == 0:
        return None
    s = 0.0
    for vp, ap in pos:
        for vn, an in neg:
            s += ap * an * (1.0 if vp > vn else 0.5 if vp == vn else 0.0)
    return s / (wp * wn)


def h4(records: list[dict]) -> dict:
    w = weights(records)
    rows = [r for r in records if r["stratum"] == "V2_mechanical"]
    rng = random.Random(SEED + 2)
    def stat(x):
        a, c = weighted_auc(x, w, "composite"), weighted_auc(x, w, "coverage_volume")
        return None if a is None or c is None else a - c
    aucs = {k: weighted_auc(rows, w, k) for k in ("composite", "coverage_volume", "factuality", "bias_diversity", "independence")}
    est = stat(rows)
    lo, hi = _pct(_boot(rows, w, stat, rng))
    d = dict(estimate=est, ci=(lo, hi))
    if lo is None:
        verdict = "inconclusive (too few resolved claims)"
    elif lo > 0:
        verdict = "supported (composite adds to coverage volume)"
    elif hi < 0:
        verdict = "reversed (coverage volume beats composite)"
    else:
        verdict = "inconclusive at this n"
    return dict(aucs=aucs, diff=d, verdict=verdict)


def age_days(r: dict) -> int | None:
    if not r.get("submitted_at"):
        return None
    return (datetime.fromisoformat(r["submitted_at"][:10]) - datetime.fromisoformat(r["extracted_at"][:10])).days


def by_age(records: list[dict]) -> dict:
    """Hold-up by age band at T1: the 3 supported-stance strata pooled, and V4 separately."""
    w = weights(records)
    rng = random.Random(SEED + 3)
    out = {}
    for group, strata in (("supported", SUPPORTED), ("V4", ("V4",))):
        for lo, hi, name in AGE_BANDS:
            rows = [r for r in records if r["stratum"] in strata and r["selected"] and age_days(r) is not None and lo <= age_days(r) <= hi]
            est = rate(rows, w)
            ci = _pct(_boot(rows, w, lambda x: rate(x, w), rng))
            out[(group, name)] = dict(n_adjudicated=len(rows), estimate=est, ci=ci)
    return out


def failure_timing(records: list[dict], use_page_age: bool = True) -> dict:
    """Taxonomy b: for each not-held claim, the earliest dated source against the week-one verdict,
    compared with T0 + 7 days. Weighted shares of wrong_at_t0, superseded and undated."""
    w = weights(records)
    tally = defaultdict(float)
    for r in records:
        if outcome(r["stratum"], r.get("label")) != "not_held":
            continue
        against = "supports" if r["stratum"] == "V4" else "contradicts"
        dates = [c["date_resolved"] for c in r.get("citations") or []
                 if c.get("stance") == against and c.get("date_resolved") and (use_page_age or c.get("date_source") == "model")]
        if not dates:
            tally["undated"] += w[r["claim_id"]]
            continue
        gap = (datetime.fromisoformat(min(dates)) - datetime.fromisoformat(r["extracted_at"][:10])).days
        tally["wrong_at_t0" if gap <= WRONG_AT_T0_DAYS else "superseded"] += w[r["claim_id"]]
    total = sum(tally.values())
    return dict(weighted=dict(tally), shares={k: v / total for k, v in tally.items()} if total else {})


def routing(with_pa: dict, without_pa: dict) -> str:
    """Decision routing: the category holding over 50% of weighted not-held claims, if both versions agree."""
    def dom(t):
        sh = t["shares"]
        best = max(("wrong_at_t0", "superseded"), key=lambda k: sh.get(k, 0)) if sh else None
        return best if best and sh.get(best, 0) > 0.5 else None
    a, b = dom(with_pa), dom(without_pa)
    if a and a == b:
        return {"wrong_at_t0": "decision 1 (week-one tier rules)", "superseded": "decision 3 (scheduled re-verification)"}[a]
    return "unresolved (the 2 date versions disagree, or no category holds over 50%)"
