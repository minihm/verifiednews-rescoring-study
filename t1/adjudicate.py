"""Blind adjudication by Claude Opus 5.5 through the Message Batches API (brief amendment 2, middle settings).

The adjudicator sees the claim text and its report date only. No fallback model is configured,
because a fallback would change the instrument; refusals are recorded as outcomes.

Crash safety: submit_batch returns as soon as the batch exists, so the caller can persist the
batch ID before polling; collect_batch can be called again later for the same batch ID, so an
interruption never causes a batch to be paid for twice.
"""

import sys
import time
from collections import Counter
from pathlib import Path

import anthropic
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "probe"))
from adjudicator_probe import ENV, PROMPT, parse_json  # noqa: E402

MODEL = "claude-opus-5-5"
EFFORT = "medium"
TOOLS = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 5},
         {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 2, "max_content_tokens": 8000}]
MAX_TOKENS = 16000
MAX_CONTINUATIONS = 2
VALID_LABELS = frozenset({"TRUE", "PARTLY", "FALSE", "UNRESOLVABLE"})
BATCH = dict(inp=2.0, out=10.0, cache_read=0.10, cache_write=2.5)   # USD per MTok
SYNC = dict(inp=4.0, out=20.0, cache_read=0.20, cache_write=5.0)
SEARCH_USD = 0.010

STUDY_ENV = dotenv_values(Path(__file__).resolve().parent.parent / ".env")
KEY_SOURCE = "study" if STUDY_ENV.get("ANTHROPIC_API_KEY") else "product"
client = anthropic.Anthropic(api_key=STUDY_ENV.get("ANTHROPIC_API_KEY") or ENV["ANTHROPIC_API_KEY"], max_retries=2)


def _cost(u: dict, price: dict) -> float:
    s = (u.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
    return ((u.get("input_tokens", 0) or 0) * price["inp"] + (u.get("output_tokens", 0) or 0) * price["out"]
            + (u.get("cache_read_input_tokens", 0) or 0) * price["cache_read"]
            + (u.get("cache_creation_input_tokens", 0) or 0) * price["cache_write"]) / 1e6 + s * SEARCH_USD


def _messages(claim_text: str, report_date: str) -> list[dict]:
    return [{"role": "user", "content": PROMPT.format(claim=claim_text, date=report_date)}]


def validate(parsed) -> dict | None:
    """A result counts as parsed only if it is a dict whose label is one of the 4 labels."""
    if isinstance(parsed, dict) and str(parsed.get("label", "")).upper() in VALID_LABELS:
        return dict(parsed, label=str(parsed["label"]).upper())
    return None


def submit_batch(items: list[dict]) -> dict:
    """items: [{"key", "claim_text", "report_date"}]. Returns {"batch_id", "submitted_at", "keys"} once the batch exists."""
    reqs = [{"custom_id": it["key"], "params": dict(model=MODEL, max_tokens=MAX_TOKENS, tools=TOOLS,
                                                     messages=_messages(it["claim_text"], it["report_date"]),
                                                     output_config={"effort": EFFORT})} for it in items]
    submitted_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())   # anchor for page_age dates (t1/dates.py)
    b = client.messages.batches.create(requests=reqs)
    return dict(batch_id=b.id, submitted_at=submitted_at, keys=[it["key"] for it in items])


def collect_batch(batch_id: str, submitted_at: str, items: list[dict], poll_s: int = 20) -> dict:
    """Wait for the batch to end and return {key: record}. Safe to call again for the same batch."""
    t = time.time()
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(poll_s)
    byk = {it["key"]: it for it in items}
    out = {}
    for r in client.messages.batches.results(batch_id):
        it = byk[r.custom_id]
        rec = dict(key=it["key"], batch_id=batch_id, submitted_at=submitted_at, collect_wait_s=time.time() - t,
                   result_type=r.result.type, usd=0.0, raw=[], usage=Counter(), continuations=0)
        if r.result.type != "succeeded":   # errored, expired or canceled: nothing billed, nothing parsed
            rec.update(stop_reason=r.result.type, parsed=None, text="", error=str(getattr(r.result, "error", ""))[:300], usage={})
            out[it["key"]] = rec
            continue
        m = r.result.message.model_dump(exclude_none=True)
        rec["raw"].append(m)
        rec["usd"] += _cost(m.get("usage", {}), BATCH)
        msgs = _messages(it["claim_text"], it["report_date"])
        while m.get("stop_reason") == "pause_turn" and rec["continuations"] < MAX_CONTINUATIONS:
            try:
                msgs = msgs + [{"role": "assistant", "content": m["content"]}]
                m = client.messages.create(model=MODEL, max_tokens=MAX_TOKENS, tools=TOOLS, messages=msgs,
                                           extra_body={"output_config": {"effort": EFFORT}}).model_dump(exclude_none=True)
            except anthropic.APIError as e:   # keep what was paid for; the claim ends unparsed
                rec["continuation_error"] = f"{type(e).__name__}: {str(e)[:200]}"
                break
            rec["raw"].append(m)
            rec["usd"] += _cost(m.get("usage", {}), SYNC)
            rec["continuations"] += 1
        for x in rec["raw"]:
            u = x.get("usage", {})
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                rec["usage"][k] += u.get(k, 0) or 0
            st = u.get("server_tool_use") or {}
            rec["usage"]["web_search_requests"] += st.get("web_search_requests", 0) or 0
            rec["usage"]["web_fetch_requests"] += st.get("web_fetch_requests", 0) or 0
        rec["usage"] = dict(rec["usage"])
        rec["stop_reason"] = m.get("stop_reason")
        rec["text"] = "".join(bl.get("text", "") for bl in m.get("content", []) if bl.get("type") == "text")
        raw_parsed = None if rec["stop_reason"] == "refusal" else parse_json(rec["text"])
        rec["parsed"] = validate(raw_parsed)
        rec["invalid_output"] = raw_parsed is not None and rec["parsed"] is None
        out[it["key"]] = rec
    return out


def adjudicate_batch(items: list[dict], poll_s: int = 20) -> dict:
    """Submit, wait and collect in one call (used by the smoke pilot)."""
    sub = submit_batch(items)
    return collect_batch(sub["batch_id"], sub["submitted_at"], items, poll_s)
