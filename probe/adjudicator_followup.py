#!/usr/bin/env python3
"""Module 1b: Opus adjudication cost through the Batch API, per specs/01b-adjudicator-cost-followup.md."""

import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adjudicator_probe import ENV, PROMPT, check_url, parse_json  # noqa: E402

STUDY = Path(__file__).resolve().parent.parent
M1 = STUDY / "data" / "adjudicator_probe" / "results.json"
OUT = STUDY / "data" / "adjudicator_followup"
REPORT = STUDY / "docs" / "ADJUDICATOR_FOLLOWUP.md"
CAP = 3.00
MODEL = "claude-opus-5-5"
ARMS = {
    "L": dict(effort="medium", tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 3}]),
    "F": dict(effort="high", tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
                                    {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3, "max_content_tokens": 8000}]),
}
BATCH = dict(inp=2.0, out=10.0, cache_read=0.10, cache_write=2.5)   # per MTok, 50% of standard
SYNC = dict(inp=4.0, out=20.0, cache_read=0.20, cache_write=5.0)
SEARCH = 0.010

client = anthropic.Anthropic(api_key=ENV["ANTHROPIC_API_KEY"], max_retries=2)


def cost(u: dict, price: dict) -> float:
    s = (u.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
    return ((u.get("input_tokens", 0) or 0) * price["inp"] + (u.get("output_tokens", 0) or 0) * price["out"]
            + (u.get("cache_read_input_tokens", 0) or 0) * price["cache_read"]
            + (u.get("cache_creation_input_tokens", 0) or 0) * price["cache_write"]) / 1e6 + s * SEARCH


def params(arm: str, claim: dict, messages=None) -> dict:
    a = ARMS[arm]
    return dict(model=MODEL, max_tokens=16000, tools=a["tools"],
                messages=messages or [{"role": "user", "content": PROMPT.format(claim=claim["claim_text"], date=claim["extracted_at"][:10])}],
                output_config={"effort": a["effort"]})


def run_batch(arm: str, claims: list[dict]) -> dict:
    t = time.time()
    b = client.messages.batches.create(requests=[{"custom_id": f"{arm}-{c['id']}", "params": params(arm, c)} for c in claims])
    print(f"arm {arm}: batch {b.id} submitted with {len(claims)} requests", flush=True)
    while True:
        b = client.messages.batches.retrieve(b.id)
        if b.processing_status == "ended":
            break
        time.sleep(20)
    turnaround = time.time() - t
    out = {}
    byid = {f"{arm}-{c['id']}": c for c in claims}
    for r in client.messages.batches.results(b.id):
        c = byid[r.custom_id]
        rec = dict(arm=arm, claim_id=c["id"], result_type=r.result.type, usd=0.0, raw=[], usage=Counter())
        if r.result.type == "succeeded":
            m = r.result.message.model_dump(exclude_none=True)
            rec["raw"].append(m)
            rec["usd"] += cost(m.get("usage", {}), BATCH)
            msgs = params(arm, c)["messages"]
            for _ in range(2):   # synchronous continuation of pause_turn, standard prices
                if m.get("stop_reason") != "pause_turn":
                    break
                msgs = msgs + [{"role": "assistant", "content": m["content"]}]
                m = client.messages.create(**{k: v for k, v in params(arm, c, msgs).items() if k != "output_config"},
                                           extra_body={"output_config": {"effort": ARMS[arm]["effort"]}}).model_dump(exclude_none=True)
                rec["raw"].append(m)
                rec["usd"] += cost(m.get("usage", {}), SYNC)
            for x in rec["raw"]:
                u = x.get("usage", {})
                for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                    rec["usage"][k] += u.get(k, 0) or 0
                rec["usage"]["web_search_requests"] += (u.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
            rec["stop_reason"] = m.get("stop_reason")
            text = "".join(bl.get("text", "") for bl in m.get("content", []) if bl.get("type") == "text")
            rec["text"] = text
            rec["parsed"] = None if rec["stop_reason"] == "refusal" else parse_json(text)
        else:
            rec.update(stop_reason=r.result.type, parsed=None, text="", error=str(getattr(r.result, "error", ""))[:300])
        rec["usage"] = dict(rec["usage"])
        out[c["id"]] = rec
    return dict(batch_id=b.id, turnaround_s=turnaround, recs=out)


def checks_for(rec: dict, cache: dict) -> list[dict]:
    res = []
    for ct in ((rec.get("parsed") or {}).get("citations") or []):
        u = (ct or {}).get("url") or ""
        if u and u not in cache:
            cache[u] = check_url(u)
        res.append(dict(url=u, cls=cache.get(u, ("missing", None))[0],
                        dated=bool(re.match(r"^\d{4}-\d{2}-\d{2}$", str((ct or {}).get("published_date") or ""))),
                        stance=(ct or {}).get("stance"), primary=(ct or {}).get("is_primary")))
    return res


def main() -> None:
    m1 = json.load(open(M1))
    claims = [r["claim"] for r in m1]
    m1_full = {r["claim"]["id"]: r["opus"] for r in m1 if r.get("opus") and r["opus"].get("label")}
    OUT.mkdir(parents=True, exist_ok=True)
    spent = 0.0
    runs = {}
    runs["L"] = run_batch("L", claims)
    spent += sum(r["usd"] for r in runs["L"]["recs"].values())
    mean_l = spent / max(len(runs["L"]["recs"]), 1)
    remaining = [c for c in claims if c["id"] not in m1_full]
    projected_f = 12 * mean_l * 3
    print(f"arm L spent ${spent:.4f} (mean ${mean_l:.4f}); arm F allowance ${projected_f:.4f}", flush=True)
    f_skipped = None
    if spent + projected_f <= CAP:
        runs["F"] = run_batch("F", remaining)
        spent += sum(r["usd"] for r in runs["F"]["recs"].values())
    else:
        f_skipped = f"cap rule: ${spent:.4f} + ${projected_f:.4f} > ${CAP:.2f}"
    cache: dict = {}
    for arm, run in runs.items():
        for rec in run["recs"].values():
            rec["checks"] = checks_for(rec, cache)
    with open(OUT / "raw.jsonl", "w") as f:
        for arm, run in runs.items():
            for rec in run["recs"].values():
                f.write(json.dumps(rec, default=str) + "\n")
    json.dump({a: {"batch_id": r["batch_id"], "turnaround_s": r["turnaround_s"],
                   "recs": {k: {kk: vv for kk, vv in v.items() if kk != "raw"} for k, v in r["recs"].items()}} for a, r in runs.items()},
              open(OUT / "results.json", "w"), indent=1, default=str)
    report(claims, runs, m1_full, spent, f_skipped)
    print(f"DONE spent ${spent:.4f} f_skipped={f_skipped}", flush=True)


def report(claims, runs, m1_full, spent, f_skipped) -> None:
    def S(recs):
        rs = list(recs.values())
        usd = [r["usd"] for r in rs]
        ch = [c for r in rs for c in r.get("checks", [])]
        lab = [r for r in rs if r.get("parsed")]
        tok_in = [r["usage"].get("input_tokens", 0) + r["usage"].get("cache_read_input_tokens", 0) for r in rs]
        return dict(n=len(rs), parsed=len(lab), mean=sum(usd) / max(len(usd), 1), max=max(usd, default=0), total=sum(usd),
                    labels=Counter((r["parsed"] or {}).get("label") for r in lab), stops=Counter(r.get("stop_reason") for r in rs),
                    searches=sum(r["usage"].get("web_search_requests", 0) for r in rs),
                    tok_in_mean=sum(tok_in) / max(len(tok_in), 1),
                    tok_out_mean=sum(r["usage"].get("output_tokens", 0) for r in rs) / max(len(rs), 1),
                    cites=len(ch), cls=Counter(c["cls"] for c in ch), dated=sum(c["dated"] for c in ch),
                    primary=sum(1 for c in ch if c["primary"] is True))
    L = ["# Module 1b: adjudicator cost follow-up", "",
         f"*Run {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by `probe/adjudicator_followup.py` per `specs/01b-adjudicator-cost-followup.md`. "
         "Arm G (Gemini Flash) was dropped before running: the key returned 429 for Gemini with grounding (see spec §2).*", "",
         f"**Engine spend this module: ${spent:.4f}** of the $3 cap. "
         f"Piece three total: ${1.9197 + spent:.4f} of $50 (verify pilot $0.0807, module 1 $1.8390).", ""]
    if f_skipped:
        L += [f"**Arm F skipped:** {f_skipped}.", ""]
    L += ["| Measure | " + " | ".join(f"Arm {a}" for a in runs) + " |", "|---|" + "---|" * len(runs)]
    stats = {a: S(r["recs"]) for a, r in runs.items()}
    def row(name, f):
        L.append(f"| {name} | " + " | ".join(f(stats[a], runs[a]) for a in runs) + " |")
    row("Settings", lambda s, r: "effort medium, search 3, no fetch" if r is runs.get("L") else "effort high, search 5, fetch 3 at 8k")
    row("Claims / parsed", lambda s, r: f"{s['n']} / {s['parsed']}")
    row("Stop reasons", lambda s, r: ", ".join(f"{k} {v}" for k, v in s["stops"].items()))
    row("Cost per claim, mean (max)", lambda s, r: f"${s['mean']:.4f} (${s['max']:.4f})")
    row("Input tokens per claim, mean (incl. cache reads)", lambda s, r: f"{s['tok_in_mean']:,.0f}")
    row("Output tokens per claim, mean", lambda s, r: f"{s['tok_out_mean']:,.0f}")
    row("Searches, total", lambda s, r: str(s["searches"]))
    row("Batch turnaround", lambda s, r: f"{r['turnaround_s'] / 60:.1f} min")
    row("Labels", lambda s, r: ", ".join(f"{k} {v}" for k, v in sorted(s["labels"].items(), key=str)))
    row("Citation URLs ok / blocked / dead / redirect / other / error / missing",
        lambda s, r: " / ".join(str(s["cls"].get(k, 0)) for k in ("ok", "blocked", "dead", "redirect-only", "other", "error", "missing")))
    row("Citations dated", lambda s, r: f"{s['dated']} of {s['cites']}")
    row("Citations marked primary", lambda s, r: f"{s['primary']} of {s['cites']}")
    lab = lambda rec: ((rec or {}).get("parsed") or {}).get("label") if rec and rec.get("parsed") else (rec or {}).get("label")
    L += ["", "## Agreement", ""]
    ov = [cid for cid in m1_full if cid in runs["L"]["recs"]]
    L.append(f"- Arm L against module 1's full synchronous run, {len(ov)} overlapping claims: same label on "
             f"{sum(lab(runs['L']['recs'][c]) == m1_full[c]['label'] for c in ov)}.")
    if "F" in runs:
        ov2 = list(runs["F"]["recs"])
        L.append(f"- Arm L against arm F, {len(ov2)} claims: same label on {sum(lab(runs['L']['recs'][c]) == lab(runs['F']['recs'][c]) for c in ov2)}.")
    L += ["", "## Per claim", "", "| Claim | Stratum | Week-one tier | Module 1 full | Arm L | Arm F | Claim (truncated) |", "|---|---|---|---|---|---|---|"]
    for c in claims:
        f = runs.get("F", {}).get("recs", {}).get(c["id"])
        L.append(f"| {c['id']} | {c['stratum']} | {c['cvs_tier']} | {(m1_full.get(c['id']) or {}).get('label') or '-'} | "
                 f"{lab(runs['L']['recs'].get(c['id'])) or 'none'} | {lab(f) or '-'} | {c['claim_text'][:80].replace('|', '/')} |")
    L += ["", "## The 6 disputed claims, side by side", ""]
    for c in claims:
        if c["stratum"] != "pilot_disputed":
            continue
        L.append(f"**{c['id']}** ({c['extracted_at'][:10]}): {c['claim_text']}")
        for a in runs:
            rec = runs[a]["recs"].get(c["id"])
            if not rec:
                continue
            p = rec.get("parsed") or {}
            key = next((x["url"] for x in rec.get("checks", []) if x["stance"] in ("contradicts", "supports")), "none")
            L.append(f"- Arm {a}: **{p.get('label')}**. {p.get('explanation') or rec.get('stop_reason')} Key citation: {key}")
        L.append("")
    L += ["Raw outputs: `data/adjudicator_followup/raw.jsonl` (gitignored). The configuration and design choice is Min's.", ""]
    REPORT.write_text("\n".join(L))


if __name__ == "__main__":
    main()
