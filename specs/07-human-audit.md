# Module 7: blinded human audit of the adjudicator

*Post-freeze. Frozen inputs are listed in `docs/FREEZE.md`.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. No API calls.

## Context, for a cold session

The study's later reference verdict comes from Claude Opus 5.5 with web search (module 6). No second model was compared, because the Gemini key had no quota. So this audit is the only independent check on the adjudicator (`docs/BRIEF.md` amendments 1 and 2). Min labels a seeded random set of adjudicated claims from the same cited evidence, without seeing stratum, week-one tier or which model produced the label. The analysis (module 8) refuses to run unless this audit passes.

## 1. Objective

Measure agreement between Min and the adjudicator on the hold-up outcome, and gate the analysis on it.

## 2. Inputs

- `data/study/adjudications.jsonl` from module 6. Only claims with a valid label are eligible (`t1/adjudicate.py:validate`). If fewer than n are eligible, the draw refuses (exit 6).
- The claim text, read from the product DB (read-only) by `t1/common.py:claim_texts`.
- **n:** 30, with a gate of at least 27 agreeing. Or **50**, with a gate of at least 45, if Min opts in before the draw. The choice is recorded in the draw command (`--n 30` or `--n 50`).
- **Draw.** `random.Random(20261019).sample(sorted eligible claim IDs, n)`, in `t1/run_audit.py draw`.
- **Sheet.** `t1/audit_sheet.py`. Columns: `audit_id, claim, report_date, adjudicated_label, explanation, citations, auditor_label, auditor_note`.
  - Citation dates are resolved by `t1/dates.py`.
  - The sheet carries no stratum, no tier, no Sonar verdict and no model name. Before anything is written, the adjudicator-written fields (explanation, citation publisher) are redacted: any term in `t1/audit_sheet.py:FORBIDDEN_TERMS`, matched case-insensitively at word boundaries, becomes `[redacted]`, unless the term also occurs in the claim text, which is shown verbatim. A post-redaction scan then refuses to write (exit 7) if anything remains.
- **Labels Min uses.** These are the adjudicator's definitions:
  - **TRUE:** the substance and stated details are supported.
  - **PARTLY:** the substance is true but a stated detail (number, date, name, place) is wrong.
  - **FALSE:** contradicted.
  - **UNRESOLVABLE:** insufficient evidence, or no checkable content.

  Min judges each claim from the cited sources. He may open them, and he may search further.
- **Agreement.** Counted on the hold-up outcome, not the exact label. Both labels are mapped through the claim's stratum by `t1/analysis.py:outcome`:
  - V1 and V2: TRUE is held; PARTLY and FALSE are not held.
  - V4: FALSE and PARTLY are held; TRUE is not held.
  - UNRESOLVABLE is unresolved.

  Both labels UNRESOLVABLE counts as agreement. Exact-label agreement is reported alongside.

## 3. Outputs

- `labeling/audit_sheet.csv` (committed blank at the draw; committed again with Min's labels).
- `data/study/audit_key.csv` (gitignored): `audit_id, claim_id, stratum, adjudicated_label`. Min does not open it.
- `docs/AUDIT_RESULT.md`: PASS or FAIL, the counts, and a per-case table.

## 4. Steps

1. From the study repo root, run `PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python t1/run_audit.py draw --n 30` (or `--n 50`). Commit `labeling/audit_sheet.csv`.
2. Min fills in `auditor_label` for every row, and `auditor_note` optionally, then saves the file as CSV.
3. Run `PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python t1/run_audit.py score`. It exits 0 on PASS and 9 on FAIL. Commit `labeling/audit_sheet.csv` and `docs/AUDIT_RESULT.md`.

## 5. Done criteria

1. Every row has a valid `auditor_label`. The scorer refuses otherwise (exit 8).
2. `docs/AUDIT_RESULT.md` is committed. The blank sheet's commit precedes the labeled sheet's commit.

## 6. Permitted downstream changes

Report formatting.

## 7. Forbidden changes

- Redrawing the sheet (the draw refuses if a sheet exists).
- Changing a label after scoring.
- Showing Min the stratum, tier or model before he labels.

## 8. Stop condition

- **FAIL** (agreement below the gate) is a stop condition for the study. Module 8 does not run, and the sequence returns to design.
- **PASS:** stop after the report. Module 8 runs next.
