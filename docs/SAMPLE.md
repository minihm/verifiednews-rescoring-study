# Study sample

*Drawn 2026-10-09T05:57:25Z by `t1/sample.py` per `specs/03-sample-draw.md`. Seed 20261016. No API calls. Binding from the freeze (module 4).*

## Checks

- Rows: 600 (target 600). Duplicates: 0. IDs from `specs/exclusions.txt`: 0. At most 3 claims per cluster per stratum: yes.
- A second draw is byte-identical: yes. Product repo unchanged: yes.

## Per stratum

| Stratum | Population | After exclusions | Drawn | Share of population | Distinct clusters | Clusters with 1 / 2 / 3 claims | factual / attributional |
|---|---|---|---|---|---|---|---|
| V1 | 1,967 | 1,953 | 150 | 7.6% | 120 | 96 / 18 / 6 | 148 / 2 |
| V2_sonar | 2,101 | 2,089 | 150 | 7.1% | 115 | 86 / 23 / 6 | 78 / 72 |
| V2_mechanical | 11,246 | 11,239 | 150 | 1.3% | 136 | 124 / 10 / 2 | 108 / 42 |
| V4 | 241 | 230 | 150 | 62.2% | 106 | 71 / 26 / 9 | 110 / 40 |

Shortfall: none.

## Extraction month by stratum

The age at T1 is measured from these dates.

| Month | V1 | V2_sonar | V2_mechanical | V4 |
|---|---|---|---|---|
| 2026-04 | 0 | 0 | 1 | 0 |
| 2026-05 | 11 | 16 | 28 | 14 |
| 2026-06 | 10 | 23 | 27 | 36 |
| 2026-07 | 36 | 30 | 25 | 43 |
| 2026-08 | 29 | 31 | 34 | 22 |
| 2026-09 | 53 | 43 | 27 | 33 |
| 2026-10 | 11 | 7 | 8 | 2 |

V4 note: every V4 claim was set by a week-one Sonar denial. Week-one Sonar results in the V2_sonar draw: {'confirmed': 150}.
