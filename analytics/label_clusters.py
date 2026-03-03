"""
label_clusters.py — OpenAI GPT-4o-mini Cluster Labelling
=========================================================
Reads clusters_summary.json (produced by cluster_topics.py).
For each cluster, sends sample texts to OpenAI and gets back a short label,
a detailed description, and a category tag.

Writes cluster labels back to:
  1. clusters_summary.json (in-place update — adds "label", "description", "category")
  2. NeonDB cluster_labels table (for reports to JOIN against)

Usage:
    python3 label_clusters.py                        # label all clusters
    python3 label_clusters.py --dry-run              # print labels, no writes
    python3 label_clusters.py --top 20               # only label top-20 clusters
    python3 label_clusters.py --input custom.json    # use custom summary file
    python3 label_clusters.py --resume               # skip already-labelled clusters
"""

import os
import sys
import json
import time
import argparse
import logging
from pathlib import Path

import psycopg2
import psycopg2.extras
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env")
DATABASE_URL   = os.environ["DATABASE_URL"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]

OUT_DIR         = Path(__file__).parent
DEFAULT_SUMMARY = OUT_DIR / "clusters_summary.json"

# gpt-4o-mini — cheap, fast, great at structured JSON output
MODEL = "gpt-4o-mini"

LABEL_PROMPT = """\
You are an expert analyst for the Indian automobile industry.

Below are {n} sample texts from a single topic cluster discovered via semantic clustering.
Your job is to identify what this cluster is about and give it a clear, useful label.

Return ONLY valid JSON with these exact keys:
{{
  "label": "<short label, 3-6 words>",
  "description": "<one sentence explaining what this cluster covers>",
  "category": "<one of: brand_launch | product_review | ev_discussion | safety_recall | pricing_finance | dealership_service | motorsport | policy_regulation | consumer_complaint | industry_news | media_content | misc>"
}}

Sample texts:
{samples}
"""


def build_label_table(conn):
    """Create cluster_labels table if it doesn't exist."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cluster_labels (
            cluster_id   INT PRIMARY KEY,
            label        TEXT,
            description  TEXT,
            category     TEXT,
            size         INT,
            labelled_at  TIMESTAMPTZ DEFAULT NOW()
        )
    """)
    conn.commit()
    cur.close()


def label_cluster(client, samples, cluster_id, size):
    """Ask OpenAI to label a single cluster. Returns dict."""
    sample_texts = "\n---\n".join(
        f"[{s['source']}] {s['text']}" for s in samples
    )
    prompt = LABEL_PROMPT.format(n=len(samples), samples=sample_texts)

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=256,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content.strip()
    return json.loads(raw)


def upsert_label(cur, cluster_id, label_data, size):
    """Insert or update a cluster label in cluster_labels table."""
    cur.execute(
        """
        INSERT INTO cluster_labels (cluster_id, label, description, category, size)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (cluster_id) DO UPDATE SET
            label       = EXCLUDED.label,
            description = EXCLUDED.description,
            category    = EXCLUDED.category,
            size        = EXCLUDED.size,
            labelled_at = NOW()
        """,
        (
            cluster_id,
            label_data.get("label"),
            label_data.get("description"),
            label_data.get("category"),
            size,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description="Label topic clusters using OpenAI gpt-4o-mini")
    parser.add_argument("--input",   default=str(DEFAULT_SUMMARY),
                        help="Input clusters_summary.json file")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print labels only, don't write to DB or file")
    parser.add_argument("--top",     type=int, default=0,
                        help="Only label top-N clusters by size (0 = all)")
    parser.add_argument("--resume",  action="store_true",
                        help="Skip clusters that already have a label")
    parser.add_argument("--delay",   type=float, default=0.3,
                        help="Seconds to wait between API calls (default: 0.3)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler()],
    )
    logger = logging.getLogger("label_clusters")

    # ── Load summary ──
    input_path = Path(args.input)
    if not input_path.exists():
        logger.error(f"  Summary file not found: {input_path}")
        logger.error("  Run cluster_topics.py first.")
        sys.exit(1)

    with open(input_path) as f:
        summary = json.load(f)

    clusters = summary.get("clusters", [])
    logger.info("")
    logger.info("=" * 65)
    logger.info("  label_clusters.py — OpenAI GPT-4o-mini Cluster Labelling")
    logger.info(f"  Input          : {input_path}")
    logger.info(f"  Total clusters : {len(clusters)}")
    logger.info(f"  Model          : {MODEL}")
    logger.info(f"  Dry run        : {args.dry_run}")
    logger.info("=" * 65)

    if args.top:
        clusters = clusters[:args.top]
        logger.info(f"  Limited to top {args.top} clusters by size")

    if args.resume:
        clusters = [c for c in clusters if not c.get("label")]
        logger.info(f"  Resume: {len(clusters)} unlabelled clusters remaining")

    if not clusters:
        logger.info("  Nothing to label.")
        return

    # ── Setup ──
    client = OpenAI(api_key=OPENAI_API_KEY)
    conn   = None if args.dry_run else psycopg2.connect(DATABASE_URL)

    if conn:
        conn.autocommit = False
        build_label_table(conn)

    start_time   = time.time()
    total_done   = 0
    total_errors = 0

    for cluster in clusters:
        cid     = cluster["cluster_id"]
        size    = cluster["size"]
        samples = cluster.get("samples", [])

        if not samples:
            logger.warning(f"  Cluster {cid}: no samples, skipping")
            continue

        try:
            label_data = label_cluster(client, samples, cid, size)
        except Exception as e:
            logger.error(f"  Cluster {cid} ({size:,} items): OpenAI error — {e}")
            total_errors += 1
            time.sleep(2)
            continue

        label       = label_data.get("label", "?")
        description = label_data.get("description", "")
        category    = label_data.get("category", "misc")

        logger.info(
            f"  [{total_done+1:>3}/{len(clusters)}]"
            f"  cluster={cid:>4d}"
            f"  size={size:>5,}"
            f"  [{category}]"
            f"  \"{label}\""
        )

        if args.dry_run:
            total_done += 1
            continue

        # Write to DB
        try:
            cur = conn.cursor()
            upsert_label(cur, cid, label_data, size)
            conn.commit()
            cur.close()
        except Exception as e:
            conn.rollback()
            logger.error(f"  Cluster {cid}: DB write error — {e}")
            total_errors += 1

        # Update summary in memory
        cluster["label"]       = label
        cluster["description"] = description
        cluster["category"]    = category
        total_done += 1

        time.sleep(args.delay)

    # ── Save updated summary ──
    if not args.dry_run:
        with open(input_path, "w") as f:
            json.dump(summary, f, indent=2, default=str)
        logger.info(f"\n  Updated summary saved → {input_path}")

    if conn:
        conn.close()

    elapsed = time.time() - start_time
    # gpt-4o-mini: ~$0.15/1M input tokens, ~1000 tokens/call
    est_cost = total_done * 1000 / 1_000_000 * 0.15
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Clusters labelled : {total_done}")
    logger.info(f"  Errors            : {total_errors}")
    logger.info(f"  Time taken        : {elapsed:.1f}s")
    logger.info(f"  Est. cost         : ~${est_cost:.4f}")
    logger.info("=" * 65)


if __name__ == "__main__":
    main()