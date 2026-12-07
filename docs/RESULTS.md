# Results

*Produced by `t1/run_analysis.py` with the frozen analysis (`docs/FREEZE.md`).*

Resolved, adjudicated claims per stratum: V1 40, V2_sonar 37, V2_mechanical 41, V4 117.

## Hold-up by stratum

*FPC intervals are reported unclipped; a hold-up rate cannot exceed 100%.*

| Stratum | Hold-up | 95% CI (cluster bootstrap) | 95% CI (FPC) | Secondary (PARTLY counted as held) | Adjudicated with a valid label | UNRESOLVABLE | PARTLY | MALFORMED |
|---|---|---|---|---|---|---|---|---|
| V1 | 98.6% | 96.3% to 100.0% | 96.7% to 100.5% | 99.3% | 45 | 5 | 1 | 3 |
| V2_sonar | 94.8% | 87.2% to 99.4% | 88.6% to 100.9% | 99.3% | 47 | 10 | 3 | 7 |
| V2_mechanical | 96.4% | 89.9% to 100.0% | 90.7% to 102.2% | 99.3% | 49 | 8 | 1 | 7 |
| V4 | 23.9% | 13.5% to 35.1% | 17.3% to 30.5% | 23.9% | 134 | 17 | 11 | 12 |

## Hypotheses (decision rules in `docs/BRIEF.md` amendment 1 item e, as narrowed by amendment 2)

- **H1** V1 minus V2_sonar: 3.8% (95% CI -1.4% to 12.1%): **inconclusive at this n**.
- **H2** V2_sonar minus V2_mechanical: -1.7% (95% CI -10.4% to 7.2%): **inconclusive at this n**.
- **H3** V4 hold-up 23.9% (FPC 95% CI 17.3% to 30.5%), against 50%: **supported**.
- **H4** AUC composite minus coverage volume, V2_mechanical: -0.122 (95% CI -0.261 to 0.246): **inconclusive at this n**. AUCs: composite 0.133, coverage_volume 0.255, factuality 0.574, bias_diversity 0.135, independence 0.144.

## Hold-up by age at T1 (descriptive; feeds decision 3)

*"Adjudicated" counts claims with a valid label, including UNRESOLVABLE. The hold-up rates exclude UNRESOLVABLE claims, so they are computed on resolved claims: 29, 59 and 30 per band for the supported group, and 17, 42 and 58 for V4.*

| Group | Age band (days) | Adjudicated | Hold-up | 95% CI |
|---|---|---|---|---|
| supported | 0-30 | 36 | 96.7% | 92.0% to 100.0% |
| supported | 31-90 | 71 | 98.6% | 96.7% to 100.0% |
| supported | over 90 | 34 | 92.8% | 81.5% to 100.0% |
| V4 | 0-30 | 19 | 17.9% | 0.0% to 45.7% |
| V4 | 31-90 | 48 | 29.8% | 10.0% to 49.8% |
| V4 | over 90 | 67 | 21.6% | 9.4% to 34.1% |

## Failure timing (taxonomy b; amendment 3 sensitivity)

- With page_age dates: wrong_at_t0 94.8%, undated 4.4%, superseded 0.9%.
- With page_age-only dates treated as undated: undated 14.1%, wrong_at_t0 85.0%, superseded 0.9%.
- Routing: **decision 1 (week-one tier rules)**.
