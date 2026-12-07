#!/usr/bin/env python3
"""Module 1: adjudicator probe, per specs/01-adjudicator-probe.md."""

import json
import random
import re
import sqlite3
import subprocess
import threading
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import anthropic
import requests
from dotenv import dotenv_values

STUDY = Path(__file__).resolve().parent.parent
PRODUCT = STUDY.parent / "verifiednews"
DB = PRODUCT / "data" / "verifiednews.db"
ENV = dotenv_values(PRODUCT / ".env")
OUT = STUDY / "data" / "adjudicator_probe"
REPORT = STUDY / "docs" / "ADJUDICATOR_PROBE.md"
EXCL = STUDY / "specs" / "exclusions.txt"

POP_CUTOFF = "2026-10-06T02:30:38Z"
SEED = 20261013
DISPUTED = [21857, 22996, 20076, 32395, 27471, 17792]
CAP_USD = 8.00
GUARD_USD = 0.75          # reserved per call so a call never starts that could cross the cap

OPUS_MODEL = "claude-opus-5-5"
OPUS_TOOLS = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
              {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 3, "max_content_tokens": 8000}]
OPUS_PRICE = dict(inp=4.0, out=20.0, cache_read=0.20, cache_write=5.0, search=0.010)
GEM_MODEL = "gemini-3.1-pro-preview"
GEM_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEM_MODEL}:generateContent"
GEM_CFG = {"temperature": 1.0, "thinkingConfig": {"thinkingLevel": "high"}}
GEM_PRICE = dict(inp=2.0, out=12.0, search=0.014)

PROMPT = """You are an independent fact-checker. Determine, from sources you find on the web now, whether the claim below is true.

Claim: "{claim}"
Date the claim was reported: {date}

Interpret time-relative wording (for example "on Friday", a person's age, "this week") relative to the report date.

Rules:
- Prefer primary sources (official records, court documents, filings, official statistics, the original statement) over secondary reports. When a primary figure exists and differs from widely repeated reporting, use the primary figure.
- Give the publication date (YYYY-MM-DD) of every page you cite if you can determine it; otherwise null.
- Labels:
  TRUE: the substance and the stated details are supported.
  PARTLY: the substance is true but a stated detail (number, date, name, place) is wrong.
  FALSE: the claim is contradicted.
  UNRESOLVABLE: you cannot find sufficient evidence, or the claim has no checkable content.
- TRUE, PARTLY and FALSE require at least one citation you actually consulted. Without one, answer UNRESOLVABLE.
- Set "malformed" to true if the claim has no checkable content on its own (for example it refers to "this information" without saying what).

Respond with only this JSON object and nothing else:
{{"label": "TRUE|PARTLY|FALSE|UNRESOLVABLE", "malformed": false, "explanation": "at most 2 sentences", "citations": [{{"url": "...", "publisher": "...", "published_date": "YYYY-MM-DD or null", "stance": "supports|contradicts|context", "is_primary": true}}]}}"""

lock = threading.Lock()
spent = {"opus": 0.0, "gemini": 0.0}
stopped = {"flag": False, "why": ""}


def open_db() -> sqlite3.Connection:
    wal = Path(str(DB) + "-wal").exists()
    running = subprocess.run(["pgrep", "-f", "run_daily|run_phase|run_weekly"], capture_output=True).stdout.strip()
    uri = f"file:{DB}?mode=ro" if (wal or running) else f"file:{DB}?mode=ro&immutable=1"
    c = sqlite3.connect(uri, uri=True)
    c.row_factory = sqlite3.Row
    return c


def select_claims(db) -> list[dict]:
    pilot = [r["claim_id"] for r in json.load(open(STUDY / "data" / "verify_pilot" / "rows.json"))]
    base = """FROM claims c WHERE c.pipeline_version IS NULL AND c.extracted_at <= ?
              AND c.claim_type IN ('factual','attributional')
              AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id)"""
    strata = {
        "V1_sonar": "AND c.cvs_tier='V1' AND c.web_verified_at IS NOT NULL",
        "V1_other": "AND c.cvs_tier='V1' AND c.web_verified_at IS NULL",
        "V2_sonar": "AND c.cvs_tier='V2' AND c.web_verified_at IS NOT NULL",
        "V2_mechanical": "AND c.cvs_tier='V2' AND c.web_verified_at IS NULL",
        "V3": "AND c.cvs_tier='V3'", "V4": "AND c.cvs_tier='V4'", "V5": "AND c.cvs_tier='V5'",
    }
    rng = random.Random(SEED)
    used_clusters = set()
    picked = []
    for name, cond in strata.items():
        rows = db.execute(f"SELECT c.id, c.cluster_id {base} {cond} ORDER BY c.id", (POP_CUTOFF,)).fetchall()
        rows = [r for r in rows if r["id"] not in pilot]
        rng.shuffle(rows)
        k = 0
        for r in rows:
            if r["cluster_id"] in used_clusters:
                continue
            used_clusters.add(r["cluster_id"])
            picked.append((name, r["id"]))
            k += 1
            if k == 2:
                break
    picked += [("pilot_disputed", cid) for cid in DISPUTED]
    out = []
    for stratum, cid in picked:
        c = dict(db.execute("SELECT id, claim_text, claim_type, cvs_tier, extracted_at FROM claims WHERE id = ?", (cid,)).fetchone())
        c["stratum"] = stratum
        out.append(c)
    EXCL.write_text("# Claim IDs excluded from the study sample: verify pilot (20) and adjudicator probe (14 new).\n"
                    + "\n".join(str(i) for i in sorted(set(pilot) | {c["id"] for c in out})) + "\n")
    return out


def parse_json(text: str):
    try:
        return json.loads(text[text.index("{"): text.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError):
        return None


def reserve(who: str) -> bool:
    with lock:
        if stopped["flag"] or sum(spent.values()) + GUARD_USD > CAP_USD:
            stopped.update(flag=True, why=stopped["why"] or f"cap guard before a {who} call")
            return False
        return True


def run_opus(claim: dict) -> dict:
    client = anthropic.Anthropic(api_key=ENV["ANTHROPIC_API_KEY"], max_retries=2)
    messages = [{"role": "user", "content": PROMPT.format(claim=claim["claim_text"], date=claim["extracted_at"][:10])}]
    usage = Counter()
    raw, t = [], time.time()
    stop_reason, final_text = None, ""
    for _ in range(4):   # first call plus up to 3 pause_turn resumes
        with client.messages.stream(model=OPUS_MODEL, max_tokens=16000, messages=messages, tools=OPUS_TOOLS,
                                    extra_body={"output_config": {"effort": "high"}}) as s:
            msg = s.get_final_message()
        d = msg.model_dump(exclude_none=True)
        raw.append(d)
        u = d.get("usage", {})
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            usage[k] += u.get(k, 0) or 0
        usage["web_search_requests"] += (u.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
        usage["web_fetch_requests"] += (u.get("server_tool_use") or {}).get("web_fetch_requests", 0) or 0
        stop_reason = msg.stop_reason
        final_text = "".join(b.get("text", "") for b in d["content"] if b.get("type") == "text")
        if stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": d["content"]}]
    p = OPUS_PRICE
    usd = (usage["input_tokens"] * p["inp"] + usage["output_tokens"] * p["out"] + usage["cache_read_input_tokens"] * p["cache_read"]
           + usage["cache_creation_input_tokens"] * p["cache_write"]) / 1e6 + usage["web_search_requests"] * p["search"]
    parsed = None if stop_reason == "refusal" else parse_json(final_text)
    return dict(stop_reason=stop_reason, parsed=parsed, usage=dict(usage), usd=usd, wall_s=time.time() - t, raw=raw, text=final_text)


def run_gemini(claim: dict) -> dict:
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT.format(claim=claim["claim_text"], date=claim["extracted_at"][:10])}]}],
            "tools": [{"google_search": {}}], "generationConfig": GEM_CFG}
    t = time.time()
    for attempt in range(3):
        r = requests.post(GEM_URL, params={"key": ENV["GEMINI_API_KEY"]}, json=body, timeout=300)
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(10 * (attempt + 1))
            continue
        break
    d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"_text": r.text}
    cand = (d.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    um = d.get("usageMetadata", {})
    queries = (cand.get("groundingMetadata") or {}).get("webSearchQueries", []) or []
    p = GEM_PRICE
    usd = ((um.get("promptTokenCount", 0) + um.get("toolUsePromptTokenCount", 0)) * p["inp"]
           + (um.get("candidatesTokenCount", 0) + um.get("thoughtsTokenCount", 0)) * p["out"]) / 1e6 + len(queries) * p["search"]
    return dict(stop_reason=cand.get("finishReason") or f"http_{r.status_code}", parsed=parse_json(text), usage=um,
                n_search=len(queries), usd=usd, wall_s=time.time() - t, raw=d, text=text,
                grounding_uris=[c.get("web", {}).get("uri") for c in (cand.get("groundingMetadata") or {}).get("groundingChunks", [])])


def worker(who: str, claims: list[dict], results: dict) -> None:
    fn = run_opus if who == "opus" else run_gemini
    for c in claims:
        if not reserve(who):
            return
        try:
            res = fn(c)
        except Exception as e:   # transport failures beyond SDK retries are recorded, not retried further
            res = dict(stop_reason=f"exception: {type(e).__name__}: {str(e)[:200]}", parsed=None, usd=0.0, wall_s=0, raw=None, text="")
        with lock:
            spent[who] += res["usd"]
            results[(who, c["id"])] = res
            fails = sum(1 for (w, _), v in results.items() if w == who and v["parsed"] is None)
            if fails >= 5:
                stopped.update(flag=True, why=f"{who}: 5 or more refusals or parse failures")
        print(f"{who} {c['id']} {res['stop_reason']} label={(res['parsed'] or {}).get('label')} ${res['usd']:.4f} {res['wall_s']:.0f}s "
              f"total ${sum(spent.values()):.3f}", flush=True)


def check_url(url: str) -> tuple[str, int | None]:
    try:
        r = requests.get(url, timeout=12, allow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/128.0 Safari/537.36"})
        host = urlparse(r.url).netloc
        if "vertexaisearch" in host or "grounding-api-redirect" in r.url:
            return "redirect-only", r.status_code
        if r.status_code == 200:
            return "ok", 200
        if r.status_code in (401, 403, 429):
            return "blocked", r.status_code
        if r.status_code in (404, 410):
            return "dead", r.status_code
        return "other", r.status_code
    except requests.RequestException:
        return "error", None


def main() -> None:
    t0 = time.time()
    status_before = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout
    db = open_db()
    claims = select_claims(db)
    db.close()
    OUT.mkdir(parents=True, exist_ok=True)
    print("claims:", [(c["stratum"], c["id"]) for c in claims], flush=True)
    results: dict = {}
    th = [threading.Thread(target=worker, args=(w, claims, results)) for w in ("opus", "gemini")]
    for x in th:
        x.start()
    for x in th:
        x.join()

    # URL checks on every citation the model returned
    url_cache = {}
    rows = []
    for c in claims:
        row = dict(claim=c)
        for who in ("opus", "gemini"):
            res = results.get((who, c["id"]))
            if res is None:
                row[who] = None
                continue
            cits = ((res["parsed"] or {}).get("citations") or [])
            checks = []
            for ct in cits:
                u = (ct or {}).get("url") or ""
                if u and u not in url_cache:
                    url_cache[u] = check_url(u)
                checks.append(dict(url=u, cls=url_cache.get(u, ("missing", None))[0], status=url_cache.get(u, (None, None))[1],
                                   dated=bool(re.match(r"^\d{4}-\d{2}-\d{2}$", str((ct or {}).get("published_date") or ""))),
                                   stance=(ct or {}).get("stance"), primary=(ct or {}).get("is_primary")))
            row[who] = dict(label=(res["parsed"] or {}).get("label"), malformed=(res["parsed"] or {}).get("malformed"),
                            explanation=(res["parsed"] or {}).get("explanation"), stop=res["stop_reason"], usd=res["usd"],
                            wall_s=res["wall_s"], checks=checks, usage=res.get("usage"), n_search=res.get("n_search"))
        rows.append(row)
    with open(OUT / "raw.jsonl", "w") as f:
        for (who, cid), res in results.items():
            f.write(json.dumps(dict(who=who, claim_id=cid, **{k: v for k, v in res.items()}), default=str) + "\n")
    json.dump(rows, open(OUT / "results.json", "w"), indent=1, default=str)
    status_after = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"], capture_output=True, text=True).stdout
    write_report(rows, time.time() - t0, status_before == status_after)
    print(f"DONE spent ${sum(spent.values()):.4f} {dict(spent)} stopped={stopped}", flush=True)


def write_report(rows, wall, unchanged) -> None:
    def stats(who):
        rs = [r[who] for r in rows if r.get(who)]
        usd = [x["usd"] for x in rs]
        checks = [ck for x in rs for ck in x["checks"]]
        labeled = [x for x in rs if x["label"]]
        cited = [x for x in labeled if x["label"] in ("TRUE", "PARTLY", "FALSE") and x["checks"]]
        return dict(n=len(rs), parsed=len(labeled), usd_total=sum(usd), usd_mean=sum(usd) / max(len(usd), 1), usd_max=max(usd, default=0),
                    wall_mean=sum(x["wall_s"] for x in rs) / max(len(rs), 1), labels=Counter(x["label"] for x in labeled),
                    stops=Counter(x["stop"] for x in rs), decisive=sum(1 for x in labeled if x["label"] in ("TRUE", "PARTLY", "FALSE")),
                    decisive_cited=len(cited), cites=len(checks), url_cls=Counter(ck["cls"] for ck in checks),
                    dated=sum(ck["dated"] for ck in checks), primary=sum(1 for ck in checks if ck["primary"] is True))
    S = {w: stats(w) for w in ("opus", "gemini")}
    both = [r for r in rows if r.get("opus") and r.get("gemini") and r["opus"]["label"] and r["gemini"]["label"]]
    agree4 = sum(r["opus"]["label"] == r["gemini"]["label"] for r in both)
    agree2 = sum((r["opus"]["label"] == "TRUE") == (r["gemini"]["label"] == "TRUE") for r in both)
    L = ["# Module 1: adjudicator probe", "",
         f"*Run {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} by `probe/adjudicator_probe.py` per `specs/01-adjudicator-probe.md`. "
         f"Wall clock {wall / 60:.1f} min (both candidates in parallel). Product repo unchanged: {'yes' if unchanged else '**NO**'}. "
         f"Stopped early: {stopped['why'] or 'no'}.*", "",
         "## Spend", "",
         f"Engine spend this module: **${sum(spent.values()):.4f}** (Opus ${spent['opus']:.4f}, Gemini ${spent['gemini']:.4f}), against the $8 module cap. "
         "Computed from returned usage at list prices (spec §2). Gemini grounding is costed at list price; the 5,000 free monthly requests are ignored.", "",
         "## Candidates side by side", "", "| Measure | Opus 5.5 + web search | Gemini 3.1 Pro Preview + grounding |", "|---|---|---|"]
    def row(name, f):
        L.append(f"| {name} | {f(S['opus'])} | {f(S['gemini'])} |")
    row("Claims returned / parsed", lambda s: f"{s['n']} / {s['parsed']}")
    row("Stop reasons", lambda s: ", ".join(f"{k} {v}" for k, v in s["stops"].items()))
    row("Cost per claim, mean (max)", lambda s: f"${s['usd_mean']:.4f} (${s['usd_max']:.4f})")
    row("Wall clock per claim, mean", lambda s: f"{s['wall_mean']:.0f} s")
    row("Labels", lambda s: ", ".join(f"{k} {v}" for k, v in sorted(s["labels"].items())))
    row("Decisive labels with at least 1 citation", lambda s: f"{s['decisive_cited']} of {s['decisive']}")
    row("Citations returned", lambda s: str(s["cites"]))
    row("Citation URLs: ok / blocked / dead / redirect-only / other / error / missing",
        lambda s: " / ".join(str(s["url_cls"].get(k, 0)) for k in ("ok", "blocked", "dead", "redirect-only", "other", "error", "missing")))
    row("Citations with a publication date", lambda s: f"{s['dated']} of {s['cites']}")
    row("Citations marked primary", lambda s: f"{s['primary']} of {s['cites']}")
    L += ["", f"**Candidate against candidate** on {len(both)} claims with both labels: same 4-way label {agree4}; same TRUE against not-TRUE {agree2}.", "",
          "## Per claim", "", "| Claim | Stratum | Week-one tier | Opus label | Gemini label | Claim (truncated) |", "|---|---|---|---|---|---|"]
    for r in rows:
        c = r["claim"]
        lab = lambda w: (r[w] or {}).get("label") or f"none ({(r[w] or {}).get('stop')})"
        L.append(f"| {c['id']} | {c['stratum']} | {c['cvs_tier']} | {lab('opus')} | {lab('gemini')} | {c['claim_text'][:90].replace('|', '/')} |")
    L += ["", "## The 6 disputed claims from the verify pilot", ""]
    for r in rows:
        if r["claim"]["stratum"] != "pilot_disputed":
            continue
        L.append(f"**{r['claim']['id']}**: {r['claim']['claim_text']}")
        for w in ("opus", "gemini"):
            x = r[w] or {}
            key = next((ck["url"] for ck in x.get("checks", []) if ck["stance"] in ("contradicts", "supports")), "")
            L.append(f"- {w}: {x.get('label')}. {x.get('explanation') or ''} Key citation: {key or 'none'}")
        L.append("")
    L += ["Raw requests and responses: `data/adjudicator_probe/raw.jsonl` (gitignored). The choice of adjudicator is Min's, from this report.", ""]
    REPORT.write_text("\n".join(L))


if __name__ == "__main__":
    main()
