# RadarOne.ai — Project Plan
**Last updated:** 2026-03-02 (CX Intelligence Engine built and live-tested — Section 12)
**Goal:** AI-powered brand intelligence platform for Indian automobile sector.
Collects Twitter + YouTube + News data → semantic analysis → narrative reports for brand clients.

---

## STATUS SUMMARY

| Layer | Status | Notes |
|---|---|---|
| Twitter collection | ✅ DONE | 39,425 tweets, 137 handles (35 failed/private) |
| YouTube video fetch | ✅ DONE | 9,246 videos from 101 channels |
| YouTube video enrich | ✅ DONE | 7,978 enriched → `videos_enriched_FINAL.xlsx` |
| YouTube comments | ⬜ NOT STARTED | Script built (`fetch_comments.py`) — run after enrich |
| YouTube transcripts | 🟡 PAUSED | Script ready, Chrome cookies added — rate limited, retry later |
| News RSS scraper | ⬜ NOT STARTED | Google News, TOI Auto, ET Auto |
| News website scraper | ⬜ NOT STARTED | autocarindia.com, zigwheels, team-bhp |
| NeonDB setup | ✅ DONE | Launch plan, ap-southeast-1 (Singapore), pgvector enabled |
| Vector embeddings — tweets | ✅ DONE | 39,425 tweets → NeonDB, $0.04 cost |
| Vector embeddings — videos | ✅ DONE | 9,146 videos → NeonDB (merged from FINAL.xlsx + videos_data.json) |
| **Total in NeonDB** | ✅ **48,571 items** | 97% date coverage, 97% likes, brand mentions tagged |
| **brands_config.py** | ✅ DONE | Shared config — 120+ brands/models, all embed scripts import from it |
| **product_catalog table** | ✅ DONE | 90+ models across 18 brands with segment/price/competitors/NCAP |
| **retag_brands.py** | ✅ DONE | Re-tags brand_mentions for all DB rows when BRANDS list updates |
| Topic clustering | ✅ DONE | cluster_topics.py — UMAP + HDBSCAN → cluster_id per row |
| Cluster labelling | ✅ DONE | label_clusters.py — GPT-4o-mini labels each cluster |
| Sentiment analysis | 🟡 RUNNING | GPT-4o-mini, `analytics/sentiment_analysis.py` — ~3-4 hrs, resumable |
| **generate_report.py** | ✅ DONE | Brand-level report — SOV, trend, narrative, channels, emerging topics |
| **report_product.py** | ✅ DONE | Product-level report — model SOV, complaints, segment comparison per model |
| **explore_clusters.py** | ✅ DONE | Interactive bubble explorer — brand filter, date zoom, click-through to full item list |
| RAG chat interface | ⬜ NOT STARTED | Query against NeonDB |
| Demo UI | ⬜ NOT STARTED | Final step — Streamlit |
| **CX — keyword monitor** | ✅ DONE | `cx/cx_monitor.py` — real-time Twitter keyword search, multi-keyword parallel, color-coded, cookie isolated |
| **CX — account monitor** | ✅ DONE | `cx/account_monitor.py` — watch 137 accounts for new tweets, batched across 8 cookies, state in cx/state.json |
| **CX — Intelligence Engine** | ✅ DONE | `cx/cx_scheduler.py` — unified 24/7 scheduler: 329 keywords + 137 accounts, cookie pool, reply tracking, engagement snapshots, live-tested |
| **CX — Embed+Sentiment pipeline** | ✅ DONE | `cx/cx_pipeline.py` — continuous embed (5min), sentiment (30min), cluster assign (4hr) for cx_live |
| **CX — Status dashboard** | ✅ DONE | `cx/cx_status.py` — terminal dashboard: cookies, DB stats, sentiment, top keywords, --watch mode |
| **CX — DB tables** | ✅ DONE | `cx_live` + `cx_engagement_snapshots` tables migrated to NeonDB |

---

## SECTION 1 — DATA SOURCES (FULL PICTURE)

### 1.1 Twitter / X
- **Script:** `twitter/Sementic/fetch_all_tweets.py`
- **Python:** Requires Python 3.11 venv → `source venv/bin/activate`
- **Input:** `twitter/Sementic/accounts_v2.json` (137 accounts)
- **Output:** `twitter/Sementic/all_tweets_data/{handle}.json`
- **Cutoff:** 2025-01-01 (scroll timeline back to this date)
- **Resume:** `python3 fetch_all_tweets.py --resume`
- **Expected:** ~50k–80k tweets total

### 1.2 YouTube — Videos (titles + descriptions)
- **Script:** `Youtube/fetch_videos.py` → resumable, 101 channels
- **Output:** `Youtube/videos_data.json` (~9,246 videos)
- **Note:** `extract_flat` mode → many fields null until enrich step

### 1.3 YouTube — Enrichment (metadata)
- **Script:** `Youtube/enrich_videos.py`
- **Input:** `videos_data.json` → **Output:** `videos_enriched.json`
- **Fills:** upload_date, like_count, comment_count, tags, categories
- **Note:** Added `cookiesfrombrowser: safari` to bypass bot detection
- **Run:** `python3 enrich_videos.py videos_data.json videos_enriched.json 8`

### 1.4 YouTube — Comments ⬜ TO BUILD
- **Script:** `Youtube/fetch_comments.py` (to build)
- **Why:** Consumer voice — actual buyers posting opinions. Journalists tell you what's good;
  comments tell you what real people hate/love.
- **Approach:** yt-dlp with `getcomments: True` per video
- **Target:** Top 100-200 comments per video, sorted by like_count
- **Output:** `Youtube/comments/{video_id}.json`

### 1.5 YouTube — Transcripts ⬜ PENDING
- **Script:** `Youtube/fetch_transcripts.py` (ready)
- **Run after:** enrich completes (need upload_date for filtering)
- **Approach:** Auto-captions via yt-dlp, English + Hindi
- **Output:** `Youtube/transcripts/{video_id}.json`

### 1.6 News — RSS Feeds ⬜ TO BUILD
- **Script:** `news/fetch_rss.py` (to build)
- **Sources:**
  - Google News auto India: `https://news.google.com/rss/search?q=automobile+india&hl=en-IN&gl=IN&ceid=IN:en`
  - Times of India Auto RSS
  - autocarindia.com RSS
  - zigwheels.com RSS
  - ET Auto RSS
- **Approach:** `feedparser` library, poll daily, store articles
- **Output:** `news/rss_articles.json`

### 1.7 News — Website Scraper ⬜ TO BUILD
- **Script:** `news/scrape_news.py` (to build)
- **Sources:** autocarindia.com, zigwheels.com, cardekho.com, cars24.com,
  team-bhp.com (forum), timesofindia.com/auto
- **Approach:** `trafilatura` for clean article text extraction
- **Output:** `news/articles/{source}/{article_id}.json`

---

## SECTION 2 — ARCHITECTURE: WHY VECTOR EMBEDDINGS

### The keyword problem
Defining keywords upfront misses emergent topics.
"Wheelbase comfort", "differential lock mud", "panoramic sunroof rattle",
"dealer attitude" — you can't predefine what consumers will say.

### Semantic vector solution
Every piece of content → 1536-dim vector → NeonDB (pgvector).
Semantically similar content clusters together regardless of exact wording.

**Enables:**
1. **Topic discovery** — cluster 100k embeddings → find actual topics, not assumed ones
2. **Semantic search** — "wheelbase comfort long drive" finds relevant content without exact match
3. **RAG** — ask "What did journalists say about XUV700 safety in Q3 2025?"
4. **Sentiment per topic** — not just "positive/negative" but nuanced by topic cluster
5. **Cross-source narrative** — same story appearing on Twitter + YouTube + news

---

## SECTION 3 — VECTOR DB: NeonDB + pgvector

### Why NeonDB
- PostgreSQL = vector search AND SQL filters in one query
- Filter by date/brand/source/author first, then rank by similarity
- Free tier at neon.tech, serverless, no local DB

### Database schema

```sql
CREATE EXTENSION IF NOT EXISTS vector;

-- Main content table
CREATE TABLE content (
    id            BIGSERIAL PRIMARY KEY,
    source        TEXT NOT NULL,     -- 'twitter' | 'youtube_title' | 'youtube_transcript'
                                     -- 'youtube_comment' | 'news_rss' | 'news_article'
    source_id     TEXT NOT NULL,     -- tweet_id, video_id, article_id, comment_id
    chunk_index   INT DEFAULT 0,     -- for long content split into chunks
    text          TEXT NOT NULL,
    embedding     vector(1536),      -- OpenAI text-embedding-3-small
    date          TIMESTAMPTZ,
    author        TEXT,              -- handle, channel name, publication
    lang          TEXT,
    likes         INT,
    views         INT,
    is_retweet    BOOLEAN DEFAULT false,
    is_reply      BOOLEAN DEFAULT false,
    cluster_id    INT,               -- filled after clustering
    sentiment     TEXT,              -- 'positive' | 'negative' | 'neutral' (filled by AI)
    sentiment_score FLOAT,
    brand_mentions TEXT[],           -- ['Mahindra', 'XUV700'] — extracted on ingest
    created_at    TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes
CREATE INDEX ON content USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX ON content (source, date, author);
CREATE INDEX ON content USING gin (brand_mentions);  -- fast brand filter
```

### Embedding model
- `text-embedding-3-small` (OpenAI) — $0.02/1M tokens
- ~100k items × ~100 tokens avg = 10M tokens = **~$0.20 total**
- Python: `pip install openai psycopg2-binary pgvector`
- Connection via `DATABASE_URL` env var from neon.tech

---

## SECTION 4 — REPORTS & INTELLIGENCE (FULL LIST)

These are the outputs RadarOne.ai produces. Each needs embeddings + clustering first.

### 4.1 Industry-level reports
| Report | Status | Description | Script |
|---|---|---|---|
| **Share of Voice** | ✅ BUILT | Which brands dominate conversation (% of mentions) | `generate_report.py` |
| **SOV Trend** | ✅ BUILT | Monthly SOV % for top brands — who is gaining/losing | `generate_report.py` |
| **Twitter vs YouTube split** | ✅ BUILT | Source split per brand — where each brand is discussed | `generate_report.py` |
| **Brand co-occurrence** | ✅ BUILT | When Mahindra is mentioned, what else appears? | `generate_report.py` |
| **Narrative timeline** | ✅ BUILT | Topic category stacked bar by month | `generate_report.py` |
| **Emerging topics** | ✅ BUILT | Clusters growing this month vs last | `generate_report.py` |
| **Channel coverage heatmap** | ✅ BUILT | YouTube channel × brand coverage matrix | `generate_report.py` |
| **Sentiment over time** | ⬜ NEEDS SENTIMENT | Brand sentiment graph month-by-month | `report_sentiment.py` (TO BUILD) |

### 4.2 Product / SKU level reports
| Report | Status | Description | Script |
|---|---|---|---|
| **Model Portfolio SOV** | ✅ BUILT | XUV700 vs Thar vs BE6e vs Scorpio — share within brand | `report_product.py` |
| **Model Mention Trend** | ✅ BUILT | Monthly line chart per model — which model is growing | `report_product.py` |
| **Category Mix per Model** | ✅ BUILT | Content type breakdown (launch/review/complaint/EV) per model | `report_product.py` |
| **Complaint Rate Ranking** | ✅ BUILT | Models ranked by % complaint content (color-coded) | `report_product.py` |
| **Top Complaint Topics** | ✅ BUILT | Cluster labels for complaint/safety/dealership per model | `report_product.py` |
| **Top Positive Topics** | ✅ BUILT | Cluster labels from product_review category per model | `report_product.py` |
| **Segment Comparison** | ✅ BUILT | XUV700 vs Fortuner vs Hyryder — SOV in segment | `report_product.py` |
| **Top Content per Model** | ✅ BUILT | Most liked tweets + most viewed videos per model | `report_product.py` |
| **Most praised/hated aspect** | ⬜ NEEDS SENTIMENT | "Panoramic sunroof" in positive vs negative context | Future |
| **Genuine concern detector** | ⬜ FUTURE | Frequency × source diversity → is it real or one person? | Future |

### 4.3 Channel / influencer level
| Report | Status | Description | Script |
|---|---|---|---|
| **Channel brand coverage** | ✅ BUILT | Which YouTube channels cover which brands (heatmap) | `generate_report.py` |
| **Channel share of voice** | ⬜ TO BUILD | Per-channel: in last 100 videos, % per brand | `report_channel.py` |
| **Influencer stance** | ⬜ NEEDS SENTIMENT | Is this journalist consistently negative on EVs? | Future |
| **RAG chat per channel** | ⬜ NEEDS TRANSCRIPTS | "What did PowerDrift say about Vitara Brezza?" | `rag_chat.py` |

### 4.4 Consumer voice (YouTube comments)
| Report | Status | Description | Script |
|---|---|---|---|
| **Real buyer concerns** | ⬜ NEEDS COMMENTS | "I own this car and the sunroof leaks" — owner feedback | Future |
| **Common pre-purchase questions** | ⬜ NEEDS COMMENTS | What do people ask most about a product | Future |
| **Sentiment vs media sentiment** | ⬜ NEEDS BOTH | Journalists say good, buyers disagree? | Future |

---

## SECTION 5 — BUILD ORDER

```
PHASE 0 — Complete data collection ✅ DONE
  ✅ Twitter fetch_all_tweets.py — 39,425 tweets, 137 handles
  ✅ YouTube fetch_videos.py — 9,246 videos from 101 channels
  ✅ YouTube enrich_videos.py — 7,978 enriched (videos_enriched_FINAL.xlsx)

PHASE 1 — Add missing data sources (partial)
  ✅ fetch_comments.py — built, ready to run (rate limited, run after transcripts)
  ✅ fetch_transcripts.py — built with Chrome cookies, paused (rate limited)
  □ fetch_rss.py — Google News + auto RSS feeds
  □ scrape_news.py — autocarindia, zigwheels, team-bhp articles

PHASE 2 — Embedding pipeline ✅ DONE (tweets + videos)
  ✅ NeonDB setup — Launch plan, Singapore, pgvector, schema created
  ✅ embed_tweets.py — 39,425 tweets → NeonDB ($0.04)
  ✅ embed_videos.py — 9,146 videos → NeonDB ($0.03)
  ✅ TOTAL: 48,571 items in NeonDB with brand_mentions, date, views, likes
  ✅ brands_config.py — shared brand list (120+ brands/models), imported by all embed scripts
  ✅ product_catalog table — 90+ models with segment/price/competitors/NCAP
  ✅ retag_brands.py — re-tags existing DB rows whenever brands_config.py is updated
  □ embed_transcripts.py — run after transcripts collected
  □ embed_comments.py — run after comments collected
  □ embed_news.py — run after news scrapers built

PHASE 3 — Analytics ← NEXT (scripts built, ready to run)
  ✅ cluster_topics.py — UMAP + HDBSCAN → assign cluster_id  ← RUN THIS FIRST
  ✅ label_clusters.py — GPT-4o-mini labels each cluster ("EV range anxiety", "SUV pricing")
  🟡 sentiment_analysis.py — GPT-4o-mini scores sentiment per item (RUNNING, ~3-4 hrs)
  ✅ brand_mentions — already tagged on ingest (Tata #1, Mahindra #2, Hyundai #3)

PHASE 4 — Reports
  ✅ generate_report.py    — Brand-level HTML report (SOV, trend, narrative, channels, emerging topics)
  ✅ report_product.py     — Product-level HTML report (model SOV, complaints, segment vs competitors)
  □ report_sentiment.py   — Brand sentiment timeline (needs sentiment_analysis.py first)
  □ report_channel.py     — Per-YouTube-channel deep dive (influencer stance, top content, brand coverage)
  □ rag_chat.py           — Natural language query against NeonDB

PHASE 5 — Demo UI
  □ Streamlit dashboard
  □ Brand selector → generates report on demand
```

---

## SECTION 6 — SCRIPTS INVENTORY

```
radarone-ai/
├── twitter/Sementic/
│   ├── fetch_all_tweets.py      ✅ DONE
│   ├── accounts_v2.json         ✅ DONE — 137 accounts
│   ├── cookies/                 ✅ DONE — 8 cookie files
│   ├── all_tweets_data/         ✅ DONE — 39,425 tweets
│   └── venv/                    ✅ Python 3.11 (required for twikit)
│
├── Youtube/
│   ├── channels.tsv             ✅ DONE — 101 channels
│   ├── fetch_videos.py          ✅ DONE — resumable
│   ├── enrich_videos.py         ✅ DONE — Chrome cookies
│   ├── fetch_transcripts.py     ✅ DONE — paused (rate limited)
│   ├── fetch_comments.py        ✅ DONE — ready to run
│   ├── videos_data.json         ✅ DONE — 9,246 videos
│   ├── videos_merged.json       ✅ DONE — 9,246 merged (FINAL.xlsx + videos_data)
│   └── videos_enriched_FINAL.xlsx ✅ DONE — 7,978 enriched rows
│
├── news/                        ⬜ TO CREATE
│   ├── fetch_rss.py             ⬜ TO BUILD
│   ├── scrape_news.py           ⬜ TO BUILD
│   └── articles/                ⬜ TO CREATE
│
├── embeddings/                  ✅ DONE
│   ├── brands_config.py         ✅ DONE — 120+ brands/models, single source of truth
│   ├── embed_tweets.py          ✅ DONE — 39,425 tweets → NeonDB
│   ├── embed_videos.py          ✅ DONE — 9,146 videos → NeonDB
│   ├── retag_brands.py          ✅ DONE — re-tags brand_mentions on all DB rows
│   ├── embed_transcripts.py     ⬜ TO BUILD
│   └── embed_comments.py        ⬜ TO BUILD
│
├── analytics/                   ✅ CREATED
│   ├── cluster_topics.py        ✅ DONE — UMAP + HDBSCAN → cluster_id to DB
│   ├── label_clusters.py        ✅ DONE — GPT-4o-mini → cluster_labels table
│   ├── clusters_summary.json    ⬜ generated after cluster_topics.py run
│   ├── sentiment_analysis.py    🟡 BUILT + RUNNING — GPT-4o-mini, batch 30, resumable (see Section 11.4)
│   └── build_cluster_files.py   ✅ DONE — pre-builds per-cluster JSON for explore_clusters.html
│
├── reports/                     ✅ CREATED
│   ├── generate_report.py       ✅ DONE — brand-level HTML report (see Section 11)
│   ├── report_product.py        ✅ DONE — product/model-level HTML report (see Section 11)
│   ├── report_sentiment.py      ⬜ TO BUILD — needs sentiment_analysis.py first
│   ├── report_channel.py        ⬜ TO BUILD — per-YouTube-channel analysis
│   ├── rag_chat.py              ⬜ TO BUILD — NLP query interface
│   └── output/                  ✅ CREATED — generated HTML files land here
│
├── setup_product_catalog.py     ✅ DONE — creates + populates product_catalog table
├── PROJECT_PLAN.md              ← THIS FILE
├── twitter-data-spec.md         ✅ Reference
└── .env                         ✅ DONE (DATABASE_URL, OPENAI_API_KEY)
```

---

## SECTION 7 — PRODUCT CATALOG (NeonDB)

### What it is
`product_catalog` table stores structured reference data for every Indian auto model.
Used by reports to auto-resolve competitor context, segment classification, pricing tier.

### Schema
```sql
CREATE TABLE product_catalog (
    id            SERIAL PRIMARY KEY,
    brand         TEXT NOT NULL,          -- "Mahindra", "Kia"
    model         TEXT NOT NULL,          -- "XUV 3XO", "Syros"
    segment       TEXT,                   -- "Compact SUV", "Mid-Size SUV"
    body_type     TEXT,                   -- "Hatchback", "SUV", "EV Coupe SUV"
    fuel          TEXT,                   -- "Petrol/Diesel", "Electric"
    status        TEXT,                   -- "Active" | "Discontinued" | "Upcoming"
    price_min     NUMERIC,                -- ₹ Lakh ex-showroom
    price_max     NUMERIC,
    monthly_sales INT,                    -- est. retail units/month
    ncap_rating   TEXT,
    competitors   TEXT[],                 -- ["Tata Nexon", "Maruti Brezza"]
    notes         TEXT,
    updated_at    TIMESTAMPTZ
);
```

### How reports use it
```sql
-- Get all content about Kia Syros AND its competitors
SELECT c.* FROM content c
WHERE c.brand_mentions && ARRAY['Syros']
   OR c.brand_mentions && (
       SELECT competitors FROM product_catalog WHERE brand='Kia' AND model='Syros'
   );

-- Segment-level Share of Voice (all compact SUVs)
SELECT c.brand_mentions, COUNT(*) FROM content c
JOIN product_catalog p ON p.model = ANY(c.brand_mentions)
WHERE p.segment = 'Compact SUV'
GROUP BY c.brand_mentions;
```

### Maintaining the catalog
- **Add new model**: Edit `PRODUCTS` list in `setup_product_catalog.py` → re-run the script
- **Refresh brand_mentions**: Run `python3 embeddings/retag_brands.py` after updating `brands_config.py`
- Current coverage: 90+ models, 18 brands, all major segments (A-Entry → Ultra-Luxury)

---

## SECTION 8 — ENTITY EXTRACTION ROADMAP

### Current approach (Tier 1 — keyword matching)
`brand_mentions` column in `content` table is populated by `extract_brands()` in `brands_config.py`.
- **What it catches**: Known brands + models from a curated list
- **What it misses**: New models not yet added, events (Bharat Mobility Expo), locations (Tamil Nadu plant), industry terms (SUV segment, EV space)
- **Maintenance**: Manual — add to `brands_config.py` → run `retag_brands.py`

### Future approach (Tier 2 — NER extraction)
Add an `entities` JSONB column to `content` table, populated by a Named Entity Recognition model.

**Why NER**:
- Extracts any organization, product, location, or event without predefinition
- Catches "Bharat Mobility Global Expo 2025" even if not in any list
- Catches "Pune manufacturing plant" or "Tamil Nadu EV corridor"
- Discovers emerging brands/models before we manually add them

**Recommended approach**:
```python
# Option A: spaCy with en_core_web_trf (transformer-based, best accuracy)
import spacy
nlp = spacy.load("en_core_web_trf")
doc = nlp(text)
entities = {
    "org":     [e.text for e in doc.ents if e.label_ == "ORG"],
    "product": [e.text for e in doc.ents if e.label_ == "PRODUCT"],
    "loc":     [e.text for e in doc.ents if e.label_ in ("GPE", "LOC")],
    "event":   [e.text for e in doc.ents if e.label_ == "EVENT"],
    "misc":    [e.text for e in doc.ents if e.label_ == "MISC"],
}

# Option B: Claude API for high-accuracy NER (more expensive, ~$0.001/tweet)
# Best for: news articles, long transcripts
# Use sparingly — only for high-value content
```

**Schema addition (when ready)**:
```sql
ALTER TABLE content ADD COLUMN IF NOT EXISTS entities JSONB;
-- Index for fast lookup
CREATE INDEX ON content USING gin (entities);
```

**Query example after NER**:
```sql
-- Find all content mentioning any auto expo event
SELECT * FROM content
WHERE entities->'event' ? 'Bharat Mobility Global Expo';

-- Find all content about manufacturing plants in any location
SELECT * FROM content
WHERE entities->>'loc' ILIKE '%plant%'
   OR text ILIKE '%manufacturing plant%';
```

**When to build**: After Phase 3 clustering. NER works best when you have a complete dataset
to run it on in one batch. Estimated cost for 48k rows with Claude: ~$50. With spaCy: free.

### Note on clustering vs NER
Clustering already solves discovery for recurring topics (a cluster will naturally form
around "auto expo launches" or "plant announcements" without NER). NER adds value for
ad-hoc queries and structured filtering — "show me all content mentioning events in Karnataka."
Use both: clustering for discovery, NER for structured retrieval.

---

## SECTION 9 — PHASE 3: TOPIC CLUSTERING PIPELINE

### Overview
Two-step pipeline: cluster → label. Run once on full dataset, re-run after adding new data.

### Step 1 — cluster_topics.py
UMAP reduces 1536-dim embeddings → 10 dims, then HDBSCAN finds clusters.
Writes `cluster_id` to every row in `content` table. Saves `clusters_summary.json`.

```bash
cd analytics/
# Install deps (one-time)
pip3 install umap-learn hdbscan anthropic matplotlib

# Run clustering (takes ~5-10 min for 48k rows)
python3 cluster_topics.py

# Options:
python3 cluster_topics.py --dry-run              # run clustering, no DB writes
python3 cluster_topics.py --min-cluster-size 50  # fewer, larger clusters
python3 cluster_topics.py --min-cluster-size 15  # more granular clusters
python3 cluster_topics.py --plot                 # also save cluster_plot.png (2D viz)
```

**Tuning HDBSCAN:**
- `--min-cluster-size 30` (default) — good for 48k rows; adjust based on cluster count
- If you get 200+ clusters → increase to 50-100
- If you get <20 clusters → decrease to 15-20
- Noise % > 30% → lower min-cluster-size or lower min-samples

**Outputs:**
- `content.cluster_id` updated in NeonDB
- `analytics/clusters_summary.json` — cluster sizes, brand distribution, sample texts

### Step 2 — label_clusters.py
Reads `clusters_summary.json`, calls OpenAI GPT-4o-mini to label each cluster.
Writes labels to `cluster_labels` table in NeonDB and back to the JSON.
Uses existing OPENAI_API_KEY — no new account needed.

```bash
# Run labelling (uses OPENAI_API_KEY from .env — already set)
python3 label_clusters.py

# Options:
python3 label_clusters.py --dry-run    # print labels only, no writes
python3 label_clusters.py --top 20     # only label top-20 clusters by size
python3 label_clusters.py --resume     # skip already-labelled clusters
```

**Cost:** ~$0.00015 per cluster (GPT-4o-mini). 100 clusters ≈ $0.015 total — essentially free.

**cluster_labels table schema:**
```sql
cluster_id  INT PRIMARY KEY
label       TEXT    -- "EV Range Anxiety Discussion"
description TEXT    -- one sentence explanation
category    TEXT    -- brand_launch | product_review | ev_discussion | ...
size        INT     -- number of rows in this cluster
labelled_at TIMESTAMPTZ
```

**Query after labelling:**
```sql
-- Show all clusters with labels
SELECT cl.label, cl.category, cl.size, cl.description
FROM cluster_labels cl
ORDER BY cl.size DESC;

-- Find all "ev_discussion" content
SELECT c.text, c.author, c.date
FROM content c
JOIN cluster_labels cl ON cl.cluster_id = c.cluster_id
WHERE cl.category = 'ev_discussion'
ORDER BY c.date DESC;

-- Brand X content by cluster topic
SELECT cl.label, COUNT(*) as cnt
FROM content c
JOIN cluster_labels cl ON cl.cluster_id = c.cluster_id
WHERE 'BE6e' = ANY(c.brand_mentions)
GROUP BY cl.label
ORDER BY cnt DESC;
```

---

## SECTION 10 — DEMO STORY

**Client pitch scenario:** Mahindra wants to know how the BE6e launch landed.

**What RadarOne.ai shows:**
1. SOV graph — BE6e captured 34% of EV conversation in Nov 2025
2. Narrative timeline — Pre-launch buzz → launch day spike → range anxiety discussion emerges → Mahindra responds
3. Sentiment chart — Overall positive but "charging infrastructure" cluster is 73% negative
4. Most cited concern — "home charging setup complexity" (genuine product concern, not FUD)
5. Who's negative — 3 specific YouTube channels driving negative content, their reach, their audience
6. Consumer voice — top comment themes from BE6e review videos
7. Competitor response — did Creta EV conversation spike when BE6e had problems?

**What RadarOne.ai shows:**
1. SOV graph — BE6e captured 34% of EV conversation in Nov 2025
2. Narrative timeline — Pre-launch buzz → launch day spike → range anxiety discussion emerges → Mahindra responds
3. Sentiment chart — Overall positive but "charging infrastructure" cluster is 73% negative
4. Most cited concern — "home charging setup complexity" (genuine product concern, not FUD)
5. Who's negative — 3 specific YouTube channels driving negative content, their reach, their audience
6. Consumer voice — top comment themes from BE6e review videos
7. Competitor response — did Creta EV conversation spike when BE6e had problems?

*This document is the source of truth. Always read before starting work on RadarOne.ai.*

---

## SECTION 11 — REPORTS: HOW THEY WORK (BUILT SCRIPTS)

### Overview
Two HTML report scripts live in `reports/`. Both output self-contained HTML files with
inline Plotly.js — no internet required to open them. All data is pulled live from NeonDB
at generation time. Rerun any time for fresh numbers.

```
reports/
├── generate_report.py     — Brand-level report
├── report_product.py      — Product/model-level report
└── output/                — Generated HTML files land here
```

---

### 11.1 — generate_report.py (Brand Intelligence Report)

**What it produces:** One HTML report per brand with 9 sections covering industry position,
competitive context, topic narrative, top content, and emerging discussions.

**Run:**
```bash
python3 reports/generate_report.py                           # industry-wide
python3 reports/generate_report.py --brand Mahindra          # single brand focus
python3 reports/generate_report.py --brand Tata --days 180   # custom lookback
python3 reports/generate_report.py --brand Mahindra,Tata     # compare multiple
python3 reports/generate_report.py --list-brands             # show valid brand names
```

**Sections generated:**

| Section | Chart type | Data source | What it answers |
|---|---|---|---|
| Industry SOV Bar | Horizontal bar | `content` table, unnest `brand_mentions`, OEM-mapped | Who dominates the market by mention count? |
| Monthly SOV Trend | Multi-line | Same + DATE_TRUNC('month') | Who is gaining / losing SOV over time? |
| Twitter vs YouTube Split | Grouped/stacked bar | Same, filtered by `source` column | Where is each brand discussed — social vs video? |
| Competitive Co-occurrence | Horizontal bar | `brand_mentions` WHERE focus brand in array, count other brands | Which brands appear alongside the focus brand most often? |
| Topic Narrative Timeline | Stacked bar by month | `content` JOIN `cluster_labels` on `cluster_id` | What type of content peaked when (launch/review/complaint)? |
| Category Donut | Pie/donut | Same aggregate | What % of content is reviews vs launches vs complaints? |
| Top Content Cards | HTML | `content` ORDER BY likes/views DESC | What are the most viral tweets and most-viewed videos? |
| Channel Coverage Heatmap | Heatmap | `content` WHERE source=youtube_video, grouped by author × brand | Which YouTube channels cover which brands? |
| Emerging Topics | Horizontal bar | `cluster_labels` JOIN recent/prior period item counts | Which discussion clusters grew most this month vs last? |

**Critical design decision — SOV is always industry-wide:**
SOV (`fetch_sov_raw`) never filters rows by brand. It unnests ALL brand_mentions from ALL
content and counts each brand across the full dataset. If you filter rows by brand first,
then count brand_mentions in those rows, the focus brand inflates to 40-50% because every
filtered row will contain it. Fix: brand filter only applies to content/narrative/channel
sections; SOV sections are always market-wide. The focus brand is just highlighted in color.

**Co-occurrence (not SOV):**
`fetch_cooccurrence()` IS brand-filtered — it only looks at rows mentioning the focus brand,
then counts what other brands appear. This correctly answers "when Mahindra is mentioned,
what other brands co-appear?" and shows true competitive context.

**brand_aliases() function:**
Returns OEM name + all model names for that OEM (e.g. Mahindra → ["Mahindra", "XUV700",
"Thar", "BE6e", "Scorpio", ...]). Used as the DB filter for all brand-specific sections.

**Output:** `reports/output/report_{brand}_{YYYYMMDD}.html`

---

### 11.2 — report_product.py (Product Intelligence Report)

**What it produces:** One HTML report per brand showing its product portfolio breakdown —
which models get discussed, what type of discussion, which have complaint issues, and how
they compare vs competitors in their segment.

**Run:**
```bash
python3 reports/report_product.py --brand Mahindra           # default 365 days
python3 reports/report_product.py --brand Tata --days 180
python3 reports/report_product.py --brand Hyundai
python3 reports/report_product.py --list-brands              # Honda, Hyundai, Kia, MG, Mahindra, Maruti, Tata, Toyota
```

**Sections generated:**

| Section | Chart type | Data source | What it answers |
|---|---|---|---|
| Model Portfolio SOV | Horizontal bar (shaded by intensity) | `content`, unnest `brand_mentions`, filter by model alias tokens | Which Mahindra model gets discussed most? (XUV700 vs Thar vs BE6e) |
| Monthly Mention Trend | Multi-line | Same + DATE_TRUNC month | Which model is growing vs declining in discussion? |
| Category Mix per Model | Stacked bar | `content` JOIN `cluster_labels`, filter by model alias tokens | Is BE6e mostly `ev_discussion`? Is Thar mostly `brand_launch`? |
| Complaint Rate Ranking | Horizontal bar (green→red) | Derived from category mix | Which model has the highest % complaint/safety/service content? |
| Top Complaint Topics | HTML cards per model | `cluster_labels.label` WHERE category IN complaint set | What specific issues are being raised about each model? |
| Top Positive Topics | HTML cards per model | `cluster_labels.label` WHERE category = `product_review` | What do reviewers praise about each model? |
| Segment Comparisons | 4 mini horizontal bars (2×2 grid) | `product_catalog.competitors` → expanded to alias tokens → mention counts | How does XUV700 rank vs Fortuner, Hyryder in its segment? |
| Top Content per Model | HTML cards (tweets + videos) | `content` ORDER BY likes/views per model | Most liked tweets and most watched videos per model |

**Model alias grouping (BRAND_MODELS dict):**
`brand_mentions` in the DB contains raw tokens from `extract_brands()`. Multiple aliases can
exist for the same product (e.g. "Thar Roxx" and "Thar" both refer to the Thar platform).
`BRAND_MODELS` groups them: `("Thar", ["Thar Roxx", "Thar"])`. Queries use
`b = ANY($all_aliases)` to match all variants, then `a2c` dict maps each alias back to the
canonical model name for aggregation. This prevents double-counting.

**Complaint detection without sentiment (current state):**
`sentiment` column in `content` is empty — `sentiment_analysis.py` not yet run.
Complaint proxy: `cluster_labels.category` values `consumer_complaint`, `safety_recall`,
`dealership_service` are treated as negative signal. `product_review` = positive signal.
Once sentiment analysis runs, refine complaint detection to use `sentiment = 'negative'`
AND those cluster categories for much higher precision.

**Segment comparison logic:**
1. Query `product_catalog` for the model's `competitors TEXT[]` (e.g. `["Tata Nexon", "Maruti Brezza"]`)
2. Match competitor strings against all alias tokens across `BRAND_MODELS`
3. Combine focus model aliases + competitor aliases → query mention counts for all
4. Show as mini bar chart — focus model highlighted in brand color, competitors grey

**Supported brands:** Mahindra, Tata, Hyundai, Kia, Maruti, Toyota, Honda, MG
(Add new brand by adding entry to `BRAND_MODELS` dict in `report_product.py`)

**Output:** `reports/output/report_product_{brand}_{YYYYMMDD}.html`

---

### 11.3 — explore_clusters.py (Interactive Cluster Explorer)

**What it produces:** A single self-contained HTML file with an interactive bubble chart
of all 431 topic clusters. Click a bubble → see all items in that cluster with links.

**Run:**
```bash
cd analytics/
python3 explore_clusters.py           # generates cluster_explorer.html
python3 -m http.server 8080           # must serve over HTTP (not file://)
open http://localhost:8080/cluster_explorer.html
```

**Requires:** `analytics/clusters_summary.json` (from cluster_topics.py) +
`analytics/cluster_data/cluster_X.json` files (from build_cluster_files.py)

**Features:**
- X axis = median date of cluster, Y axis = random jitter, bubble size = cluster size
- Brand filter sidebar: click brand to highlight clusters mentioning that brand
- Date zoom: drag to zoom in on a time range (zooms axis only, does not refilter)
- Click bubble: shows 10 sample items instantly, then loads full item list from cluster JSON
- Items include clickable links: Twitter → `x.com/{author}/status/{source_id}`, YouTube → `youtube.com/watch?v={source_id}`
- Brand distribution sidebar shows % share bars for each brand in the cluster

---

### 11.4 — What's NOT yet available (requires future work)

| Feature | Blocker | When |
|---|---|---|
| Sentiment per item | 🟡 Running — `analytics/sentiment_analysis.py` (GPT-4o-mini, ~3-4 hrs) | Complete when done |
| "Most praised feature" chart | Needs sentiment + NER on item text | After sentiment |
| "Most hated aspect" chart | Needs sentiment + complaint cluster labelling | After sentiment |
| Consumer voice analysis | Run `fetch_comments.py` + embed_comments.py | Phase 1/2 pending |
| YouTube transcript analysis | Resume `fetch_transcripts.py` (rate limited) | Phase 1 pending |
| RAG chat ("What did PowerDrift say about...?") | Needs transcripts + rag_chat.py | After transcripts |
| News coverage reports | Build fetch_rss.py + scrape_news.py | Phase 1 pending |

---

## Section 12 — CX Live Monitoring (Twitter Only — Phase 1)

**Goal:** Detect brand mentions and track 137 known automotive accounts in near real-time on Twitter/X.
**Scope (current phase):** Twitter only. Finish Twitter monitoring end-to-end before adding other sources.

**Full requirements doc:** `analytics/cx_requirements.md` ← read before building any CX component

### 12.0 — Target Architecture (Full CX Intelligence Engine)

The current 2-script system (keyword monitor + account monitor) will evolve into a unified engine:

| Component | File | Status | What it does |
|---|---|---|---|
| Keyword monitor (basic) | `cx/cx_monitor.py` | ✅ Done | 8 keywords, 1 cookie per keyword |
| Account monitor | `cx/account_monitor.py` | ✅ Done | 137 accounts, fixed 30-min cycle |
| **Unified scheduler** | `cx/cx_scheduler.py` | ⬜ TO BUILD | Cookie pool + 100+ keywords + smart polling + replies + engagement |
| **Live pipeline** | `cx/cx_pipeline.py` | ⬜ TO BUILD | Continuous embed + sentiment for cx_live table |
| Keyword registry | `cx/keywords.json` | ⬜ TO BUILD | 108 keywords across 4 tiers, editable |

**New monitoring sources (full system):**
1. **108 keywords** across 4 tiers (Tier 1: every 1 min → Tier 4: every 30 min)
2. **137 accounts** with smart polling (high-activity: 15 min, medium: 60 min, low: 4 hrs)
3. **Reply tracking** on viral tweets (replies >= 20 OR likes >= 500) — 30 min for 24h, then 4h
4. **Engagement delta** snapshots at T+0, T+1h, T+4h, T+12h, T+24h, T+48h per tweet

**Cookie math:**
- Full system needs ~38 req/min → 8 cookies (80 req/min) is sufficient at 47% utilization
- Recommended: 16 cookies total (8 more) for safety buffer and future growth headroom

**New DB tables needed** (run before building scheduler):
```sql
CREATE TABLE cx_live (...);              -- real-time feed, all detected tweets
CREATE TABLE cx_engagement_snapshots (...); -- engagement over time per tweet
ALTER TABLE content ADD COLUMN parent_id TEXT; -- reply linking
```
See `analytics/cx_requirements.md` Section 4 for full SQL.

---

### 12.1 — Keyword Monitor ✅ DONE

**File:** `cx/cx_monitor.py`
**What it does:** Searches Twitter every 30s for any tweet mentioning a brand keyword. Up to 8 keywords simultaneously, each with its own dedicated cookie.

```bash
twitter/Sementic/venv/bin/python3 cx/cx_monitor.py \
  --keywords "tata sierra" "mahindra xuv700" "hyundai creta" "kia seltos" \
  --interval 30
```

Key design:
- Each keyword → own dedicated cookie (no sharing = no rate-limit conflicts)
- First poll: silently seeds existing tweets (no noise on startup)
- 404 = no results this poll → skip silently
- 429 = rate limited → wait 15 min, then resume
- Max 8 keywords with 8 cookies at 30s interval (only 20% of rate limit used)

---

### 12.2 — Account Timeline Monitor ✅ DONE

**File:** `cx/account_monitor.py`
**What it does:** Watches 137 known automotive journalists, influencers, and media outlets for new tweets. Only fetches NEW tweets since last run using `last_tweet_id`.

**Source:** `twitter/Sementic/accounts_v2.json` (137 accounts — handle, user_id, category, followers)
**State file:** `cx/state.json` — persists `last_tweet_id` per handle between runs

How it works:
```
Run 1: Fetch @autocarindiamag latest tweet → save last_tweet_id = "2028391234"
Run 2: Fetch tweets AFTER id=2028391234 → only new ones returned
       0 new → silent skip | 1+ new → print tweet card
```

Batching across 8 cookies:
```
137 accounts ÷ 8 cookies = ~17 accounts per cookie per cycle
All 8 batches run in parallel → results in ~30-60 seconds total
137 req / 30 min cycle = well under 150 req/15 min limit
```

Run modes:
```bash
python3 cx/account_monitor.py              # one-shot run
python3 cx/account_monitor.py --loop 30    # loop every 30 min
python3 cx/account_monitor.py --category Outlet        # only media outlets
python3 cx/account_monitor.py --min-followers 10000    # high-reach only
```

---

### 12.3 — Build Order & Status

| Step | File | Status |
|---|---|---|
| Keyword search monitor | `cx/cx_monitor.py` | ✅ Done |
| Multi-keyword parallel | `cx/cx_monitor.py` | ✅ Done |
| Cookie isolation + error handling | `cx/cx_monitor.py` | ✅ Done |
| Account timeline monitor | `cx/account_monitor.py` | ✅ Done |
| Persist tweets to NeonDB `cx_alerts` | both scripts | ⬜ After monitor |
| AI classifier (complaint/praise/neutral) | `cx/classify.py` | ⬜ After DB |
| Live dashboard | `cx/dashboard.py` | ⬜ After classifier |

---

### 12.4 — Cookie Budget (8 cookies = enough for everything)

| Use | Cookies | Interval | Rate limit % |
|---|---|---|---|
| cx_monitor.py — 8 keywords | 8 (dedicated) | 30s | 20% each |
| account_monitor.py — 137 accounts | 8 (shared, batched) | 30 min | ~12% each |

8 cookies is sufficient. Both scripts can run simultaneously without conflict.

---

## SECTION 13 — COST TRACKER (ALL AI + INFRA SPEND)

**Last updated:** 2026-03-02
Track every real-money expense here. Update after each run. Total at bottom.

---

### 13.1 — Infrastructure

| Service | Plan | Cost | Notes |
|---|---|---|---|
| **NeonDB** (PostgreSQL + pgvector) | **Launch** | **~$0.07/month** (Mar 2026, compute only so far) | Upgraded from free tier after hitting 0.5 GB limit mid-video upload (~3k videos were pending). Launch plan: usage-based — $0.35/GB-month storage + $0.20/GB-month instant restore + compute hours. Current billing: 0.63 compute hours = $0.07 this period. Storage charge not yet appearing — will grow as more data added. |

---

### 13.2 — OpenAI API Spend (to date)

| Script | Model | What it did | Tokens | Cost |
|---|---|---|---|---|
| `embed_tweets.py` | `text-embedding-3-small` ($0.02/1M) | 39,425 tweets embedded | ~2M tokens | **$0.04** |
| `embed_videos.py` | `text-embedding-3-small` ($0.02/1M) | 9,146 videos embedded | ~1.5M tokens | **$0.03** |
| `label_clusters.py` | `gpt-4o-mini` ($0.15/$0.60 per 1M in/out) | 431 clusters labelled (GPT assigned label + category + description per cluster) | ~65k tokens | **~$0.07** |
| `sentiment_analysis.py` | `gpt-4o-mini` ($0.15/$0.60 per 1M in/out) | 48,571 items scored — sentiment + score (-1.0 to +1.0), batch 30 items/call | ~5.8M in + ~1.5M out | **~$1.75** 🟡 RUNNING |

**Subtotal — OpenAI to date: ~$1.89**

---

### 13.3 — Total Spend To Date

| Category | Cost |
|---|---|
| NeonDB — Launch plan (Mar 2026, compute) | $0.07 |
| OpenAI embeddings | $0.07 |
| OpenAI cluster labelling | $0.07 |
| OpenAI sentiment analysis | ~$1.75 (in progress) |
| **TOTAL** | **~$1.96** |

---

### 13.4 — Projected Future Costs

| Task | Model | Estimate | When |
|---|---|---|---|
| Embed YouTube comments (~50k comments) | `text-embedding-3-small` | ~$0.05 | After `fetch_comments.py` runs |
| Embed YouTube transcripts (~3k videos × 3k tokens avg) | `text-embedding-3-small` | ~$0.18 | After transcripts collected |
| Embed news articles (~10k articles) | `text-embedding-3-small` | ~$0.05 | After news scrapers built |
| Re-cluster after new data added | Free (local UMAP/HDBSCAN) | $0.00 | After each new data source |
| Re-label new clusters (~50 new) | `gpt-4o-mini` | ~$0.01 | After re-cluster |
| Re-score sentiment for new items | `gpt-4o-mini` | ~$0.20/10k items | After each new data batch |
| NER extraction on full dataset (optional) | `claude-haiku-4-5` | ~$5–15 | Phase 4 if needed |
| RAG queries (ongoing usage) | `gpt-4o-mini` | ~$0.001/query | Phase 5 demo |

**Projected total to reach full demo:** **~$4–6**

---

### 13.5 — Cost Notes

- **OpenAI pricing used** (as of 2026-03):
  - `text-embedding-3-small`: $0.02 per 1M tokens
  - `gpt-4o-mini` input: $0.15 per 1M tokens
  - `gpt-4o-mini` output: $0.60 per 1M tokens
- All scripts use `OPENAI_API_KEY` from `.env`
- Resumability: all scripts skip already-processed rows — safe to interrupt without wasting spend
- NeonDB is on **Launch plan** (usage-based, no fixed monthly fee)
  - Storage: $0.35/GB-month — embeddings alone ~300 MB, will grow with transcripts + comments
  - Compute: billed per compute-hour (serverless, scales to zero after 5 min idle)
  - Expected monthly NeonDB cost at full scale: ~$1–3/month

---

## SECTION 14 — TWITTER REPLY FETCHING

**Full analysis report:** `analytics/reply_analysis_report.md` ← read this before building

### 14.1 — What We Found (2026-03-02 analysis)

DB has `metadata->>'replies'` (reply count) stored for all 32,837 original tweets.
No need to guess thresholds — filter directly on stored reply count.

**Reply distribution in DB:**
```
reply_count >= 1  : 16,232 tweets (49%)
reply_count >= 5  :  6,263 tweets (19%)  ← fetch threshold
reply_count >= 10 :  3,846 tweets (12%)
reply_count >= 50 :  1,210 tweets  (4%)
reply_count >= 100:    681 tweets  (2%)
```

**Key insight:** High-reply accounts are NOT the corporate OEM handles — they're individual CEOs:
- @anandmahindra — avg **187.8 replies/tweet** (601 tweets, 100% have replies)
- @bhash (OLA CEO) — avg **452.1 replies/tweet** (154 tweets, 100% have replies)
- Corporate handles (@TataMotors_Cars, @HyundaiIndia) avg only 3–6 replies/tweet

### 14.2 — Account Tiers for fetch_replies.py

**Tier 1 — Fetch ALL tweets (every tweet has discussion):**
`@anandmahindra`, `@bhash`, `@TataMotors_Cars`, `@Mahindra_Auto`, `@MotorOctane`

**Tier 2 — Fetch tweets with reply_count >= 5:**
OEM: `@HondaCarIndia`, `@volkswagenindia`, `@KiaInd`, `@MGMotorIn`, `@HyundaiIndia`, `@SkodaIndia`, `@Maruti_Corp`, `@Toyota_India`
Media: `@BunnyPunia`, `@hormazdsorabjee`, `@SirishChandran`, `@sidpatankar`
Govt: `@nitin_gadkari` (road/EV policy)
YouTube: `@Ganikgagan`, `@FasBeam`, `@ashishmasih1`

**Tier 3 — Fetch tweets with reply_count >= 20 only:**
`@MotorBeam`, `@carandbike`, `@rushlane`, `@amitabhk87`, `@PiyushGoyal`, `@NHAI_Official`

**Skip (avg replies < 1 — pure broadcast):**
`@autocarindiamag`, `@ETAuto`, `@CarWale`, `@CarDekho`, `@91wheels`, `@Zigwheels`, `@autocarpro`

### 14.3 — Estimated Output

| Tier | Target tweets | Replies collected |
|---|---|---|
| Tier 1 | ~1,400 | ~28,000 |
| Tier 2 | ~1,000 | ~15,000 |
| Tier 3 | ~300 | ~3,000 |
| After quality filter | — | **~25,000–35,000** |

### 14.4 — Script to Build: fetch_replies.py

```
File:    twitter/Sementic/fetch_replies.py
Method:  twikit client.search_tweet(f"conversation_id:{tweet_id}", product='Latest', count=20)
Filter:  keep replies with len(text) > 25 chars
Store:   source='twitter_reply', parent_id=source_id (NEW column needed)
DB migration: ALTER TABLE content ADD COLUMN IF NOT EXISTS parent_id TEXT;
Resume:  skip tweet_ids already in DB as parent_id
Runtime: ~2–3 hours (8 cookies parallel, 0.5s sleep per tweet)
```

### 14.5 — When to Build

**AFTER** `sentiment_analysis.py` completes. Then:
1. Run `fetch_replies.py` → collects ~30k replies
2. Run `embed_tweets.py` on new source='twitter_reply' rows
3. Re-run `cluster_topics.py` (adds replies to existing clusters or forms new ones)
4. Re-run `sentiment_analysis.py --source twitter_reply` (only new rows)

**Status:** ⬜ NOT STARTED — waiting for sentiment_analysis.py to finish
