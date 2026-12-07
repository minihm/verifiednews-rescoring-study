# Linking probe: in-corpus T1 reconstruction

*Run 2026-10-09T00:33:57Z by `probe/linking_probe.py`. Read-only on the product DB, model loaded offline, no LLM calls, no SRQ computation. Per `specs/capture-spec.md` amendment 3.*

## Setup

- Model `all-MiniLM-L6-v2`, Hugging Face revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, embeddings over article titles only (as in `src/process/cluster.py`). Embeddings for the clustering input are **not precomputed** in the product DB (`article_embeddings` holds 'content'/'taxonomy'/'org_identity' facets for the B2B layer, not titles). They were computed locally for all 147,674 titled articles: computed, 2176 s on CPU.
- Link rule: a candidate article links to a cluster when its mean cosine distance to the cluster's T0 members is at most the threshold. This is the average-linkage merge test production uses, applied to one article against the cluster. Linked articles never join the comparison set, so links cannot chain.
- T0 members: `cluster_articles` members with `ingested_at <= topic_clusters.created_at`.
- Candidates: titled articles with `ingested_at` in (T0, min(T0 + 90 d, corpus cutoff)], category equal to the cluster's or NULL (the production pool rule in `run_phase1.py`), `published_at` NULL or after T0, and not a stored member.
- Corpus cutoff (max `ingested_at` at run): 2026-10-08T22:53:26Z. Population: 1182 clusters (pin 2026-10-06T02:30:38Z).
- Linking all 1182 clusters at all 3 thresholds took 145 s. Seed 20261009.

## (a, b) 15 probe clusters

| Stratum | Cluster | Category | Topic label | T0 members | Candidates | Linked at 0.25 | 0.30 | 0.35 |
|---|---|---|---|---|---|---|---|---|
| 2026-04 | 17857 | geopolitics | US naval blockade of Iranian ports and Strait | 21 | 13526 | 0 | 0 | 11 |
| 2026-04 | 17946 | economy | Global wholesale and consumer inflation surge in March | 4 | 6681 | 0 | 0 | 2 |
| 2026-04 | 15673 | economy | Trump's Iran threats drive oil prices and stock market volat | 20 | 7098 | 0 | 0 | 12 |
| 2026-05 | 23704 | geopolitics | UPDATE | 3 | 13233 | 0 | 0 | 0 |
| 2026-05 | 20946 | health | Hantavirus outbreak risk and pandemic concerns | 4 | 8409 | 8 | 44 | 98 |
| 2026-06 | 28306 | geopolitics | US strikes Iran after military helicopter downed | 10 | 12842 | 0 | 0 | 1 |
| 2026-06 | 26407 | tech | SpaceX plans record $75 billion IPO offering | 5 | 14991 | 4 | 9 | 19 |
| 2026-07 | 32004 | domestic_politics | Le Pen runs for presidency despite embezzlement conviction | 9 | 15249 | 0 | 0 | 2 |
| 2026-07 | 34004 | tech | OpenAI AI model autonomously hacked another company | 5 | 13517 | 2 | 17 | 59 |
| 2026-08 | 39265 | health | Sword attack kills one at Swedish high school | 3 | 4226 | 2 | 3 | 4 |
| 2026-08 | 38778 | health | Ebola outbreak in Congo becomes deadliest in history | 18 | 4687 | 26 | 47 | 58 |
| 2026-09 | 42838 | climate_energy | Trump administration loosens EPA carbon emissions limits | 4 | 1715 | 0 | 2 | 5 |
| 2026-09 | 45000 | geopolitics | Trump rejects Iran proposal to reopen Strait of Hormuz | 7 | 1734 | 1 | 2 | 5 |
| 2026-10 | 46046 | tech | Amazon invests $1B in data center communities amid backlash | 3 | 897 | 0 | 0 | 0 |
| 2026-10 | 45962 | climate_energy | Swiss glaciers experience record ice loss year | 4 | 698 | 1 | 1 | 1 |

Full title lists per cluster and threshold: `docs/linking_probe/cluster_titles.md`.

## (c) Negative control

100 random (article, cluster) pairs, seeded. The article has a non-NULL category different from the cluster's, and was ingested outside (T0 - 30 d, T0 + 90 d].

| Threshold | Pairs passing |
|---|---|
| 0.25 | 0 of 100 |
| 0.30 | 0 of 100 |
| 0.35 | 0 of 100 |

Distance distribution of control pairs: min 0.742, Q1 0.8835, median 0.9435, Q3 1.008, max 1.136, mean 0.9.

## (d) Coverage feasibility at 0.30, all 1,182 clusters

- Clusters with at least 1 linked post-T0 article: **740 of 1182 (62.6%)**.
- Linked articles per cluster: min 0, Q1 0, median 1, Q3 5, max 237, mean 6.6.
- Count bins: 0: 442, 1: 181, 2-5: 285, 6-10: 112, 11-50: 134, 51+: 28.
- Total linked (cluster, article) pairs: 7,843.

| Stratum | Clusters | With 1 or more linked | Median linked | Windows truncated at cutoff |
|---|---|---|---|---|
| 2026-04 | 27 | 11 | 0 | 0 |
| 2026-05 | 167 | 107 | 2 | 0 |
| 2026-06 | 204 | 138 | 2 | 0 |
| 2026-07 | 247 | 165 | 2 | 185 |
| 2026-08 | 246 | 159 | 1 | 246 |
| 2026-09 | 246 | 142 | 1 | 246 |
| 2026-10 | 45 | 18 | 0 | 45 |

## (e) Ingest continuity

Monthly ingested articles by `ingested_at`. Pool = category in `config.CATEGORIES` or NULL (the candidate pool). Median over full months (2026-05, 2026-06, 2026-07, 2026-08, 2026-09): 22,004. Flag: pool count under half the median (11,002).

| Month | All articles | Pool | Flag |
|---|---|---|---|
| 2026-04 (partial month) | 11,701 | 11,524 |  |
| 2026-05 | 30,879 | 27,216 |  |
| 2026-06 | 24,083 | 21,113 |  |
| 2026-07 | 24,963 | 22,004 |  |
| 2026-08 | 25,683 | 22,820 |  |
| 2026-09 | 24,629 | 21,905 |  |
| 2026-10 (partial month) | 5,736 | 5,165 | **under half median** |

- Pool ingest span: 2026-04-02 to 2026-10-08 (190 days). Days with 0 pool articles: 22 (2026-04-05, 2026-04-06, 2026-04-07, 2026-04-08, 2026-04-10, 2026-04-11, 2026-04-14, 2026-04-16, 2026-04-17, 2026-04-18, 2026-04-19, 2026-04-20, 2026-04-21, 2026-04-22, 2026-04-23, 2026-04-24, 2026-04-25, 2026-04-28, 2026-05-01, 2026-05-02, 2026-06-13, 2026-10-07).
- Days with pool ingest under half the daily median (750): 2 (2026-04-27, 2026-05-30).
- Windows truncated at the corpus cutoff (T0 + 90 d after 2026-10-08T22:53:26Z): 722 of 1182 clusters.

## (f) Labeling sample

`labeling/link_pairs_t030_n50.csv`: 50 linked pairs at 0.30, drawn with `random.Random(20261010)` from all 7,843 linked pairs. Each row shows the cluster's topic label, the T0 member title nearest to the linked article, and the linked article. The `same_story` column is empty for labeling. Distances are withheld from the labeling file and kept in `data/linking_probe/link_pairs_t030_n50_key.csv`.

Wall clock, whole probe: 2335 s. Cost: $0 engine (no API calls).

## Addendum: 2 follow-up checks on cached embeddings (same run day)

These were run because 2 numbers did not reconcile: the largest probe clusters (17857 with 21 T0 members, 15673 with 20) linked 0 articles at 0.30 out of more than 7,000 candidates each, and every control pair was 0.74 or further.

**Self-consistency: does a cluster's own T0 membership pass the link rule?** For each T0 member: its mean cosine distance to the other T0 members (leave one out).
- Population: 96.3% of T0 members pass their own cluster's rule at 0.30. **18 clusters have no member that passes**; they cannot link any article at 0.30, so their 0 is structural, not an absence of new coverage.
- By stratum, mean leave-one-out distance and clusters with no member passing:

  | Stratum | Mean distance | Clusters with no member passing |
  |---|---|---|
  | 2026-04 | 0.302 | 4 |
  | 2026-05 | 0.202 | 2 |
  | 2026-06 | 0.202 | 2 |
  | 2026-07 | 0.207 | 3 |
  | 2026-08 | 0.199 | 2 |
  | 2026-09 | 0.200 | 5 |
  | 2026-10 | 0.199 | 0 |

- **April clusters are looser than every later month.** That is consistent with April predating the threshold change from 0.4 to 0.3 noted at `config.py:459`, and with 24 of 27 April clusters containing GDELT articles. The 0.30 rule is therefore stricter on April than the rule its clusters were built with, and April's 11 of 27 linked rate is partly an instrument effect.
- Probe clusters with low self-consistency: 17857 (0.366, 0% pass), 17946 (0.362, 0%), 42838 (0.371, 0%), 15673 (0.336, 30%). These account for 3 of the 6 zero-link probe clusters at 0.30.

**Harder negative control.** Item (c) asked for articles outside the cluster's window **or** topic. The run above required both, a different category **and** outside the window, which makes the control easier than specified. A second set of 100 seeded pairs (`random.Random(20261011)`) with the **same category**, ingested outside (T0 - 30 d, T0 + 90 d]: **0 of 100 pass at 0.25, 0.30 or 0.35.** Minimum distance 0.491, median 0.877. The closest pair was Strait of Hormuz coverage months apart (cluster 38469 vs a 2026-04-04 article). Random pairs rarely fall near the threshold even within a topic, so neither control measures precision near θ. The human labels carry that.
