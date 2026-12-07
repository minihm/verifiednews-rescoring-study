#!/usr/bin/env python3
"""Linking probe for in-corpus T1 reconstruction (spec amendment 3).

Read-only on the product DB. No LLM calls, no network (model loaded offline),
no SRQ computation. Embeds titles with the production clustering model and
links post-T0 production-ingested articles to each cluster by the production
average-linkage rule.

Outputs:
    docs/LINKING_PROBE.md                      report (a to e)
    docs/linking_probe/cluster_titles.md       per-cluster title lists (b)
    labeling/link_pairs_t030_n50.csv           50 pairs for human labeling (f)
    data/linking_probe/                        embeddings cache, pair key with distances (gitignored)
"""

import csv
import hashlib
import json
import os
import random
import sqlite3
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import numpy as np

STUDY = Path(__file__).resolve().parent.parent
PRODUCT_DB = STUDY.parent / "verifiednews" / "data" / "verifiednews.db"
OUT_DATA = STUDY / "data" / "linking_probe"
REPORT = STUDY / "docs" / "LINKING_PROBE.md"
TITLES_MD = STUDY / "docs" / "linking_probe" / "cluster_titles.md"
LABEL_CSV = STUDY / "labeling" / "link_pairs_t030_n50.csv"

POP_CUTOFF = "2026-10-06T02:30:38Z"      # population pin, as in the capture spec
CATEGORIES = ("tech", "geopolitics", "economy", "domestic_politics", "health", "climate_energy")  # config.CATEGORIES
MODEL_NAME = "all-MiniLM-L6-v2"           # config.EMBEDDING_MODEL
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
THRESHOLDS = (0.25, 0.30, 0.35)
PRIMARY = 0.30
WINDOW_DAYS = 90
SEED = 20261009
PROBE_ALLOC = {"2026-04": 3}              # 3 for the oldest stratum, 2 for each other
NEG_N = 100
NEG_EXCLUSION_DAYS_BEFORE = 30
LABEL_N = 50
TS = "%Y-%m-%dT%H:%M:%SZ"


def ts(s: str) -> datetime:
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def iso(d: datetime) -> str:
    return d.strftime(TS)


def quart(xs):
    if not xs:
        return "n/a"
    if len(xs) == 1:
        return f"min {xs[0]}, max {xs[0]}"
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return f"min {min(xs)}, Q1 {q[0]:g}, median {q[1]:g}, Q3 {q[2]:g}, max {max(xs)}, mean {statistics.mean(xs):.1f}"


def main() -> None:
    t_start = time.time()
    src = sqlite3.connect(f"file:{PRODUCT_DB}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    corpus_cutoff = src.execute("SELECT MAX(ingested_at) FROM articles").fetchone()[0]

    # Population: same pin as the capture spec
    pop = [r[0] for r in src.execute(
        """SELECT DISTINCT c.cluster_id FROM claims c
           WHERE c.pipeline_version IS NULL AND c.extracted_at <= ?
             AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id)""", (POP_CUTOFF,))]
    clusters = {}
    for r in src.execute(f"SELECT id, created_at, category, topic_label FROM topic_clusters WHERE id IN ({','.join('?' * len(pop))})", pop):
        clusters[r["id"]] = dict(t0=r["created_at"], category=r["category"], label=r["topic_label"])
    assert len(clusters) == 1182, len(clusters)

    # Articles: every titled article that can be a T0 member or a candidate
    arts = src.execute(
        """SELECT id, url_hash, title, source_domain, category, ingested_at, published_at, feed_origin
           FROM articles WHERE title IS NOT NULL ORDER BY ingested_at, id""").fetchall()
    idx_by_hash = defaultdict(list)
    for i, a in enumerate(arts):
        idx_by_hash[a["url_hash"]].append(i)
    ing = np.array([ts(a["ingested_at"]).timestamp() for a in arts])
    cat = np.array([a["category"] if a["category"] is not None else "" for a in arts], dtype=object)
    pub_ok_after = {}  # computed per cluster

    # Embeddings, cached by title list hash
    OUT_DATA.mkdir(parents=True, exist_ok=True)
    titles = [a["title"] for a in arts]
    key = hashlib.sha256(("\n".join(titles) + MODEL_REVISION).encode()).hexdigest()[:16]
    emb_path = OUT_DATA / f"emb_{key}.npy"
    t_emb = time.time()
    if emb_path.exists():
        E = np.load(emb_path)
        emb_note = "loaded from cache"
    else:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION, device="cpu")
        E = model.encode(titles, batch_size=256, show_progress_bar=False, convert_to_numpy=True).astype(np.float32)
        np.save(emb_path, E)
        emb_note = "computed"
    emb_s = time.time() - t_emb
    E /= np.linalg.norm(E, axis=1, keepdims=True).clip(min=1e-12)

    def t0_members(cid):
        t0 = clusters[cid]["t0"]
        hashes = [r[0] for r in src.execute("SELECT url_hash FROM cluster_articles WHERE cluster_id = ? ORDER BY url_hash", (cid,))]
        idx = sorted({i for h in hashes for i in idx_by_hash.get(h, []) if arts[i]["ingested_at"] <= t0})
        return idx, set(hashes)

    def candidates(cid, member_hashes):
        c = clusters[cid]
        t0 = ts(c["t0"])
        end = min(t0 + timedelta(days=WINDOW_DAYS), ts(corpus_cutoff))
        lo = np.searchsorted(ing, t0.timestamp(), side="right")
        hi = np.searchsorted(ing, end.timestamp(), side="right")
        out = []
        for i in range(lo, hi):
            a = arts[i]
            if cat[i] not in (c["category"], ""):
                continue
            if a["url_hash"] in member_hashes:
                continue
            if a["published_at"] and a["published_at"][:19] <= c["t0"][:19]:
                continue
            out.append(i)
        return np.array(out, dtype=int), end

    def avg_dist(cand_idx, mem_idx):
        if len(cand_idx) == 0:
            return np.array([])
        return 1.0 - (E[cand_idx] @ E[mem_idx].T).mean(axis=1)

    # Full population at all thresholds (needed for (d) at 0.30 and for the label sample)
    t_link = time.time()
    per = {}
    for cid in clusters:
        mem, mh = t0_members(cid)
        cand, end = candidates(cid, mh)
        d = avg_dist(cand, mem)
        per[cid] = dict(mem=mem, cand=cand, d=d, end=end,
                        truncated=ts(clusters[cid]["t0"]) + timedelta(days=WINDOW_DAYS) > ts(corpus_cutoff))
    link_s = time.time() - t_link

    def stratum(cid):
        return clusters[cid]["t0"][:7]

    by_stratum = defaultdict(list)
    for cid in sorted(clusters):
        by_stratum[stratum(cid)].append(cid)

    # (a) 15 probe clusters, seeded, stratified
    rng = random.Random(SEED)
    probe = []
    for s in sorted(by_stratum):
        probe += [(s, c) for c in rng.sample(by_stratum[s], PROBE_ALLOC.get(s, 2))]
    assert len(probe) == 15

    # (c) negative control
    neg = []
    pop_ids = sorted(clusters)
    while len(neg) < NEG_N:
        cid = rng.choice(pop_ids)
        c = clusters[cid]
        t0 = ts(c["t0"])
        i = rng.randrange(len(arts))
        a = arts[i]
        if not a["category"] or a["category"] in (c["category"], "_excluded") or a["category"] not in CATEGORIES:
            continue
        t = ts(a["ingested_at"])
        if t0 - timedelta(days=NEG_EXCLUSION_DAYS_BEFORE) < t <= t0 + timedelta(days=WINDOW_DAYS):
            continue
        d = float(avg_dist(np.array([i]), per[cid]["mem"])[0])
        neg.append((cid, i, d))

    # (e) ingest continuity
    month_all, month_pool, day_pool = Counter(), Counter(), Counter()
    for a in arts:
        m = a["ingested_at"][:7]
        month_all[m] += 1
        if a["category"] is None or a["category"] in CATEGORIES:
            month_pool[m] += 1
            day_pool[a["ingested_at"][:10]] += 1
    first_day, last_day = min(day_pool), max(day_pool)
    d0 = datetime.strptime(first_day, "%Y-%m-%d")
    span = (datetime.strptime(last_day, "%Y-%m-%d") - d0).days + 1
    zero_days = [(d0 + timedelta(days=k)).strftime("%Y-%m-%d") for k in range(span)
                 if day_pool[(d0 + timedelta(days=k)).strftime("%Y-%m-%d")] == 0]
    low_days = [(d0 + timedelta(days=k)).strftime("%Y-%m-%d") for k in range(span)
                if 0 < day_pool[(d0 + timedelta(days=k)).strftime("%Y-%m-%d")] < 0.5 * statistics.median(day_pool.values())]

    # (f) label sample: 50 random linked pairs at 0.30 across the population
    pairs = [(cid, int(per[cid]["cand"][k]), float(per[cid]["d"][k]))
             for cid in sorted(clusters) for k in np.nonzero(per[cid]["d"] <= PRIMARY)[0]]
    lab = random.Random(SEED + 1).sample(pairs, min(LABEL_N, len(pairs)))
    LABEL_CSV.parent.mkdir(exist_ok=True)
    with open(LABEL_CSV, "w", newline="") as f, open(OUT_DATA / "link_pairs_t030_n50_key.csv", "w", newline="") as fk:
        w, wk = csv.writer(f), csv.writer(fk)
        w.writerow(["pair_id", "cluster_id", "cluster_topic_label", "cluster_created_at", "t0_title_nearest",
                    "linked_title", "linked_source", "linked_ingested_at", "days_after_t0", "same_story"])
        wk.writerow(["pair_id", "cluster_id", "article_id", "avg_cosine_distance"])
        for pid, (cid, i, d) in enumerate(lab, 1):
            mem = per[cid]["mem"]
            nearest = mem[int(np.argmax(E[mem] @ E[i]))]
            days = (ts(arts[i]["ingested_at"]) - ts(clusters[cid]["t0"])).total_seconds() / 86400
            w.writerow([pid, cid, clusters[cid]["label"] or "", clusters[cid]["t0"], arts[nearest]["title"],
                        arts[i]["title"], arts[i]["source_domain"], arts[i]["ingested_at"], f"{days:.1f}", ""])
            wk.writerow([pid, cid, arts[i]["id"], f"{d:.4f}"])

    # ---------------- report ----------------
    def n_at(cid, th):
        return int((per[cid]["d"] <= th).sum())

    L = []
    L += ["# Linking probe: in-corpus T1 reconstruction", "",
          f"*Run {iso(datetime.now(timezone.utc))} by `probe/linking_probe.py`. Read-only on the product DB, model loaded offline, "
          "no LLM calls, no SRQ computation. Per `specs/capture-spec.md` amendment 3.*", "",
          "## Setup", "",
          f"- Model `{MODEL_NAME}`, Hugging Face revision `{MODEL_REVISION}`, embeddings over article titles only (as in `src/process/cluster.py`). "
          f"Embeddings for the clustering input are **not precomputed** in the product DB (`article_embeddings` holds 'content'/'taxonomy'/'org_identity' facets for the B2B layer, not titles). "
          f"They were computed locally for all {len(arts):,} titled articles: {emb_note}, {emb_s:.0f} s on CPU.",
          "- Link rule: a candidate article links to a cluster when its mean cosine distance to the cluster's T0 members is at most the threshold. "
          "This is the average-linkage merge test production uses, applied to one article against the cluster. Linked articles never join the comparison set, so links cannot chain.",
          "- T0 members: `cluster_articles` members with `ingested_at <= topic_clusters.created_at`.",
          f"- Candidates: titled articles with `ingested_at` in (T0, min(T0 + {WINDOW_DAYS} d, corpus cutoff)], category equal to the cluster's or NULL "
          "(the production pool rule in `run_phase1.py`), `published_at` NULL or after T0, and not a stored member.",
          f"- Corpus cutoff (max `ingested_at` at run): {corpus_cutoff}. Population: {len(clusters)} clusters (pin {POP_CUTOFF}).",
          f"- Linking all {len(clusters)} clusters at all 3 thresholds took {link_s:.0f} s. Seed {SEED}.", ""]

    L += ["## (a, b) 15 probe clusters", "",
          "| Stratum | Cluster | Category | Topic label | T0 members | Candidates | Linked at 0.25 | 0.30 | 0.35 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for s, cid in probe:
        c = clusters[cid]
        L.append(f"| {s} | {cid} | {c['category']} | {(c['label'] or '').replace('|', '/')[:60]} | {len(per[cid]['mem'])} | "
                 f"{len(per[cid]['cand'])} | {n_at(cid, 0.25)} | {n_at(cid, 0.30)} | {n_at(cid, 0.35)} |")
    L += ["", "Full title lists per cluster and threshold: `docs/linking_probe/cluster_titles.md`.", ""]

    negd = [d for _, _, d in neg]
    L += ["## (c) Negative control", "",
          f"{NEG_N} random (article, cluster) pairs, seeded. The article has a non-NULL category different from the cluster's, and was ingested outside "
          f"(T0 - {NEG_EXCLUSION_DAYS_BEFORE} d, T0 + {WINDOW_DAYS} d].", "",
          "| Threshold | Pairs passing |", "|---|---|"]
    for th in THRESHOLDS:
        L.append(f"| {th:.2f} | {sum(d <= th for d in negd)} of {NEG_N} |")
    L += ["", f"Distance distribution of control pairs: {quart([round(d, 3) for d in negd])}.", ""]
    passing = [(cid, i, d) for cid, i, d in neg if d <= max(THRESHOLDS)]
    if passing:
        L += ["Control pairs passing at 0.35 or below:", ""]
        for cid, i, d in passing:
            L.append(f"- cluster {cid} ({clusters[cid]['label']}) vs \"{arts[i]['title']}\" ({arts[i]['ingested_at'][:10]}, {d:.3f})")
        L.append("")

    cnt = {cid: n_at(cid, PRIMARY) for cid in clusters}
    allc = [cnt[c] for c in sorted(clusters)]
    bins = [(0, 0), (1, 1), (2, 5), (6, 10), (11, 50), (51, 10 ** 9)]
    L += ["## (d) Coverage feasibility at 0.30, all 1,182 clusters", "",
          f"- Clusters with at least 1 linked post-T0 article: **{sum(1 for x in allc if x > 0)} of {len(allc)} ({100 * sum(1 for x in allc if x > 0) / len(allc):.1f}%)**.",
          f"- Linked articles per cluster: {quart(allc)}.",
          "- Count bins: " + ", ".join(f"{a if a == b else f'{a}-{b}' if b < 10 ** 9 else f'{a}+'}: {sum(1 for x in allc if a <= x <= b)}" for a, b in bins) + ".",
          f"- Total linked (cluster, article) pairs: {sum(allc):,}.", "",
          "| Stratum | Clusters | With 1 or more linked | Median linked | Windows truncated at cutoff |", "|---|---|---|---|---|"]
    for s in sorted(by_stratum):
        xs = [cnt[c] for c in by_stratum[s]]
        L.append(f"| {s} | {len(xs)} | {sum(1 for x in xs if x > 0)} | {statistics.median(xs):g} | {sum(per[c]['truncated'] for c in by_stratum[s])} |")
    L.append("")

    full_months = sorted(m for m in month_pool if m not in (first_day[:7], last_day[:7]))
    med = statistics.median([month_pool[m] for m in full_months])
    L += ["## (e) Ingest continuity", "",
          f"Monthly ingested articles by `ingested_at`. Pool = category in `config.CATEGORIES` or NULL (the candidate pool). "
          f"Median over full months ({', '.join(full_months)}): {med:,.0f}. Flag: pool count under half the median ({med / 2:,.0f}).", "",
          "| Month | All articles | Pool | Flag |", "|---|---|---|---|"]
    for m in sorted(month_all):
        partial = " (partial month)" if m in (first_day[:7], last_day[:7]) else ""
        flag = "**under half median**" if month_pool[m] < med / 2 else ""
        L.append(f"| {m}{partial} | {month_all[m]:,} | {month_pool[m]:,} | {flag} |")
    L += ["", f"- Pool ingest span: {first_day} to {last_day} ({span} days). Days with 0 pool articles: {len(zero_days)}"
          + (f" ({', '.join(zero_days[:40])}{' ...' if len(zero_days) > 40 else ''})" if zero_days else "") + ".",
          f"- Days with pool ingest under half the daily median ({statistics.median(day_pool.values()):.0f}): {len(low_days)}"
          + (f" ({', '.join(low_days[:40])}{' ...' if len(low_days) > 40 else ''})" if low_days else "") + ".",
          f"- Windows truncated at the corpus cutoff (T0 + {WINDOW_DAYS} d after {corpus_cutoff}): {sum(p['truncated'] for p in per.values())} of {len(per)} clusters.", ""]

    L += ["## (f) Labeling sample", "",
          f"`labeling/link_pairs_t030_n50.csv`: {len(lab)} linked pairs at 0.30, drawn with `random.Random({SEED + 1})` from all {len(pairs):,} linked pairs. "
          "Each row shows the cluster's topic label, the T0 member title nearest to the linked article, and the linked article. "
          "The `same_story` column is empty for labeling. Distances are withheld from the labeling file and kept in `data/linking_probe/link_pairs_t030_n50_key.csv`.", "",
          f"Wall clock, whole probe: {time.time() - t_start:.0f} s. Cost: $0 engine (no API calls).", ""]
    REPORT.write_text("\n".join(L))

    T = ["# Linking probe: title lists for the 15 probe clusters", "",
         "*Companion to `docs/LINKING_PROBE.md`. Linked lists are cumulative: 0.30 includes 0.25, 0.35 includes 0.30. "
         "Each line: ingested date, source, mean cosine distance, title.*", ""]
    for s, cid in probe:
        c = clusters[cid]
        T += [f"## Cluster {cid} ({s}, {c['category']}): {c['label']}", "", f"T0 {c['t0']}. T0 member titles:", ""]
        T += [f"- {arts[i]['title']} ({arts[i]['source_domain']})" for i in per[cid]["mem"]]
        order = np.argsort(per[cid]["d"])
        for lo, hi in ((0, 0.25), (0.25, 0.30), (0.30, 0.35)):
            sel = [k for k in order if lo < per[cid]["d"][k] <= hi] if lo else [k for k in order if per[cid]["d"][k] <= hi]
            T += ["", f"**{'Linked at 0.25' if not lo else f'Added between {lo:.2f} and {hi:.2f}'}: {len(sel)}**", ""]
            for k in sel:
                i = per[cid]["cand"][k]
                T.append(f"- {arts[i]['ingested_at'][:10]} | {arts[i]['source_domain']} | {per[cid]['d'][k]:.3f} | {arts[i]['title']}")
        T.append("")
    TITLES_MD.parent.mkdir(parents=True, exist_ok=True)
    TITLES_MD.write_text("\n".join(T))
    print(json.dumps(dict(clusters=len(clusters), linked_any=sum(1 for x in allc if x > 0), pairs=len(pairs),
                          neg_pass={th: sum(d <= th for d in negd) for th in THRESHOLDS}, wall_s=round(time.time() - t_start))))


if __name__ == "__main__":
    main()
