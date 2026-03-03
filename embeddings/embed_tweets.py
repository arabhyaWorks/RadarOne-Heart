"""
embed_tweets.py — Tweet Embedder → NeonDB
==========================================
Reads all tweet JSON files from twitter/Sementic/all_tweets_data/
Generates embeddings via OpenAI text-embedding-3-small
Inserts into NeonDB content table (skips already-inserted tweets).

Usage:
    python3 embed_tweets.py              # embed all tweets
    python3 embed_tweets.py --limit 500  # test with 500 tweets first
    python3 embed_tweets.py --no-retweets  # skip retweets (original tweets only)
"""

import json
import os
import sys
import time
import argparse
import logging
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import psycopg2.extras
from openai import OpenAI
from dotenv import load_dotenv

from brands_config import BRANDS_SORTED, extract_brands  # noqa: F401

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")

DATABASE_URL = os.environ["DATABASE_URL"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]

TWEETS_DIR   = Path(__file__).parent.parent / "twitter" / "Sementic" / "all_tweets_data"
EMBED_MODEL  = "text-embedding-3-small"
BATCH_SIZE   = 500   # texts per OpenAI API call (max 2048)
DB_BATCH     = 100   # rows per DB insert


def parse_tweet_date(date_str: str):
    """Parse Twitter date format to datetime."""
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%a %b %d %H:%M:%S +0000 %Y").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def load_all_tweets(tweets_dir: Path, skip_retweets: bool = False) -> list[dict]:
    """Load all tweets from per-handle JSON files."""
    all_tweets = []
    files = sorted(tweets_dir.glob("*.json"))

    for fpath in files:
        if fpath.name.startswith("_") or "log" in fpath.name:
            continue
        try:
            with open(fpath) as f:
                tweets = json.load(f)
            for t in tweets:
                if skip_retweets and t.get("is_retweet"):
                    continue
                all_tweets.append(t)
        except Exception as e:
            print(f"  ⚠ Could not read {fpath.name}: {e}")

    return all_tweets


def embed_batch(client: OpenAI, texts: list[str]) -> list[list[float]]:
    """Call OpenAI embeddings API for a batch of texts."""
    # Clean and truncate texts (model max ~8191 tokens ≈ 32k chars)
    cleaned = [t[:8000] if t else " " for t in texts]
    response = client.embeddings.create(
        model=EMBED_MODEL,
        input=cleaned,
    )
    return [item.embedding for item in response.data]


def insert_rows(cur, rows: list[dict]):
    """Bulk insert rows into content table. Skip duplicates."""
    if not rows:
        return 0

    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO content
            (source, source_id, chunk_index, text, embedding,
             date, author, lang, likes, views,
             is_retweet, is_reply, brand_mentions, metadata)
        VALUES %s
        ON CONFLICT (source, source_id, chunk_index) DO NOTHING
        """,
        [
            (
                r["source"],
                r["source_id"],
                r["chunk_index"],
                r["text"],
                r["embedding"],
                r["date"],
                r["author"],
                r["lang"],
                r["likes"],
                r["views"],
                r["is_retweet"],
                r["is_reply"],
                r["brand_mentions"],
                json.dumps(r["metadata"]),
            )
            for r in rows
        ],
        template="(%s, %s, %s, %s, %s::vector, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
    )
    return cur.rowcount


def main():
    parser = argparse.ArgumentParser(description="Embed tweets → NeonDB")
    parser.add_argument("--limit",       type=int, default=0,
                        help="Max tweets to process (0 = all)")
    parser.add_argument("--no-retweets", action="store_true",
                        help="Skip retweets (only original tweets + replies)")
    parser.add_argument("--batch-size",  type=int, default=BATCH_SIZE,
                        help=f"OpenAI batch size (default: {BATCH_SIZE})")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("embed_tweets")

    logger.info("")
    logger.info("=" * 65)
    logger.info("  embed_tweets.py — Tweet Embedder → NeonDB")
    logger.info(f"  Model   : {EMBED_MODEL}")
    logger.info(f"  Source  : {TWEETS_DIR}")
    logger.info(f"  Batch   : {args.batch_size} texts per API call")
    logger.info("=" * 65)

    # ── Load tweets ──
    logger.info("  Loading tweets...")
    tweets = load_all_tweets(TWEETS_DIR, skip_retweets=args.no_retweets)
    logger.info(f"  Loaded {len(tweets):,} tweets from {TWEETS_DIR}")

    if args.limit:
        tweets = tweets[:args.limit]
        logger.info(f"  Limited to {args.limit} tweets (test mode)")

    logger.info("")

    # ── Connect to DB ──
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()

    # Check already-embedded tweets
    cur.execute("SELECT COUNT(*) FROM content WHERE source = 'twitter'")
    already_done = cur.fetchone()[0]
    logger.info(f"  Already in DB: {already_done:,} tweets")

    # Get set of already-embedded tweet IDs for deduplication
    cur.execute("SELECT source_id FROM content WHERE source = 'twitter'")
    done_ids = {row[0] for row in cur.fetchall()}

    tweets_to_embed = [t for t in tweets if str(t.get("tweet_id", "")) not in done_ids]
    logger.info(f"  To embed      : {len(tweets_to_embed):,} tweets")
    logger.info("=" * 65 + "\n")

    if not tweets_to_embed:
        logger.info("  Nothing to embed. All tweets already in DB.")
        return

    # ── OpenAI client ──
    client = OpenAI(api_key=OPENAI_API_KEY)

    start_time     = time.time()
    total_inserted = 0
    total_skipped  = 0
    total_errors   = 0
    batch_num      = 0

    # Process in batches
    for batch_start in range(0, len(tweets_to_embed), args.batch_size):
        batch = tweets_to_embed[batch_start: batch_start + args.batch_size]
        batch_num += 1

        texts = [t.get("text", "") for t in batch]

        try:
            embeddings = embed_batch(client, texts)
        except Exception as e:
            logger.error(f"  Batch {batch_num}: OpenAI error — {e}")
            total_errors += len(batch)
            time.sleep(5)
            continue

        # Build rows for DB
        rows = []
        for tweet, embedding in zip(batch, embeddings):
            text = tweet.get("text", "")
            rows.append({
                "source":        "twitter",
                "source_id":     str(tweet.get("tweet_id", "")),
                "chunk_index":   0,
                "text":          text,
                "embedding":     str(embedding),
                "date":          parse_tweet_date(tweet.get("date")),
                "author":        tweet.get("author_handle"),
                "lang":          tweet.get("lang"),
                "likes":         tweet.get("likes") or 0,
                "views":         tweet.get("views"),
                "is_retweet":    tweet.get("is_retweet", False),
                "is_reply":      tweet.get("is_reply", False),
                "brand_mentions": extract_brands(text),
                "metadata": {
                    "author_name":      tweet.get("author_name"),
                    "author_followers": tweet.get("author_followers"),
                    "retweets":         tweet.get("retweets"),
                    "replies":          tweet.get("replies"),
                    "hashtags":         tweet.get("hashtags"),
                },
            })

        # Insert into DB
        try:
            insert_rows(cur, rows)
            conn.commit()
            inserted = len(rows)
            total_inserted += inserted
        except Exception as e:
            conn.rollback()
            logger.error(f"  Batch {batch_num}: DB error — {e}")
            total_errors += len(batch)
            continue

        # Progress
        processed = batch_start + len(batch)
        elapsed   = time.time() - start_time
        rate      = processed / elapsed if elapsed > 0 else 0
        remaining = (len(tweets_to_embed) - processed) / rate if rate > 0 else 0
        est_cost  = (processed * 50 / 1_000_000) * 0.02  # ~50 tokens/tweet

        logger.info(
            f"  [{processed:>6}/{len(tweets_to_embed):,}]"
            f"  batch={batch_num}"
            f"  inserted={total_inserted:,}"
            f"  rate={rate:.0f}/s"
            f"  ~{remaining/60:.0f}m left"
            f"  est. cost=${est_cost:.4f}"
        )

    cur.close()
    conn.close()

    elapsed = time.time() - start_time
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Tweets embedded : {total_inserted:,}")
    logger.info(f"  Skipped (dup)   : {total_skipped:,}")
    logger.info(f"  Errors          : {total_errors:,}")
    logger.info(f"  Time taken      : {elapsed/60:.1f} min")
    logger.info(f"  Est. cost       : ${(len(tweets_to_embed) * 50 / 1_000_000) * 0.02:.4f}")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()
