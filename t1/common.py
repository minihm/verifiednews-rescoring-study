"""Shared paths and loaders for the study runners (modules 5 to 8)."""

import csv
import json
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDY / "probe"))
from adjudicator_probe import open_db  # noqa: E402,F401

SAMPLE = STUDY / "sample" / "sample.csv"
STUDY_DATA = STUDY / "data" / "study"
SONAR_OUT = STUDY_DATA / "t1_sonar.jsonl"
ADJ_OUT = STUDY_DATA / "adjudications.jsonl"
SELECTION = STUDY / "results" / "adjudication_selection.csv"
AUDIT_SHEET = STUDY / "labeling" / "audit_sheet.csv"
AUDIT_KEY = STUDY_DATA / "audit_key.csv"
AUDIT_RESULT = STUDY / "docs" / "AUDIT_RESULT.md"
STRATA = ("V1", "V2_sonar", "V2_mechanical", "V4")
MODULE2_MEAN_ADJ_USD = 0.1041          # docs/SMOKE_PILOT.md, measured
SHARES = (0.25, 0.20, 0.15, 0.10)       # docs/BRIEF.md amendment 2
SELECTION_SEED = 20261018
AUDIT_SEED = 20261019


def load_sample() -> list[dict]:
    with open(SAMPLE) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["claim_id"], r["cluster_id"] = int(r["claim_id"]), int(r["cluster_id"])
    return rows


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in open(path)] if path.exists() else []


def append_jsonl(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def claim_texts(ids: list[int]) -> dict[int, str]:
    db = open_db()
    out = {r["id"]: r["claim_text"] for r in db.execute(
        f"SELECT id, claim_text FROM claims WHERE id IN ({','.join('?' * len(ids))})", ids)}
    db.close()
    return out
