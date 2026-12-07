#!/usr/bin/env python3
"""Capture post-ingest GDELT coverage per cluster, per specs/capture-spec.md.

Reads the product DB read-only, writes data/capture.sqlite (gitignored) and
appends docs/CAPTURE_LOG.md, committing the log once per completed stratum.

Usage:
    python capture/capture.py --dry-run   # sample, queries, mutation rows; no requests
    python capture/capture.py             # full capture, resumable
"""

import argparse
import ast
import hashlib
import json
import random
import re
import sqlite3
import statistics
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

STUDY = Path(__file__).resolve().parent.parent
PRODUCT = STUDY.parent / "verifiednews"
PRODUCT_DB = PRODUCT / "data" / "verifiednews.db"
LOG_MD = STUDY / "docs" / "CAPTURE_LOG.md"

CUTOFF = "2026-10-06T02:30:38Z"
SEED = 20261008
SAMPLE_PER_STRATUM = 300
WINDOW_DAYS = 90
BUILDER_COMMIT = "9f420b5"
GDELT_COMMIT = "6a4f0cf"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
MAXRECORDS = 100
MIN_SPACING_S = 20.0   # raised from 6.0 on 2026-10-08 (spec amendment 2); 6 s drew 429 on 7 of 8 requests
BACKOFF_429 = [15, 45, 120, 300, 600]   # gdelt.py _RETRY_429_TIMEOUT, extended per spec
BACKOFF_EMPTY = [5, 20]                 # gdelt.py _RETRY_EMPTY
HARD_BLOCK_CONSECUTIVE = 3
FINAL = ("captured", "no_query", "rate_limit_exhausted", "query_error",
         "skipped_after_refusal", "not_attempted_hard_block")
DATE_WORDS = re.compile(r"\b(date|time|range|months?|timespan|startdatetime|enddatetime)\b", re.I)
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.strftime(TS_FMT)


def parse_ts(s: str) -> datetime:
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def product_git_status() -> str:
    out = subprocess.run(["git", "-C", str(PRODUCT), "status", "--short"],
                         capture_output=True, text=True, check=True).stdout
    return hashlib.sha256(out.encode()).hexdigest()


def load_builder():
    """Extract _CORR_STOPWORDS and _generate_corroboration_query verbatim from the committed blob."""
    src = subprocess.run(["git", "-C", str(PRODUCT), "show", f"{BUILDER_COMMIT}:scripts/run_phase1.py"],
                         capture_output=True, text=True, check=True).stdout
    keep = []
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "_CORR_STOPWORDS" for t in node.targets):
            keep.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name == "_generate_corroboration_query":
            keep.append(node)
    assert len(keep) == 2, "builder definitions not found"
    code = "\n\n".join(ast.get_source_segment(src, n) for n in keep)
    ns: dict = {}
    exec(compile(code, f"run_phase1.py@{BUILDER_COMMIT}", "exec"), ns)
    return ns["_generate_corroboration_query"], hashlib.sha256(code.encode()).hexdigest()


def check_config() -> None:
    text = (PRODUCT / "config.py").read_text()
    assert f'GDELT_BASE_URL = "{GDELT_URL}"' in text
    assert f"GDELT_MAX_RECORDS = {MAXRECORDS}" in text


SCHEMA = """
CREATE TABLE IF NOT EXISTS run_meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sample (
    cluster_id INTEGER PRIMARY KEY, stratum TEXT, draw_order INTEGER, t0 TEXT, t0_source TEXT,
    window_start TEXT, window_end TEXT, window_truncated INTEGER, n_titles_t0 INTEGER,
    query_t0 TEXT, query_now TEXT, query_differs INTEGER, status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cluster_id INTEGER, attempt INTEGER, requested_at TEXT,
    params_json TEXT, http_status INTEGER, elapsed_s REAL, body TEXT, classification TEXT,
    backoff_s REAL);
CREATE TABLE IF NOT EXISTS articles (
    cluster_id INTEGER, url TEXT, domain TEXT, seendate TEXT, title TEXT, language TEXT,
    sourcecountry TEXT, url_mobile TEXT, socialimage TEXT, in_window INTEGER,
    in_product_corpus INTEGER, is_member_now INTEGER, is_member_now_norm INTEGER);
CREATE TABLE IF NOT EXISTS mutation (
    cluster_id INTEGER PRIMARY KEY, link_ts_present INTEGER, members_now INTEGER,
    members_ingested_after_t0 INTEGER, snapshot_table TEXT, snapshot_pipeline_version TEXT,
    snapshot_count_implied INTEGER, snapshot_count_basis TEXT, list_differs INTEGER,
    snapshot_scored_at TEXT, backfill_lag_s REAL);
CREATE TABLE IF NOT EXISTS refusals (stratum TEXT, cluster_id INTEGER, window_start TEXT, window_end TEXT, body TEXT);
"""


def build_sample(src: sqlite3.Connection, out: sqlite3.Connection, builder) -> dict:
    """Population, T0, strata, seeded draw, queries and mutation rows. Idempotent."""
    if out.execute("SELECT COUNT(*) FROM sample").fetchone()[0]:
        return json.loads(out.execute("SELECT value FROM run_meta WHERE key='population'").fetchone()[0])
    pop = [r[0] for r in src.execute(
        """SELECT DISTINCT c.cluster_id FROM claims c
           WHERE c.pipeline_version IS NULL AND c.extracted_at <= ?
             AND EXISTS (SELECT 1 FROM claim_sources s WHERE s.claim_id = c.id)
           ORDER BY c.cluster_id""", (CUTOFF,))]
    live = {r[0] for r in src.execute("SELECT id FROM topic_clusters")}
    missing = [c for c in pop if c not in live]
    pop = [c for c in pop if c in live]
    capture_time = now_utc()
    link_ts = int(any(r[1] not in ("cluster_id", "url_hash") for r in src.execute("PRAGMA table_info(cluster_articles)")))

    info = {}
    for cid in pop:
        snap, table = None, None
        for t in ("cluster_score_history", "cluster_score_history_v1"):
            snap = src.execute(f"SELECT * FROM {t} WHERE cluster_id = ? ORDER BY scored_at LIMIT 1", (cid,)).fetchone()
            if snap:
                table = t
                break
        tc = src.execute("SELECT created_at, is_syndicated FROM topic_clusters WHERE id = ?", (cid,)).fetchone()
        # T0 = cluster creation (spec amendment 2026-10-08); the snapshot row is kept for part 4
        info[cid] = dict(snap=snap, table=table, t0=tc["created_at"], t0_source="topic_clusters.created_at",
                         syndicated=tc["is_syndicated"])

    strata: dict[str, list[int]] = {}
    for cid in pop:
        strata.setdefault(info[cid]["t0"][:7], []).append(cid)
    rng = random.Random(SEED)
    rows = []
    for stratum in sorted(strata):
        ids = sorted(strata[stratum])
        drawn = rng.sample(ids, min(SAMPLE_PER_STRATUM, len(ids)))
        for order, cid in enumerate(drawn):
            rows.append((stratum, order, cid))

    for stratum, order, cid in rows:
        i = info[cid]
        t0 = parse_ts(i["t0"])
        end = min(t0 + timedelta(days=WINDOW_DAYS), capture_time)
        members = src.execute(
            """SELECT a.title, a.ingested_at FROM cluster_articles ca
               JOIN articles a ON a.url_hash = ca.url_hash
               WHERE ca.cluster_id = ? ORDER BY ca.url_hash""", (cid,)).fetchall()
        titles_t0 = [m["title"] for m in members if m["title"] is not None and m["ingested_at"] <= i["t0"]]
        titles_now = [m["title"] for m in members if m["title"] is not None]
        q0, qn = builder(titles_t0), builder(titles_now)
        out.execute("""INSERT INTO sample VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (cid, stratum, order, i["t0"], i["t0_source"], iso(t0), iso(end),
                     int(t0 + timedelta(days=WINDOW_DAYS) > capture_time), len(titles_t0),
                     q0, qn, int(q0 != qn), "pending" if q0 else "no_query"))

        # Part 4: count-only mutation record
        n_now = len(members)
        n_after = sum(1 for m in members if m["ingested_at"] > i["t0"])
        snap = i["snap"]
        implied, basis, differs, pv = None, None, None, None
        if snap is not None:
            pv = snap["pipeline_version"]
            cov = snap["srq_coverage_volume"]
            if pv in ("v1.0", "backfill_v1"):
                implied, basis = int(round(cov)), "raw_count"
            elif i["syndicated"]:
                basis = "indeterminate_syndicated"
            elif cov is not None and cov < 1.0:
                implied, basis = int(round(cov * 10)), "cov_ratio"
            else:
                basis = "indeterminate_capped"
        else:
            basis = "no_snapshot"
        if implied is not None:
            differs = int(implied != n_now)
        elif basis == "indeterminate_capped" and n_now < 10:
            differs = 1
        snap_at, lag = score_write(src, cid)
        out.execute("INSERT INTO mutation VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (cid, link_ts, n_now, n_after, i["table"], pv, implied, basis, differs, snap_at, lag))

    population = dict(clusters=len(pop), missing_from_topic_clusters=len(missing),
                      strata={s: len(v) for s, v in sorted(strata.items())}, capture_time=iso(capture_time))
    out.execute("INSERT OR REPLACE INTO run_meta VALUES ('population', ?)", (json.dumps(population),))
    out.commit()
    return population


class Gdelt:
    """Rate-limited GDELT DOC 2.0 client that stores every attempt as fetched."""

    def __init__(self, out: sqlite3.Connection):
        self.out = out
        self.last = 0.0
        self.session = requests.Session()

    def classify(self, status, body, err):
        if err:
            return err
        if status == 429 or "limit requests" in (body or "")[:400]:
            return "rate_limited"
        if status == 403:
            return "forbidden"
        if not (body or "").strip():
            return "empty"
        try:
            d = json.loads(body, strict=False)
            if isinstance(d, dict) and ("articles" in d or d == {}):
                return "ok"
        except ValueError:
            pass
        return "date_refused" if DATE_WORDS.search(body) else "query_error"

    def fetch(self, cid: int, params: dict):
        n429 = nempty = attempt = 0
        while True:
            wait = MIN_SPACING_S - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            attempt += 1
            t, status, body, err = time.time(), None, "", None
            try:
                r = self.session.get(GDELT_URL, params=params, timeout=60)
                status, body = r.status_code, r.text
            except requests.exceptions.Timeout:
                err = "timeout"
            except requests.exceptions.ConnectionError:
                err = "connection_error"
            self.last = time.time()
            cls = self.classify(status, body, err)
            backoff = 0
            if cls in ("rate_limited", "timeout", "connection_error") and n429 < len(BACKOFF_429):
                backoff = BACKOFF_429[n429]
            elif cls == "empty" and nempty < len(BACKOFF_EMPTY):
                backoff = BACKOFF_EMPTY[nempty]
            self.out.execute(
                "INSERT INTO requests (cluster_id, attempt, requested_at, params_json, http_status, elapsed_s, body, classification, backoff_s) VALUES (?,?,?,?,?,?,?,?,?)",
                (cid, attempt, iso(now_utc()), json.dumps(params), status, round(self.last - t, 3), body, cls, backoff))
            self.out.commit()
            if cls in ("rate_limited", "timeout", "connection_error"):
                if n429 >= len(BACKOFF_429):
                    return "rate_limit_exhausted", None
                n429 += 1
                time.sleep(backoff)
                continue
            if cls == "empty":
                if nempty >= len(BACKOFF_EMPTY):
                    return "query_error", None
                nempty += 1
                time.sleep(backoff)
                continue
            if cls == "ok":
                return "captured", json.loads(body, strict=False)
            return cls, body   # forbidden | date_refused | query_error


def norm_url(u: str) -> str:
    """Scheme, www, query, fragment and trailing slash stripped, lowercased host. Used only for overlap counts."""
    u = (u or "").strip()
    u = re.sub(r"^https?://", "", u, flags=re.I)
    u = re.split(r"[?#]", u, maxsplit=1)[0].rstrip("/")
    host, _, path = u.partition("/")
    return host.lower().removeprefix("www.") + ("/" + path if path else "")


def migrate(src, out) -> None:
    """Amendment 2 additions on a DB created before them: new columns, backfilled from stored data."""
    cols = {r[1] for r in out.execute("PRAGMA table_info(mutation)")}
    for c, t in (("snapshot_scored_at", "TEXT"), ("backfill_lag_s", "REAL")):
        if c not in cols:
            out.execute(f"ALTER TABLE mutation ADD COLUMN {c} {t}")
    if "is_member_now_norm" not in {r[1] for r in out.execute("PRAGMA table_info(articles)")}:
        out.execute("ALTER TABLE articles ADD COLUMN is_member_now_norm INTEGER")
    for (cid,) in out.execute("SELECT cluster_id FROM mutation WHERE snapshot_scored_at IS NULL").fetchall():
        snap_at, lag = score_write(src, cid)
        out.execute("UPDATE mutation SET snapshot_scored_at = ?, backfill_lag_s = ? WHERE cluster_id = ?", (snap_at, lag, cid))
    for (cid,) in out.execute("SELECT DISTINCT cluster_id FROM articles WHERE is_member_now_norm IS NULL").fetchall():
        members = member_norms(src, cid)
        for rowid, url in out.execute("SELECT rowid, url FROM articles WHERE cluster_id = ?", (cid,)).fetchall():
            out.execute("UPDATE articles SET is_member_now_norm = ? WHERE rowid = ?", (int(norm_url(url) in members), rowid))
    out.commit()


def member_norms(src, cid: int) -> set[str]:
    return {norm_url(r[0]) for r in src.execute(
        "SELECT a.url FROM cluster_articles ca JOIN articles a ON a.url_hash = ca.url_hash WHERE ca.cluster_id = ?", (cid,))}


def score_write(src, cid: int):
    """Score-write timestamp (first snapshot row) and its lag after cluster creation, in seconds."""
    for t in ("cluster_score_history", "cluster_score_history_v1"):
        r = src.execute(f"SELECT MIN(scored_at) FROM {t} WHERE cluster_id = ?", (cid,)).fetchone()
        if r and r[0]:
            created = src.execute("SELECT created_at FROM topic_clusters WHERE id = ?", (cid,)).fetchone()[0]
            return r[0], (parse_ts(r[0]) - parse_ts(created)).total_seconds()
    return None, None


def seen_iso(s: str) -> str | None:
    """GDELT seendate 20260329T143000Z to ISO 8601, as in gdelt.py _parse_gdelt_date."""
    if not s or len(s) < 15:
        return None
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[9:11]}:{s[11:13]}:{s[13:15]}Z"


def store_articles(src, out, cid: int, t0: str, data: dict) -> int:
    members = {r[0] for r in src.execute(
        "SELECT a.url FROM cluster_articles ca JOIN articles a ON a.url_hash = ca.url_hash WHERE ca.cluster_id = ?", (cid,))}
    norms = {norm_url(u) for u in members}
    arts = data.get("articles") or []
    for a in arts:
        sd = seen_iso(a.get("seendate", ""))
        url = a.get("url", "")
        in_corpus = src.execute("SELECT 1 FROM articles WHERE url = ?", (url,)).fetchone() is not None
        out.execute("INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (cid, url, a.get("domain"), sd, a.get("title"), a.get("language"), a.get("sourcecountry"),
                     a.get("url_mobile"), a.get("socialimage"), int(bool(sd) and sd > t0), int(in_corpus),
                     int(url in members), int(norm_url(url) in norms)))
    return len(arts)


def quartiles(xs: list[int]) -> str:
    if not xs:
        return "n/a"
    if len(xs) < 2:
        return f"min {xs[0]}, max {xs[0]}"
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return f"min {min(xs)}, Q1 {q[0]:g}, median {q[1]:g}, Q3 {q[2]:g}, max {max(xs)}"


def write_log_section(out, stratum: str, wall_s: float, refused: list) -> None:
    s = dict(out.execute("SELECT status, COUNT(*) FROM sample WHERE stratum = ? GROUP BY 1", (stratum,)).fetchall())
    n = sum(s.values())
    attempted = n - s.get("not_attempted_hard_block", 0) - s.get("skipped_after_refusal", 0) - s.get("no_query", 0)
    per = out.execute(
        """SELECT sm.cluster_id,
                  (SELECT COUNT(*) FROM articles a WHERE a.cluster_id = sm.cluster_id) n_all,
                  (SELECT COUNT(*) FROM articles a WHERE a.cluster_id = sm.cluster_id AND a.in_window = 1) n_win,
                  (SELECT COUNT(*) FROM articles a WHERE a.cluster_id = sm.cluster_id AND a.in_window = 1 AND a.in_product_corpus = 0) n_new,
                  (SELECT COUNT(*) FROM articles a WHERE a.cluster_id = sm.cluster_id AND a.in_window = 1 AND a.is_member_now = 0) n_beyond,
                  (SELECT COUNT(*) FROM articles a WHERE a.cluster_id = sm.cluster_id AND a.in_window = 1 AND a.is_member_now_norm = 0) n_beyond_norm
           FROM sample sm WHERE sm.stratum = ? AND sm.status = 'captured'""", (stratum,)).fetchall()
    win = [r["n_win"] for r in per]
    new = [r["n_new"] for r in per]
    beyond = [r["n_beyond"] for r in per]
    beyond_n = [r["n_beyond_norm"] for r in per]
    capped = sum(1 for r in per if r["n_all"] >= MAXRECORDS)
    lag = out.execute(
        """SELECT COUNT(*) n, SUM(backfill_lag_s > 60) late, MAX(backfill_lag_s) mx FROM mutation mu
           JOIN sample sm ON sm.cluster_id = mu.cluster_id WHERE sm.stratum = ?""", (stratum,)).fetchone()
    spacing = [r[0] for r in out.execute("SELECT value FROM run_meta WHERE key LIKE 'spacing:%' ORDER BY key")]
    rq = out.execute(
        """SELECT COUNT(*) total, SUM(classification IN ('rate_limited','timeout','connection_error')) rl,
                  SUM(backoff_s) backoff FROM requests r JOIN sample sm ON sm.cluster_id = r.cluster_id
           WHERE sm.stratum = ?""", (stratum,)).fetchone()
    m = out.execute(
        """SELECT SUM(link_ts_present) lts, SUM(list_differs = 1) d1, SUM(list_differs = 0) d0,
                  SUM(list_differs IS NULL) dn, SUM(members_ingested_after_t0 > 0) after_t0
           FROM mutation mu JOIN sample sm ON sm.cluster_id = mu.cluster_id WHERE sm.stratum = ?""", (stratum,)).fetchone()
    basis = out.execute(
        """SELECT snapshot_count_basis, COUNT(*) FROM mutation mu JOIN sample sm ON sm.cluster_id = mu.cluster_id
           WHERE sm.stratum = ? GROUP BY 1 ORDER BY 1""", (stratum,)).fetchall()
    smeta = out.execute(
        """SELECT SUM(query_differs) qd, SUM(window_truncated) wt, MIN(window_start) ws, MAX(window_end) we
           FROM sample WHERE stratum = ?""", (stratum,)).fetchone()
    lines = [
        f"## Stratum {stratum}",
        "",
        f"*Completed {iso(now_utc())}. Wall clock {wall_s / 60:.1f} min.*",
        "",
        f"- Clusters in stratum (sampled): {n}. Requests attempted for: {attempted}.",
        "- Status counts: " + ", ".join(f"{k} {v}" for k, v in sorted(s.items())) + ".",
        f"- Windows: earliest start {smeta['ws']}, latest end {smeta['we']}, truncated at capture time {smeta['wt'] or 0}.",
        f"- `query_t0` differs from `query_now` (current membership): {smeta['qd'] or 0} clusters.",
        f"- Captured clusters with at least 1 in-window article: {sum(1 for x in win if x > 0)} of {len(win)}.",
        f"- In-window articles per captured cluster: {quartiles(win)}. Total {sum(win)}.",
        f"- In-window articles not already in the product corpus, per captured cluster: {quartiles(new)}. Total {sum(new)}.",
        f"- **Feasibility gate.** Captured clusters with at least 1 in-window article beyond the stored list: "
        f"{sum(1 for x in beyond if x > 0)} of {len(per)} by exact URL, {sum(1 for x in beyond_n if x > 0)} of {len(per)} by normalized URL.",
        f"- **Added articles per captured cluster** (in-window, not in the stored list, normalized URL): {quartiles(beyond_n)}. "
        f"Total {sum(beyond_n)}. Exact-URL version: {quartiles(beyond)}.",
        f"- **Capped share.** Responses at the {MAXRECORDS}-record cap: {capped} of {len(per)}"
        + (f" ({100 * capped / len(per):.0f}%)." if per else "."),
        f"- Score-write lag after creation: {lag['late'] or 0} of {lag['n']} clusters over 60 s (max {(lag['mx'] or 0) / 86400:.1f} days).",
        "- Pacing: " + ("; ".join(spacing) if spacing else f"{MIN_SPACING_S:g} s minimum spacing") + ".",
        f"- Requests: {rq['total'] or 0}. Rate-limit incidents (429, timeout, connection error): {rq['rl'] or 0}. "
        f"Backoff slept: {(rq['backoff'] or 0) / 60:.1f} min. Clusters `rate_limit_exhausted`: {s.get('rate_limit_exhausted', 0)}.",
        f"- Date refusals: {len(refused)}" + ("." if not refused else ": " + "; ".join(
            f"cluster {c} window {a} to {b}" for c, a, b in refused) + "."),
        f"- Stored article list (part 4): link timestamps present {m['lts'] or 0} of {n}. "
        f"List differs from score row: yes {m['d1'] or 0}, no {m['d0'] or 0}, indeterminate {m['dn'] or 0}. "
        f"Clusters with members ingested after T0: {m['after_t0'] or 0}.",
        "- Snapshot count basis: " + ", ".join(f"{b} {c}" for b, c in basis) + ".",
    ]
    if win and all(x == 0 for x in [r["n_all"] for r in per]):
        lines.append("- **Flag:** every captured cluster returned 0 articles. Possible silent refusal; not retried per spec.")
    LOG_MD.write_text(LOG_MD.read_text() + "\n" + "\n".join(lines) + "\n")
    subprocess.run(["git", "-C", str(STUDY), "add", "docs/CAPTURE_LOG.md"], check=True)
    subprocess.run(["git", "-C", str(STUDY), "commit", "-q", "-m",
                    f"capture: stratum {stratum} log\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"],
                   check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    check_config()
    builder, builder_sha = load_builder()
    status_before = product_git_status()
    src = sqlite3.connect(f"file:{PRODUCT_DB}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    db_path = STUDY / "data" / ("capture_dryrun.sqlite" if args.dry_run else "capture.sqlite")
    db_path.parent.mkdir(exist_ok=True)
    out = sqlite3.connect(db_path)
    out.row_factory = sqlite3.Row
    out.executescript(SCHEMA)
    spec_commit = subprocess.run(["git", "-C", str(STUDY), "log", "-1", "--format=%h", "--", "specs/capture-spec.md"],
                                 capture_output=True, text=True).stdout.strip()
    for k, v in dict(spec_commit=spec_commit, builder_commit=BUILDER_COMMIT, gdelt_commit=GDELT_COMMIT,
                     builder_sha256=builder_sha, seed=SEED, cutoff=CUTOFF, product_status_sha_before=status_before).items():
        out.execute("INSERT OR IGNORE INTO run_meta VALUES (?, ?)", (k, str(v)))
    out.execute("INSERT OR REPLACE INTO run_meta VALUES ('last_start', ?)", (iso(now_utc()),))
    if not out.execute("SELECT 1 FROM run_meta WHERE key LIKE 'spacing:%'").fetchone():
        out.execute("INSERT INTO run_meta VALUES ('spacing:1', '6 s from run start 2026-10-08T22:51Z (clusters drawn 0 to 1)')")
    out.execute("INSERT OR IGNORE INTO run_meta VALUES (?, ?)", (f"spacing:{MIN_SPACING_S:g}",
                f"{MIN_SPACING_S:g} s from {iso(now_utc())}"))
    out.commit()

    population = build_sample(src, out, builder)
    migrate(src, out)
    print("population", json.dumps(population), flush=True)
    if args.dry_run:
        return

    if not LOG_MD.exists():
        LOG_MD.write_text(
            "# Capture log\n\n*Appended by `capture/capture.py` after each completed stratum, per "
            f"`specs/capture-spec.md` (spec commit `{spec_commit}`). Raw data is in `data/capture.sqlite`, "
            "which is gitignored by location and not committed.*\n\n"
            f"Population: {population['clusters']} clusters "
            f"({population['missing_from_topic_clusters']} referenced clusters missing from `topic_clusters`, excluded). "
            "Strata: " + ", ".join(f"{k} {v}" for k, v in population["strata"].items()) + ".\n")

    gd = Gdelt(out)
    consecutive_exhausted = 0
    hard_block = False
    strata = [r[0] for r in out.execute("SELECT DISTINCT stratum FROM sample ORDER BY stratum")]
    logged = {r[0] for r in out.execute("SELECT key FROM run_meta WHERE key LIKE 'logged:%'")}
    for stratum in strata:
        if f"logged:{stratum}" in logged:
            continue
        t_start = time.time()
        refused: list = []
        rows = out.execute("SELECT * FROM sample WHERE stratum = ? ORDER BY draw_order", (stratum,)).fetchall()
        for row in rows:
            cid = row["cluster_id"]
            if row["status"] in FINAL:
                continue
            if hard_block:
                out.execute("UPDATE sample SET status = 'not_attempted_hard_block' WHERE cluster_id = ?", (cid,))
                continue
            if refused:
                out.execute("UPDATE sample SET status = 'skipped_after_refusal' WHERE cluster_id = ?", (cid,))
                continue
            params = dict(query=row["query_t0"], mode="ArtList", maxrecords=MAXRECORDS, format="json",
                          sort="DateDesc", startdatetime=parse_ts(row["window_start"]).strftime("%Y%m%d%H%M%S"),
                          enddatetime=parse_ts(row["window_end"]).strftime("%Y%m%d%H%M%S"))
            status, payload = gd.fetch(cid, params)
            n_art = None
            if status == "captured":
                n_art = store_articles(src, out, cid, row["t0"], payload)
                consecutive_exhausted = 0
            elif status == "rate_limit_exhausted":
                consecutive_exhausted += 1
            elif status == "date_refused":
                refused.append((cid, row["window_start"], row["window_end"]))
                out.execute("INSERT INTO refusals VALUES (?,?,?,?,?)",
                            (stratum, cid, row["window_start"], row["window_end"], payload))
            else:
                consecutive_exhausted = 0
            if status == "forbidden" or consecutive_exhausted >= HARD_BLOCK_CONSECUTIVE:
                hard_block = True
            final = {"forbidden": "rate_limit_exhausted", "date_refused": "query_error"}.get(status, status)
            out.execute("UPDATE sample SET status = ? WHERE cluster_id = ?", (final, cid))
            out.commit()
            print(f"{stratum} #{row['draw_order']} cluster {cid}: {status} articles={n_art}", flush=True)
        out.execute("INSERT OR REPLACE INTO run_meta VALUES (?, ?)", (f"logged:{stratum}", iso(now_utc())))
        out.commit()
        write_log_section(out, stratum, time.time() - t_start, refused)
        print(f"stratum {stratum} logged and committed", flush=True)
        if hard_block:
            break

    status_after = product_git_status()
    out.execute("INSERT OR REPLACE INTO run_meta VALUES ('product_status_sha_after', ?)", (status_after,))
    out.execute("INSERT OR REPLACE INTO run_meta VALUES ('last_end', ?)", (iso(now_utc()),))
    out.commit()
    print("HARD_BLOCK" if hard_block else "ALL_STRATA_DONE",
          "product_repo_unchanged" if status_after == status_before else "PRODUCT_REPO_CHANGED", flush=True)


if __name__ == "__main__":
    main()
