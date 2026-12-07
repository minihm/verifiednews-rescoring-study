"""T1 Sonar re-check: the product's web_verify request, rebuilt to keep usage and the raw body.

Request fields come from src/verify/web_verify.py at product commit 563942a.
"""

import json
import sys
import time
from pathlib import Path

import requests

PRODUCT = Path(__file__).resolve().parent.parent.parent / "verifiednews"
sys.path.insert(0, str(PRODUCT))
from config import PERPLEXITY_API_KEY  # noqa: E402
from src.verify import web_verify as wv  # noqa: E402
from dotenv import dotenv_values  # noqa: E402

STUDY_ENV = dotenv_values(Path(__file__).resolve().parent.parent / ".env")
KEY_SOURCE = "study" if STUDY_ENV.get("PERPLEXITY_API_KEY") else "product"
PERPLEXITY_API_KEY = STUDY_ENV.get("PERPLEXITY_API_KEY") or PERPLEXITY_API_KEY


def web_verify_pinned() -> bool:
    """True if the product's src/verify/web_verify.py is identical to commit 563942a."""
    import subprocess
    return subprocess.run(["git", "-C", str(PRODUCT), "diff", "--quiet", "563942a", "--", "src/verify/web_verify.py"]).returncode == 0


def sonar_check(claim_text: str) -> dict:
    """Return verdict, parsed JSON, usage, cost in USD as reported, citations and the raw body."""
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
    try:
        resp = requests.post(wv._BASE_URL, headers={"Authorization": f"Bearer {PERPLEXITY_API_KEY}",
                                                    "Content-Type": "application/json"},
                             json=payload, timeout=wv._TIMEOUT)
    except requests.RequestException as e:
        return dict(verdict="error", parsed=None, usage={}, usd=0.0, citations=[], http_status=None,
                    body=f"{type(e).__name__}: {e}", elapsed_s=round(time.time() - t, 2))
    elapsed = time.time() - t
    time.sleep(wv._RATE_LIMIT_SLEEP)
    out = dict(http_status=resp.status_code, elapsed_s=round(elapsed, 2), body=resp.text, usage={}, citations=[], parsed=None)
    if resp.status_code != 200:
        return dict(out, verdict="error", usd=0.0)
    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
    except (ValueError, KeyError, IndexError, TypeError):
        return dict(out, verdict="error", usd=0.0)
    if content.startswith("```"):   # the same fence stripping as verify_claim
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = None
    usage = data.get("usage", {})
    c = usage.get("cost")
    usd = float(c["total_cost"]) if isinstance(c, dict) and c.get("total_cost") is not None else float(c or 0)
    return dict(out, parsed=parsed, verdict=(parsed or {}).get("verdict", "error"), usage=usage, usd=usd,
                citations=data.get("citations", []))
