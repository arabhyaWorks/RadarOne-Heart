"""
cluster_topics.py — UMAP + HDBSCAN Topic Clustering
=====================================================
Pulls all embeddings from NeonDB, runs UMAP dimensionality reduction,
then HDBSCAN clustering. Writes cluster_id back to content table.
Saves cluster summary JSON for label_clusters.py to consume.

Flow:
  NeonDB (embeddings) → UMAP (1536 → 10 dims) → HDBSCAN → cluster_id per row
  → UPDATE content SET cluster_id = ... → clusters_summary.json

Usage:
    python3 cluster_topics.py                  # cluster all
    python3 cluster_topics.py --dry-run        # run clustering, no DB writes
    python3 cluster_topics.py --source twitter # only fetch from one source
    python3 cluster_topics.py --umap-dims 10 --min-cluster-size 30

Outputs:
    analytics/clusters_summary.json  — cluster stats + sample texts (used by label_clusters.py)
    analytics/cluster_plot.png       — optional 2D scatter plot (requires matplotlib)
"""

import os
import sys
import json
import time
import argparse
import logging
from pathlib import Path

import numpy as np
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

# Optional imports — graceful degradation
try:
    import umap
    HAS_UMAP = True
except ImportError:
    HAS_UMAP = False

try:
    import hdbscan
    HAS_HDBSCAN = True
except ImportError:
    HAS_HDBSCAN = False

try:
    import matplotlib
    matplotlib.use("Agg")   # non-interactive backend
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

FETCH_BATCH  = 5000   # rows per SELECT
UPDATE_BATCH = 1000   # rows per UPDATE
OUT_DIR      = Path(__file__).parent
SUMMARY_FILE = OUT_DIR / "clusters_summary.json"
PLOT_FILE    = OUT_DIR / "cluster_plot.png"


# ─────────────────────────────────────────────────────────────
# DB helpers
# ─────────────────────────────────────────────────────────────

def fetch_embeddings(conn, source=None, logger=None):
    """
    Fetch all (id, embedding) rows from content.
    Returns two parallel lists: ids, embeddings (numpy array).
    """
    cur = conn.cursor()

    count_sql = "SELECT COUNT(*) FROM content WHERE embedding IS NOT NULL"
    if source:
        count_sql += f" AND source = '{source}'"
    cur.execute(count_sql)
    total = cur.fetchone()[0]
    if logger:
        logger.info(f"  Rows with embeddings : {total:,}")

    ids        = []
    embeddings = []
    offset     = 0

    fetch_sql = "SELECT id, embedding FROM content WHERE embedding IS NOT NULL"
    if source:
        fetch_sql += f" AND source = '{source}'"

    start = time.time()
    while True:
        page_sql = fetch_sql + f" ORDER BY id LIMIT {FETCH_BATCH} OFFSET {offset}"
        cur.execute(page_sql)
        rows = cur.fetchall()
        if not rows:
            break

        for row_id, emb_str in rows:
            ids.append(row_id)
            # psycopg2 returns vector as string "[0.1,0.2,...]" with pgvector
            if isinstance(emb_str, str):
                vec = np.fromstring(emb_str.strip("[]"), sep=",", dtype=np.float32)
            else:
                vec = np.array(emb_str, dtype=np.float32)
            embeddings.append(vec)

        offset += len(rows)
        elapsed = time.time() - start
        if logger:
            logger.info(f"  Fetched {offset:,}/{total:,} rows  ({elapsed:.1f}s)")

    cur.close()
    return ids, np.array(embeddings, dtype=np.float32)


def write_cluster_ids(conn, id_cluster_pairs, dry_run=False, logger=None):
    """Write cluster_id back to content table in batches."""
    if dry_run:
        if logger:
            logger.info("  [dry-run] Skipping DB writes.")
        return

    cur = conn.cursor()
    total  = len(id_cluster_pairs)
    done   = 0
    start  = time.time()

    for batch_start in range(0, total, UPDATE_BATCH):
        batch = id_cluster_pairs[batch_start: batch_start + UPDATE_BATCH]

        # cluster_id = -1 means HDBSCAN noise point → store as NULL
        buf = [(row_id, (cid if cid >= 0 else None)) for row_id, cid in batch]

        psycopg2.extras.execute_values(
            cur,
            "UPDATE content SET cluster_id = data.cid "
            "FROM (VALUES %s) AS data(id, cid) "
            "WHERE content.id = data.id",
            buf,
            template="(%s, %s::int)",
        )
        conn.commit()
        done += len(batch)

        if logger:
            elapsed = time.time() - start
            logger.info(f"  Updated {done:,}/{total:,} rows  ({elapsed:.1f}s)")

    cur.close()


# ─────────────────────────────────────────────────────────────
# Clustering helpers
# ─────────────────────────────────────────────────────────────

def run_umap(embeddings, n_components=10, n_neighbors=15, min_dist=0.0, logger=None):
    """UMAP: 1536-dim → n_components-dim."""
    if not HAS_UMAP:
        raise ImportError("umap-learn not installed. Run: pip install umap-learn")

    if logger:
        logger.info(f"  Running UMAP: {embeddings.shape[1]}d → {n_components}d")
        logger.info(f"    n_neighbors={n_neighbors}  min_dist={min_dist}")

    reducer = umap.UMAP(
        n_components=n_components,
        n_neighbors=n_neighbors,
        min_dist=min_dist,
        metric="cosine",
        random_state=42,
        low_memory=False,
        verbose=False,
    )
    start = time.time()
    reduced = reducer.fit_transform(embeddings)
    elapsed = time.time() - start
    if logger:
        logger.info(f"  UMAP done in {elapsed:.1f}s → shape {reduced.shape}")
    return reduced, reducer


def run_hdbscan(reduced, min_cluster_size=30, min_samples=5, logger=None):
    """HDBSCAN clustering on reduced embeddings."""
    if not HAS_HDBSCAN:
        raise ImportError("hdbscan not installed. Run: pip install hdbscan")

    if logger:
        logger.info(f"  Running HDBSCAN: min_cluster_size={min_cluster_size}, min_samples={min_samples}")

    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=min_cluster_size,
        min_samples=min_samples,
        metric="euclidean",
        cluster_selection_method="eom",  # excess of mass — better for varied sizes
    )
    start = time.time()
    labels = clusterer.fit_predict(reduced)
    elapsed = time.time() - start

    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    n_noise    = int((labels == -1).sum())
    if logger:
        logger.info(f"  HDBSCAN done in {elapsed:.1f}s")
        logger.info(f"  Clusters found : {n_clusters}")
        logger.info(f"  Noise points   : {n_noise:,} ({100*n_noise/len(labels):.1f}%)")

    return labels, clusterer


# ─────────────────────────────────────────────────────────────
# Summary / plot helpers
# ─────────────────────────────────────────────────────────────

def build_cluster_summary(ids, labels, conn, top_n=10):
    """
    For each cluster, fetch sample texts from DB.
    Returns list of dicts sorted by cluster size desc.
    """
    from collections import defaultdict, Counter

    # Group ids by cluster_id
    cluster_map = defaultdict(list)
    for row_id, label in zip(ids, labels):
        cluster_map[int(label)].append(row_id)

    cur = conn.cursor()
    summaries = []

    for cid, cids_list in sorted(cluster_map.items()):
        if cid == -1:
            continue  # skip noise

        # Fetch sample rows (up to top_n), sorted by likes desc
        sample_ids = cids_list[:500]   # limit lookup
        cur.execute(
            """
            SELECT id, source, text, author, date, likes, brand_mentions
            FROM content
            WHERE id = ANY(%s)
            ORDER BY COALESCE(likes, 0) DESC
            LIMIT %s
            """,
            (sample_ids, top_n),
        )
        rows = cur.fetchall()

        # Brand distribution
        all_brands = []
        for r in rows:
            bm = r[6] or []
            all_brands.extend(bm)
        brand_dist = dict(Counter(all_brands).most_common(5))

        # Source distribution
        source_counts = Counter(r[1] for r in rows)

        summaries.append({
            "cluster_id":   cid,
            "size":         len(cids_list),
            "brand_dist":   brand_dist,
            "source_dist":  dict(source_counts),
            "label":        None,   # filled by label_clusters.py
            "samples": [
                {
                    "id":     r[0],
                    "source": r[1],
                    "text":   (r[2] or "")[:300],
                    "author": r[3],
                    "date":   r[4].isoformat() if r[4] else None,
                    "likes":  r[5],
                }
                for r in rows
            ],
        })

    cur.close()

    # Sort by size desc
    summaries.sort(key=lambda x: x["size"], reverse=True)
    return summaries


def save_summary(summaries, noise_count, total):
    """Write clusters_summary.json."""
    data = {
        "total_rows":    total,
        "total_clusters": len(summaries),
        "noise_count":   noise_count,
        "generated_at":  time.strftime("%Y-%m-%dT%H:%M:%S"),
        "clusters":      summaries,
    }
    with open(SUMMARY_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)
    return SUMMARY_FILE


def save_plot(reduced_2d, labels):
    """Save a 2D scatter plot coloured by cluster_id."""
    if not HAS_MATPLOTLIB:
        return None

    fig, ax = plt.subplots(figsize=(14, 10))
    unique_labels = sorted(set(labels))
    cmap = plt.cm.get_cmap("tab20", max(len(unique_labels), 1))

    for i, label in enumerate(unique_labels):
        mask  = labels == label
        color = "lightgrey" if label == -1 else cmap(i)
        alpha = 0.15 if label == -1 else 0.6
        size  = 2   if label == -1 else 4
        ax.scatter(
            reduced_2d[mask, 0], reduced_2d[mask, 1],
            c=[color], s=size, alpha=alpha,
            label=f"Cluster {label}" if label != -1 else "Noise",
        )

    ax.set_title("RadarOne — Topic Clusters (UMAP 2D)", fontsize=14)
    ax.set_xlabel("UMAP dim 1")
    ax.set_ylabel("UMAP dim 2")
    ax.legend(loc="upper right", fontsize=6, markerscale=3, ncol=3)
    plt.tight_layout()
    plt.savefig(PLOT_FILE, dpi=150)
    plt.close()
    return PLOT_FILE


# ─────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="UMAP + HDBSCAN topic clustering → NeonDB")
    parser.add_argument("--dry-run",           action="store_true",
                        help="Run clustering but don't write cluster_id to DB")
    parser.add_argument("--source",            default=None,
                        help="Filter by source (e.g. 'twitter', 'youtube_video')")
    parser.add_argument("--umap-dims",         type=int, default=10,
                        help="UMAP output dimensions (default: 10)")
    parser.add_argument("--umap-neighbors",    type=int, default=15,
                        help="UMAP n_neighbors (default: 15)")
    parser.add_argument("--min-cluster-size",  type=int, default=30,
                        help="HDBSCAN min_cluster_size (default: 30)")
    parser.add_argument("--min-samples",       type=int, default=5,
                        help="HDBSCAN min_samples (default: 5)")
    parser.add_argument("--plot",              action="store_true",
                        help="Save 2D UMAP scatter plot (slower — runs UMAP twice)")
    parser.add_argument("--no-summary",        action="store_true",
                        help="Skip building clusters_summary.json")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("cluster_topics")

    logger.info("")
    logger.info("=" * 65)
    logger.info("  cluster_topics.py — UMAP + HDBSCAN Topic Clustering")
    logger.info(f"  Source filter  : {args.source or 'all'}")
    logger.info(f"  UMAP dims      : {args.umap_dims}  neighbors={args.umap_neighbors}")
    logger.info(f"  HDBSCAN min_cluster_size={args.min_cluster_size}  min_samples={args.min_samples}")
    logger.info(f"  Dry run        : {args.dry_run}")
    logger.info("=" * 65)

    # Dependency checks
    if not HAS_UMAP:
        logger.error("umap-learn not found. Install: pip install umap-learn")
        sys.exit(1)
    if not HAS_HDBSCAN:
        logger.error("hdbscan not found. Install: pip install hdbscan")
        sys.exit(1)

    # ── Connect ──
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False

    # ── Fetch embeddings ──
    logger.info("")
    logger.info("  Step 1/4 — Fetching embeddings from NeonDB...")
    t0 = time.time()
    ids, embeddings = fetch_embeddings(conn, source=args.source, logger=logger)
    logger.info(f"  Fetched {len(ids):,} embeddings in {time.time()-t0:.1f}s")
    logger.info(f"  Embedding matrix: {embeddings.shape}")

    if len(ids) == 0:
        logger.error("  No embeddings found. Exiting.")
        conn.close()
        sys.exit(1)

    # ── UMAP ──
    logger.info("")
    logger.info("  Step 2/4 — UMAP dimensionality reduction...")
    reduced, _ = run_umap(
        embeddings,
        n_components=args.umap_dims,
        n_neighbors=args.umap_neighbors,
        logger=logger,
    )

    # ── HDBSCAN ──
    logger.info("")
    logger.info("  Step 3/4 — HDBSCAN clustering...")
    labels, _ = run_hdbscan(
        reduced,
        min_cluster_size=args.min_cluster_size,
        min_samples=args.min_samples,
        logger=logger,
    )

    n_clusters  = len(set(labels)) - (1 if -1 in labels else 0)
    noise_count = int((labels == -1).sum())

    # Print cluster size distribution
    from collections import Counter
    size_dist = Counter(labels)
    logger.info("")
    logger.info("  Top 20 clusters by size:")
    for cid, cnt in sorted(size_dist.items(), key=lambda x: -x[1])[:20]:
        tag = " (noise)" if cid == -1 else ""
        logger.info(f"    cluster {cid:>4d} : {cnt:>5,} items{tag}")

    # ── Write cluster_ids to DB ──
    logger.info("")
    logger.info("  Step 4/4 — Writing cluster_id to NeonDB...")
    id_cluster_pairs = list(zip(ids, labels.tolist()))
    write_cluster_ids(conn, id_cluster_pairs, dry_run=args.dry_run, logger=logger)

    # ── Build summary JSON ──
    if not args.no_summary:
        logger.info("")
        logger.info("  Building clusters_summary.json...")
        summaries = build_cluster_summary(ids, labels, conn, top_n=10)
        out_path  = save_summary(summaries, noise_count, len(ids))
        logger.info(f"  Saved → {out_path}")

    # ── Optional 2D plot ──
    if args.plot:
        logger.info("")
        logger.info("  Generating 2D UMAP plot (second UMAP pass, 2 dims)...")
        reduced_2d, _ = run_umap(
            embeddings,
            n_components=2,
            n_neighbors=args.umap_neighbors,
            logger=logger,
        )
        plot_path = save_plot(reduced_2d, labels)
        if plot_path:
            logger.info(f"  Plot saved → {plot_path}")
        else:
            logger.info("  matplotlib not available — skipping plot")

    conn.close()

    # ── Final summary ──
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Rows processed : {len(ids):,}")
    logger.info(f"  Clusters found : {n_clusters}")
    logger.info(f"  Noise points   : {noise_count:,} ({100*noise_count/len(ids):.1f}%)")
    if not args.no_summary:
        logger.info(f"  Summary file   : {SUMMARY_FILE}")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()
