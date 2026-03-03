"""
db_migrate.py — One-time DB migration for CX live tables
=========================================================
Run ONCE before starting cx_scheduler.py.
Safe to re-run: all statements use IF NOT EXISTS / ADD COLUMN IF NOT EXISTS.

Usage:
    twitter/Sementic/venv/bin/python3 cx/db_migrate.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "twitter" / "Sementic" / "venv" /
                       "lib" / "python3.11" / "site-packages"))

import psycopg2
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

MIGRATIONS = [
    (
        "cx_live table",
        """
        CREATE TABLE IF NOT EXISTS cx_live (
            id              BIGSERIAL PRIMARY KEY,
            tweet_id        TEXT NOT NULL UNIQUE,
            source_type     TEXT,
            keyword         TEXT,
            parent_tweet_id TEXT,
            author          TEXT,
            text            TEXT,
            likes           INT DEFAULT 0,
            retweets        INT DEFAULT 0,
            replies         INT DEFAULT 0,
            views           INT,
            lang            TEXT,
            tweet_date      TIMESTAMPTZ,
            detected_at     TIMESTAMPTZ DEFAULT NOW(),
            embedding       vector(1536),
            sentiment       TEXT,
            sentiment_score FLOAT,
            brand_mentions  TEXT[],
            cluster_id      INT
        )
        """
    ),
    (
        "cx_live index: detected_at",
        "CREATE INDEX IF NOT EXISTS cx_live_detected_at ON cx_live (detected_at DESC)"
    ),
    (
        "cx_live index: brand_mentions gin",
        "CREATE INDEX IF NOT EXISTS cx_live_brand ON cx_live USING gin (brand_mentions)"
    ),
    (
        "cx_live index: source_type",
        "CREATE INDEX IF NOT EXISTS cx_live_source ON cx_live (source_type, detected_at DESC)"
    ),
    (
        "cx_live index: author",
        "CREATE INDEX IF NOT EXISTS cx_live_author ON cx_live (author, detected_at DESC)"
    ),
    (
        "cx_engagement_snapshots table",
        """
        CREATE TABLE IF NOT EXISTS cx_engagement_snapshots (
            id           BIGSERIAL PRIMARY KEY,
            tweet_id     TEXT NOT NULL,
            snapshot_num INT,
            likes        INT DEFAULT 0,
            retweets     INT DEFAULT 0,
            replies      INT DEFAULT 0,
            views        INT,
            captured_at  TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE (tweet_id, snapshot_num)
        )
        """
    ),
    (
        "cx_engagement_snapshots index: tweet_id",
        "CREATE INDEX IF NOT EXISTS cx_snap_tweet ON cx_engagement_snapshots (tweet_id)"
    ),
    (
        "content table: add parent_id column",
        "ALTER TABLE content ADD COLUMN IF NOT EXISTS parent_id TEXT"
    ),
]


def main():
    print(f"\n{'='*60}")
    print("  db_migrate.py — CX tables setup")
    print(f"{'='*60}\n")

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()

    ok = 0
    for name, sql in MIGRATIONS:
        try:
            cur.execute(sql)
            conn.commit()
            print(f"  ✅  {name}")
            ok += 1
        except Exception as e:
            conn.rollback()
            print(f"  ❌  {name} — {e}")

    cur.close()
    conn.close()

    print(f"\n  Done: {ok}/{len(MIGRATIONS)} migrations applied.\n")
    if ok == len(MIGRATIONS):
        print("  ✅  All good — ready to run cx_scheduler.py\n")
    else:
        print("  ⚠️  Some migrations failed — check errors above\n")


if __name__ == "__main__":
    main()
