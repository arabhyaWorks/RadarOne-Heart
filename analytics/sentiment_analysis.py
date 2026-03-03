"""
sentiment_analysis.py — Sentiment Scoring for All Content
==========================================================
Uses GPT-4o-mini to score sentiment for every item in the content table.
Updates two columns:
  - sentiment       TEXT  → 'positive' | 'negative' | 'neutral'
  - sentiment_score FLOAT → -1.0 (very negative) to +1.0 (very positive)

Batches 30 items per API call (structured JSON output) for efficiency.
Fully resumable — skips rows WHERE sentiment IS NOT NULL.

Cost estimate:
  ~48,500 items × ~120 tokens avg = ~5.8M input tokens
  GPT-4o-mini at $0.15/1M = ~$0.87 total
  Output tokens (30 chars per item) ≈ very small, ~$0.10
  Total: < $1 for the full dataset

Usage:
    python3 sentiment_analysis.py                  # score all items
    python3 sentiment_analysis.py --limit 200      # test with 200 items
    python3 sentiment_analysis.py --dry-run        # print samples, no DB writes
    python3 sentiment_analysis.py --batch 20       # smaller batches (more stable)
    python3 sentiment_analysis.py --source twitter # only score twitter items
"""

import os
import sys
import json
import time
import argparse
import logging
from pathlib import Path
from datetime import datetime

import psycopg2
import psycopg2.extras
from openai import OpenAI, RateLimitError, APIError
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL   = os.environ["DATABASE_URL"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]

MODEL      = "gpt-4o-mini"
BATCH_SIZE = 30   # items per API call

SYSTEM_PROMPT = """\
You are a sentiment analyser for Indian automobile industry content (tweets and YouTube video titles/descriptions).

For each item, determine the overall sentiment expressed toward the automotive product, brand, or topic.

Guidelines:
- positive: enthusiasm, praise, good review, satisfaction, excitement about a launch
- negative: complaint, criticism, concern, disappointment, problem report, safety issue
- neutral: factual announcement, price listing, news report with no clear opinion, comparison without judgment

Return a JSON object with a single key "results" containing an array.
One object per item in the same order as input. No extra text.
Format: {"results": [{"id": <int>, "sentiment": "positive"|"negative"|"neutral", "score": <float -1.0 to 1.0>}, ...]}

Score guidelines:
  +1.0 = extremely positive ("best car ever, zero complaints")
  +0.5 = moderately positive ("decent performance, good value")
   0.0 = perfectly neutral  ("Mahindra launches BE6e at ₹18.9 lakh")
  -0.5 = moderately negative ("AC problems in first month")
  -1.0 = extremely negative  ("dangerous failure, do not buy")
"""


def connect():
    return psycopg2.connect(DATABASE_URL)


def fetch_unscored(conn, limit: int = 0, source: str = ""):
    """Fetch rows without sentiment, oldest first. Returns list of (id, text, source)."""
    cur = conn.cursor()
    sql = "SELECT id, text, source FROM content WHERE sentiment IS NULL"
    params = []
    if source:
        sql += " AND source = %s"
        params.append(source)
    sql += " ORDER BY id"
    if limit:
        sql += " LIMIT %s"
        params.append(limit)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def count_remaining(conn, source: str = "") -> int:
    cur = conn.cursor()
    sql = "SELECT COUNT(*) FROM content WHERE sentiment IS NULL"
    params = []
    if source:
        sql += " AND source = %s"
        params.append(source)
    cur.execute(sql, params)
    n = cur.fetchone()[0]
    cur.close()
    return n


def count_total(conn) -> dict:
    cur = conn.cursor()
    cur.execute("""
        SELECT sentiment, COUNT(*) FROM content
        WHERE sentiment IS NOT NULL
        GROUP BY sentiment ORDER BY COUNT(*) DESC
    """)
    rows = cur.fetchall()
    cur.close()
    return {r[0]: r[1] for r in rows}


def score_batch(client: OpenAI, batch: list) -> list:
    """
    Send a batch of (id, text, source) to GPT-4o-mini.
    Returns list of {id, sentiment, score} dicts.
    Raises on API error (caller handles retry).
    """
    items_json = json.dumps([
        {"id": row[0], "text": (row[1] or "")[:300]}
        for row in batch
    ], ensure_ascii=False)

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": f"Score the sentiment of these {len(batch)} items:\n{items_json}"},
        ],
        temperature=0,
        max_tokens=len(batch) * 30 + 100,  # ~30 tokens per item
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content.strip()

    # GPT sometimes wraps array in {"results": [...]} — handle both
    parsed = json.loads(raw)
    if isinstance(parsed, list):
        results = parsed
    elif isinstance(parsed, dict):
        # find the list value
        for v in parsed.values():
            if isinstance(v, list):
                results = v
                break
        else:
            raise ValueError(f"Unexpected JSON structure: {list(parsed.keys())}")
    else:
        raise ValueError(f"Unexpected JSON type: {type(parsed)}")

    # Validate and normalise
    valid = []
    ids_in_batch = {row[0] for row in batch}
    for item in results:
        try:
            item_id  = int(item["id"])
            sent     = str(item.get("sentiment", "neutral")).lower().strip()
            score    = float(item.get("score", 0.0))
            if sent not in ("positive", "negative", "neutral"):
                sent = "neutral"
            score = max(-1.0, min(1.0, score))
            if item_id in ids_in_batch:
                valid.append({"id": item_id, "sentiment": sent, "score": score})
        except (KeyError, TypeError, ValueError):
            continue

    return valid


def write_batch(conn, results: list):
    """Bulk-update sentiment + sentiment_score for a list of result dicts."""
    if not results:
        return
    cur = conn.cursor()
    psycopg2.extras.execute_batch(
        cur,
        "UPDATE content SET sentiment = %s, sentiment_score = %s WHERE id = %s",
        [(r["sentiment"], r["score"], r["id"]) for r in results],
        page_size=500,
    )
    conn.commit()
    cur.close()


def main():
    parser = argparse.ArgumentParser(
        description="RadarOne.ai — Sentiment Analysis via GPT-4o-mini"
    )
    parser.add_argument("--limit",   type=int, default=0,
                        help="Only score N items (0 = all). Use for test runs.")
    parser.add_argument("--batch",   type=int, default=BATCH_SIZE,
                        help=f"Items per API call (default: {BATCH_SIZE})")
    parser.add_argument("--source",  default="",
                        help="Filter by source: twitter | youtube_video (default: all)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print first batch results, skip DB writes")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("sentiment_analysis")

    client = OpenAI(api_key=OPENAI_API_KEY)
    conn   = connect()

    remaining = count_remaining(conn, args.source)
    already   = count_total(conn)
    already_n = sum(already.values())

    logger.info("")
    logger.info("=" * 65)
    logger.info("  sentiment_analysis.py — RadarOne.ai")
    logger.info(f"  Model         : {MODEL}")
    logger.info(f"  Batch size    : {args.batch}")
    logger.info(f"  Source filter : {args.source or 'all'}")
    logger.info(f"  Already scored: {already_n:,}  {already}")
    logger.info(f"  Remaining     : {remaining:,}")
    if args.limit:
        logger.info(f"  Limit         : {args.limit} (test mode)")
    if args.dry_run:
        logger.info("  Dry-run mode  : ON (no DB writes)")
    logger.info("=" * 65)

    if remaining == 0:
        logger.info("  Nothing to do — all items already scored.")
        conn.close()
        return

    # Fetch all unscored rows (into memory — ~48k × 3 fields is fine)
    rows = fetch_unscored(conn, limit=args.limit, source=args.source)
    logger.info(f"  Loaded {len(rows):,} rows to score")

    total      = len(rows)
    done       = 0
    errors     = 0
    cost_input = 0   # rough token count
    t0         = time.time()

    for batch_start in range(0, total, args.batch):
        batch = rows[batch_start: batch_start + args.batch]

        # Retry loop for rate limits / transient errors
        for attempt in range(4):
            try:
                results = score_batch(client, batch)
                break
            except RateLimitError:
                wait = 20 * (attempt + 1)
                logger.warning(f"  Rate limited — waiting {wait}s...")
                time.sleep(wait)
            except APIError as e:
                wait = 10 * (attempt + 1)
                logger.warning(f"  API error ({e}) — waiting {wait}s (attempt {attempt+1})")
                time.sleep(wait)
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(f"  Parse error: {e} — skipping batch")
                results = []
                break
        else:
            logger.error("  Batch failed after 4 attempts — skipping")
            errors += len(batch)
            continue

        done       += len(results)
        cost_input += sum(len((r[1] or "")[:300]) for r in batch) // 4  # rough tokens

        if args.dry_run:
            logger.info(f"  [DRY-RUN] Sample results ({len(results)} items):")
            for r in results[:5]:
                text_preview = next(
                    (row[1] or "")[:80] for row in batch if row[0] == r["id"]
                )
                logger.info(f"    id={r['id']}  {r['sentiment']:8s}  {r['score']:+.2f}  {text_preview!r}")
            conn.close()
            logger.info("  Dry-run complete. Exiting.")
            return

        write_batch(conn, results)

        # Progress log every 10 batches or when near the end
        batch_num = batch_start // args.batch + 1
        total_batches = (total + args.batch - 1) // args.batch
        if batch_num % 10 == 0 or batch_num == total_batches:
            elapsed  = time.time() - t0
            rate     = done / elapsed if elapsed > 0 else 0
            eta_secs = (total - done) / rate if rate > 0 else 0
            eta_str  = f"{eta_secs/60:.0f}m" if eta_secs > 60 else f"{eta_secs:.0f}s"
            est_cost = cost_input / 1_000_000 * 0.15
            logger.info(
                f"  [{batch_num:>4}/{total_batches}]"
                f"  scored {done:>6,}/{total:,}"
                f"  errors {errors}"
                f"  rate {rate:.0f}/s"
                f"  ETA {eta_str}"
                f"  ~${est_cost:.2f}"
            )

        # Brief pause to stay well under rate limits (30k tokens/min for gpt-4o-mini)
        # Each batch ≈ 30 items × 150 tokens = 4,500 tokens — can do ~6/sec
        time.sleep(0.3)

    conn.close()
    elapsed = time.time() - t0
    est_cost = cost_input / 1_000_000 * 0.15

    # Final distribution check
    conn2 = connect()
    dist   = count_total(conn2)
    conn2.close()

    logger.info("")
    logger.info("=" * 65)
    logger.info(f"  Scored        : {done:,} items")
    logger.info(f"  Errors/skipped: {errors}")
    logger.info(f"  Time          : {elapsed/60:.1f} min")
    logger.info(f"  Est. API cost : ~${est_cost:.2f}")
    logger.info(f"  Distribution  : {dist}")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()
