"""
Export cx_live tweets to Excel with multiple sheets:
  Sheet 1 — All Tweets (full dataset)
  Sheet 2 — By Keyword (pivot: keyword → count, top tweets)
  Sheet 3 — By Brand
  Sheet 4 — Account Timeline tweets only
  Sheet 5 — Replies only
  Sheet 6 — Engagement Snapshots
"""

import os, sys
import psycopg2
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

OUTPUT_FILE = f"reports/cx_live_export_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

print("Connecting to NeonDB...")
conn = psycopg2.connect(os.environ["DATABASE_URL"])

# ── Sheet 1: All Tweets ──────────────────────────────────────────────────────
print("Fetching all tweets...")
df_all = pd.read_sql("""
    SELECT
        id,
        tweet_id,
        source_type,
        keyword,
        author,
        text,
        likes,
        retweets,
        replies,
        views,
        lang,
        tweet_date AT TIME ZONE 'Asia/Kolkata' AS tweet_date_ist,
        detected_at AT TIME ZONE 'Asia/Kolkata' AS detected_at_ist,
        sentiment,
        sentiment_score,
        brand_mentions,
        parent_tweet_id
    FROM cx_live
    ORDER BY tweet_date DESC
""", conn)
print(f"  {len(df_all):,} rows fetched")

# ── Sheet 2: Keyword Summary ─────────────────────────────────────────────────
print("Building keyword summary...")
df_kw = pd.read_sql("""
    SELECT
        keyword,
        COUNT(*)                                            AS total_tweets,
        COUNT(*) FILTER (WHERE lang = 'en')                AS english,
        COUNT(*) FILTER (WHERE lang = 'hi')                AS hindi,
        COUNT(*) FILTER (WHERE lang NOT IN ('en','hi','in','und') AND lang IS NOT NULL) AS other_lang,
        ROUND(AVG(likes))                                  AS avg_likes,
        ROUND(AVG(retweets))                               AS avg_rts,
        MAX(likes)                                         AS max_likes,
        MAX(tweet_date AT TIME ZONE 'Asia/Kolkata')        AS latest_tweet
    FROM cx_live
    WHERE source_type = 'keyword_match'
    GROUP BY keyword
    ORDER BY total_tweets DESC
""", conn)

# ── Sheet 3: Brand Summary ───────────────────────────────────────────────────
print("Building brand summary...")
df_brand = pd.read_sql("""
    SELECT
        UNNEST(brand_mentions)                             AS brand,
        COUNT(*)                                           AS total_tweets,
        COUNT(*) FILTER (WHERE lang = 'en')                AS english,
        ROUND(AVG(likes))                                  AS avg_likes,
        MAX(likes)                                         AS max_likes,
        MIN(tweet_date AT TIME ZONE 'Asia/Kolkata')        AS first_seen,
        MAX(tweet_date AT TIME ZONE 'Asia/Kolkata')        AS last_seen
    FROM cx_live
    WHERE brand_mentions IS NOT NULL AND array_length(brand_mentions,1) > 0
    GROUP BY brand
    ORDER BY total_tweets DESC
""", conn)

# ── Sheet 4: Account Timeline ────────────────────────────────────────────────
print("Fetching account timeline tweets...")
df_acc = pd.read_sql("""
    SELECT
        author,
        text,
        likes,
        retweets,
        replies,
        views,
        lang,
        tweet_date AT TIME ZONE 'Asia/Kolkata' AS tweet_date_ist,
        sentiment,
        tweet_id
    FROM cx_live
    WHERE source_type = 'account_timeline'
    ORDER BY likes DESC
""", conn)

# ── Sheet 5: Replies ─────────────────────────────────────────────────────────
print("Fetching replies...")
df_rep = pd.read_sql("""
    SELECT
        r.author,
        r.text                                              AS reply_text,
        r.likes,
        r.tweet_date AT TIME ZONE 'Asia/Kolkata'           AS reply_date_ist,
        r.parent_tweet_id,
        r.lang,
        p.author                                           AS original_author,
        p.text                                             AS original_tweet,
        p.likes                                            AS original_likes,
        p.replies                                          AS original_replies
    FROM cx_live r
    LEFT JOIN cx_live p ON r.parent_tweet_id = p.tweet_id
    WHERE r.source_type = 'reply'
    ORDER BY r.tweet_date DESC
""", conn)

# ── Sheet 6: Engagement Snapshots ────────────────────────────────────────────
print("Fetching engagement snapshots...")
df_eng = pd.read_sql("""
    SELECT
        s.tweet_id,
        s.snapshot_num,
        CASE s.snapshot_num
            WHEN 0 THEN 'T+0 (detected)'
            WHEN 1 THEN 'T+1h'
            WHEN 2 THEN 'T+4h'
            WHEN 3 THEN 'T+12h'
            WHEN 4 THEN 'T+24h'
            WHEN 5 THEN 'T+48h'
            ELSE 'T+?'
        END                                                AS snapshot_label,
        s.likes,
        s.retweets,
        s.replies,
        s.views,
        s.captured_at AT TIME ZONE 'Asia/Kolkata'          AS captured_ist,
        c.author,
        LEFT(c.text, 100)                                  AS tweet_preview
    FROM cx_engagement_snapshots s
    LEFT JOIN cx_live c ON s.tweet_id = c.tweet_id
    ORDER BY s.tweet_id, s.snapshot_num
""", conn)

conn.close()
print(f"  Engagement snapshots: {len(df_eng):,}")

# ── Write Excel ───────────────────────────────────────────────────────────────
os.makedirs("reports", exist_ok=True)
print(f"\nWriting Excel → {OUTPUT_FILE}")

with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:

    # Sheet 1
    df_all.to_excel(writer, sheet_name="All Tweets", index=False)

    # Sheet 2
    df_kw.to_excel(writer, sheet_name="By Keyword", index=False)

    # Sheet 3
    if not df_brand.empty:
        df_brand.to_excel(writer, sheet_name="By Brand", index=False)

    # Sheet 4
    df_acc.to_excel(writer, sheet_name="Account Timeline", index=False)

    # Sheet 5
    df_rep.to_excel(writer, sheet_name="Replies", index=False)

    # Sheet 6
    df_eng.to_excel(writer, sheet_name="Engagement Snapshots", index=False)

    # ── Auto-fit column widths ─────────────────────────────────────────────
    for sheet_name in writer.sheets:
        ws = writer.sheets[sheet_name]
        for col in ws.columns:
            max_len = max(
                (len(str(cell.value)) if cell.value else 0 for cell in col),
                default=0
            )
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 60)

print(f"\nDone! File saved: {OUTPUT_FILE}")
print(f"  Sheet 'All Tweets'          : {len(df_all):,} rows")
print(f"  Sheet 'By Keyword'          : {len(df_kw):,} keywords")
print(f"  Sheet 'By Brand'            : {len(df_brand):,} brands")
print(f"  Sheet 'Account Timeline'    : {len(df_acc):,} rows")
print(f"  Sheet 'Replies'             : {len(df_rep):,} rows")
print(f"  Sheet 'Engagement Snapshots': {len(df_eng):,} rows")
