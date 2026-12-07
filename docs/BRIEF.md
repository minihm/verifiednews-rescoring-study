# Brief: piece three, VerifiedNews temporal re-verification

*Draft 2026-10-09 for review. Design pass held at the module list; no specs written.*

**Status: pilot stage.** Only small-sample pilots run (the adjudicator probe and the smoke pilot, about 20 claims each, outside the sample). The 1,050-claim sample in §3 is a design target. Nothing at that scale, and nothing over the full history, runs until Min approves it after the pilots report.

* Grounded in `docs/PROBES.md`, `docs/LINKING_PROBE.md`, `docs/VERIFY_PILOT.md` and the amendments in `specs/capture-spec.md`. Where this brief and `PIECES_2_TO_4.md` disagree, the probes win, and the disagreements are listed in §9.*

---

## 1. The question

VerifiedNews assigns every claim a verification tier (CVS, V1 to V5) within its first week, from the evidence available then. Months later, much more is known. **How often do week-one CVS verdicts hold up against a later, better-informed, adjudicated verdict, and does that differ between tiers earned by an individual check and tiers earned mechanically from cluster coverage?**

Secondary: does the week-one source reporting quality score (SRQ) predict which verdicts hold up, and if it does, does that signal come from coverage volume, which rises mechanically with the number of articles, or from the informational components?

**The decision this informs.** Three product decisions, recorded with what was actually decided once the result is in:
1. Whether VerifiedNews keeps publishing cluster-level V2 "Corroborated" for claims that were never individually checked.
2. Whether a single Sonar "denied" should set a claim to V4 "Contested".
3. Whether to add a scheduled re-verification pass at day N, and what N should be.

## 2. Why it can come out either way

The population is 16,181 verifiable claims (factual or attributional) in the pinned main-pipeline set. Their week-one tiers come from 2 different routes:

| Week-one tier | Claims | Of which Sonar-checked in week one | Route to the tier |
|---|---|---|---|
| V1 Verified | 1,967 | 1,672 | Sonar confirmed with an official source, or a fact-check match |
| V2 Corroborated | 13,347 | 2,101 | **11,246 by the mechanical rule alone**: 3+ outlets, 2+ bias categories, mean factuality at least 0.6 |
| V3 Reported | 240 | 160 | 1 credible source |
| V4 Contested | 241 | 241 | Every one set by a Sonar denial |
| V5 Unverified | 386 | 258 | Default |

The mechanical V2 rule reads the coverage of the whole cluster. `run_phase2.py` links every cluster article to every claim in it (PROBES.md §2), so a specific claim can be V2 because its story was widely covered, whether or not those outlets stated that claim. That rule could be a sound proxy, and mechanical V2 may hold up about as well as Sonar-checked V2. It could also be a coverage label presented as corroboration, failing on detail claims. Neither outcome is predictable from the data in hand.

The pilot shows the opposite risk for V4. All 5 week-one denials came back confirmed at T1. At least 2 of those week-one denials were detail disputes (an age 1 year off, a vote margin), and at least 1 was a garbled verdict (`VERIFY_PILOT.md`). With 20 claims none of this is an estimate, but it shows the tiers can fail in both directions.

## 3. Unit, population and sample

- **Unit:** the claim. Claims are nested in clusters (mean 13.6 verifiable claims per cluster), and every interval accounts for that.
- **Population:** the 16,181 verifiable claims within the pinned set (17,332 main-pipeline claims with `claim_sources`, extracted at or before 2026-10-06T02:30:38Z). Analytical (799) and predictive (352) claims are excluded, because their tier ceilings (V3 and V5) make "held up" undefined.
- **Strata:** week-one tier crossed with whether the claim was Sonar-checked in week one, giving 7 strata:

  | Stratum | Population |
  |---|---|
  | V1 Sonar-checked | 1,672 |
  | V1 other | 295 |
  | V2 Sonar-checked | 2,101 |
  | V2 mechanical | 11,246 |
  | V3 | 240 |
  | V4 | 241 |
  | V5 | 386 |

- **Sample:** 150 claims per stratum, 1,050 in total, drawn with a seed recorded at the freeze. Within a stratum, at most 3 claims per cluster, so a few large clusters cannot dominate. The 20 pilot claims are excluded.
- **Why 150:** at a hold-up rate near 0.8, 150 claims give a 95% interval of about ±6.4 points before clustering; the cluster cap keeps the design effect small. That is enough to separate V2 mechanical from V2 Sonar-checked if they differ by about 12 points or more. **n is not a budget lever**; if cost forces a change, the agreement-audit share in §4 moves, not n.
- **Frozen before any T1 call on the sample.** Sample selection after seeing results is the failure this freeze exists to prevent.

## 4. T1: the adjudicated later verdict

T0 is the stored week-one verdict: `claims.cvs_tier`, plus `web_verify_result` where present, as of the freeze. Nothing at T0 is recomputed.

T1 is built in 2 phases:

1. **T1 Sonar.** Every sampled claim is re-checked with the product's own Sonar request (`web_verify.py` at `563942a`, rebuilt only to keep usage and raw output, as in the pilot). Cost measured in the pilot: about $0.004 per claim.
2. **Adjudication, blind.** A different-family model with web search gives a T1 label from primary or strong sources. It must cite the source URL it relies on, and an uncited verdict becomes UNRESOLVABLE. It does not see the T0 tier, the T0 Sonar verdict or the T1 Sonar verdict. It adjudicates:
   - every claim where T1 Sonar disagrees with the stance the T0 tier implies (V1 to V3 imply supported, V4 implies contradicted);
   - every V5 claim;
   - a random 25% of the agreements.

   For agreements that are not adjudicated, the agreed verdict stands as the label. The audited 25% measures how often agreement is wrong, and the estimate is weighted accordingly (a 2-phase design).

**T1 labels:**
- **TRUE:** substance and details supported.
- **PARTLY:** substance true, a stated detail wrong.
- **FALSE:** contradicted.
- **UNRESOLVABLE:** insufficient evidence, not checkable, or no citation.

A separate flag, **MALFORMED**, marks claims with no checkable content, such as "A source confirmed this to Fox News Digital". Extraction quality is reported as its own finding.

**Held up:**
- For V1 to V3, held means TRUE, and PARTLY is reported separately.
- For V4, held means FALSE or PARTLY, meaning the denial had substance.
- For V5 there is no hold-up. The reported measure is the resolution rate, TRUE or FALSE against UNRESOLVABLE.

**Which adjudicator** is settled by the first module, a probe, on cost per claim, citation rate and agreement. The candidates are Gemini with Google Search grounding (key present in the product `.env`) and Claude Opus with web search. Both are a different family from Perplexity Sonar.

**Human audit.** Min labels 30 adjudicated cases, blind to the adjudicator's label, from the same evidence it cited. The adjudicator is accepted if Min agrees on at least 27 of 30. This is the human anchor the linking step lacked, and it is a decision for Min (§10).

## 5. Leakage, addressed

The usual retrospective problem is a model knowing the outcome from training. Here it splits in 2:

- **T0 is stored, not rescored.** No model re-derives a week-one verdict, so nothing from after T0 can enter T0.
- **T1 is meant to know the outcome.** The risk moves to whether T1 is right. 3 controls:
  1. The adjudicator must cite a source, and its verdict is judged on that source, not on recall.
  2. It is blind to every earlier verdict, so it cannot anchor on T0 or on Sonar.
  3. The human audit checks citations as well as labels.

  What cannot be controlled is the adjudicator using recalled knowledge to choose which source to cite. That is stated as a limit.

The pilot already shows the specific failure to guard against: months later, Sonar accepted the figure outlets kept repeating over the primary figure (Wahab's margin, Menefee's age). The adjudicator prompt requires primary figures where they exist, and the human audit is drawn to include disagreements of that kind.

## 6. The SRQ decomposition, kept separate from CVS

SRQ measures how well a story was reported; CVS measures whether a claim is true. The product keeps them structurally separate, and so does the study: SRQ is used only as a **predictor** of CVS hold-up, never combined with it.

Within V2 mechanical, the largest stratum, the analysis fits hold-up (TRUE against not TRUE) on each week-one SRQ component and on the composite, and compares AUCs with bootstrap intervals. The components are coverage volume, factuality, bias diversity and independence, at weights 0.20, 0.30, 0.35 and 0.15. If coverage volume alone predicts about as well as the composite, SRQ's early signal is mostly coverage. This is the decomposition from `PIECES_2_TO_4.md`, now attached to an outcome rather than to score drift.

## 7. What would falsify the expected findings

Directions are stated now so a null is interpretable:
- **H1:** hold-up rate V1 Sonar-checked ≥ V2 Sonar-checked ≥ V3. **Falsified** if V3 holds up at least as well as V2 Sonar-checked, with intervals separated.
- **H2:** V2 mechanical holds up less often than V2 Sonar-checked. **Falsified** if the difference is under 5 points with the interval covering 0. That would mean the coverage rule is as good as an individual check, which is itself the product-relevant result.
- **H3:** V4 holds up (the denial had substance) in under 50% of cases. **Falsified** if the interval lies above 50%.
- **H4:** coverage volume's AUC is within 0.03 of the composite's. **Falsified** if the composite beats it by more than that, with an interval excluding 0.

## 8. Known limits, stated as limits

- T1 is a model verdict anchored by 30 human labels, not ground truth.
- The T1 horizon varies: week-one dates run from 2026-05-05 (the first Sonar run) to 2026-10-06, so the latest strata get only days to weeks of hindsight. The horizon is reported per claim and used as a covariate.
- The product pipeline is live, not dormant. The scoring and tier code has been static since `68c695f` (2026-05-12, a no-op None filter in `compute_srq`) and `563942a` (2026-04-30, the Sonar pass). April claims predate the Sonar pass.
- Stored T0 tiers are the tiers after the week-one Sonar pass, which ran within 7 days for every checked claim.
- Article-based T1 is not used. `LINKING_PROBE.md` showed that coverage linked over 90 days is mostly new events in the same storyline (Fable labels: 0 of 16 same-event after day 30), so that work stands as a finding, not as an instrument.

## 9. Corrections to `PIECES_2_TO_4.md`

| `PIECES_2_TO_4.md` says | The probes found |
|---|---|
| "The project is dormant" | The pipeline ran daily through 2026-10-08. What is static is the scoring code. |
| "The corpus is article-timestamped, so the evidence state at T can be reconstructed" | Article timestamps exist, but cluster membership mutates after scoring (about 9% of determinable lists) and links carry no timestamps. |
| The study rescores SRQ | The primary outcome is CVS hold-up; SRQ becomes a predictor. |

## 10. Cost ceiling and open decisions

**Engine ceiling: $40**, set before design. Estimate:

| Item | Calls | Estimated cost |
|---|---|---|
| T1 Sonar, sample plus smoke pilot | 1,070 | about $4.50 |
| Adjudication: disagreements, all V5, 25% of agreements | about 450 to 550 | $15 to $33 at $0.03 to $0.06 per claim; set by the first module |

If the probe prices adjudication above about $0.06 per claim, the design lowers the agreement-audit share, to no less than 15%, or picks the cheaper adjudicator. Inference spend for the study sessions is reported separately at every module boundary.

**Open decisions for Min:**
1. Accept the human audit of 30 cases, or use a second-model adjudicator instead, which is weaker for the reason in the labeling note of `specs/capture-spec.md`.
2. Confirm the adjudicator candidates.
3. Confirm the 3 product decisions in §1 as the decisions this piece informs.

## 11. What goes public

- **Public:** specs, analysis code, aggregate results, the label taxonomy, and the sampled claim texts with T0 and T1 labels. The claims are drawn from news coverage of public events and figures.
- **Not public:** raw Perplexity and adjudicator responses (provider terms), API keys and `.env`, and the product repo.

## 12. Freeze

Frozen at the freeze module, before any T1 call on the sample:
- the sample: strata, seed, cluster cap, exclusions;
- the T1 procedure: the Sonar request, the adjudicator model and version, its prompt, the adjudication selection rule, and the agreement-audit share;
- the label taxonomy and the hold-up definitions;
- the human-audit criterion;
- the analysis code, including weights and cluster-bootstrap intervals;
- the stopping rules;
- the cost ceiling.

**Justification.** These are the inputs that decide what counts as "held up". The modules before the freeze, the adjudicator probe and the smoke pilot, set values the freeze consumes, so those later specs are dry-read before it commits.

---

## Amendment 1, 2026-10-09: Min's answers and amendments a to f, before module 1

This supersedes the text above wherever they differ. Sections above that are affected: §3 (strata), §4 (blinding, audit, adjudicator), §7 (H1 to H4), §10 (cost), §12 (frozen items).

### Answers to the open decisions

1. **Human audit.** Min audits 30 adjudicated cases himself; the gate is at least 27 of 30 agreeing. If he opts in, it becomes 50 cases with a gate of at least 45. The cases are drawn seeded-random from all adjudicated cases. He is blind to stratum, week-one tier, and which model produced the label.
2. **Adjudicator candidates.** Gemini with Google Search grounding against Claude Opus with web search. Module 1 also measures:
   - whether each cited URL resolves;
   - whether each citation carries a publication date;
   - how often the 2 candidates agree with each other.

   The winner's model version, search configuration, prompt and temperature (or sampling settings where temperature is not accepted) are frozen.
3. **Product decisions.** The 3 decisions in §1 stand. **Age at T1** (days from claim extraction to its T1 adjudication) is a pre-registered covariate. Hold-up is reported by age band: 0 to 30, 31 to 90, 91 to 150 and over 150 days. That gives decision 3 (day N) a curve rather than a single number.

### a. What this brief supersedes

This brief supersedes the in-corpus reconstruction design in `specs/capture-spec.md`, which moves to `specs/archive/capture-spec.md`. **The linking probe ran.** Its results are summarized in `docs/PROBES.md` (section "Linking probe"), and the full report is `docs/LINKING_PROBE.md`.

### b. Taxonomy for verdicts that did not hold up

The adjudicator must give a publication date for every citation. Every non-hold-up is labeled by the date of its earliest dated contradicting source:
- **wrong-at-T0:** that source was published on or before T0 + 7 days, so the information existed in week one;
- **superseded:** that source was published after T0 + 7 days, so the facts changed or emerged later;
- **undated:** no dated contradicting source.

This is a pre-registered secondary analysis. It routes between decision 1 (if wrong-at-T0 dominates, the week-one tier rules are the problem) and decision 3 (if superseded dominates, scheduled re-verification is the remedy).

### c. Blindness

- **T1 Sonar** runs in a fresh context. Its request carries the claim text only, as the product's request does, and no week-one tier or verdict.
- **The adjudicator is fully independent.** It receives the claim text and the date the claim was reported, and returns its own cited verdict. It is never told that a disagreement exists, never shown either Sonar verdict, and never shown which sources or instruments produced earlier verdicts.

  The report date is included because claims such as "37 years old" or "on Friday" cannot be checked without it; it is not a verdict. This is recorded as a choice for the freeze to confirm.

### d. Strata under 150

A stratum whose population is under 150 is taken whole. At the pin, the smallest strata are V3 (240), V4 (241) and V1 other (295), so no stratum is currently under 150. The rule applies if the cluster cap of 3 claims or the exclusions reduce a stratum below 150.

### e. Minimum detectable effects at n = 150 per stratum

All at α = 0.05 two-sided and power 0.8, computed by hand from the standard formulas. Design effect (DEFF) from clustering is 1.0 to 1.2 under the cap of 3 claims per cluster.

**Difference between 2 strata in hold-up rate:**

| Baseline hold-up rate | MDE, DEFF 1.0 | MDE, DEFF 1.2 |
|---|---|---|
| 0.8 | 12.9 points | 14.2 points |
| 0.7 | 14.8 points | 16.2 points |
| 0.5 | 16.2 points | 17.7 points |

The 2-phase estimate (only 10% to 25% of agreements adjudicated) adds variance that is not included here, so these are lower bounds.

**One stratum against a fixed value:** the 95% interval half-width is 7.3 to 8.8 points.

**AUC difference within V2 mechanical** (about 30 non-hold-ups among 150 if hold-up is near 0.8): the MDE is about 0.10 to 0.16, depending on how correlated the 2 AUCs are (Hanley-McNeil standard errors).

**Decision rules.** These replace §7. "Supported" needs the 95% interval to exclude the null; a difference whose interval covers 0 is reported as **inconclusive at this n**, never as "no difference".
- **H1 (tier order).** Supported if V2 Sonar-checked exceeds V3, and V1 Sonar-checked exceeds or equals V2 Sonar-checked, with the V2 against V3 interval excluding 0. Falsified if V3 exceeds V2 Sonar-checked with the interval excluding 0. Only differences of about 13 points or more are reliably detectable.
- **H2 (mechanical against checked V2).** Supported if V2 mechanical is lower than V2 Sonar-checked with the interval excluding 0. Falsified if it is higher with the interval excluding 0. Otherwise inconclusive: **equivalence cannot be claimed at this n**. The earlier "under 5 points" rule is withdrawn because it is below the MDE.
- **H3 (V4 denials).** Supported if the upper interval bound for V4 hold-up is under 50%. Falsified if the lower bound is over 50%. Otherwise inconclusive (half-width about 8 points).
- **H4 (SRQ decomposition).** Restated: the composite's AUC exceeds coverage volume's AUC with the interval of the difference excluding 0. Only gains of about 0.10 or more are detectable. Otherwise inconclusive. **The earlier "within 0.03" equivalence rule is withdrawn:** that margin is far below the MDE, and the study cannot show that coverage volume explains SRQ's signal. It can only fail to show that the other components add to it.

### f. Cost floor and cap

- The agreement-audit share floors at **10%**, replacing 15% in §10.
- If the $40 engine ceiling would break with the share at the floor, adjacent tiers are merged (fewer strata at 150 each). n per stratum and the 10% floor are never reduced.
- The $40 counts inside the standing **$50 cap for piece three, pilots included**.
- Engine spend to date for piece three: **$0.0807** (the verify pilot's Sonar calls, as reported by Perplexity). The Fable labeling run was session inference, reported on the inference side.

**Module 1 spend cap: $8**, inside the $50.

---

## Amendment 2, 2026-10-09: design B and the adjudicator, after modules 1 and 1b

Decided by Min after `docs/ADJUDICATOR_PROBE.md` and `docs/ADJUDICATOR_FOLLOWUP.md`. This supersedes §3, §4 and §10, and amendment 1 where they differ.

### Strata: design B

4 strata, 150 claims each, **600 in total**, drawn under the rules in §3 and amendment 1 (seeded, at most 3 claims per cluster, `specs/exclusions.txt` excluded, strata under 150 taken whole):

| Stratum | Population at the pin |
|---|---|
| V1, Sonar-checked and other merged | 1,967 |
| V2 Sonar-checked | 2,101 |
| V2 mechanical | 11,246 |
| V4 | 241 |

**V3 and V5 are dropped**, which changes 2 things:
- **H1 narrows** to V1 against V2 Sonar-checked. The V3 comparison is gone.
- **The V5 resolution rate is not measured.**

H2, H3 and H4, the age-at-T1 bands and taxonomy b are unchanged. These are the questions behind product decisions 1 to 3.

### Adjudicator: Claude Opus 5.5 (`claude-opus-5-5`), through the Message Batches API, middle settings

| Setting | Value |
|---|---|
| `output_config.effort` | `medium` |
| `web_search_20260209` | `max_uses` 5 |
| `web_fetch_20260209` | `max_uses` 2, `max_content_tokens` 8000 |
| `max_tokens` | 16000 |
| Prompt | `PROMPT` in `probe/adjudicator_probe.py` |
| Fallback model | none |
| `pause_turn` | continued synchronously, up to 2 times |

**Why these settings.** The lean arm (3 searches, no fetch) left 4 of 20 claims UNRESOLVABLE, at least 1 because it hit the search limit, and dated only 59% of citations; taxonomy b needs dates. Module 1's full settings dated 86% but cost about $0.23 per claim synchronously. The middle settings are confirmed or rejected by module 2 before the freeze.

**Gemini was not run.** The key's free tier gives 0 requests for 3.1 Pro and returned 429 for Flash with grounding. **So candidate-against-candidate agreement was never measured.** The human audit is the only independent check on the adjudicator. Opus is a different vendor and model family from Perplexity Sonar, the T0 and T1 instrument. These points are stated as limits.

### Adjudication selection, with the agreement share set by a pre-registered rule

**Adjudicated:**
- every claim where T1 Sonar disagrees with the stance its week-one tier implies (V1 and V2 imply supported, V4 implies contradicted);
- a seeded random share of the agreements.

**The share** is fixed after the T1 Sonar pass, by a mechanical rule written now. It is the largest of 25%, 20%, 15% and 10% for which:

> (adjudication count × module 2's measured mean cost per adjudication) + spend to that point ≤ the $40 ceiling.

**If even 10% does not fit**, strata are merged, V2 Sonar-checked into V1 first, before the share or n is reduced.

### Cost

- Engine spend to date for piece three: **$3.70** (verify pilot $0.08, module 1 $1.84, module 1b $1.78).
- Ceiling for the study: **$40**, inside the $50 piece cap.
- Estimate, unmeasured until module 2: Sonar at about $2.40 for 600 claims, plus adjudication at about $20 to $32, depending on the disagreement rate and the share.

---

## Amendment 3, 2026-10-09: citation dates, after the smoke pilot's date-rate stop

Decided by Min after `docs/SMOKE_PILOT.md` (date rate 66%, under the 75% threshold; 4 of 5 contradicting citations undated).

**Rule.** A citation's date is resolved by `t1/dates.py`:
1. The adjudicator's `published_date`, when it is a YYYY-MM-DD value (`date_source` = `model`).
2. Otherwise, the `page_age` the same URL carried in that adjudication's own `web_search` results. That value has the form "N days ago" and is converted against the batch submission date recorded by `t1/adjudicate.py` (`date_source` = `page_age`).
3. Otherwise, undated.

The adjudicator, its prompt and its settings are unchanged. No smoke rerun is needed, because the rule applies only to stored outputs.

**Effect on the smoke data:** 54 of 56 citations dated (96%), and 5 of 5 contradicting citations dated (37 dates from the model, 17 from `page_age`). This is computed with `t1/dates.py` on `data/smoke_discarded/raw.jsonl`. **Under this rule the smoke date-rate check passes**, and the other 4 smoke checks had passed.

**Pre-registered sensitivity.** `page_age` can be a last-modified age rather than a publication age; a Britannica event page showed "1 days ago". Taxonomy b (wrong-at-T0 against superseded) is therefore reported twice:
- with `page_age` dates;
- with `page_age`-only dates treated as undated.

Where the 2 versions disagree on which category dominates, decision routing (decision 1 against decision 3) is reported as unresolved.

**Spend to date:** $5.87 of $50 (verify pilot $0.08, module 1 $1.84, module 1b $1.78, module 2 $2.16).

---

## Amendment 4, 2026-10-09: adjudicator confirmed, and spend safeguards

Decided by Min.

**Adjudicator.** Claude Opus 5.5 at the middle settings (amendment 2), called through the API. These alternatives were considered and not taken:
- **Sonnet 5.5.** It would save about $12 to $15, but its quality on hard cases is unmeasured.
- **A Claude Code subagent.** It would lose 3 things:
  - enforced blinding, because a subagent can read the repo, including the week-one tiers;
  - the `page_age` search metadata that amendment 3 depends on;
  - per-claim cost accounting and a pinned tool configuration.

**Safeguards.** All 3 apply to every paid module after the freeze. The code is `t1/spend.py`.
1. **Provider-side hard limit (Min sets it up).**
   - A dedicated Anthropic Console workspace with a monthly spend limit of **$45**, and an API key created in that workspace.
   - A Perplexity balance capped at about $5, with auto-reload off.
   - The keys go in the study repo's `.env`, which is gitignored by location. `t1/adjudicate.py` and `t1/sonar.py` use the study `.env` keys when they are present (recorded as `KEY_SOURCE`).
   - **Paid modules after the freeze refuse to run unless both clients report `KEY_SOURCE` = `study`.**
2. **Chunked spending with a gate before every chunk.**
   - Adjudication runs in batches of at most **25** claims.
   - Before each batch, the gate refuses if the study spend plus the batch's worst case would pass the **$40** ceiling, or the piece total would pass the **$50** cap.
   - The worst case is **$0.41** per claim under the frozen per-call limits (5 searches, about 100k input tokens, 16k output tokens), so about $10.25 for a full batch.
   - Near the ceiling, the runner shrinks the last batch to fit the worst-case allowance.
   - Every paid call is recorded in `data/spend_ledger.json`.
3. **A review checkpoint at $30**, 75% of the ceiling.
   - Once study spend reaches $30, the next gate pauses with a status report until Min approves (`data/CHECKPOINT_APPROVED_30`). Overshoot past $30 is bounded by 1 batch.
   - A kill switch, `data/STOP`, refuses the next gate.

**What hitting a limit means.** Completed calls are kept, so nothing is lost or paid twice. The run stops and reports. Continuing is Min's decision, using the pre-registered fallbacks: the agreement share down to its 10% floor, then merging strata. The share is fixed from the measured disagreement rate before any adjudication starts, which makes hitting the ceiling mid-run unlikely.
