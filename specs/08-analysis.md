# Module 8: frozen analysis

*Post-freeze. The analysis code is frozen; see `docs/FREEZE.md`.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only, for the week-one SRQ components. No API calls.

## Context, for a cold session

Modules 5 to 7 produced, for the 600 sample claims:
- a T1 Sonar agreement flag;
- for a selected subset, a blind adjudicated verdict;
- a passed human audit of the adjudicator.

This module computes the pre-registered results with the frozen code in `t1/analysis.py`. The definitions are in that file's docstring and in `docs/FREEZE.md`.

## 1. Objective

Produce the pre-registered results: hold-up by stratum, H1 to H4 under their decision rules, hold-up by age band, and failure timing with its sensitivity version.

## 2. Inputs

- `sample/sample.csv`, `data/study/t1_sonar.jsonl`, `results/adjudication_selection.csv` and `data/study/adjudications.jsonl`.
- `docs/AUDIT_RESULT.md` showing PASS. The runner refuses otherwise (exit 11).
- **Week-one SRQ components** for H4, read from `claims` and `claim_sources`:
  - composite, factuality and bias diversity as stored;
  - coverage volume = min(`srq_source_count` / 10, 1);
  - independence = min(distinct `claim_sources.source_domain` / 6, 1).
- **Frozen code:**
  - `t1/analysis.py`: the estimator, outcomes, bootstrap, decision rules, age bands and failure timing;
  - `t1/run_analysis.py`: assembly and report;
  - `t1/dates.py`: citation dates.
- **Command:** `PYTHONDONTWRITEBYTECODE=1 ../verifiednews/.venv/bin/python t1/run_analysis.py`, from the study repo root.

## 3. Outputs

- `results/claims_labeled.csv` (committed): `claim_id, stratum, agrees, adjudicated_with_valid_label, weight, label, outcome, age_days`.
- `docs/RESULTS.md` (committed), containing:
  - hold-up by stratum, with cluster-bootstrap and FPC intervals, the secondary rate, and counts of adjudicated, UNRESOLVABLE, PARTLY and MALFORMED claims;
  - H1 to H4, each with its estimate, interval and verdict;
  - hold-up by age band;
  - failure timing, with and without `page_age` dates, and the routing.

## 4. Done criteria

1. Both outputs exist and are committed.
2. Re-running produces identical outputs, because the bootstrap seeds are fixed.
3. No frozen file differs from the freeze: `git diff freeze-v1 -- t1/ sample/ specs/` prints nothing.

## 5. Permitted downstream changes

- Formatting of `docs/RESULTS.md`.
- **Additional analyses**, labeled "exploratory, not pre-registered" in a separate section or file. They do not replace any pre-registered result.

## 6. Forbidden changes

- Any change to `t1/analysis.py`, `t1/run_analysis.py`, `t1/dates.py` or the inputs.
- Changing an outcome mapping, interval method, decision rule, age band or weight.
- Imputing claims without a valid label. They are missing: they get weight 0, and within their (stratum, agreement) cell the cell's weight is spread over the labeled claims (missing at random within the cell; `t1/analysis.py:weights`). Their count appears in `docs/ADJUDICATION_PASS.md`.

## 7. Stop condition

- If any stratum has fewer than 20 resolved, adjudicated claims, `t1/run_analysis.py` flags it in `docs/RESULTS.md` and prints "not applied" in place of the verdict of every hypothesis that uses it (the rate is still shown). Report this to Min in the module's closing message.
- Otherwise, stop after the report. Module 9 (write-up and decision record) follows.
