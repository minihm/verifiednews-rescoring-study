# PROBES — VerifiedNews temporal rescoring (piece three)

*Run 2026-10-05 (local) / 2026-10-06 UTC. Probe job only: no design, no scoring-code changes, nothing in the product repo committed, cleaned or written. Product repo: `../verifiednews` (read-only; DB opened `mode=ro`). Probe scripts and raw outputs are kept outside both repos (session scratchpad), not committed.*

**Before you read the results, note these setup gaps.** The study repo already existed (commit `3e61a7f`), so step 0 was not re-run. It is incomplete compared with SETUP_PIECES_2_AND_3.md step 0: no `.gitignore`, no `specs/`, and none of the three docs (PORTFOLIO_DURABLE.md, PIECE_STARTUP.md, PIECES_2_TO_4.md) are in `docs/`. Nothing here depended on them. They should be added before step 2.

**About the probe list.** This report follows the five probes in the task prompt. They differ from the four probes in SETUP_PIECES_2_AND_3.md "Step 1 prompt". Those (pipeline executes? / how many claims thickened? / reconstructing evidence at time T / weights from code) are only partly covered here: weights in §2, reconstructability in §2–3.

---

## 1. News APIs, plan tier, historical depth

**Sources the ingest uses** (`config.py`, `src/ingest/`, `scripts/run_phase1.py`):

| Source | How used | Auth / tier | Articles in DB (`feed_origin`) | Stored `published_at` range |
|---|---|---|---|---|
| RSS: `BROAD_RSS_FEEDS` (Google News topic/search RSS, AP) + curated `RSS_FEEDS` | **Primary** discovery (`config.py:237` "These replace GDELT as the primary discovery mechanism") | Free, keyless | `rss` 101,634 | 2026-03-26 → 2026-10-06 |
| GDELT DOC 2.0 API (`src/ingest/gdelt.py`, `GDELT_BASE_URL=https://api.gdeltproject.org/api/v2/doc/doc`, `GDELT_TIMESPAN="7d"`, `maxrecords=100`) | Supplemental keyword queries + per-cluster corroboration | Free, keyless (`gdelt.py` docstring: "No API key required"; config.py: "GDELT's free API") | `gdelt` 9,565; `gdelt_corroboration` 3,320 | `gdelt` 2026-03-26 → 2026-05-05; `gdelt_corroboration` 2026-05-04 → 2026-06-01 |
| Google News search RSS (`src/ingest/google_news.py`) | Supplementary query feed | Free, keyless | (counted under `rss`) | — |
| GDELT GKG 2.1 raw files (`src/ingest/gdelt_gkg.py`) | Org-mention NER for the B2B intel layer, not claim scoring | Free | n/a (separate table) | files available from 2015-02-19 |
| Others: `hn` 18,748, vertical RSS ~9.3k, `press_release` 1,316, `reddit` 968, `perplexity_web` 1,536 | Mostly the B2B intel layer; `perplexity_web` came from Phase 2.5 web_verify (Perplexity Sonar, paid per use) | — | — | — |

**Plan tier.** No news API in use has a paid plan. `.env` holds keys for Anthropic, Google Fact Check, ClaimBuster, Perplexity, xAI, Gemini and others, but none for a news API (key names only were inspected; values not read). Article ingest is all free and keyless.

**Documented historical depth:**
- **GDELT DOC 2.0** searches "a rolling window of the last 3 months of coverage", and STARTDATETIME/ENDDATETIME "must be within the last 3 months" (GDELT blog, "GDELT DOC 2.0 API Debuts"). **Measured, this contradicts the documentation:** queries with explicit STARTDATETIME/ENDDATETIME returned articles dated inside the requested window for 2026-07-04→05, 2026-07-06→07, **2026-04-01→02** (seendates 20260401T…) and **2026-01-01→02** (seendates 20260101T…). So the live API answered at least ~9 months back, beyond the documented 3. Windows at 2025-10-01 and 2024-01-01 got only HTTP 429 (rate limit), so the true limit is **undetermined**. Undocumented depth may change without notice.
- **RSS / Google News RSS** has no historical query. A feed returns only its current items: Google News topic feeds are ~100 top stories, and search feeds use `when:3d`. Past RSS items cannot be re-queried at all.
- GDELT ingest effectively stopped: the last `gdelt` article is dated 2026-05-05 and the last `gdelt_corroboration` article 2026-06-01.

**Earliest article date retrievable today:**
- **By re-query** (GDELT DOC): documented ≈ **2026-07-06**. **Observed ≤ 2026-01-01**, which covers the whole corpus (earliest stored RSS/GDELT `published_at` 2026-03-26), but that depth is undocumented. Whether a specific stored GDELT article is returned again by its original query was **not** tested: none of the 10 sampled claims had GDELT-origin articles. RSS: only items currently in the feed (days).
- **By stored URL** (plain HTTP GET): no API depth limit applies. The oldest claim articles tested (2026-04-03/04, claim 817) re-fetched with HTTP 200. For the RSS-origin majority this is the only re-pull route, because RSS has no query history.

---

## 2. Stored score snapshots

**The unit of scoring is the cluster, not the claim.** Snapshot tables key on `cluster_id`. Claims carry a single SRQ copy of their own, with no history.

### Snapshot tables

| Table | Rows | Distinct clusters | `scored_at` range | `pipeline_version` | `trigger` |
|---|---|---|---|---|---|
| `cluster_score_history` | 23,934 | 23,934 | 2026-05-08T11:16:32Z → 2026-10-06T02:18:59Z | all `run_phase1_v1` | all `initial` |
| `cluster_score_history_v1` (legacy) | 1,834 | 1,834 | 2026-04-29T07:51:08Z → 2026-05-07T01:47:33Z | `v1.0` 955, `run_phase1_v1` 599, `run_weekly_v1` 157, `backfill_v1` 123 | all `initial` |

**Per cadence** (joined to `topic_clusters.cadence`):

| | daily | weekly |
|---|---|---|
| `cluster_score_history` rows | 10,894 (weeks 2026-W19 → W41) | 12,955 (2026-W19 → W39) |
| `cluster_score_history_v1` rows | 181 | 1,496 |
| `topic_clusters` total | 11,075 | 14,451 (from 2026-W14) |

85 rows in `cluster_score_history` point to cluster IDs that no longer exist in `topic_clusters`.

**Every cluster has exactly one snapshot** (`max(count per cluster) = 1` in both tables). No cluster has ever been re-scored. `scripts/rescore_clusters.py` (the MBFC-update re-scorer) has never written a row, `mbfc_versions` is empty, and `data/mbfc_ratings.csv` has not changed since commit `2e7c016` (2026-04-27). There is no stored time series of a single cluster's score.

### Exact persisted columns

`cluster_score_history`: `id, cluster_id, scored_at, mbfc_snapshot_date, srq_coverage_volume, srq_factuality_avg, srq_bias_diversity, srq_source_independence, srq_composite, article_count, score_trigger, notes, pipeline_version, mbfc_version_id, trigger`

`cluster_score_history_v1`: `id, cluster_id, scored_at, pipeline_version, mbfc_version_id, srq_composite, srq_bias_diversity, srq_factuality_avg, srq_source_independence, srq_coverage_volume, trigger`

`claims` (SRQ-related): `srq_source_count, srq_bias_categories, srq_factuality_avg, srq_bias_diversity, srq_composite, cvs_tier, cvs_label, cvs_explanation, extracted_at, scored_at, pipeline_version`

### Component vs composite

The SRQ formula, read from code (`src/verify/scorer.py:compute_srq`, `config.py:403-413`; constants unchanged since the initial commit `07decec`):

```
composite = 0.35*bias_diversity + 0.30*factuality_weight + 0.20*coverage_volume + 0.15*source_independence
coverage_volume     = min(source_count / 10, 1.0)                       # SRQ_VOLUME_CAP=10
factuality_weight   = 0.8*mean(fact) + 0.2*min(fact)                    # unrated → 0.5
bias_diversity      = min(|bias categories excl. unrated| / 4, 1) * min(rated_count / 5, 1)
source_independence = min(|ownership groups| / 6, 1.0)
```

There are four components and no others. CLAUDE.md documents `coverage_volume = min(source_count/15, 1.0)`, but the code uses **/10**.

- **Cluster snapshots store all four components plus the composite.** Caveats:
  - In `cluster_score_history_v1`, `srq_coverage_volume` is a **raw article count** for `v1.0` and `backfill_v1` rows (1,036 of 1,834 rows > 1; max 44), not the 0–1 component. In `run_phase1_v1`/`run_weekly_v1` rows, and in all of `cluster_score_history` (max 1.0), it is the 0–1 component.
  - `cluster_score_history.article_count` is NULL in all 23,934 rows, because the insert at `scripts/run_phase1.py:1056` never writes it.
  - `source_independence` uses source **domains**, not ownership groups, in `run_phase1.py` and `run_phase2.py`. `rescore_clusters.py` uses MBFC `ownership_group`. The component means different things depending on which path wrote it.
- **Claims store only part of the decomposition:** `srq_factuality_avg` (= factuality_weight), `srq_bias_diversity`, `srq_composite`, `srq_source_count`, `srq_bias_categories`. **`coverage_volume` and `source_independence` are not stored per claim.** `coverage_volume` can be derived from `srq_source_count`, and `source_independence` from `claim_sources` domains.
- Claim SRQ (`scripts/run_phase2.py:277`) is computed over the cluster's **top 6 articles by factuality** (`MAX_ARTICLES_PER_CLUSTER=6`). The cluster snapshot covers all cluster articles, with a syndication adjustment. The two differ by design whenever a cluster has more than 6 articles.
- `claims.scored_at` is set only on the 10,322 `lite_v1` claims and is NULL on every run_phase2 claim, so a run_phase2 claim's score time is its `extracted_at`.

### Article IDs / URLs per claim per snapshot

- `claim_sources(claim_id, article_id, source_domain, bias_rating, factuality_rating)` links each claim to the article IDs it was scored on. `articles.url` gives the URLs. It has **no timestamp or snapshot key**, but because each claim was scored exactly once, it effectively is the article set for that single scoring.
- Coverage: the 17,332 claims written by `run_phase2.py` (`pipeline_version` NULL) all have `claim_sources` rows (3–6 per claim, mean 4.77), and `srq_source_count` equals the `claim_sources` count for all 17,332. The 10,322 `lite_v1` claims (2026-05-05 → 05-20) have **no `claim_sources` and no SRQ**. Claims total 27,654.
- Clusters: `cluster_articles(cluster_id, url_hash)` holds **current** membership with no timestamp. `run_phase1.py:~540-610` (GDELT corroboration) adds articles to existing clusters and updates `topic_clusters` SRQ **without writing a history row**. So a snapshot's article set is not stored and can drift from current membership. Example: cluster 23704's snapshot has coverage 0.2 (2 articles), but it has 3 members now (§4, claim 17500).
- Per-article bias/factuality are snapshotted on `articles` at ingest (`bias_tagger.py` docstring), so the ratings used at scoring time are recoverable.

Claims by month (run_phase2 claims): 2026-04 413 · 05 2,334 · 06 3,127 · 07 3,589 · 08 3,578 · 09 3,580 · 10 711. CVS tiers across all claims: V1 2,014 · V2 13,501 · V3 9,075 · V4 249 · V5 2,815.

---

## 3. Re-pull of 10 claims

**Selection.** The pool was claims written by `run_phase2.py` (so `claim_sources` exist), one claim per cluster, drawn with `random.Random(20261005)`. The month quota was weighted to the oldest: 2026-04 ×4, 05 ×2, and one each for 06, 07, 08 and 09.

**Method.** Each `claim_sources` article was fetched by its stored URL: plain `requests.get`, browser User-Agent, redirects followed, 25 s timeout, 1 s between requests. Re-query by original query was not possible: every article was RSS-origin, so there is no query to replay, and the GDELT window cannot reach these dates anyway (§1).

The stored version is known exactly, not inferred. Claim extraction (`run_phase2.py:242`) reads `articles.title` + `articles.content_summary`, which are stored. Re-pulled pages were compared with those fields: headline similarity (difflib ratio), and the share of stored-summary words (>3 chars) that appear in the page body.

| Claim | Cluster / cadence / extracted | Claim text (truncated) | Articles | 200 w/ content | 403 | Google News shell | 404 |
|---|---|---|---|---|---|---|---|
| 1692 | 17942 / weekly / 2026-04-15 | Nasdaq rose | 3 | 3 | 0 | 0 | 0 |
| 817 | 15464 / weekly / 2026-04-04 | Supreme Court reexamining birthright citizenship | 6 | 5 | 1 (thehill) | 0 | 0 |
| 1683 | 17950 / weekly / 2026-04-15 | 70% of respondents say fertilizer too expensive | 4 | 3 | 1 (thehill) | 0 | 0 |
| 1630 | 17882 / weekly / 2026-04-15 | Trump threats to fire Fed Chair Powell | 6 | 5 | 1 (thehill) | 0 | 0 |
| 17500 | 23704 / daily / 2026-05-23 | Gabbard wrote a resignation letter | 3 | 2 | 1 (axios) | 0 | 0 |
| 18122 | 24799 / daily / 2026-05-31 | Vessel attempting to breach blockade of Iranian ports | 3 | 1 | 1 (washingtontimes) | 1 | 0 |
| 19549 | 28051 / daily / 2026-06-12 | El Niño has officially started | 3 | 2 | 1 (thehill) | 0 | 0 |
| 24822 | 35154 / daily / 2026-07-29 | State ban pre-empted by federal law | 4 | 2 | 1 (thehill) | 1 | 0 |
| 26829 | 38021 / daily / 2026-08-15 | Trump: Hormuz to become part of US | 6 | 4 | 1 (thehill) | 1 | 0 |
| 29424 | 41626 / daily / 2026-09-07 | Three people critically injured | 6 | 5 | 1 (ft.com) | 0 | 0 |
| **Total** | | | **44** | **32** | **9** | **3** | **0** |

**404s: none.** Every stored URL still resolves.

**403s (9): bot blocks, not deletions.** Pages returned 9–93 words of block/interstitial text. thehill.com blocked all 6 requests, plus axios.com, washingtontimes.com and ft.com. A different client might get through; this was not tried.

**Google News redirect URLs (3).** These are `news.google.com/rss/articles/…` links that resolve only through JavaScript, so a plain GET returns a 2-word "Google News" shell. These articles are also stored as `source_domain = news.google.com`, rated `unrated`/`unrated` (fact 0.5). The real publisher is only in the title suffix ("- Politico", "- Ars Technica", "- Al Jazeera"). 11,322 of 79,285 RSS `claim_sources` links are Google News redirect URLs. This is a scoring-input artifact as much as a re-pull problem.

**Paywalls.** Only one is a real hard paywall: ft.com, which also returned 403. A regex scan for paywall markers flagged more pages, but on inspection the rest are false positives or metered pages that still served the full text:
- The Verge declares `isAccessibleForFree: false` but served 2,405 words (summary overlap 0.98).
- Benzinga and Ars Technica pages contain the string "paywall" but served the full text (overlap 1.0).
- BBC and NPR load piano/tinypass scripts and served the full text.

**Text vs the scored version.** Among the 32 pages retrieved:

- **Same story, headline rewritten since ingest:** 5 pages (title similarity 0.31–0.56; stored summary still largely in the body, overlap 0.64–1.0):
  - Al Jazeera 7906 and 104383
  - BBC 52354 and 122703 ("Five dead after Amazon cargo plane crashes…" → "Investigators begin work on why cargo plane overran Miami runway")
  - NPR 122711
- **Cosmetic headline change only** (site suffix, prefix or capitalization): 3 pages (freshfruitportal 7368, DW 104255, reason.com 89624).
- **Substantially different page at the same URL (live pages):**
  - Guardian live blog 7541 (claim 1630): stored "Trump threatens to fire Fed chair Jerome Powell…", now "House Democrats file six articles of impeachment against defense secretary Pete Hegseth – as it happened" (overlap 0.56).
  - Al Jazeera live blog 104379 (claim 26829): now "Iran says Hormuz under its control…", overlap 0.29.
  - Proactive Investors 7787 (claim 1692): a live markets page, stored "Nasdaq rises but Dow Jones slips…", now "S&P 500 powers to fresh record close…".
- **Stored summary was not article text:** reason.com 89624, where `content_summary` is image alt text ("A gavel in front of a picture of a market investment chart"). Two Guardian summaries are raw HTML (`<p>…<ul><li>`).
- **Unchanged:** the other 21 pages (title similarity ≥0.9; stored summary found in the body).

Tally of the 32: 3 live pages changed, 5 headlines rewritten, 3 cosmetic, 21 unchanged.

The pages served today are **not** the scored version for at least 3 of 32 (live pages), and headlines were rewritten on 5 more. **SRQ does not read article text at all**: its inputs are source count, domain and MBFC ratings. Text drift therefore cannot move SRQ. It can only move claim extraction, and through the claim set, CVS.

---

## 4. Recompute at the stored snapshot

**Interpretation, flagged.** Each claim, and each cluster, has exactly one stored snapshot (§2). The 10 claims are spread across the date range, so they do not share a snapshot date. Each claim was therefore recomputed against **its own single snapshot**, compared both with the claim row and with its cluster's `cluster_score_history(_v1)` row.

Both recomputes call the product's current `compute_srq` (imported read-only, no bytecode written), with inputs built exactly as in `run_phase2.py:277`: source_count = number of articles, ownership = set of domains, unrated factuality → 0.5.

- **A** uses the stored `claim_sources` articles with their stored per-article ratings. This is a reproducibility check of the code.
- **B** uses only the 32 articles that re-pulled with content, with the domain taken from the final URL and ratings from the current `data/mbfc_ratings.csv` via `tag_article`. Neither the domain nor the MBFC rating changed for any re-pulled article, so B differs from A **only** because articles were lost in the re-pull.

Columns: cov = coverage_volume, fact = factuality_weight, bias = bias_diversity, ind = source_independence, comp = composite. "—" = not stored.

| Claim | Version | n | cov | fact | bias | ind | comp |
|---|---|---|---|---|---|---|---|
| 1692 | stored claim | 3 | — | 0.4267 | 0.2 | — | 0.333 |
| | stored cluster snap (v1, `v1.0`) | | 3.0† | 0.4267 | 0.2 | 0.5 | 0.333 |
| | A recompute | 3 | 0.3 | 0.4267 | 0.2 | 0.5 | 0.333 |
| | B re-pulled | 3 | 0.3 | 0.4267 | 0.2 | 0.5 | 0.333 |
| 817 | stored claim | 6 | — | 0.8133 | 0.5 | — | 0.664 |
| | stored cluster snap (v1, 21 arts)‡ | | 21.0† | 0.6219 | 0.75 | 1.0 | 0.7991 |
| | A | 6 | 0.6 | 0.8133 | 0.5 | 0.8333 | 0.664 |
| | B | 5 | 0.5 | 0.896 | 0.5 | 0.6667 | 0.6438 |
| 1683 | stored claim | 4 | — | 0.52 | 0.05 | — | 0.3535 |
| | stored cluster snap (v1) | | 4.0† | 0.52 | 0.05 | 0.6667 | 0.3535 |
| | A | 4 | 0.4 | 0.52 | 0.05 | 0.6667 | 0.3535 |
| | B | 3 | 0.3 | 0.5 | 0.0 | 0.5 | 0.285 |
| 1630 | stored claim | 6 | — | 0.76 | 0.5 | — | 0.673 |
| | stored cluster snap (v1, 15 arts)‡ | | 15.0† | 0.596 | 0.5 | 1.0 | 0.7038 |
| | A | 6 | 0.6 | 0.76 | 0.5 | 1.0 | 0.673 |
| | B | 5 | 0.5 | 0.792 | 0.5 | 0.8333 | 0.6376 |
| 17500 | stored claim | 3 | — | 0.8533 | 0.3 | — | 0.496 |
| | stored cluster snap | | 0.2 | 0.8533 | 0.3 | 0.3333 | 0.451 |
| | A | 3 | 0.3 | 0.8533 | 0.3 | 0.5 | 0.496 |
| | B | 2 | 0.2 | 0.88 | 0.1 | 0.3333 | 0.389 |
| 18122 | stored claim | 3 | — | 0.5867 | 0.2 | — | 0.381 |
| | stored cluster snap | | 0.3 | 0.5867 | 0.2 | 0.5 | 0.381 |
| | A | 3 | 0.3 | 0.5867 | 0.2 | 0.5 | 0.381 |
| | B | 1 | 0.1 | 1.0 | 0.05 | 0.1667 | 0.3625 |
| 19549 | stored claim | 3 | — | 0.7067 | 0.3 | — | 0.452 |
| | stored cluster snap | | 0.3 | 0.7067 | 0.3 | 0.5 | 0.452 |
| | A | 3 | 0.3 | 0.7067 | 0.3 | 0.5 | 0.452 |
| | B | 2 | 0.2 | 0.8 | 0.2 | 0.3333 | 0.4 |
| 24822 | stored claim | 4 | — | 0.64 | 0.45 | — | 0.5295 |
| | stored cluster snap | | 0.4 | 0.64 | 0.45 | 0.6667 | 0.5295 |
| | A | 4 | 0.4 | 0.64 | 0.45 | 0.6667 | 0.5295 |
| | B | 2 | 0.2 | 0.8 | 0.2 | 0.3333 | 0.4 |
| 26829 | stored claim | 6 | — | 0.62 | 0.5 | — | 0.606 |
| | stored cluster snap | | 0.6 | 0.62 | 0.5 | 0.8333 | 0.606 |
| | A | 6 | 0.6 | 0.62 | 0.5 | 0.8333 | 0.606 |
| | B | 4 | 0.4 | 0.68 | 0.4 | 0.5 | 0.499 |
| 29424 | stored claim | 6 | — | 0.88 | 0.5 | — | 0.709 |
| | stored cluster snap (12 arts)‡ | | 1.0 | 0.66 | 1.0 | 1.0 | 0.898 |
| | A | 6 | 0.6 | 0.88 | 0.5 | 1.0 | 0.709 |
| | B | 5 | 0.5 | 0.864 | 0.5 | 0.8333 | 0.6592 |

† Raw article count stored in the 0–1 column (legacy `v1.0` rows); dividing by 10 gives the component.
‡ The cluster has more than 6 articles, so the claim (top 6) and the cluster snapshot (all articles) score different article sets by design.

**Findings (mismatches reported, not fixed):**

1. **The code reproduces the stored values exactly (A):** 10/10 claims match stored fact, bias and composite to 4 dp. For the 7 clusters with ≤6 articles, A also matches every component of the cluster snapshot, except 17500.
2. **Stale snapshot (17500, cluster 23704):** the snapshot was scored on 2 articles (cov 0.2, ind 0.333, comp 0.451). The claim and current membership have 3. An article joined after the snapshot and no new history row was written.
3. **Re-pull loss (B vs A):** 9/10 claims lose articles. Composite drops 0.019–0.130 (mean drop ≈0.065), and the composite is unchanged only for 1692. All four components move:
   - **cov** and **ind** fall mechanically with lost articles.
   - **bias** falls when rated outlets drop below `RATED_SOURCE_MIN=5`.
   - **fact** *rises* in 7/9 claims, because the lost articles are disproportionately thehill (mostly-factual 0.6) and Google News shells (unrated 0.5).

   The loss is caused by retrieval, not by the evidence changing. A re-pull-based rescoring would mix retrieval loss into any temporal change.
4. **No MBFC or domain drift:** for all 32 re-pulled articles, the current MBFC rating and final domain equal the stored values.

---

## 5. Cost and wall clock

- **API cost: $0 per claim** for both steps. Step 3 is plain HTTP GETs to publisher URLs; no paid API and no LLM was called. Step 4 is pure arithmetic (`compute_srq`); SRQ needs no model call. Re-extracting claims or re-running CVS verification (Haiku / Google Fact Check / Perplexity) would cost money, but this probe did not measure that.
- **Wall clock, step 3:** 69.4 s total for 44 fetches. Per claim: 4.0–10.3 s (mean 6.9 s), which includes the 1 s politeness sleep per article (≈4.4 s per claim). Per-claim figures: 1692 5.8 · 817 10.3 · 1683 6.0 · 1630 9.6 · 17500 4.7 · 18122 4.3 · 19549 4.0 · 24822 5.5 · 26829 10.0 · 29424 9.2 s.
- **Wall clock, step 4:** 0.064 s for all 10 claims (≈6 ms per claim), including DB reads and loading the MBFC CSV.
- **GDELT:** the free API rate-limits at "one every 5 seconds" per IP. During this probe 9 of 13 scripted date-window queries got HTTP 429 even at 12–120 s spacing (4 succeeded), which bounds any GDELT-based re-query to well under 1 query per 5 s in practice.

---

## Product repo state

`git status --short` in `../verifiednews` showed 90 entries at the end of the probe, the same as at the start. No files were written there; Python ran with `PYTHONDONTWRITEBYTECODE=1`, and the DB was opened read-only. The product pipeline was live during the probe: the newest snapshot is 2026-10-06T02:18:59Z and the newest claim 02:30:38Z.

---

## Linking probe (run 2026-10-09, design retired 2026-10-09)

Full report: `docs/LINKING_PROBE.md`. The design it tested, an in-corpus T1 built by linking post-T0 production-ingested articles to each cluster with the production clustering rule, is archived in `specs/archive/capture-spec.md` and retired by `docs/BRIEF.md` amendment 1.

- **Coverage.** At θ = 0.30, 740 of 1,182 clusters (62.6%) gained at least 1 linked article within 90 days (median 1 per cluster, maximum 237).
- **Negative controls.** 0 of 100 control pairs passed in either control set.
- **Self-consistency.** 18 clusters cannot link at 0.30 by construction, and April clusters are looser than later months.
- **Precision against labels.** Fable labeled **14 of 50** sampled linked pairs same-story (28%), against a 90% acceptance criterion. Distance did not separate yes from no (medians 0.258 and 0.263). Elapsed time did: 10 of 21 yes within 7 days, 0 of 16 after day 30.
- **Reading.** Over 90 days, title-linked coverage is mostly new events in the same storyline, not further reporting of the original claims. That is why T1 moved to adjudicated re-verification.
