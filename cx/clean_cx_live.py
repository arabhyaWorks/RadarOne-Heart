"""
clean_cx_live.py — Retroactively clean noise from cx_live table
================================================================
Runs the same relevance filter (cx_relevance.classify) on all existing
rows in cx_live and removes the ones that are noise.

Steps:
  1. Fetch all rows from cx_live in batches
  2. Run classify() on each
  3. Save noise rows to cx/noise/noise_backfill_YYYYMMDD.jsonl (backup)
  4. DELETE noise rows from NeonDB
  5. Print stats

Usage:
    python3 cx/clean_cx_live.py            # dry run (preview only)
    python3 cx/clean_cx_live.py --delete   # actually delete
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR / "cx"))

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv(PROJECT_DIR / ".env")

from cx_relevance import classify

NOISE_DIR = PROJECT_DIR / "cx" / "noise"
NOISE_DIR.mkdir(exist_ok=True)

BATCH_SIZE = 500

GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"


def main():
    parser = argparse.ArgumentParser(description="Clean noise from cx_live table")
    parser.add_argument("--delete", action="store_true",
                        help="Actually delete noise rows (default: dry run only)")
    parser.add_argument("--source-type", default="keyword_match",
                        help="Only clean this source_type (default: keyword_match)")
    args = parser.parse_args()

    mode = "DELETE" if args.delete else "DRY RUN"
    print(f"\n{BOLD}cx_live Noise Cleaner — {mode}{RESET}")
    print(f"Source type: {args.source_type}")
    print("─" * 60)

    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur  = conn.cursor()

    # ── count total rows to process ───────────────────────────────────────────
    cur.execute(
        "SELECT COUNT(*) FROM cx_live WHERE source_type = %s",
        (args.source_type,)
    )
    total = cur.fetchone()[0]
    print(f"Total {args.source_type} rows to scan: {total:,}\n")

    # ── open noise backup file ────────────────────────────────────────────────
    today = datetime.now().strftime("%Y%m%d_%H%M")
    backup_path = NOISE_DIR / f"noise_backfill_{today}.jsonl"
    backup_file = open(backup_path, "w", encoding="utf-8")
    print(f"Noise backup → {backup_path}\n")

    # ── scan in batches ────────────────────────────────────────────────────────
    noise_ids   = []
    kept        = 0
    noise_total = 0
    noise_by_reason  = {}
    noise_by_keyword = {}

    offset = 0
    while True:
        cur.execute(
            """
            SELECT id, tweet_id, source_type, keyword, author, text,
                   lang, likes, retweets, tweet_date
            FROM cx_live
            WHERE source_type = %s
            ORDER BY id
            LIMIT %s OFFSET %s
            """,
            (args.source_type, BATCH_SIZE, offset)
        )
        rows = cur.fetchall()
        if not rows:
            break

        for (row_id, tweet_id, source_type, keyword, author,
             text, lang, likes, retweets, tweet_date) in rows:

            is_rel, reason = classify(
                text or "", lang, keyword, source_type
            )

            if is_rel:
                kept += 1
            else:
                noise_total += 1
                noise_ids.append(row_id)
                noise_by_reason[reason]  = noise_by_reason.get(reason, 0) + 1
                noise_by_keyword[keyword] = noise_by_keyword.get(keyword, 0) + 1
                # write to backup
                backup_file.write(json.dumps({
                    "id":         row_id,
                    "tweet_id":   tweet_id,
                    "keyword":    keyword,
                    "author":     author,
                    "lang":       lang,
                    "likes":      likes,
                    "reason":     reason,
                    "text":       (text or "")[:280],
                    "tweet_date": str(tweet_date),
                }, ensure_ascii=False) + "\n")

        offset += BATCH_SIZE
        pct = min(100, 100 * offset / total)
        print(f"  Scanned {min(offset, total):,}/{total:,} ({pct:.0f}%)  "
              f"— noise so far: {noise_total:,}", end="\r")

    backup_file.close()
    print()

    # ── summary ────────────────────────────────────────────────────────────────
    print(f"\n{BOLD}{'─'*60}{RESET}")
    print(f"  Scanned  : {total:,} rows")
    print(f"  {GREEN}Relevant : {kept:,} ({100*kept/total:.1f}%){RESET}")
    print(f"  {RED}Noise    : {noise_total:,} ({100*noise_total/total:.1f}%){RESET}")

    print(f"\n{BOLD}Top rejection reasons:{RESET}")
    for reason, cnt in sorted(noise_by_reason.items(), key=lambda x: -x[1])[:10]:
        print(f"  {reason:<40} {cnt:>5}")

    print(f"\n{BOLD}Top noisy keywords:{RESET}")
    for kw, cnt in sorted(noise_by_keyword.items(), key=lambda x: -x[1])[:20]:
        print(f"  {kw:<35} {cnt:>5}")

    if not args.delete:
        print(f"\n{YELLOW}DRY RUN — nothing deleted.{RESET}")
        print(f"Run with --delete to remove {noise_total:,} noise rows from NeonDB.")
        print(f"Backup already saved to: {backup_path}")
        conn.close()
        return

    # ── delete in batches ─────────────────────────────────────────────────────
    print(f"\n{RED}{BOLD}Deleting {noise_total:,} noise rows from cx_live...{RESET}")
    deleted = 0
    chunk_size = 1000
    for i in range(0, len(noise_ids), chunk_size):
        chunk = noise_ids[i:i + chunk_size]
        cur.execute(
            "DELETE FROM cx_live WHERE id = ANY(%s)",
            (chunk,)
        )
        conn.commit()
        deleted += len(chunk)
        print(f"  Deleted {deleted:,}/{noise_total:,}", end="\r")

    print()

    # ── final count ───────────────────────────────────────────────────────────
    cur.execute("SELECT COUNT(*) FROM cx_live")
    remaining = cur.fetchone()[0]
    print(f"\n{GREEN}{BOLD}Done.{RESET}")
    print(f"  Deleted  : {deleted:,} noise rows")
    print(f"  Remaining: {remaining:,} rows in cx_live")
    print(f"  Backup   : {backup_path}")
    conn.close()


if __name__ == "__main__":
    main()
