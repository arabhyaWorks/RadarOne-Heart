"""
cx_pipeline.py — Continuous Embed + Sentiment for cx_live
==========================================================
Runs alongside cx_scheduler.py as a SEPARATE process.
Three loops that run on a schedule:

  Loop A — Embed (every 5 min):
    SELECT cx_live rows WHERE embedding IS NULL → text-embedding-3-small → UPDATE

  Loop B — Sentiment (every 30 min):
    SELECT cx_live rows WHERE sentiment IS NULL AND embedding IS NOT NULL
    → GPT-4o-mini batch (30 items/call) → UPDATE

  Loop C — Cluster assignment (every 4 hours):
    SELECT cx_live rows WHERE cluster_id IS NULL AND embedding IS NOT NULL
    → cosine similarity to cluster_labels centroids → UPDATE

Usage:
    twitter/Sementic/venv/bin/python3 cx/cx_pipeline.py
    twitter/Sementic/venv/bin/python3 cx/cx_pipeline.py --embed-only
    twitter/Sementic/venv/bin/python3 cx/cx_pipeline.py --loop-once
"""

import asyncio
import argparse
import json
import logging
import logging.handlers
import os
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.parent
VENV_SITE   = PROJECT_DIR / "twitter" / "Sementic" / "venv" / "lib" / "python3.11" / "site-packages"
LOG_DIR     = PROJECT_DIR / "cx" / "logs"

sys.path.insert(0, str(VENV_SITE))
sys.path.insert(0, str(PROJECT_DIR / "embeddings"))

LOG_DIR.mkdir(exist_ok=True)

import psycopg2
import psycopg2.extras
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(dotenv_path=PROJECT_DIR / ".env")
DATABASE_URL  = os.environ["DATABASE_URL"]
OPENAI_API_KEY= os.environ["OPENAI_API_KEY"]

try:
    from brands_config import extract_brands
except ImportError:
    def extract_brands(text): return []

EMBED_MODEL     = "text-embedding-3-small"
SENTIMENT_MODEL = "gpt-4o-mini"
EMBED_BATCH     = 500
SENTIMENT_BATCH = 30

INTERVAL_EMBED     = 300    # 5 minutes
INTERVAL_SENTIMENT = 1800   # 30 minutes
INTERVAL_CLUSTER   = 14400  # 4 hours

BOLD  = "\033[1m"
RESET = "\033[0m"
GREEN = "\033[92m"
BLUE  = "\033[94m"
CYAN  = "\033[96m"
GREY  = "\033[90m"
WHITE = "\033[97m"


# ── logging ────────────────────────────────────────────────────────────────────
def setup_logging() -> logging.Logger:
    log = logging.getLogger("cx_pipeline")
    log.setLevel(logging.DEBUG)
    today = datetime.now().strftime("%Y-%m-%d")
    fh = logging.handlers.TimedRotatingFileHandler(
        LOG_DIR / f"pipeline_{today}.log",
        when="midnight", backupCount=30, encoding="utf-8"
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-5s | %(message)s",
                                       datefmt="%Y-%m-%d %H:%M:%S"))
    log.addHandler(fh)
    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(logging.INFO)
    sh.setFormatter(logging.Formatter(f"{CYAN}%(asctime)s{RESET}  %(message)s",
                                       datefmt="%H:%M:%S"))
    log.addHandler(sh)
    return log

logger = setup_logging()


# ── DB helpers ─────────────────────────────────────────────────────────────────
def db_connect():
    return psycopg2.connect(DATABASE_URL)


# ── Loop A: Embed ──────────────────────────────────────────────────────────────
def run_embed_loop(conn, client: OpenAI) -> int:
    cur = conn.cursor()
    cur.execute(
        "SELECT id, text FROM cx_live WHERE embedding IS NULL ORDER BY detected_at LIMIT %s",
        (EMBED_BATCH,)
    )
    rows = cur.fetchall()
    if not rows:
        return 0

    ids   = [r[0] for r in rows]
    texts = [r[1] or " " for r in rows]
    cleaned = [t[:8000] for t in texts]

    response = client.embeddings.create(model=EMBED_MODEL, input=cleaned)
    embeddings = [item.embedding for item in response.data]

    updated = 0
    for row_id, text, emb in zip(ids, texts, embeddings):
        brands = extract_brands(text)
        cur.execute(
            """
            UPDATE cx_live
            SET embedding = %s::vector, brand_mentions = %s
            WHERE id = %s
            """,
            (str(emb), brands, row_id)
        )
        updated += 1

    conn.commit()
    cur.close()
    return updated


# ── Loop B: Sentiment ──────────────────────────────────────────────────────────
SENTIMENT_SYSTEM = """You are a sentiment classifier for Indian automotive social media.
For each tweet/reply, output JSON with these fields:
  "id": <same as input>,
  "sentiment": "positive" | "negative" | "neutral",
  "score": float from -1.0 (very negative) to +1.0 (very positive)

Rules:
- Complaints, defects, breakdowns, service failures → negative
- Launch excitement, feature praise, ownership pride → positive
- Informational, news, neutral commentary → neutral
- Hinglish is common — read it accurately
- If unclear, choose neutral

Return ONLY a JSON array of objects. No markdown, no prose."""


def score_batch(client: OpenAI, items: list[tuple[int, str]]) -> list[dict]:
    payload = [{"id": row_id, "text": text[:500]} for row_id, text in items]
    response = client.chat.completions.create(
        model=SENTIMENT_MODEL,
        messages=[
            {"role": "system", "content": SENTIMENT_SYSTEM},
            {"role": "user",   "content": json.dumps(payload)},
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )
    try:
        raw = json.loads(response.choices[0].message.content)
        # response may be {"results": [...]} or just [...]
        if isinstance(raw, list):
            return raw
        for v in raw.values():
            if isinstance(v, list):
                return v
    except Exception as e:
        logger.warning(f"sentiment parse error: {e}")
    return []


def run_sentiment_loop(conn, client: OpenAI) -> int:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, text FROM cx_live
        WHERE sentiment IS NULL AND embedding IS NOT NULL
        ORDER BY detected_at LIMIT %s
        """,
        (SENTIMENT_BATCH * 10,)  # fetch more, process in batches
    )
    rows = cur.fetchall()
    if not rows:
        return 0

    updated = 0
    for i in range(0, len(rows), SENTIMENT_BATCH):
        batch = rows[i:i + SENTIMENT_BATCH]
        try:
            results = score_batch(client, batch)
        except Exception as e:
            logger.error(f"sentiment API error: {e}")
            time.sleep(5)
            continue

        result_map = {r["id"]: r for r in results if "id" in r}
        for row_id, _ in batch:
            res = result_map.get(row_id)
            if not res:
                continue
            sentiment = res.get("sentiment", "neutral")
            score     = float(res.get("score", 0.0))
            cur.execute(
                "UPDATE cx_live SET sentiment = %s, sentiment_score = %s WHERE id = %s",
                (sentiment, score, row_id)
            )
            updated += 1

        conn.commit()
        time.sleep(0.5)  # be gentle with the API

    cur.close()
    return updated


# ── Loop C: Cluster assignment ─────────────────────────────────────────────────
def run_cluster_loop(conn) -> int:
    cur = conn.cursor()
    # fetch unassigned rows
    cur.execute(
        """
        SELECT id, embedding::text FROM cx_live
        WHERE cluster_id IS NULL AND embedding IS NOT NULL
        LIMIT 1000
        """
    )
    rows = cur.fetchall()
    if not rows:
        return 0

    updated = 0
    for row_id, emb_text in rows:
        # Find nearest cluster centroid via pgvector cosine similarity
        cur.execute(
            """
            SELECT cluster_id FROM cluster_labels
            WHERE embedding IS NOT NULL
            ORDER BY embedding <=> %s::vector
            LIMIT 1
            """,
            (emb_text,)
        )
        result = cur.fetchone()
        if result:
            cur.execute(
                "UPDATE cx_live SET cluster_id = %s WHERE id = %s",
                (result[0], row_id)
            )
            updated += 1

    conn.commit()
    cur.close()
    return updated


# ── stats helpers ──────────────────────────────────────────────────────────────
def get_db_stats(conn) -> dict:
    cur = conn.cursor()
    stats = {}
    queries = {
        "cx_live_total":      "SELECT COUNT(*) FROM cx_live",
        "pending_embed":      "SELECT COUNT(*) FROM cx_live WHERE embedding IS NULL",
        "pending_sentiment":  "SELECT COUNT(*) FROM cx_live WHERE sentiment IS NULL AND embedding IS NOT NULL",
        "pending_cluster":    "SELECT COUNT(*) FROM cx_live WHERE cluster_id IS NULL AND embedding IS NOT NULL",
        "sentiment_pos":      "SELECT COUNT(*) FROM cx_live WHERE sentiment = 'positive'",
        "sentiment_neg":      "SELECT COUNT(*) FROM cx_live WHERE sentiment = 'negative'",
        "sentiment_neu":      "SELECT COUNT(*) FROM cx_live WHERE sentiment = 'neutral'",
        "last_1h_keyword":    "SELECT COUNT(*) FROM cx_live WHERE source_type = 'keyword_match' AND detected_at > NOW() - INTERVAL '1 hour'",
        "last_1h_account":    "SELECT COUNT(*) FROM cx_live WHERE source_type = 'account_timeline' AND detected_at > NOW() - INTERVAL '1 hour'",
        "last_1h_reply":      "SELECT COUNT(*) FROM cx_live WHERE source_type = 'reply' AND detected_at > NOW() - INTERVAL '1 hour'",
    }
    for key, sql in queries.items():
        try:
            cur.execute(sql)
            stats[key] = cur.fetchone()[0]
        except Exception:
            stats[key] = -1
    cur.close()
    return stats


# ── main pipeline ──────────────────────────────────────────────────────────────
async def pipeline_loop(args):
    conn    = db_connect()
    oai     = OpenAI(api_key=OPENAI_API_KEY)

    last_embed     = 0.0
    last_sentiment = 0.0
    last_cluster   = 0.0
    total_embedded  = 0
    total_scored    = 0
    total_clustered = 0

    logger.info(
        f"\n{'='*60}\n"
        f"  cx_pipeline.py — Embed + Sentiment + Cluster\n"
        f"  Embed every {INTERVAL_EMBED//60}m | Sentiment every {INTERVAL_SENTIMENT//60}m "
        f"| Cluster every {INTERVAL_CLUSTER//3600}h\n"
        f"{'='*60}"
    )

    while True:
        now = time.time()

        # ── Loop A: Embed ──────────────────────────────────────────────────────
        if now - last_embed >= INTERVAL_EMBED:
            try:
                n = run_embed_loop(conn, oai)
                total_embedded += n
                if n > 0:
                    logger.info(
                        f"{GREEN}▶ EMBED{RESET}  +{n} rows embedded "
                        f"(total={total_embedded:,})"
                    )
                else:
                    logger.debug("EMBED: nothing pending")
            except Exception as e:
                logger.error(f"embed error: {e}")
                conn = db_connect()  # reconnect on failure
            last_embed = now

        # ── Loop B: Sentiment ──────────────────────────────────────────────────
        if not args.embed_only and now - last_sentiment >= INTERVAL_SENTIMENT:
            try:
                n = run_sentiment_loop(conn, oai)
                total_scored += n
                if n > 0:
                    logger.info(
                        f"{BLUE}▶ SENTIMENT{RESET} +{n} rows scored "
                        f"(total={total_scored:,})"
                    )
                    # Print distribution snapshot
                    stats = get_db_stats(conn)
                    pos = stats.get("sentiment_pos", 0)
                    neg = stats.get("sentiment_neg", 0)
                    neu = stats.get("sentiment_neu", 0)
                    total_s = pos + neg + neu or 1
                    logger.info(
                        f"  sentiment: {GREEN}+{pos/total_s*100:.0f}%{RESET} "
                        f"| {CYAN}~{neu/total_s*100:.0f}%{RESET} "
                        f"| \033[91m-{neg/total_s*100:.0f}%{RESET}"
                    )
                else:
                    logger.debug("SENTIMENT: nothing pending")
            except Exception as e:
                logger.error(f"sentiment error: {e}")
            last_sentiment = now

        # ── Loop C: Cluster ────────────────────────────────────────────────────
        if not args.embed_only and now - last_cluster >= INTERVAL_CLUSTER:
            try:
                n = run_cluster_loop(conn)
                total_clustered += n
                if n > 0:
                    logger.info(
                        f"{CYAN}▶ CLUSTER{RESET} +{n} rows assigned "
                        f"(total={total_clustered:,})"
                    )
            except Exception as e:
                logger.error(f"cluster error: {e}")
            last_cluster = now

        if args.loop_once:
            break

        await asyncio.sleep(10)  # check every 10s, actual work rate-controlled above


def main():
    parser = argparse.ArgumentParser(description="cx_pipeline.py — CX embed + sentiment")
    parser.add_argument("--embed-only", action="store_true",
                        help="Run only the embed loop (skip sentiment + cluster)")
    parser.add_argument("--loop-once", action="store_true",
                        help="Run each loop once then exit")
    args = parser.parse_args()

    try:
        asyncio.run(pipeline_loop(args))
    except KeyboardInterrupt:
        logger.info("👋  Pipeline stopped.")


if __name__ == "__main__":
    main()
