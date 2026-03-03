"""
retag_brands.py — Re-tag brand_mentions for all rows in NeonDB
==============================================================
Run this whenever brands_config.py is updated to backfill
brand_mentions for existing content rows.

Usage:
    python3 retag_brands.py             # re-tag all rows
    python3 retag_brands.py --dry-run   # count without updating
    python3 retag_brands.py --limit 500 # test on first 500 rows
"""

import os
import sys
import time
import argparse
import logging
from pathlib import Path

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

# brands_config is in the same directory
sys.path.insert(0, str(Path(__file__).parent))
from brands_config import extract_brands

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

FETCH_BATCH  = 5000   # rows fetched per SELECT
UPDATE_BATCH = 1000   # rows per UPDATE


def main():
    parser = argparse.ArgumentParser(description="Re-tag brand_mentions for all content rows")
    parser.add_argument("--dry-run", action="store_true", help="Count only, no updates")
    parser.add_argument("--limit",   type=int, default=0,  help="Process only N rows (test mode)")
    parser.add_argument("--source",  default=None,         help="Filter by source (e.g. 'twitter')")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("retag_brands")

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()

    # Get total count
    if args.source:
        cur.execute("SELECT COUNT(*) FROM content WHERE source = %s", (args.source,))
    else:
        cur.execute("SELECT COUNT(*) FROM content")
    total = cur.fetchone()[0]

    logger.info("")
    logger.info("=" * 65)
    logger.info("  retag_brands.py — Re-tag brand_mentions")
    logger.info(f"  Total rows   : {total:,}")
    logger.info(f"  Source filter: {args.source or 'all'}")
    logger.info(f"  Dry run      : {args.dry_run}")
    logger.info("=" * 65)

    if args.dry_run:
        logger.info("  Dry run — no updates will be made.")
        cur.close()
        conn.close()
        return

    fetch_sql = "SELECT id, text FROM content"
    if args.source:
        fetch_sql += f" WHERE source = '{args.source}'"
    if args.limit:
        fetch_sql += f" LIMIT {args.limit}"

    start_time    = time.time()
    processed     = 0
    total_updated = 0
    offset        = 0
    limit         = args.limit or total

    while offset < limit:
        # Re-query each page — safe across commits
        page_limit = min(FETCH_BATCH, limit - offset)
        base_sql   = fetch_sql + f" ORDER BY id LIMIT {page_limit} OFFSET {offset}"
        cur.execute(base_sql)
        rows = cur.fetchall()
        if not rows:
            break

        buf = [(row[0], extract_brands(row[1] or "")) for row in rows]

        psycopg2.extras.execute_values(
            cur,
            "UPDATE content SET brand_mentions = data.brands "
            "FROM (VALUES %s) AS data(id, brands) "
            "WHERE content.id = data.id",
            buf,
            template="(%s, %s::text[])",
        )
        conn.commit()

        processed     += len(rows)
        total_updated += len(rows)
        offset        += len(rows)

        elapsed   = time.time() - start_time
        rate      = processed / elapsed if elapsed > 0 else 0
        remaining = (limit - processed) / rate if rate > 0 else 0
        logger.info(
            f"  [{processed:>6}/{limit:,}]"
            f"  updated={total_updated:,}"
            f"  rate={rate:.0f}/s"
            f"  ~{remaining/60:.1f}m left"
        )

    cur.close()
    conn.close()

    elapsed = time.time() - start_time
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Rows processed : {processed:,}")
    logger.info(f"  Rows updated   : {total_updated:,}")
    logger.info(f"  Time taken     : {elapsed/60:.1f} min")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()