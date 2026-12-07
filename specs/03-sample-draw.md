# Module 3: sample draw

*Written 2026-10-09 under `docs/BRIEF.md` amendments 1 to 4. No API calls, no spend. The sample becomes binding at the freeze (module 4), not here.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product DB is opened read-only: `mode=ro`, or `mode=ro&immutable=1` when no `-wal` file is present and no pipeline process is running. No `-wal` file means the DB is closed, and a read-only open cannot create the shared-memory file.

## 1. Objective

Draw the study sample: 150 claims in each of the 4 design-B strata, 600 in total, by a seeded rule fixed in this spec before the draw runs.

## 2. Inputs

- **Product DB (read-only):** `../verifiednews/data/verifiednews.db`.
- **Population.** Claims with all of:
  - `pipeline_version IS NULL`;
  - at least 1 `claim_sources` row;
  - `extracted_at <= '2026-10-06T02:30:38Z'`;
  - `claim_type IN ('factual','attributional')`.
- **Exclusions.** Every claim ID in `specs/exclusions.txt`: the verify pilot (20), the adjudicator probe (14) and the smoke pilot (20), 54 in total.
- **Strata**, each defined on stored week-one values:

  | Stratum | Definition |
  |---|---|
  | V1 | `cvs_tier = 'V1'` |
  | V2_sonar | `cvs_tier = 'V2'` and `web_verified_at IS NOT NULL` |
  | V2_mechanical | `cvs_tier = 'V2'` and `web_verified_at IS NULL` |
  | V4 | `cvs_tier = 'V4'` |

- **Draw rule.**
  - One `random.Random(20261016)` instance is used across the strata, in the order V1, V2_sonar, V2_mechanical, V4.
  - For each stratum: sort the eligible claim IDs ascending, shuffle them with that instance, then walk the shuffled list. Take a claim unless its cluster already has 3 claims in that stratum's sample. Stop at 150.
  - A stratum with fewer than 150 eligible claims under the cap is taken whole, and the shortfall is reported.
- **Seed:** 20261016, fixed here before the draw.

## 3. Outputs

- `sample/sample.csv` (committed), with columns `claim_id, stratum, cluster_id, cvs_tier, web_verify_result, claim_type, extracted_at`. Claim text is not stored here; it is read from the product DB at run time.
- `docs/SAMPLE.md`, giving for each stratum:
  - the population before and after exclusions;
  - claims drawn;
  - distinct clusters, and claims per cluster (1, 2 or 3);
  - claim type mix;
  - extraction month distribution (feeds the age-at-T1 bands);
  - the share of the stratum's population the sample covers.

## 4. Done criteria

1. `sample/sample.csv` has 600 rows. Exactly 150 per stratum, unless a shortfall is reported.
2. No duplicate `claim_id`, and no `claim_id` in `specs/exclusions.txt`.
3. No cluster has more than 3 claims in any one stratum.
4. Running the script a second time produces a byte-identical `sample/sample.csv`. This is checked and stated in the report.
5. Both outputs are committed.
6. `../verifiednews` `git status --short` is the same before and after the run.

## 5. Permitted downstream changes

Report formatting.

## 6. Forbidden changes

- Changing the seed, population, strata, cap or exclusions after the draw.
- Redrawing to change the sample's composition.
- Calling any API.

## 7. Stop condition

- If any stratum falls short of 150, stop and report before module 4. Whether to proceed is Min's decision.
- Otherwise, stop after the report. The freeze is module 4 and needs its own approval.
