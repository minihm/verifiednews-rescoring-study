> **Archived 2026-10-09.** Superseded by `docs/BRIEF.md` (amendment 1, item a). Kept as the record of the GDELT capture and the in-corpus reconstruction, including the linking-instrument rules and the labeling result.

# Capture spec: post-ingest GDELT coverage per cluster

*Written 2026-10-08, before any capture request was sent. Committed before the run; its commit timestamp precedes the first entry in `docs/CAPTURE_LOG.md`. If any value below changes after the run starts, amend this file with a dated note at the end. Do not edit values in place.*

This module runs no test suite, makes no commits to the system-under-study repo (`../verifiednews`), writes no spec-change notes, and modifies no system code. The product repo and its database are read-only for this module. No LLM calls, no paid APIs, and no SRQ or CVS computation on captured data.

---

## 1. Objective

For every sampled cluster, capture as-fetched GDELT DOC 2.0 responses for the window (T0, T0+90d], using the cluster's ingest-time corroboration query, plus a count-only record of post-scoring changes to the cluster's stored article list.

## 2. Inputs

**Product DB (read-only):** `../verifiednews/data/verifiednews.db`, opened with `mode=ro`.

**Population.** Every cluster that has at least one main-pipeline claim. A main-pipeline claim has `claims.pipeline_version IS NULL` and at least 1 `claim_sources` row. The pipeline is still live, so the population is pinned to the claims that existed at probe time: `claims.extracted_at <= '2026-10-06T02:30:38Z'`. That gives 17,332 claims. Clusters must also still exist in `topic_clusters`. Result: **1,182 clusters**. Clusters referenced by claims but missing from `topic_clusters` are counted in the log and excluded, because they have no T0 and no member list.

**T0** (the cluster's score time):
1. `cluster_score_history.scored_at` for the cluster (at most 1 row per cluster, per PROBES.md §2).
2. Otherwise `cluster_score_history_v1.scored_at`.
3. Otherwise `topic_clusters.created_at`.

The source used is recorded per cluster.

**Strata.** Calendar month of T0 in UTC. Population sizes at the cutoff:

| Stratum | 2026-04 | 2026-05 | 2026-06 | 2026-07 | 2026-08 | 2026-09 | 2026-10 |
|---|---|---|---|---|---|---|---|
| Clusters | 27 | 167 | 204 | 247 | 246 | 246 | 45 |

**Sample.** In each stratum, draw `min(300, N_stratum)` clusters with `random.Random(20261008)`: list the cluster IDs in ascending order, call `rng.sample(ids, k)` once per stratum, and process strata oldest first, reusing the same `rng` instance. **No stratum reaches 300, so the sample is a census of all 1,182 population clusters.** Clusters are still processed in drawn order, so that a stratum cut short by a block leaves a random subset attempted rather than the lowest IDs.

**Window.** `startdatetime = T0` (format `YYYYMMDDHHMMSS`, UTC). `enddatetime = min(T0 + 90 days, capture time)`. The window counts as open, and is truncated, when T0 + 90 days is later than capture time. The left bound is exclusive: returned articles with `seendate <= T0` are kept in raw storage and flagged `in_window = 0` in normalized rows. GDELT's seendate resolution is 15 minutes.

**Query construction, reused verbatim from the product repo:**

- Query builder: `_generate_corroboration_query` and `_CORR_STOPWORDS` in `scripts/run_phase1.py`. They were introduced in commit `68c695f` (2026-05-12) and are unchanged through `9f420b5` (2026-06-03, the file's last commit; the working tree matches it). The capture script loads both from `git show 9f420b5:scripts/run_phase1.py` by parsing the source and executing only those two definitions. It does not import `run_phase1.py`, because importing it attaches a log file handler under the product's `logs/` directory. The sha256 of the extracted source is recorded in `run_meta`.
- Title input: the title query in `_corroborate_clusters_with_gdelt` (same file), `GROUP_CONCAT(a.title)` over `cluster_articles` joined to `articles` with `a.title IS NOT NULL`. That function's selection filters (`article_count >= 3`, top 12 by `srq_composite` per week) chose which clusters got corroborated. They are not part of query construction and are not applied, because the sample defines the clusters.

  Two specified adjustments are applied, and both are recorded:
  1. Titles come from members with `articles.ingested_at <= T0`. This reconstructs the ingest-time input; later members include the corroboration additions that PROBES.md §2 found mutate clusters after scoring. The query from current membership is also stored as `query_now`, and `query_differs` is recorded. `query_now` is never sent.
  2. Titles are ordered by `ca.url_hash`, the `cluster_articles` primary-key order the original unordered `GROUP_CONCAT` would normally follow. This makes word-frequency ties reproducible.
- If the builder returns `None` (fewer than 2 titles, or no usable words), no request is sent and the cluster is recorded as `no_query`, matching ingest-time behavior.

**Request.** `GET https://api.gdeltproject.org/api/v2/doc/doc` (`config.GDELT_BASE_URL`) with `query`, `mode=ArtList`, `maxrecords=100` (`config.GDELT_MAX_RECORDS`), `format=json` and `sort=DateDesc`. These are the same parameters as `fetch_gdelt_articles` in `src/ingest/gdelt.py` (commit `6a4f0cf`, unmodified in the working tree), with one change: `timespan` is replaced by `startdatetime`/`enddatetime`. This is the minimum change that expresses a historical window. `fetch_gdelt_articles` itself is not called, because it accepts only a relative timespan and discards the raw response. Its English-only filter is not applied at capture; language is stored instead.

**Rate limits and backoff.**
- At least 6 s between any 2 requests. GDELT asks for 1 request per 5 s.
- On HTTP 429, timeout or connection error: wait 15, 45, then 120 s (the verbatim `_RETRY_429_TIMEOUT` from `gdelt.py`), then extend with 300 and 600 s. After those 5 retries the cluster is recorded `rate_limit_exhausted`.
- On an empty body or unparseable JSON that is not the rate-limit message: wait 5, then 20 s (verbatim `_RETRY_EMPTY`), then classify (see Done criteria).

## 3. Outputs

All under `../verifiednews-rescoring-study/`.

**`data/capture.sqlite`** (gitignored by location; never committed). Tables:
- `run_meta`: spec commit, product commits used, extracted builder sha256, seed, population cutoff, capture start and end times.
- `sample`: `cluster_id, stratum, draw_order, t0, t0_source, window_start, window_end, window_truncated, n_titles_t0, query_t0, query_now, query_differs, status`.
- `requests`: every HTTP attempt, `cluster_id, attempt, requested_at, params_json, http_status, elapsed_s, body` (raw, as fetched), `classification`.
- `articles`: normalized rows from the final successful response, `cluster_id, url, domain, seendate, title, language, sourcecountry, url_mobile, socialimage, in_window, in_product_corpus` (exact URL match against product `articles.url`), `is_member_now` (URL is in the cluster's current member list).
- `mutation` (part 4 of the task): `cluster_id, link_ts_present, members_now, members_ingested_after_t0, snapshot_table, snapshot_pipeline_version, snapshot_count_implied, snapshot_count_basis, list_differs`.

**`docs/CAPTURE_LOG.md`**, one section appended per completed stratum: clusters attempted, statuses by count, clusters with at least 1 in-window article, the in-window article count distribution (min, quartiles, max, count of responses at the 100 cap), rate-limit incidents (429 count, total backoff seconds, exhausted clusters), refusals with the refused date, `query_differs` count, the part 4 mutation counts, and wall clock. Committed after each stratum.

**Part 4 definitions** (count only, read from stored product data):
- `link_ts_present`: 1 if `cluster_articles` has any column besides `cluster_id` and `url_hash` (checked with `PRAGMA table_info`), else 0. At spec time the table has only those 2 columns, so the expected value is 0 for every cluster.
- `members_ingested_after_t0`: members with `articles.ingested_at > T0`.
- `snapshot_count_implied`: the article count the snapshot row was computed on, where the stored row determines it.
  - `run_phase1_v1` and `run_weekly_v1` rows store `coverage_volume = min(n/10, 1)`. When the value is below 1.0 and `topic_clusters.is_syndicated = 0`, n = round(value × 10), basis `cov_ratio`.
  - `v1.0` and `backfill_v1` rows store the raw count, basis `raw_count`.
  - Otherwise NULL, basis `indeterminate_capped` or `indeterminate_syndicated`.
- `list_differs`:
  - 1 when the implied count is known and differs from `members_now`, or when the value is capped and `members_now` is below 10.
  - 0 when the implied count is known and equal.
  - NULL when indeterminate.

## 4. Done criteria

1. Every sampled cluster has exactly 1 `sample` row, with status one of `captured`, `no_query`, `rate_limit_exhausted`, `query_error`, `skipped_after_refusal` or `not_attempted_hard_block`.
2. Every `captured` cluster has at least 1 `requests` row with a non-empty `body` and HTTP 200, and its `articles` row count equals the length of that body's `articles` array.
3. Every sampled cluster has exactly 1 `mutation` row.
4. `docs/CAPTURE_LOG.md` has 1 section per stratum attempted, each committed in its own commit.
5. Response classification:
   - `ok`: JSON with an `articles` key, or `{}`, meaning zero results.
   - `rate_limited`: the body contains "limit requests", or HTTP 429.
   - `date_refused`: a non-JSON or error body whose text mentions a date, time or range ("date", "time", "range", "month", "timespan").
   - `query_error`: any other non-JSON or error body.
6. No file under `../verifiednews` is modified: its `git status --short` output is the same before and after the run.

## 5. Permitted downstream changes

- How progress is printed, what extra diagnostics are logged, and how the log is formatted.
- Raising the minimum spacing above 6 s, or adding longer backoff steps, if GDELT keeps returning 429 (record the change in the log).
- Resuming an interrupted run: clusters with a final status are skipped, and the rest are processed in their original draw order.

## 6. Forbidden changes

- Changing the population, cutoff, seed, strata, sample rule, window definition, T0 definition, query builder, title input rule or request parameters without a dated amendment here before further capture.
- Writing new GDELT queries, adding control queries, or retrying a stratum after a `date_refused`.
- Computing any SRQ component or CVS tier on captured data.
- Writing to the product repo or DB, or calling any LLM or paid API.

## 7. Stop condition

- **Date refusal.** Record the refused `startdatetime`/`enddatetime` in the log, mark the stratum's remaining clusters `skipped_after_refusal`, and move to the next stratum. The refusal boundary is itself a finding.
- **Hard block.** 3 consecutive clusters end `rate_limit_exhausted`, or any HTTP 403 from GDELT. Mark all remaining clusters `not_attempted_hard_block`, write and commit the log section for the current stratum, and stop.
- **Silent refusal suspected.** If a stratum finishes with every `captured` cluster returning 0 articles, flag it in the log. Do not retry; continue.
- **Normal end.** Stop after all 7 strata, oldest first.

---

## Amendment 2026-10-08, before any capture request

**T0 is `topic_clusters.created_at` for every cluster.** This replaces the 3-step T0 rule in §2.

Reason: the pre-run dry run showed that the old rule gave every 2026-04 cluster the same T0, 2026-04-29T07:51:08Z. That is the time of the bulk `v1.0` backfill into `cluster_score_history_v1`, not the cluster's ingest or score time. For those 27 clusters the backfill row was written 14 to 25 days after the cluster was created; for example, cluster 15464 was created 2026-04-04T09:17:02Z and its first claim extracted 2026-04-04T10:09:23Z. For the other 1,155 population clusters (1,140 in `cluster_score_history`, 15 `run_phase1_v1` rows in `cluster_score_history_v1`), `scored_at` is within 60 s of `created_at`, so their T0 is unchanged in substance. Strata sizes are unchanged: 27, 167, 204, 247, 246, 246, 45.

The part 4 comparison still uses the cluster's snapshot row. For the 27 `v1.0` clusters, that row is the backfill computed on 2026-04-29, so `list_differs` for them compares the current list against the backfill-time count.

---

## Amendment 2, 2026-10-08, after cluster 1 of 1,182 was captured (founder decisions)

Recorded here so they do not live only in a chat. Items 1 to 4 are pre-registration inputs for the design pass. Items 5 to 7 change the capture.

1. **Unit and n.** The scoring unit is the cluster. The study is a census of n = 1,182 clusters, with the 17,332 claims as the nested secondary unit. The draw rule in §2 is unchanged; it yields a census because no stratum reaches 300.
2. **Primary instrument keeps the cap.** `maxrecords=100`, `sort=DateDesc`, as at ingest. T1 is measured with the instrument the pipeline itself uses. For a capped cluster, the captured set is the source mix at the end of the window; coverage volume is pinned at its ceiling either way, because the code divides by 10. The cap removes the thickening trajectory for capped clusters only.
3. **Conditional robustness pass.** If the 2026-04 stratum's capped share exceeds 20%, a split-window full-coverage pass runs after the census, on a small random subsample of capped clusters only. Its subsample size and seed are set and committed before it runs. If the capped share is 20% or less, the trajectory sub-question uses uncapped clusters, with capping stated as the selection rule.
4. **T1 set** = stored article list ∪ captured set, deduplicated by URL, so articles arriving between creation and score write are not double-counted. This is an analysis rule; the capture stores both inputs. Overlap is recorded by exact URL (`is_member_now`) and by normalized URL (`is_member_now_norm`: scheme, `www.`, query, fragment and trailing slash stripped, host lowercased).
5. **Score-write timestamp per cluster.** `mutation.snapshot_scored_at` (first snapshot row) and `mutation.backfill_lag_s` (seconds after `created_at`) are added, to be used as a covariate. Backfilled from stored product data for the existing DB.
6. **Log additions per stratum:**
   - the feasibility gate: captured clusters with at least 1 in-window article beyond the stored list, by exact and by normalized URL;
   - the distribution of added articles per cluster;
   - the capped share as a percentage;
   - the score-write lag count;
   - the pacing in force.
7. **Pacing (operational, permitted under §5).** Minimum spacing raised from 6 s to 20 s. At 6 s, 7 of the first 8 requests drew HTTP 429 and 11 min of backoff. The backoff schedule and the hard-block rule are unchanged.

**Instrument validation, before the freeze.** Run the rebuilt call and the product's `fetch_gdelt_articles` (`src/ingest/gdelt.py` at `6a4f0cf`) back to back on 3 topics: the `query_t0` of draw orders 0, 1 and 2 in the 2026-10 stratum.
- The original uses `timespan="7d"`.
- The rebuilt call uses `startdatetime`/`enddatetime` = now minus 7 days to now.
- Both results are compared as URL sets after the original's English filter is applied to both.

If the sets reconcile, the rebuilt call is the ingest instrument; if not, the difference is a finding. The validation runs outside the capture's rate budget: after the census, or in a pause between strata. It is recorded in `docs/CAPTURE_LOG.md`.

---

## Amendment 3, 2026-10-08: in-corpus reconstruction replaces the GDELT capture

**This amendment supersedes §1 to §7 and amendments 1 and 2 wherever they describe the GDELT capture.** Still in force:
- the population pin (17,332 claims, 1,182 clusters, cutoff 2026-10-06T02:30:38Z);
- T0 = `topic_clusters.created_at` (amendment 1);
- the census and nested-unit statement (amendment 2, item 1);
- the score-write timestamp as a covariate (amendment 2, item 5);
- the part 4 mutation definitions.

### Why GDELT was abandoned

GDELT was removed from the product pipeline in commit `9f420b5` (2026-06-03; `scripts/run_phase1.py:1127`, "Step 3.5 (GDELT corroboration) removed"). Earlier, GDELT ingest pre-queries had also been removed (`run_phase1.py:643` and `:665`). GDELT was never the evidence instrument for 95% of the population:

| Month | Clusters | RSS only at ingest |
|---|---|---|
| 2026-04 | 27 | 3 (24 had GDELT category-query articles; none had per-cluster corroboration) |
| 2026-05 | 167 | 139 (2 had GDELT ingest articles, 28 had corroboration) |
| 2026-06 to 2026-10 | 988 | 988 |
| **Total** | **1,182** | **1,128** |

A GDELT T1 would therefore measure a change of instrument as well as a change of time. The 11 clusters already captured showed 0 URL overlap with the stored lists, which is consistent with that. Amendment 2's same-instrument rationale for keeping the 100-record cap rested on a false premise and no longer applies.

**Archive.** The partial capture (11 of 1,182 clusters captured, 863 article rows, raw responses for 32 requests) is kept, not deleted, at `data/archive/gdelt_capture_2026-10-08/` (`capture.sqlite`, `capture_run.out`, `CAPTURE_LOG_header_only.md`). It is gitignored by location. `capture/capture.py` stays in the repo as the code that produced it and is not run again.

### The in-corpus design

- **T0 list.** The stored scored article list: `cluster_articles` members with `articles.ingested_at <= T0`. For claims, the secondary unit, the T0 list is the claim's `claim_sources` rows.
- **T1 list.** T0 list ∪ production-ingested articles in (T0, T0 + 90 d] that are linked to the cluster as the same story, deduplicated by `url_hash`. Production already ran the RSS instrument daily over the whole observation window and stored every article it ingested, so T1 uses the product's own instrument and needs no external API.
- **Window.** (T0, min(T0 + 90 d, corpus cutoff)] by `articles.ingested_at`. The corpus cutoff is the maximum `ingested_at` in the product DB at the frozen run, recorded in the run output. A window counts as truncated when T0 + 90 d is later than the cutoff.
- **Candidate pool.** The production clustering pool rule in `scripts/run_phase1.py` (the category query near line 940): titled articles whose `category` equals the cluster's `topic_clusters.category` or is NULL. Also required:
  - `published_at` is NULL or later than T0, so old items re-ingested after T0 do not count as new evidence;
  - the article is not already a T0 member.

  The production query's `covered_in_week` gate is not applied. It is an episode-selection rule, not an evidence rule.
- **Scoring code, pinned as is.** `src/verify/scorer.py` at commit `68c695f`, unmodified in the working tree (sha256 prefix `49c64b4cbb719cda`). The SRQ constants and `FACTUALITY_MAP` in `config.py` are unchanged since `07decec` (block sha256 prefix `5a8ba840ea3667b1`); `config.py` has other uncommitted changes that do not touch them. No SRQ is computed until a later module's spec says so.

### The linking instrument

Cross-day linking is a **new application** of the production clustering rule. Production clusters within a single run's article pool and never links across days; its storyline tables (`watchlist_items`, `watchlist_clusters`) are empty.

- **Model.** `EMBEDDING_MODEL = "all-MiniLM-L6-v2"` (`config.py:458`), loaded through sentence-transformers 5.3.0 (torch 2.11.0, CPU) from the local Hugging Face cache, offline, at revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. The cache holds 2 snapshots (`1110a243`, `c9745ed1`). Their `model.safetensors` (sha256 `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`), tokenizer and config are identical, so the choice between them does not affect embeddings.
- **Input.** The article title only, as `src/process/cluster.py` (commit `07decec`) embeds it.
- **Distance.** Cosine distance, 1 minus cosine similarity.
- **Rule.** Average linkage, article against members, not article to centroid. A candidate article *a* links to cluster *C* when the mean, over all T0 members *m* of *C*, of the cosine distance between *a* and *m* is at most the threshold θ. This is the merge criterion `AgglomerativeClustering(metric="cosine", linkage="average")` applies to a single article against a cluster. Linked articles are never added to the comparison set, so links cannot chain.
- **Threshold.** Production uses θ = 0.30 (`CLUSTER_DISTANCE_THRESHOLD`, `config.py:459`). The linking probe reports 0.25, 0.30 and 0.35. θ is frozen after the probe and the human labeling below, and before any SRQ is computed.

### Precision criterion, written before labeling

A random sample of 50 linked (cluster, article) pairs at θ = 0.30, drawn with seed 20261010 (`random.Random(20261009 + 1)`) from all linked pairs over the 1,182 clusters, is labeled same-story yes/no by Min. The labeling file shows no distances. The labels file is `labeling/link_pairs_t030_n50.csv`.

- **Acceptance: at least 45 of 50 pairs (90%) labeled yes.** If met, θ = 0.30 is frozen.
- **If 44 or fewer:** θ = 0.30 is not frozen and the sequence returns to design. A different θ needs its own seeded 50-pair sample and the same 90% criterion, written here before that sample is labeled.
- The labels are not edited after they are read, and pairs are not redrawn.

### Probe

`probe/linking_probe.py`, read-only on the product DB, offline, no LLM calls, no SRQ computation. Report: `docs/LINKING_PROBE.md`. Design facts from the probe (ingest gaps, truncated windows) are added below as a dated note after it runs.

### Note 2026-10-08: design facts from the linking probe

From `docs/LINKING_PROBE.md`, run 2026-10-09T00:33:57Z against corpus cutoff 2026-10-08T22:53:26Z.

- **Window truncation.** 722 of 1,182 windows end at the corpus cutoff instead of T0 + 90 d: 185 of 247 in 2026-07, and all of 2026-08 (246), 2026-09 (246) and 2026-10 (45). Later strata observe less post-T0 time.
- **Ingest gaps.** Over 2026-04-02 to 2026-10-08 (190 days), 22 days have 0 pool articles:
  - 18 in April (04-05 to 04-08, 04-10, 04-11, 04-14, 04-16 to 04-25, 04-28), when ingest ran in weekly batches;
  - 05-01, 05-02, 06-13 and 10-07.
  - 2 further days are under half the daily median of 750 (04-27, 05-30).
  - Monthly pool counts for full months range from 21,113 to 27,216 (median 22,004). The only month under half the median is the partial 2026-10.
- **Instrument strictness varies by stratum.** 18 clusters link nothing at θ = 0.30 by construction, because no T0 member passes its own cluster's rule. 2026-04 clusters are looser (mean member-to-rest distance 0.302, against about 0.20 in later months), so the rule under-links April relative to how those clusters were built.
- **Feasibility at θ = 0.30.** 740 of 1,182 clusters (62.6%) gain at least 1 linked post-T0 article. Linked articles per cluster: median 1, Q3 5, max 237; 7,843 linked pairs in total.

These are recorded as facts. No design response is chosen here.

### Note 2026-10-08: labeling definition, written before labeling

For `labeling/link_pairs_t030_n50.csv`, `same_story` is labeled as follows:

- **yes:** the linked article reports on the same event or development the cluster's claims are about, so it could serve as evidence for or against those claims. Follow-ups, updates, corrections and new facts about that same event count as yes.
- **no:** the linked article is about a different event, even within the same ongoing storyline, topic or actors. For example, a later strike in the same conflict, or a different milestone of the same outbreak or negotiation.

Every pair gets yes or no; blanks are not allowed. The labeler sees the cluster topic label, the nearest T0 title and the linked title; this definition is applied to the cluster's subject as given by its topic label and T0 title. Labels are final once the file is returned. The acceptance criterion in amendment 3 (at least 45 of 50 yes) applies unchanged.

### Note 2026-10-08: labeling file revised before labeling

The first version of `labeling/link_pairs_t030_n50.csv` showed titles only. Min looked at a few rows and found same-story undecidable from 2 headlines and a topic label. The definition above refers to the cluster's claims, which the file did not show.

The file was regenerated with **the same 50 pairs** (same `pair_id`, cluster and linked article; checked against `data/linking_probe/link_pairs_t030_n50_key.csv`; nothing redrawn). Added columns:
- `cluster_claims`: the cluster's top 3 main-pipeline claims by `check_worthiness`;
- `t0_summary` and `linked_summary`: `articles.content_summary` with HTML stripped, cut at 320 characters.

The operational question replaces the earlier wording: **does the linked article report on at least one of the cluster's claims, by confirming, contradicting or updating it?** Same event counts as yes; a different event in the same storyline counts as no. When the summary is too thin, decide from what is written, not from memory of the events; unsure counts as no. Guide: `labeling/README.md`. No pair had been labeled before this revision. The acceptance criterion (at least 45 of 50 yes) is unchanged.

### Note 2026-10-08: labeler is Fable, decided before any labeling

By Min's decision, the 50 pairs are labeled by **Claude Fable 5.1** (`claude-fable-5-1`), run as a subagent of the study session, not by Min. **Acceptance (at least 45 of 50 yes) is computed on Fable's labels.**

**Blinding.** Fable receives only:
- the text of `labeling/README.md`;
- the 50 rows of `labeling/link_pairs_t030_n50.csv` (commit `5db79fe`), pasted into its prompt.

It is told not to open files or use tools, and to judge from the supplied text alone. It does not see distances, the key file, `docs/LINKING_PROBE.md` or any probe results. That instruction cannot be enforced from outside the subagent; this is stated as a limit. Fable returns `yes`/`no` per `pair_id` with a 1-sentence reason. The labels are written into the CSV unedited, with a `labeled_by` column.

**Limits, stated as limits.**
1. **Correlated errors.** Fable reads titles and summaries, the same surface the title-embedding linker uses. The pairs most likely to decide the 90% (same actors and keywords, different event) are where both are most likely to be wrong together. Fable's labels are therefore weaker evidence of precision than an independent human's.
2. **Leakage.** The events are from 2026 and may be in Fable's training data. It may judge from knowledge of what happened rather than from the supplied text, despite instructions.
3. **No human ground truth** anchors the linking instrument in this design, and the study states this.
4. **A deliberate LLM call** in a module family whose capture brief said no LLM calls; the inference spend is reported.

Not changed: the pairs, the definition, the acceptance threshold, and the rule that labels are final once returned.

### Note 2026-10-08: first Fable run discarded; rows now given as a generated file

The first Fable labeling run was **stopped and discarded before it returned any output**. Its prompt held the guide text correctly, but the 50 pairs in it were written by the study session, not copied from `labeling/link_pairs_t030_n50.csv`; only pair 1, and part of pair 2, matched the file. The session launched the run in the same step as reading the file and never compared the two. No labels from that run exist or are used. It labeled pairs that are not in the sample, so it does not count as a labeling of this file under the "labels are final" rule.

**Revised procedure.**
- The rows are not retyped. `data/labeling/fable_rows.txt` (gitignored by location; sha256 prefix `3969e5830ee4125b`, 50 pairs) is generated by script from `labeling/link_pairs_t030_n50.csv` at `5db79fe`. It contains topic label, claims, nearest T0 title and summary, linked title and summary, source, dates, and nothing else.
- Fable is told to read **only that file** and to use no other tool or file. This replaces "pasted into its prompt" in the labeler note above, so that the rows reach Fable verbatim.
- Fable echoes the first 6 words of each pair's linked title. Each echo is checked against the CSV before any label is accepted. A mismatch on any pair voids the run.
- Unchanged: the acceptance threshold is not shown to Fable, and the definition, pairs and acceptance criterion are as recorded above.

### Note 2026-10-08: labeling result. Acceptance not met; θ = 0.30 not frozen; return to design

Fable (`claude-fable-5-1`) labeled the 50 pairs from `data/labeling/fable_rows.txt`.
- The transcript shows exactly 1 tool call, a Read of that file, so the blinding instruction was followed.
- All 50 `linked_title_start` echoes match the CSV.
- Labels are written unedited into `labeling/link_pairs_t030_n50.csv` (`same_story`, `labeled_by`, `label_reason`). The raw output is in `data/labeling/fable_labels_raw.json`.

**14 of 50 yes (28%), against the criterion of at least 45 of 50.** Under amendment 3, θ = 0.30 is not frozen and the sequence returns to design. Labels are final; no pair is redrawn or relabeled.

**Facts recorded with the result, with no design response chosen:**
- **Distance does not separate the labels.** Median link distance is 0.258 for yes pairs and 0.263 for no pairs. Yes by distance band:

  | Distance band | Yes |
  |---|---|
  | 0.20 or less | 1 of 7 |
  | 0.20 to 0.25 | 5 of 11 |
  | 0.25 to 0.30 | 8 of 32 |

  A tighter θ does not reach 90% on this sample.
- **Elapsed time does separate them.** Yes by days after T0:

  | Days after T0 | Yes |
  |---|---|
  | 0 to 7 | 10 of 21 |
  | 7 to 30 | 4 of 13 |
  | 30 to 90 | 0 of 16 |

- **Fable's reasons for no.** The usual reason is a later, separate development of the same storyline: a new death toll, a later strike, a ruling after oral arguments. Pairs 9, 11 and 26 are syndicated copies of 1 headline with thin summaries, and all 3 were labeled no. This bears on limit 1 in the labeler note, and on how strictly the "same event" definition was applied.
