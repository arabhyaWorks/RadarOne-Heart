"""
build_cluster_files.py — Pre-build per-cluster item JSON files
==============================================================
Queries NeonDB for ALL items in each cluster (with original URLs).
Saves analytics/cluster_data/cluster_X.json for each cluster.

These files are loaded on-demand by cluster_explorer.html when a bubble
is clicked — requires serving the analytics/ folder over HTTP (not file://).

Usage:
    python3 build_cluster_files.py             # build all clusters
    python3 build_cluster_files.py --top 50    # only top 50 by size

    Then serve:
        cd analytics && python3 -m http.server 8080
        open http://localhost:8080/cluster_explorer.html
"""

import os
import sys
import json
import time
import argparse
import logging
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

OUT_DIR      = Path(__file__).parent
SUMMARY_FILE = OUT_DIR / "clusters_summary.json"
DATA_DIR     = OUT_DIR / "cluster_data"


def build_url(source: str, author: str, source_id: str) -> str:
    if not source_id:
        return ""
    s = (source or "").lower()
    if s == "twitter":
        return f"https://x.com/{author}/status/{source_id}"
    if "youtube" in s:
        return f"https://youtube.com/watch?v={source_id}"
    return ""


def main():
    parser = argparse.ArgumentParser(description="Pre-build per-cluster JSON files")
    parser.add_argument("--top",   type=int, default=0,
                        help="Only build top-N clusters by size (0 = all)")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing files (default: skip)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("build_cluster_files")

    DATA_DIR.mkdir(exist_ok=True)

    if not SUMMARY_FILE.exists():
        logger.error(f"clusters_summary.json not found. Run cluster_topics.py first.")
        sys.exit(1)

    with open(SUMMARY_FILE) as f:
        summary = json.load(f)

    clusters = summary["clusters"]
    if args.top:
        clusters = clusters[:args.top]

    logger.info("")
    logger.info("=" * 60)
    logger.info("  build_cluster_files.py")
    logger.info(f"  Clusters to build : {len(clusters)}")
    logger.info(f"  Output dir        : {DATA_DIR}")
    logger.info(f"  Force overwrite   : {args.force}")
    logger.info("=" * 60)

    conn = psycopg2.connect(DATABASE_URL)
    cur  = conn.cursor()

    skipped = 0
    built   = 0
    t0      = time.time()

    for i, c in enumerate(clusters, 1):
        cid      = c["cluster_id"]
        out_file = DATA_DIR / f"cluster_{cid}.json"

        if out_file.exists() and not args.force:
            skipped += 1
            continue

        cur.execute(
            """
            SELECT source, source_id, author, text, date, likes, views
            FROM content
            WHERE cluster_id = %s
            ORDER BY COALESCE(likes, 0) DESC
            """,
            (cid,),
        )
        rows = cur.fetchall()

        items = []
        for row in rows:
            source, source_id, author, text, date, likes, views = row
            items.append({
                "source":    source    or "",
                "source_id": source_id or "",
                "author":    author    or "",
                "text":      (text or "")[:400],
                "date":      date.isoformat() if date else "",
                "likes":     likes or 0,
                "views":     views or 0,
                "url":       build_url(source, author, source_id),
            })

        data = {
            "cluster_id": cid,
            "label":      c.get("label") or "",
            "size":       c["size"],
            "items":      items,
        }

        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

        logger.info(
            f"  [{i:>3}/{len(clusters)}]  cluster_{cid}.json"
            f"  {len(items):>4} items"
            f"  {out_file.stat().st_size//1024} KB"
        )
        built += 1

    cur.close()
    conn.close()

    elapsed = time.time() - t0
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"  Built   : {built} files")
    logger.info(f"  Skipped : {skipped} files (already exist)")
    logger.info(f"  Time    : {elapsed:.1f}s")
    logger.info("")
    logger.info("  To open explorer with full item lists:")
    logger.info(f"    cd {OUT_DIR}")
    logger.info(f"    python3 -m http.server 8080")
    logger.info(f"    open http://localhost:8080/cluster_explorer.html")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
