"""
embed_videos.py — YouTube Video Embedder → NeonDB
===================================================
Reads videos_data.json (or videos_enriched.json if available)
Embeds title + description as a single text chunk per video
Inserts into NeonDB content table.

Usage:
    python3 embed_videos.py                          # uses best available file
    python3 embed_videos.py --input videos_data.json
    python3 embed_videos.py --limit 100              # test mode
"""

import json
import os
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

DATABASE_URL  = os.environ["DATABASE_URL"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]

YOUTUBE_DIR  = Path(__file__).parent.parent / "Youtube"
EMBED_MODEL  = "text-embedding-3-small"
BATCH_SIZE   = 500


def parse_upload_date(date_str):
    """Parse YYYYMMDD or YYYY-MM-DD string to datetime."""
    if not date_str:
        return None
    s = str(date_str).strip()[:10]   # handle both formats, truncate time if present
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


import math

def safe_str(val) -> str:
    """Convert value to string, treating NaN/float/None as empty string."""
    if val is None:
        return ""
    if isinstance(val, float) and math.isnan(val):
        return ""
    return str(val)


def clean_val(val):
    """Return None for NaN/null, else the original value — safe for JSON/DB."""
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


def clean_dict(d: dict) -> dict:
    """Recursively clean a dict so NaN values become None (JSON-safe)."""
    return {k: clean_val(v) for k, v in d.items()}


def build_video_text(video: dict) -> str:
    """Combine title + description into a single embeddable text."""
    title   = safe_str(video.get("title"))
    desc    = safe_str(video.get("description"))[:1000]
    channel = safe_str(video.get("channel_name"))
    parts = [f"Channel: {channel}", f"Title: {title}"]
    if desc.strip():
        parts.append(f"Description: {desc}")
    return "\n".join(parts)


def embed_batch(client: OpenAI, texts: list) -> list:
    cleaned = [t[:8000] if t else " " for t in texts]
    response = client.embeddings.create(model=EMBED_MODEL, input=cleaned)
    return [item.embedding for item in response.data]


def insert_rows(cur, rows: list) -> int:
    if not rows:
        return 0
    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO content
            (source, source_id, chunk_index, text, embedding,
             date, author, lang, likes, views,
             brand_mentions, metadata)
        VALUES %s
        ON CONFLICT (source, source_id, chunk_index) DO UPDATE SET
            text          = EXCLUDED.text,
            embedding     = EXCLUDED.embedding,
            date          = COALESCE(EXCLUDED.date, content.date),
            likes         = COALESCE(EXCLUDED.likes, content.likes),
            views         = COALESCE(EXCLUDED.views, content.views),
            brand_mentions = EXCLUDED.brand_mentions,
            metadata      = EXCLUDED.metadata
        """,
        [
            (
                r["source"], r["source_id"], r["chunk_index"],
                r["text"], r["embedding"],
                r["date"], r["author"], r["lang"],
                r["likes"], r["views"],
                r["brand_mentions"], json.dumps(r["metadata"]),
            )
            for r in rows
        ],
        template="(%s, %s, %s, %s, %s::vector, %s, %s, %s, %s, %s, %s, %s)",
    )
    return cur.rowcount


def main():
    parser = argparse.ArgumentParser(description="Embed YouTube videos → NeonDB")
    parser.add_argument("--input",  default=None,
                        help="Input JSON file (default: auto-detect best available)")
    parser.add_argument("--limit",  type=int, default=0,
                        help="Max videos to process (0 = all)")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("embed_videos")

    # Auto-detect best input file
    if args.input:
        input_path = Path(args.input)
    else:
        enriched = YOUTUBE_DIR / "videos_enriched.json"
        base     = YOUTUBE_DIR / "videos_data.json"
        # Prefer enriched if it has meaningful enriched count
        input_path = enriched if enriched.exists() else base

    logger.info("")
    logger.info("=" * 65)
    logger.info("  embed_videos.py — YouTube Video Embedder → NeonDB")
    logger.info(f"  Model  : {EMBED_MODEL}")
    logger.info(f"  Input  : {input_path}")
    logger.info("=" * 65)

    with open(input_path) as f:
        videos = json.load(f)
    logger.info(f"  Loaded {len(videos):,} videos")

    if args.limit:
        videos = videos[:args.limit]
        logger.info(f"  Limited to {args.limit} (test mode)")

    # Connect to DB
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    cur = conn.cursor()

    cur.execute("SELECT COUNT(*) FROM content WHERE source = 'youtube_video'")
    already_done = cur.fetchone()[0]
    logger.info(f"  Already in DB : {already_done:,} videos")

    cur.execute("SELECT source_id FROM content WHERE source = 'youtube_video'")
    done_ids = {row[0] for row in cur.fetchall()}

    to_embed = [v for v in videos if v.get("video_id") and v["video_id"] not in done_ids]
    logger.info(f"  To embed      : {len(to_embed):,} videos")
    logger.info("=" * 65 + "\n")

    if not to_embed:
        logger.info("  Nothing to embed.")
        return

    client = OpenAI(api_key=OPENAI_API_KEY)

    start_time     = time.time()
    total_inserted = 0
    total_errors   = 0
    batch_num      = 0

    for batch_start in range(0, len(to_embed), args.batch_size):
        batch = to_embed[batch_start: batch_start + args.batch_size]
        batch_num += 1

        texts = [build_video_text(v) for v in batch]

        try:
            embeddings = embed_batch(client, texts)
        except Exception as e:
            logger.error(f"  Batch {batch_num}: OpenAI error — {e}")
            total_errors += len(batch)
            time.sleep(5)
            continue

        rows = []
        for video, embedding in zip(batch, embeddings):
            text = build_video_text(video)
            rows.append({
                "source":        "youtube_video",
                "source_id":     video["video_id"],
                "chunk_index":   0,
                "text":          text,
                "embedding":     str(embedding),
                "date":          parse_upload_date(video.get("upload_date")),
                "author":        safe_str(video.get("channel_name")) or None,
                "lang":          safe_str(video.get("language")) or None,
                "likes":         int(video["like_count"]) if str(video.get("like_count","")).replace(".0","").isdigit() else None,
                "views":         int(video["view_count"]) if str(video.get("view_count","")).replace(".0","").isdigit() else None,
                "brand_mentions": extract_brands(text),
                "metadata": clean_dict({
                    "video_id":      video.get("video_id"),
                    "url":           video.get("url"),
                    "duration":      video.get("duration"),
                    "comment_count": video.get("comment_count"),
                    "thumbnail":     video.get("thumbnail"),
                    "tags":          safe_str(video.get("tags")) or None,
                    "categories":    safe_str(video.get("categories")) or None,
                }),
            })

        try:
            insert_rows(cur, rows)
            conn.commit()
            total_inserted += len(rows)
        except Exception as e:
            conn.rollback()
            logger.error(f"  Batch {batch_num}: DB error — {e}")
            total_errors += len(batch)
            continue

        processed = batch_start + len(batch)
        elapsed   = time.time() - start_time
        rate      = processed / elapsed if elapsed > 0 else 0
        remaining = (len(to_embed) - processed) / rate if rate > 0 else 0
        est_cost  = (processed * 150 / 1_000_000) * 0.02

        logger.info(
            f"  [{processed:>5}/{len(to_embed):,}]"
            f"  batch={batch_num}"
            f"  inserted={total_inserted:,}"
            f"  rate={rate:.0f}/s"
            f"  ~{remaining/60:.1f}m left"
            f"  est. cost=${est_cost:.4f}"
        )

    cur.close()
    conn.close()

    elapsed = time.time() - start_time
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Videos embedded : {total_inserted:,}")
    logger.info(f"  Errors          : {total_errors:,}")
    logger.info(f"  Time taken      : {elapsed/60:.1f} min")
    logger.info(f"  Est. cost       : ${(len(to_embed) * 150 / 1_000_000) * 0.02:.4f}")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()