#!/usr/bin/env python3
"""T1 re-verification pilot, per docs/VERIFY_PILOT.md. Read-only on the product DB."""

import json
import random
import sqlite3
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

STUDY = Path(__file__).resolve().parent.parent
PRODUCT = STUDY.parent / "verifiednews"
sys.path.insert(0, str(PRODUCT))
from config import PERPLEXITY_API_KEY  # noqa: E402
from src.verify import web_verify as wv  # noqa: E402
from src.verify.fact_check import find_best_match, search_fact_checks  # noqa: E402

POP_CUTOFF = "2026-10-06T02:30:38Z"
SEED = 20261012
STRATA = {"confirmed": 10, "denied": 5, "uncertain": 5}
CAP_USD = 1.00
PRICE_IN, PRICE_OUT = 1.0 / 1e6, 5.0 / 1e6   # web_verify.py docstring
OUT = STUDY / "data" / "verify_pilot"
REPORT = STUDY / "docs" / "VERIFY_PILOT.md"


def sonar(claim_text: str) -> dict:
    """The verify_claim request, rebuilt to keep usage and the raw body."""
    payload = {
        "model": wv._MODEL,
        "messages": [
            {"role": "system", "content": wv._SYSTEM_PROMPT},
            {"role": "user", "content": f"Verify this claim: {claim_text}"},
        ],
        "max_tokens": 300,
        "temperature": 0.0,
        "return_citations": True,
    }
    t = time.time()
    resp = requests.post(wv._BASE_URL, headers={"Authorization": f"Bearer {PERPLEXITY_API_KEY}",
                                                "Content-Type": "application/json"},
                         json=payload, timeout=wv._TIMEOUT)
    elapsed = time.time() - t
    time.sleep(wv._RATE_LIMIT_SLEEP)
    out = dict(http_status=resp.status_code, elapsed_s=round(elapsed, 2), body=resp.text)
    if resp.status_code != 200:
        out.update(verdict="error", parsed=None, usage={}, citations=[])
        return out
    data = resp.json()
    content = data["choices"][0]["message"]["content"].strip()
    if content.startswith("```"):   # same fence stripping as verify_claim
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = None
    out.update(parsed=parsed, verdict=(parsed or {}).get("verdict", "error"),
               usage=data.get("usage", {}), citations=data.get("citations", []))
    return out


def cost_of(usage: dict) -> tuple[float, str]:
    c = usage.get("cost")
    if isinstance(c, dict) and c.get("total_cost") is not None:
        return float(c["total_cost"]), "reported"
    if isinstance(c, (int, float)):
        return float(c), "reported"
    return usage.get("prompt_tokens", 0) * PRICE_IN + usage.get("completion_tokens", 0) * PRICE_OUT, "token_estimate"


def main() -> None:
    assert PERPLEXITY_API_KEY, "no Perplexity key"
    t_start = time.time()
    db = sqlite3.connect(f"file:{PRODUCT / 'data' / 'verifiednews.db'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rng = random.Random(SEED)
    sample = []
    for res, k in STRATA.items():
        ids = [r[0] for r in db.execute(
            """SELECT c.id FROM claims c WHERE c.web_verify_result = ? AND c.pipeline_version IS NULL
               AND c.extracted_at <= ? AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id)
               ORDER BY c.id""", (res, POP_CUTOFF))]
        sample += rng.sample(ids, k)

    OUT.mkdir(parents=True, exist_ok=True)
    raw = open(OUT / "raw.jsonl", "w")
    spent, rows = 0.0, []
    for cid in sample:
        c = dict(db.execute("""SELECT id, claim_text, claim_type, cvs_tier, extracted_at, web_verified_at,
                                      web_verify_result, web_verify_sources, web_verify_explanation
                               FROM claims WHERE id = ?""", (cid,)).fetchone())
        if spent + 0.02 > CAP_USD:   # 0.02 is far above any observed per-call cost; stop before the cap
            print("CAP REACHED before claim", cid)
            break
        s = sonar(c["claim_text"])
        usd, basis = cost_of(s["usage"])
        spent += usd
        fcs = search_fact_checks(c["claim_text"])
        time.sleep(1.2)
        match = find_best_match(c["claim_text"], fcs)
        p = s["parsed"] or {}
        row = dict(claim_id=cid, claim_type=c["claim_type"], t0_tier=c["cvs_tier"], t0_date=c["extracted_at"][:10],
                   t0_sonar=c["web_verify_result"], t1_sonar=s["verdict"], t1_confidence=p.get("confidence"),
                   t1_sources=p.get("independent_source_count"), t1_source_type=p.get("primary_source_type"),
                   t1_explanation=p.get("explanation"), n_citations=len(s["citations"]),
                   fc_results=len(fcs), fc_match=bool(match), fc_rating=(match or {}).get("rating"),
                   usd=round(usd, 6), cost_basis=basis, tokens_in=s["usage"].get("prompt_tokens"),
                   tokens_out=s["usage"].get("completion_tokens"), sonar_s=s["elapsed_s"],
                   claim_text=c["claim_text"], t0_explanation=c["web_verify_explanation"])
        rows.append(row)
        raw.write(json.dumps(dict(claim=c, sonar=s, fact_checks=fcs, match=match), default=str) + "\n")
        raw.flush()
        print(f"{cid} T0={c['web_verify_result']} T1={s['verdict']} fc={len(fcs)}/{bool(match)} ${usd:.5f} ({basis})", flush=True)
    raw.close()
    wall = time.time() - t_start

    agree = Counter((r["t0_sonar"], r["t1_sonar"]) for r in rows)
    usd = [r["usd"] for r in rows]
    L = ["", "---", "", f"## Results, run {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}", "",
         f"{len(rows)} of {len(sample)} claims processed. Wall clock {wall:.0f} s ({wall / max(len(rows), 1):.1f} s per claim, Sonar plus fact check plus spacing).", "",
         "### T0 against T1 Sonar verdict", "", "| T0 \\ T1 | confirmed | denied | uncertain | error |", "|---|---|---|---|---|"]
    for t0 in STRATA:
        L.append(f"| {t0} | " + " | ".join(str(agree.get((t0, t1), 0)) for t1 in ("confirmed", "denied", "uncertain", "error")) + " |")
    same = sum(v for (a, b), v in agree.items() if a == b)
    L += ["", f"Same verdict at T1: {same} of {len(rows)}.", "",
          "### Cost", "",
          f"- Total ${sum(usd):.4f}; per claim mean ${sum(usd) / max(len(usd), 1):.5f}, max ${max(usd, default=0):.5f}. "
          f"Basis: {dict(Counter(r['cost_basis'] for r in rows))}.",
          f"- Tokens per call: input {sorted(r['tokens_in'] for r in rows if r['tokens_in'] is not None)}, "
          f"output {sorted(r['tokens_out'] for r in rows if r['tokens_out'] is not None)}.",
          "- Google Fact Check calls are free (API key quota).", "",
          "### Fact checks at T1", "",
          f"- Claims with at least 1 fact-check result: {sum(r['fc_results'] > 0 for r in rows)} of {len(rows)}. "
          f"With a match passing `find_best_match`: {sum(r['fc_match'] for r in rows)}.", "",
          "### Per claim", "", "| Claim | Type | T0 tier | T0 date | T0 Sonar | T1 Sonar | T1 sources | Fact-check match | Claim (truncated) | T1 explanation |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        esc = lambda s: (s or "").replace("|", "/").replace("\n", " ")
        L.append(f"| {r['claim_id']} | {r['claim_type']} | {r['t0_tier']} | {r['t0_date']} | {r['t0_sonar']} | {r['t1_sonar']} | "
                 f"{r['t1_sources']} | {r['fc_rating'] if r['fc_match'] else 'none'} | {esc(r['claim_text'])[:80]} | {esc(r['t1_explanation'])[:120]} |")
    L += ["", "Raw responses: `data/verify_pilot/raw.jsonl` (gitignored by location)."]
    REPORT.write_text(REPORT.read_text() + "\n".join(L) + "\n")
    json.dump(rows, open(OUT / "rows.json", "w"), indent=1)
    print(f"DONE {len(rows)} claims, ${sum(usd):.4f}, {wall:.0f}s")


if __name__ == "__main__":
    main()
