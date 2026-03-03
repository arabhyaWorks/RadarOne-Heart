# RadarOne.ai — Full Technical Review Document
**Prepared:** 2026-03-02
**Purpose:** Complete technical review for senior developer critique.
Covers current state, architecture, full keyword lists, cookie budget, DB schema,
implementation plan, and open questions. Meant to answer: "Are we doing this right?
What's good, what's risky, what can be better?"

---

## TABLE OF CONTENTS

1. [Project Goal](#1-project-goal)
2. [What We Have Built (Current State)](#2-what-we-have-built)
3. [Data Stack Overview](#3-data-stack-overview)
4. [Database — NeonDB Schema (Existing)](#4-database--neondb-schema-existing)
5. [CX Monitoring — Current Architecture & Its Problem](#5-cx-monitoring--current-architecture--its-problem)
6. [CX Engine — New Architecture (Planned)](#6-cx-engine--new-architecture-planned)
7. [Monitoring Source 1: Keyword Search (Full List)](#7-monitoring-source-1-keyword-search-full-list)
8. [Monitoring Source 2: Account Timeline (137 Accounts)](#8-monitoring-source-2-account-timeline-137-accounts)
9. [Monitoring Source 3: Reply Tracking on Viral Tweets](#9-monitoring-source-3-reply-tracking-on-viral-tweets)
10. [Monitoring Source 4: Engagement Delta Tracking](#10-monitoring-source-4-engagement-delta-tracking)
11. [Cookie Budget — Full Math](#11-cookie-budget--full-math)
12. [New DB Tables to Create](#12-new-db-tables-to-create)
13. [Build Plan & Sequence](#13-build-plan--sequence)
14. [Cost Tracker](#14-cost-tracker)
15. [Open Questions / Areas for Critique](#15-open-questions--areas-for-critique)
16. [File Tree](#16-file-tree)

---

## 1. Project Goal

RadarOne.ai is an **AI-powered brand intelligence platform for the Indian automobile sector**.

**Target clients:** Indian car OEMs (Tata, Mahindra, Hyundai, Kia, Maruti, etc.) and auto
media agencies who want to know:
- What are people saying about my brand RIGHT NOW?
- Is this a trend or a one-off spike?
- What's the sentiment — brand-level and per product model?
- How am I doing vs competitors?
- Who are the key influencers driving the narrative?

**Two products being built in parallel:**

### Product A — Historical Intelligence (retrospective, batch)
- 48,571 items already in DB (39,425 tweets + 9,146 YouTube videos)
- Data range: Jan 2025–Mar 2026
- Topic clustering (UMAP + HDBSCAN): 431 clusters discovered
- Sentiment (GPT-4o-mini): ~14.9% done, running now
- Reports already built: Brand SOV, trend, narrative timeline, product model comparison
- Planned: Sentiment timeline, channel analysis, RAG chat

### Product B — Real-Time CX Intelligence (live 24/7 monitor)
- Detect new brand mentions within 1–30 min of being posted
- Track how tweets go viral (engagement delta)
- Monitor replies on high-engagement tweets
- Feed new content into the same embedding + sentiment pipeline continuously

**This document is primarily about Product B (the real-time CX engine) and its architecture.**

---

## 2. What We Have Built

### Fully Done ✅

| Component | What it is | Notes |
|---|---|---|
| `twitter/Sementic/fetch_all_tweets.py` | Timeline scroll for 137 accounts back to Jan 2025 | 39,425 tweets collected |
| `Youtube/fetch_videos.py` | Fetch 9,246 YouTube video titles + descriptions | 101 channels |
| `Youtube/enrich_videos.py` | Fill nulls (upload_date, likes, comment_count, tags) | 7,978 enriched |
| `embeddings/embed_tweets.py` | OpenAI text-embedding-3-small → NeonDB | $0.04 cost |
| `embeddings/embed_videos.py` | Same embedding pipeline for videos | $0.03 cost |
| `embeddings/brands_config.py` | Shared config — 120+ brand/model names | Single source of truth |
| `analytics/cluster_topics.py` | UMAP + HDBSCAN → assigns cluster_id to all 48k rows | 431 clusters |
| `analytics/label_clusters.py` | GPT-4o-mini labels each cluster | "EV range anxiety", "dealership complaint" etc. |
| `analytics/sentiment_analysis.py` | GPT-4o-mini batch sentiment scoring | Currently running, ~14.9% done |
| `reports/generate_report.py` | Brand-level HTML report | SOV, trend, narrative, channels |
| `reports/report_product.py` | Product/model-level HTML report | Model SOV, complaint ranking, segment compare |
| `reports/explore_clusters.py` | Interactive cluster bubble explorer | Brand filter, date zoom |
| `cx/cx_monitor.py` | Real-time keyword search monitor | 1 cookie per keyword, max 8 simultaneous |
| `cx/account_monitor.py` | 137 account timeline watcher | Fixed 30-min cycle, 8 cookies |
| `embeddings/product_catalog` table | 90+ models, 18 brands, segment/price/NCAP | Lookup table for reports |

### In Progress 🟡

| Component | Status |
|---|---|
| `analytics/sentiment_analysis.py` | Running (PID 6977). 7,230/48,571 done (14.9%) |
| YouTube transcripts | Script built, rate-limited. Retry later. |

### Planned, Not Started ⬜

| Component | When |
|---|---|
| `cx/cx_scheduler.py` | After sentiment finishes |
| `cx/cx_pipeline.py` | After scheduler stable |
| `cx/keywords.json` | Before scheduler |
| News RSS scraper | Parallel track |
| News website scraper | Parallel track |
| YouTube comments | Run `fetch_comments.py` (script exists) |
| `reports/report_sentiment.py` | After sentiment scoring done |
| RAG chat interface | After transcripts |
| Streamlit demo UI | Final step |

---

## 3. Data Stack Overview

```
DATA SOURCES                      PROCESSING                     STORAGE + ANALYSIS
──────────────                    ──────────                     ──────────────────

Twitter (twikit)                  text-embedding-3-small         NeonDB (PostgreSQL + pgvector)
 - 137 known accounts         →   (1536-dim vectors)         →   content table (48,571 rows)
 - keyword search (CX)            OpenAI $0.02/1M tokens         cx_live table (new, planned)
 - account timelines (CX)
                                  UMAP + HDBSCAN                 cluster_labels table
YouTube (yt-dlp)              →   topic clustering           →   431 clusters discovered
 - 101 channels                   scikit-learn, umap-learn
 - titles + descriptions
 - transcripts (pending)          GPT-4o-mini                    sentiment / sentiment_score
 - comments (pending)         →   batch sentiment scoring    →   columns in content table
                                  30 items/call, $0.01/1k
News RSS + websites
 - 15+ sources (planned)          extract_brands()               brand_mentions TEXT[]
                                  regex on brand list        →   column in content table
                                  brands_config.py               + GIN index for fast filter

CX live monitor (planned)     →   same embed + sentiment     →   cx_live table
 - 170+ keywords                  pipeline runs every            cx_engagement_snapshots
 - 137 account timelines          5 min (embed) /
 - reply tracking                 30 min (sentiment)
 - engagement snapshots
```

**Key architectural decision:** Everything goes into vectors. No keyword filtering at ingest.
Semantic similarity clusters content → no need to predefine topics. Topics emerge from data.

---

## 4. Database — NeonDB Schema (Existing)

**Provider:** NeonDB (neon.tech) — managed Postgres + pgvector
**Region:** ap-southeast-1 (Singapore — closest to India for latency)
**Plan:** Launch plan (paid, $0.07 billed so far)
**pgvector:** Enabled — ivfflat index for ANN vector search

```sql
-- Main content table (48,571 rows as of 2026-03-02)
CREATE TABLE content (
    id              BIGSERIAL PRIMARY KEY,
    source          TEXT NOT NULL,
    -- Values: 'twitter' | 'youtube_title' | 'youtube_transcript'
    --         'youtube_comment' | 'news_rss' | 'news_article'
    source_id       TEXT NOT NULL,          -- tweet_id, video_id, article_id
    chunk_index     INT DEFAULT 0,          -- for chunked long content
    text            TEXT NOT NULL,
    embedding       vector(1536),           -- text-embedding-3-small
    date            TIMESTAMPTZ,
    author          TEXT,                   -- handle or channel name
    lang            TEXT,
    likes           INT,
    views           INT,
    is_retweet      BOOLEAN DEFAULT false,
    is_reply        BOOLEAN DEFAULT false,
    cluster_id      INT,                    -- filled by cluster_topics.py
    sentiment       TEXT,                   -- 'positive' | 'negative' | 'neutral'
    sentiment_score FLOAT,                  -- -1.0 to +1.0
    brand_mentions  TEXT[],                 -- ['Mahindra', 'XUV700']
    metadata        JSONB,                  -- tweets: {replies, retweets, hashtags, author_followers}
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    parent_id       TEXT,                   -- planned: link reply → original tweet
    UNIQUE (source, source_id, chunk_index)
);

-- Indexes
CREATE INDEX ON content USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
CREATE INDEX ON content (source, date, author);
CREATE INDEX ON content USING gin (brand_mentions);

-- Cluster labels (filled by label_clusters.py)
CREATE TABLE cluster_labels (
    cluster_id   INT PRIMARY KEY,
    label        TEXT,
    description  TEXT,
    size         INT,
    avg_likes    FLOAT,
    sample_texts TEXT[]
);

-- Product catalog (for reports)
CREATE TABLE product_catalog (
    brand       TEXT,
    model       TEXT,
    segment     TEXT,     -- 'compact SUV' | 'midsize sedan' | etc.
    price_range TEXT,     -- '₹8–14L'
    competitors TEXT[],
    ncap_rating TEXT,
    launch_year INT,
    PRIMARY KEY (brand, model)
);
```

**Current data stats:**
- Total rows: 48,571
  - Twitter: 39,425 (32,837 original + 6,249 retweets + 339 replies from our accounts)
  - YouTube: 9,146 (titles + descriptions)
- Sentiment done: ~7,230 / 48,571 (14.9%) — running
- Clusters: 431 clusters found, all labelled
- Brand mentions: tagged at ingest via brands_config.py (120+ brands/models)

---

## 5. CX Monitoring — Current Architecture & Its Problem

### What we have today

**Script 1: `cx/cx_monitor.py`**
- Keyword search on Twitter in real-time
- Each keyword gets ONE dedicated cookie, runs in asyncio coroutine
- Polls every 30s per keyword, prints new tweets to terminal (color-coded)
- Deduplication: in-memory `seen_ids` set (cleared on restart)
- Error handling: 429 → sleep 15 min, 404 → skip
- **Critical limitation:** `len(keywords) > len(cookies)` → hard exit
  With 8 cookies, MAX 8 simultaneous keywords

**Script 2: `cx/account_monitor.py`**
- Watches 137 accounts for new tweets
- Splits 137 accounts across 8 cookies (~17 accounts/cookie), runs in parallel
- Each cycle: get latest 5 tweets per account → compare vs `state.json` → print new ones
- State: `cx/state.json` — persists `{handle: last_tweet_id}` across restarts
- Fixed 30-min cycle for ALL 137 accounts regardless of how active they are

### Current problems

| Problem | Impact |
|---|---|
| 1 cookie per keyword in cx_monitor.py | Hard cap of 8 keywords with 8 cookies |
| No DB writes in either script | All detections are print-only — nothing stored |
| Fixed 30-min cycle for all accounts | @rushlane posts 15x/day — 30-min cycle misses nothing but wastes quota; @GlobalNCAP posts once/week — polling every 30 min wastes 1,000 calls/month for nothing |
| Only last 5 tweets per account | count=5 is sufficient now but misses burst spikes |
| No reply tracking | Consumer replies to viral tweets are the highest-quality signal we can get |
| No engagement tracking | A tweet at T+0 has 50 likes; at T+4h it has 50,000 — we'd miss this |
| No continuous embed/sentiment | Even if we stored detections, nothing runs pipeline on cx_live data |

---

## 6. CX Engine — New Architecture (Planned)

### Design: Shared Cookie Pool + Priority Queue Scheduler

**Core insight:** The "1 cookie per keyword" model is wrong. The right model is:
> N tasks compete for M cookies. A central scheduler assigns tasks to cookies, enforcing per-cookie rate limits.

```
                   ┌────────────────────────────────┐
                   │        PRIORITY QUEUE           │
                   │  [(next_due_at, task), ...]     │
                   │  sorted by next_due_at (heapq)  │
                   └───────────────┬────────────────┘
                                   │ pop tasks due now
                                   ▼
                   ┌────────────────────────────────┐
                   │          SCHEDULER LOOP         │
                   │  (asyncio, runs every 0.1s)     │
                   │  assign task → least-loaded     │
                   │  cookie that has budget         │
                   └───┬────────────────────────────┘
                       │
         ┌─────────────┴──────────────────────────┐
         ▼             ▼             ▼             ▼
    Cookie 1       Cookie 2       Cookie 3  ...  Cookie 8
    (twikit        (twikit        (twikit         (twikit
     Client)        Client)        Client)         Client)
    req_count       req_count      ...
    window_reset    window_reset
         │
         ▼
   Execute task:
   KeywordTask | AccountTask | ReplyTask | EngagementTask
         │
         ▼
   Results → cx_live table + engagement_snapshots
         │
         ▼
   cx_pipeline.py (separate process):
   every 5 min  → embed new cx_live rows
   every 30 min → sentiment score new cx_live rows
   every 4 hrs  → assign cluster_id to new rows
```

### CookieWorker (rate limit enforcement)

```python
class CookieWorker:
    max_req_per_window = 150     # Twitter's limit: 150 req / 15 min per cookie
    window_seconds = 900         # 15 minutes

    def can_execute(self) -> bool:
        if time.time() > self.window_reset_at:
            self.req_count = 0
            self.window_reset_at = time.time() + self.window_seconds
        return self.req_count < self.max_req_per_window

    async def execute(self, task) -> Result:
        self.req_count += 1
        return await task.run(self.client)
```

### Four Task Types

```python
# 1. KeywordTask — search for keyword, get newest tweets
KeywordTask(
    keyword="XUV700",
    tier=1,
    interval_sec=60,       # re-run every 60 seconds
    last_seen_id=None      # persisted in keywords.json
)
# → client.search_tweet(keyword, product='Latest', count=20)
# → diff against last_seen_id
# → new tweets → cx_live table

# 2. AccountTask — fetch timeline for one account
AccountTask(
    handle="TataMotors_Cars",
    user_id="12345",
    interval_sec=3600,     # poll every 60 min (medium-activity account)
    last_seen_id=None
)
# → client.get_user_by_id(user_id) → user.get_tweets(count=20)  ← 20, not 5
# → NEW tweets (id > last_seen_id): write to cx_live, check viral threshold
# → ALL 20 returned tweets: write engagement snapshot (FREE — see Section 10)

# 3. ReplyTask — fetch replies to a viral tweet
ReplyTask(
    tweet_id="1234567890",
    watch_until=<72h from detection>,
    schedule=[30min × 48, 4hr × 12]
)
# → client.search_tweet(f"conversation_id:{tweet_id}", product='Latest', count=20)
# → filter len(text) > 25 chars
# → cx_live with source_type='reply', parent_tweet_id set

# 4. EngagementTask — snapshot engagement for keyword-discovered tweet
EngagementTask(
    tweet_id="1234567890",
    snapshot_num=1,        # 0=T+0, 1=T+1h, 2=T+4h, 3=T+12h, 4=T+24h, 5=T+48h
    scheduled_at=<time>
)
# → client.get_tweet_by_id(tweet_id)  ← fetches current likes/retweets/replies/views
# → INSERT INTO cx_engagement_snapshots
```

### State persistence: `cx/scheduler_state.json`

```json
{
  "keywords": {
    "XUV700": {"last_seen_id": "1884234567890", "next_due_at": 1740985600},
    "Sierra": {"last_seen_id": null, "next_due_at": 1740985660}
  },
  "accounts": {
    "TataMotors_Cars": {"last_seen_id": "1884234111", "next_due_at": 1740989200},
    "bhash": {"last_seen_id": "1884111222", "next_due_at": 1740985900}
  },
  "reply_watch": [
    {"tweet_id": "1884000001", "watch_until": 1741072000, "last_seen_id": null}
  ],
  "engagement_queue": [
    {"tweet_id": "1884000002", "snapshot_num": 2, "scheduled_at": 1740987600}
  ]
}
```

### Continuous pipeline: `cx/cx_pipeline.py`

Runs as a separate process alongside the scheduler.

```python
# Loop A — embed (every 5 min)
SELECT id, text FROM cx_live WHERE embedding IS NULL ORDER BY detected_at LIMIT 500
→ OpenAI text-embedding-3-small (batch)
→ extract_brands() for brand_mentions
→ UPDATE cx_live SET embedding = $1, brand_mentions = $2 WHERE id = $3

# Loop B — sentiment (every 30 min)
SELECT id, text FROM cx_live WHERE sentiment IS NULL AND embedding IS NOT NULL LIMIT 300
→ GPT-4o-mini batch (30 items/call) — same as analytics/sentiment_analysis.py
→ UPDATE cx_live SET sentiment = $1, sentiment_score = $2 WHERE id = $3

# Loop C — cluster assignment (every 4 hours)
SELECT id, embedding FROM cx_live WHERE cluster_id IS NULL AND embedding IS NOT NULL
→ SELECT cluster_id FROM cluster_labels ORDER BY embedding <=> $1 LIMIT 1
→ UPDATE cx_live SET cluster_id = $1 WHERE id = $2
```

---

## 7. Monitoring Source 1: Keyword Search (Full List)

### How Twitter search works (critical context for the list below)

Twitter search is **substring match**, not exact phrase. Searching `Sierra` finds any tweet
containing the word, written as "Tata Sierra", "sierra price", "#TataSierra", etc.

So we use the **shortest unique model name** — we do NOT need "Tata Sierra" AND "Sierra".
"Sierra" alone catches everything.

**Exception — ambiguous words** (common English words that happen to be car model names):
| Ambiguous word | Keyword to use | Why |
|---|---|---|
| City | `Honda City` | "city" = any city |
| Safari | `Tata Safari` | safari trips, Africa |
| Swift | `Maruti Swift` | Taylor Swift, swift bird |
| Jazz | `Honda Jazz` | Jazz music |
| Carnival | `Kia Carnival` | Carnival events |
| Sonet | `Sonet` | unique enough, keep single word |
| Glanza | `Glanza` | unique, keep as-is |

---

### Keyword count summary (updated)

| Tier | Sub-group | Count | Poll interval | Req/min |
|---|---|---|---|---|
| Tier 1 | Core high-buzz models | 25 | 60 sec | 25.0 |
| Tier 2A | Brand names + remaining models | 70 | 5 min | 14.0 |
| Tier 2B | Spelling variants of Tier 1 | 18 | 5 min | 3.6 |
| Tier 2C | CX complaint vocabulary | 35 | 5 min | 7.0 |
| Tier 2D | Variant / trim codes | 20 | 5 min | 4.0 |
| Tier 3 | OEM + media handles | 85 | 15 min | 5.7 |
| Tier 3+ | Dealer group handles | 55 | 15 min | 3.7 |
| Tier 4 | Generic industry terms | 28 | 30 min | 0.9 |
| Tier 4+ | Generic complaint + recall | 22 | 30 min | 0.7 |
| **Total** | | **358** | | **64.6** |

---

### Tier 1 — 25 keywords — poll every 60 seconds

High-discussion, actively launched or launching models. Every minute because:
- A viral tweet can get 1,000 replies in <30 min
- We need to catch it early enough to track the arc

```
XUV700        Thar          BE6e          Creta EV      Nexon EV
Seltos        Syros         Thar Roxx     XUV 3XO       Punch EV
Scorpio N     XEV 9e        Curvv EV      Harrier EV    Ioniq 5
Windsor EV    Grand Vitara  Sierra        XUV 7XO       BE 6e
Kylaq         Kushaq        BYD Atto 3    EV6           Nexon
```

Notes:
- `Sierra` = Tata Sierra (upcoming EV, high pre-launch buzz)
- `XUV 7XO` = new Mahindra 3-row electric, active launch period
- `XEV 9e` = Mahindra flagship electric, active launch
- `BE 6e` and `BE6e` both included — users write it both ways

---

### Tier 2A — 70 keywords — Brand names + remaining models — poll every 5 minutes

Brand names + remaining models. Less active than Tier 1 but still important.

**Brand names (13):**
```
Tata Motors         Hyundai India       Kia India           Maruti Suzuki
Toyota India        Honda Cars India    MG Motor India      Volkswagen India
Skoda India         OLA Electric        Mahindra Electric   Ather Energy
BYD India
```

**Mahindra models (6):**
```
XUV400    XUV300    Bolero    Alturas    Scorpio Classic    Marazzo
```

**Tata models (7):**
```
Tata Safari    Harrier    Punch    Altroz    Tiago    Curvv    Tigor
```

**Hyundai models (8):**
```
Venue    Alcazar    Exter    Verna    i20    Tucson    Ioniq 6    (Creta in Tier 1)
```

**Kia models (4):**
```
Carens    Kia Carnival    Sonet    (Seltos, Syros in Tier 1)
```

**Maruti models (8):**
```
Brezza    Maruti Swift    Baleno    Fronx    Jimny    Ertiga    Wagon R    Dzire    Invicto
```

**Toyota models (4):**
```
Fortuner    Innova    Hyryder    Taisor
```

**Honda models (6):**
```
Glanza    Honda City    Honda Jazz    Amaze    Elevate    City eHEV
```

**Skoda/VW models (3):**
```
Virtus    Taigun    Tiguan
```

**MG models (4):**
```
Hector Plus    ZS EV    Astor    Comet EV    MG Windsor
```

**Other OEMs (6):**
```
Jeep Compass    Jeep Meridian    Renault Kiger    Renault Kwid
Nissan Magnite  BYD Seal         Citroen Basalt
```

**Two-wheelers / EVs (4):**
```
Ola S1 Pro    iQube    Ather 450X    Royal Enfield Guerrilla
```

---

### Tier 2B — 18 keywords — Spelling variants of Tier 1 — poll every 5 minutes

Twitter users omit spaces, swap digit 0 for letter O, or drop suffixes. The canonical
Tier 1 keyword is polled every 60s; variants polled every 5 min are sufficient.

```
XUV7OO (O not 0)  XUV 700       Xuv700
ScorpioN          Scorpio-N
NexonEV           Nexon ev
CretaEV           Creta ev      Creta-EV
HarrierEV         Harrier ev
CurvvEV
BE6               XEV9e         XEV9
Thar roxx         Tharroxx
```

---

### Tier 2C — 35 keywords — CX Complaint Vocabulary — poll every 5 minutes

**Why this matters:** Most complaint tweets do NOT name the brand/model. Someone tweeting
"my airbag light came on 3 days after delivery, dealer says normal" won't mention the model.
These terms surface multi-brand systemic issues for clustering.

**Noise level:** Low — these terms are sufficiently auto-specific.

Service & dealership:
```
"panel gap"        "paint peel"          "steering pulls"      "brake noise"
"airbag light"     "engine check light"  "job card"            "service advisor"
"warranty denied"  "extended warranty"   "spare parts delay"   "parts not available"
```
Mechanical (auto-specific enough):
```
DCT    AMT    CVT    "clutch judder"    "gearbox noise"    "turbo lag"
"DPF regeneration"  "EPC light"
```
EV-specific:
```
"range drop"               "battery warranty"         "charging error"
"BMS fault"                "fast charging not working" "regen braking"
"SOC drop"                 "charger not working"      "V2L not working"
```
Delivery & pricing:
```
"waiting period"    "delivery delay"      "on-road price"
"dealer markup"     "insurance forced"    "accessories forced"    "allocation issue"
```

---

### Tier 2D — 20 keywords — Variant/Trim codes — poll every 5 minutes

Buyers and owners discuss specific trims, not just model names. Trim-level discourse
reveals which variants are controversial (AX7L buyers vs MX5 buyers, etc.).

```
AX7L        MX5         MX9
"N Line"    "GT Line"   "X Line"
"Dark Edition"   "Kaziranga"   "Fearless"   "Adventure edition"
"GR Sport"
"Sportline"  "Monte Carlo"
"HTX+"   "SX O"   "SX(O)"
ZXi          "ZXi Plus"
"Gold edition"   "Gravity edition"
```

---

### Tier 3 — ~85 Twitter handles — OEM + Media — poll every 15 minutes

**Why handles as keywords?** This catches tweets that TAG these accounts.
E.g., "@TataMotors my car has been at the service center for 3 weeks and no one is helping!"
This is NOT a timeline tweet from Tata Motors — it's a consumer complaint *at* them.
This source captures public complaints, questions, and brand callouts.

Different from account_monitor (which watches what these accounts TWEET), Tier 3 watches
what OTHER people TWEET *at* them.

**OEM + Brand handles (34):**
```
@TataMotors         @TataMotors_Cars    @TataCompanies      @TataNexon
@tatapunch          @MahindraAuto       @Mahindra_Auto      @anandmahindra
@MahindraElectric   @KiaInd             @HyundaiIndia       @Maruti_Corp
@MarutiSuzukiIndia  @Toyota_India       @ToyotaKirloskar    @HondaCarIndia
@MGMotorIn          @SkodaIndia         @volkswagenindia    @bhash
@OlaElectric        @AtherEnergy        @AtherHQ            @RoyalEnfield
@HeroMotoCorp       @TVSMotorCo         @BajajAuto          @GlobalNCAP
@nitin_gadkari      @NHAI_Official      @PiyushGoyal        @MORTHIndia
@siamindia          @FADA_India
```

**High-engagement media / journalist handles (34):**
```
@MotorOctane        @MotorBeam          @PowerDrift         @carandbike
@autocarindiamag    @rushlane           @odmag              @hormazdsorabjee
@sidpatankar        @SirishChandran     @BunnyPunia         @CyrusDhabhar
@Ganikgagan         @ashishmasih1       @FasBeam            @evoIndia
@91wheels           @CarWale            @CarDekho           @BikeWale
@V3Cars             @drivespark         @Zigwheels          @carblogindia
@amitabhk87         @manukumarjain      @GoenkaPk           @ParthJindal11
@TeslaClubIN        @pluginindia        @EVReporter
```

---

### Tier 3+ — 55 dealer group handles — poll every 15 minutes

**Purpose:** Catch customer complaints *directed at* dealers. When a buyer tweets
"@AdvaithHyundai my car has been at your service center for 3 weeks and nobody is
answering!" — that's ground-level CX data we'd otherwise miss entirely.

This is different from account_monitor watching the dealer's own posts.
Tier 3 keyword search for dealer handles catches what customers say *to* them.

Maruti dealers: `@saiserviceindia`, `@popularmaruti`, `@CompetentMaruti`, `@Kataria_Autos`,
`@Varun_Motors`, `@Pasco_Maruti`, `@PremMotors`, `@MyCarPune`, `@Rohan_Motors`,
`@TRSawhneyMotors`, `@KTL_Maruti`, `@JamkashMaruti`, `@Chowgule_Auto`, `@MandoviMotors`,
`@Motorcraft_Maruti`, `@ShivamAutozone`, `@SKWheels`, `@ExcellAutovista`, `@Velox_Mulund`,
`@Vitesse_Mumbai`, `@Singla_Agency`, `@Rana_Motors`, `@Saya_Auto`, `@Shreyash_Auto`,
`@Autovista_Maruti`

Multi-OEM / national: `@SahSanghi`, `@JakheteGroup`, `@Star_Motors`, `@SireeshAuto`,
`@GroupLandmark`, `@PPSMotors`, `@KuttukaranGroup`, `@Bhandari_Auto`

Tata: `@ppstata`, `@KeyMotors`

Toyota: `@NandiToyota`, `@GalaxyToyota`, `@UttamToyota`, `@RajeshMotors_Toyota`

Hyundai: `@AdvaithHyundai`, `@Trident_Hyundai`, `@PopularHyundai`, `@KunHyundai`,
`@HansHyundai`, `@BlueHyundai`, `@LambaHyundai`, `@HimgiriHyundai`, `@KonceptHyundai`,
`@RamaaHyundai`, `@UnityHyundai`, `@BaggaLink_Hyundai`

Other: `@GlobalSkoda`, `@NavnitMotors`, `@TridentRenault`

---

### Tier 4 — 28 generic terms — poll every 30 minutes

Industry context, policy, and consumer issues that don't mention specific brands.

**Launch & market (8):**
```
"Auto Expo India"        "Bharat Mobility"        "car launch India"
"new car India"          "SIAM annual"            "India auto sales"
"Indian car market"      "auto sector India"
```

**EV & policy (10):**
```
"EV charging India"      "EV subsidy India"       "FAME scheme"
"PLI auto India"         "electric vehicle India" "EV range India"
"charging station India" "electric car India"     "hybrid car India"
"flex fuel India"
```

**Consumer issues (9):**
```
"car waiting period"          "car delivery delay India"    "service center complaint"
"car recall India"            "car price hike"              "road safety India"
"NCAP India"                  "car insurance India"         "car finance India"
```

**Competition (4):**
```
"Tesla India"    "BYD India"    "China car India"    "luxury EV India"
```

---

### Keyword count summary

| Tier | Count | Poll interval | Req/min |
|---|---|---|---|
| Tier 1 | 25 | 60 sec | 25.0 |
| Tier 2 | 70 | 5 min | 14.0 |
| Tier 3 | 85 | 15 min | 5.7 |
| Tier 4 | 28 | 30 min | 0.9 |
| **Total** | **208** | — | **45.6** |

---

### Tier 4+ additions — Complaint (generic) + Recall/Safety — poll every 30 minutes

**Generic complaint terms (~12) — high noise, worth catching anyway:**
```
"car rust India"    "car rattling"      "car vibration problem"
"clutch slipping"   "gearbox problem"   "engine stall"
"12V battery drain" "EV fire India"     "car fire India"     "car breakdown India"
```
Note: Use "12V battery drain" not "battery drain" — the latter matches phones/laptops.

**Recall + safety triggers (~10) — low volume, extremely high value:**
These terms are rare in normal discourse. When they appear, a crisis is forming.
```
recall    BNCAP    GNCAP    "ASEAN NCAP"    "crash test India"
"OTA update"    "software recall"    "airbag recall"
"car fire recall"    "NHTSA India"
```

---

## 8. Monitoring Source 2: Account Timeline (137 + 55 dealer Accounts)

We watch 137 accounts across 7 categories:
- OEM (car brand handles): 15 accounts
- Media/Outlet (auto publications): 60 accounts
- Journalist/Individual: 20 accounts
- YouTube (cross-platform): 15 accounts
- Government/Policy: 10 accounts
- Industry Body: 7 accounts
- Social/Influencer: 10 accounts

### Smart polling by activity level

Activity data from DB analysis (Jan 2025–Mar 2026, ~15 months):

**High-activity (>2 posts/day) → poll every 15 min — 15 accounts:**
```
@rushlane @MotorBeam @CarDekho @CarWale @91wheels @odmag @autox
@autocarpro @ETAuto @autocarindiamag @JagranNews @NavbharatTimes
@Mathrubhumi @htTweets @bsindia
```
Rationale: These outlets push 5-20 posts/day. 30-min cycle would still catch everything
but 15-min gives faster detection.

**Medium-activity (0.5–2 posts/day) → poll every 60 min — ~65 accounts:**
```
@TataMotors_Cars @HyundaiIndia @nitin_gadkari @PiyushGoyal @MORTHIndia
@NHAI_Official @anandmahindra @bhash @MotorOctane @carandbike
@BunnyPunia @sidpatankar @SkodaIndia @volkswagenindia @KiaInd
@MGMotorIn @HondaCarIndia @Mahindra_Auto @Maruti_Corp @Toyota_India
@PowerDrift @hormazdsorabjee @SirishChandran @CyrusDhabhar
+ ~40 more mid-tier accounts
```
Rationale: These post daily or a few times/week. 60-min polling is sufficient.

**Low-activity (<0.5 posts/day) → poll every 4 hours — ~57 accounts:**
```
@manukumarjain @ParthJindal11 @GoenkaPk @vinkeshgulati @ACMAIndia
@FADA_India @siamindia @SCI_Official @GlobalNCAP @TeslaClubIN
@pluginindia @EVReporter + all remaining accounts
```
Rationale: Posting weekly or less. 30-min polling burns ~1,400 req/month for accounts
that post once. 4-hour polling = ~180 req/month per account.

### Dealer group accounts — poll every 4 hours (55 accounts, new)

55 dealer groups added to account_monitor at low-activity tier. Why:
- Their OWN tweets include: new stock arrivals, delivery events, offers — these are brand signals
- Their REPLIES to customers are the richest dealer-level CX data available
- A dealer replying "We're sorry, please DM us your job card number" signals a complaint;
  a dealer replying "Congratulations on your new car!" signals a delivery
- At 4-hour polling: 55 dealers × 20 tweets = 1,100 dealer posts tracked per cycle for FREE
  (same engagement snapshot trick as any AccountTask)

See Section 7 Tier 3+ for the full dealer handle list.

### Smart engagement: what account_monitor already gives us for free

When `AccountTask` calls `user.get_tweets(count=20)`, twikit returns the **current
engagement data for ALL 20 returned tweets** in that single API call.

This means:
- 1 API call → new tweet detection (id > last_seen_id) + engagement snapshot for ALL 20 tweets
- @TataMotors_Cars polled every 60 min → hourly engagement snapshot for their last 20 tweets, FREE
- 137 accounts × 20 tweets × polling_rate → dense engagement coverage of every OEM/media tweet

No separate "engagement check" API call needed for accounts we monitor.

### New count=20 vs current count=5

Current `account_monitor.py` uses `count=5`. This is too low because:
- Account may post multiple times between poll cycles
- Missing tweets that posted then scrolled out of the 5-tweet window
- count=20 catches the last ~20 posts — more than enough for any realistic burst

---

## 9. Monitoring Source 3: Reply Tracking on Viral Tweets

### Why this matters

Looking at our DB data:
- @bhash (OLA CEO): avg 452 replies/tweet — many tweets have 1,000-2,500 replies
- @anandmahindra: avg 188 replies/tweet, some 3,000+
- @MotorOctane: avg 21 replies/tweet, top tweets 700+

Consumer replies on viral car tweets are the HIGHEST quality signal. Real owners,
real complaints, real praise. Much higher signal-to-noise than random keyword matches.

### Trigger condition — two-tier system

**High-signal known accounts** (@bhash, @anandmahindra, @MotorOctane, @BunnyPunia,
@nitin_gadkari, @Ganikgagan) — lower threshold because every tweet generates replies:
- `replies >= 10` OR `likes >= 200`

**All other accounts/keyword matches** — standard threshold:
- `replies >= 20` OR `likes >= 500`

Rationale: @bhash averages 452 replies/tweet. Waiting for 20 replies means missing
the first ~10 minutes of conversation. Start tracking early.

### Conversation expansion

When `KeywordTask` detects a tweet with `replies >= 20` and the tweet is itself a
reply (`in_reply_to_tweet_id` is not null):
- Fetch the ROOT tweet (original tweet in the thread)
- Add the ROOT tweet to reply_watch (not the mid-thread entry point)
- This ensures full thread context and correct brand extraction

### Polling schedule

After a tweet enters reply_watch:
```
T+0      → immediate reply fetch (seed seen_ids)
T+30min  → fetch again
T+1h     → fetch again
...every 30 min for 24 hours (48 fetches total)
T+28h, T+32h, T+36h ... T+72h → every 4 hours (12 fetches)
STOP after 72 hours
```
Rationale: Twitter conversations have ~90% of their replies within 24 hours.
Most fresh controversy is resolved or moved on within 72 hours.

### API method

```python
client.search_tweet(
    f"conversation_id:{tweet_id}",
    product='Latest',
    count=20
)
```

### Quality filter

Keep only replies where:
- `len(text) > 25 chars` — removes emoji-only/bot replies ("🔥🔥", "nice")
- Language filter optional (Hindi + English both valuable for Indian market)
- Skip replies from verified OEM accounts (brand's own customer service responses)

### Storage

`cx_live` table with:
- `source_type = 'reply'`
- `parent_tweet_id = original_tweet_id`
- Full embed + sentiment pipeline runs on these replies same as any other cx_live row

---

## 10. Monitoring Source 4: Engagement Delta Tracking

### What it enables

Comparing engagement at two points in time tells us:
- Is this tweet going viral? (10 likes at T+0 → 50,000 at T+4h = viral signal)
- When did it peak? (likes growth plateau = conversation over)
- Did the brand's response at T+2h help or hurt? (compare velocity before/after)
- What's the engagement decay curve? (useful for predicting total lifetime reach)

### Two-track system

**Track A — Account-monitored tweets (FREE, no extra API calls):**

Every `AccountTask` already gets engagement for the 20 returned tweets as a side effect
of fetching timelines. We write ALL of these (not just new tweets) to `cx_engagement_snapshots`.

```python
# Inside AccountTask.run():
all_returned_tweets = await user.get_tweets(count=20)

for tweet in all_returned_tweets:
    # Write engagement snapshot for every tweet in the result, not just new ones
    snapshot_num = classify_snapshot(tweet_first_seen_at, now())
    # snapshot_num: 0=T+0 (first time seen), 1=T+1h, 2=T+4h, 3=T+12h, 4=T+24h, 5=T+48h
    upsert cx_engagement_snapshots(
        tweet_id=tweet.id,
        snapshot_num=snapshot_num,
        likes=tweet.favorite_count,
        retweets=tweet.retweet_count,
        replies=tweet.reply_count,
        views=tweet.view_count
    )

# Only WRITE to cx_live for genuinely new tweets (id > last_seen_id)
new_tweets = [t for t in all_returned_tweets if int(t.id) > int(last_seen_id)]
for t in new_tweets:
    insert cx_live(...)
```

This gives us engagement tracking for ~2,740 tweets (137 accounts × 20 tweets) at zero
extra API cost per cycle.

**Track B — Keyword-discovered tweets (needs separate EngagementTask):**

Keywords surface tweets from users NOT in our 137 accounts.
For high-engagement ones, schedule explicit follow-up snapshots:

```
Trigger: likes >= 100 OR replies >= 20 at detection time
Schedule EngagementTask at: T+1h, T+4h, T+12h, T+24h, T+48h
Method: client.get_tweet_by_id(tweet_id)  ← fetches current engagement
Store: cx_engagement_snapshots
```

### Engagement snapshot schedule

| Snapshot | Time | Purpose |
|---|---|---|
| 0 | T+0 (detection) | Baseline |
| 1 | T+1 hour | Early viral signal |
| 2 | T+4 hours | Peak detection |
| 3 | T+12 hours | Mid-term |
| 4 | T+24 hours | Daily peak |
| 5 | T+48 hours | 2-day tail (final for most content) |

---

## 11. Cookie Budget — Full Math

### Twitter rate limits per cookie

- Hard limit: **150 requests / 15 min = 10 req/min** per cookie
- Exceeding → HTTP 429, twikit raises exception
- Window resets every 15 min (rolling window, not fixed clock)
- Consequence of hitting 429: must wait for window reset (up to 15 min dead time)

### Current utilization (before expansion)

```
cx_monitor.py:    8 keywords × 2 req/min each = 16 req/min  (1 req / 30s per keyword)
account_monitor:  137 accounts / 30 min = 4.6 req/min aggregate
                  (split across 8 cookies = 0.57 req/min per cookie)

Total: ~20 req/min
Available (8 cookies): 80 req/min
Utilization: 25%
```

### After full expansion (new scheduler + all keyword tiers + dealer handles)

| Task | Count | Interval | Req/min |
|---|---|---|---|
| Tier 1 keywords | 25 | 60 sec | 25.0 |
| Tier 2A brand + model | 70 | 5 min | 14.0 |
| Tier 2B spelling variants | 18 | 5 min | 3.6 |
| Tier 2C CX complaint vocab | 35 | 5 min | 7.0 |
| Tier 2D variant/trim codes | 20 | 5 min | 4.0 |
| Tier 3 OEM + media handles | 85 | 15 min | 5.7 |
| Tier 3+ dealer handles (keyword search) | 55 | 15 min | 3.7 |
| Tier 4 generic (original) | 28 | 30 min | 0.9 |
| Tier 4+ complaint + recall | 22 | 30 min | 0.7 |
| Account — high activity | 15 | 15 min | 1.0 |
| Account — medium | 65 | 60 min | 1.1 |
| Account — low (existing) | 57 | 4 hr | 0.2 |
| Account — dealer handles (new) | 55 | 4 hr | 0.2 |
| Reply tracking (est. 50 active threads) | 50 | 30 min | 1.7 |
| Engagement snapshots (keyword-discovered) | ~100 | staggered | 0.5 |
| **TOTAL** | | | **~70 req/min** |
| Available (8 cookies × 10 req/min) | | | **80 req/min** |
| **Utilization** | | | **~87%** |

### Verdict

**8 cookies is marginal** at ~87% utilization.
- Normal operation: fine
- Burst event (product recall, EV fire news, viral brand crisis): hits 429s, missed detections
- Cookie expiry: if 1 cookie dies, 9 remaining cover 78 req/min — over 8 cookies' 70 req/min limit

**10 cookies = minimum safe** (70 req/min → 70% utilization with 10 cookies at 10 req/min each)

**16 cookies = strongly recommended:**
- 70 req/min ÷ 16 = **44% utilization** — very comfortable
- 2 cookies can die simultaneously and system still runs at 56% (fine)
- Headroom to grow to 400+ keywords without architecture changes
- Burst events handled without 429s

**Required action: add at least 2 more cookie accounts** before deploying at full scale.

### How to get more cookies

Each cookie = 1 Twitter/X account. Log in via browser, export cookies JSON.
Accounts must be aged (>30 days) and have some activity to not get flagged.
Scraper accounts can be kept minimal (no tweets needed, just login).

Current location: `twitter/Sementic/cookies/*.json`
Scheduler auto-detects all files in that directory — just drop new cookie files in,
no code change needed.

---

## 12. New DB Tables to Create

Run these SQL statements against NeonDB **once** before building the scheduler.
All use `IF NOT EXISTS` so safe to re-run.

```sql
-- Table 1: Real-time CX live feed
-- Everything detected by cx_scheduler.py lands here first
CREATE TABLE IF NOT EXISTS cx_live (
    id              BIGSERIAL PRIMARY KEY,
    tweet_id        TEXT NOT NULL UNIQUE,
    source_type     TEXT,
    -- 'keyword_match' | 'account_timeline' | 'reply'
    keyword         TEXT,           -- keyword that found this (if keyword_match)
    parent_tweet_id TEXT,           -- original tweet (if source_type='reply')
    author          TEXT,
    text            TEXT,
    likes           INT DEFAULT 0,
    retweets        INT DEFAULT 0,
    replies         INT DEFAULT 0,
    views           INT,
    lang            TEXT,
    tweet_date      TIMESTAMPTZ,
    detected_at     TIMESTAMPTZ DEFAULT NOW(),
    embedding       vector(1536),   -- filled by cx_pipeline.py Loop A
    sentiment       TEXT,           -- filled by cx_pipeline.py Loop B
    sentiment_score FLOAT,          -- filled by cx_pipeline.py Loop B
    brand_mentions  TEXT[],         -- filled by cx_pipeline.py Loop A
    cluster_id      INT             -- filled by cx_pipeline.py Loop C
);
CREATE INDEX IF NOT EXISTS cx_live_detected_at ON cx_live (detected_at DESC);
CREATE INDEX IF NOT EXISTS cx_live_brand ON cx_live USING gin (brand_mentions);
CREATE INDEX IF NOT EXISTS cx_live_embedding ON cx_live
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 50);

-- Table 2: Engagement over time
CREATE TABLE IF NOT EXISTS cx_engagement_snapshots (
    id           BIGSERIAL PRIMARY KEY,
    tweet_id     TEXT NOT NULL,
    snapshot_num INT,
    -- 0=T+0, 1=T+1h, 2=T+4h, 3=T+12h, 4=T+24h, 5=T+48h
    likes        INT DEFAULT 0,
    retweets     INT DEFAULT 0,
    replies      INT DEFAULT 0,
    views        INT,
    captured_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tweet_id, snapshot_num)
);
CREATE INDEX IF NOT EXISTS cx_snap_tweet ON cx_engagement_snapshots (tweet_id);

-- Alter existing content table: link historical replies to parent tweets
ALTER TABLE content ADD COLUMN IF NOT EXISTS parent_id TEXT;
```

### Schema decision notes

- `cx_live` is intentionally a **separate table** from `content`.
  Reason: live CX data is ephemeral, noisy, and not fully processed.
  We don't want 3am spammy tweets polluting our historical analytics dataset.
  Once a cx_live row is validated (embedded + sentiment scored + not noise),
  we may migrate it to `content` — that decision is a future step.

- `UNIQUE (tweet_id, snapshot_num)` on engagement_snapshots is critical.
  AccountTask will try to write the same tweet's engagement on every poll cycle.
  The UNIQUE constraint with `ON CONFLICT DO NOTHING` prevents duplicates without code-side tracking.

---

## 13. Build Plan & Sequence

### Why we're not building this yet

`sentiment_analysis.py` is currently running (PID 6977, ~3-4 hours total).
We want sentiment done before building the scheduler because:
1. Clustering is already done with existing data
2. Once scheduler runs, new cx_live rows flood in — we want clean batch separation
3. cx_pipeline.py (embed + sentiment on cx_live) reuses the exact same patterns as
   sentiment_analysis.py — easier to code once we've seen it run to completion

### Step-by-step sequence

```
Step 1 (DONE) ✅
  - analytics/cx_requirements.md — full requirements doc
  - analytics/reply_analysis_report.md — per-account reply stats from real DB data
  - PROJECT_PLAN.md — updated with CX architecture, cost tracker, reply strategy

Step 2 (NEXT — wait for sentiment to finish)
  DB migration: run Section 12 SQL against NeonDB
  Estimated time: 2 minutes. No risk (all IF NOT EXISTS, no data changes).

Step 3
  Create cx/keywords.json — full keyword registry
  Format: {"tier1": [{"keyword": "XUV700", "interval_sec": 60, "last_seen_id": null}], ...}
  This is the source of truth. Tier changes = edit JSON, no code change.

Step 4
  Build cx/cx_scheduler.py — the main component (~400-500 lines):
  - asyncio event loop, heapq priority queue
  - CookieWorker class with rate limit tracking
  - 4 task types: KeywordTask, AccountTask, ReplyTask, EngagementTask
  - State serialization to cx/scheduler_state.json
  - --dry-run flag (shows task queue, no API calls)
  - --debug flag (verbose per-task logging)

Step 5
  Test run:
  - python3 cx/cx_scheduler.py --dry-run   → verify task queue looks right
  - python3 cx/cx_scheduler.py --tier 1    → only run Tier 1 keywords, 5 min
  - Check cx_live table has rows in NeonDB
  - Run for 1 hour → check cx_engagement_snapshots getting populated

Step 6
  Build cx/cx_pipeline.py — embed + sentiment on cx_live (~150 lines):
  - 3 loops (embed every 5 min, sentiment every 30 min, cluster every 4 hr)
  - Near-identical to existing analytics/sentiment_analysis.py patterns
  - Run alongside scheduler as separate process

Step 7 (future, when we have 16 cookies)
  No code changes needed. Just add cookie JSON files to twitter/Sementic/cookies/.
  Scheduler auto-discovers cookies at startup.
```

### Files to create vs keep

| File | Action | Notes |
|---|---|---|
| `cx/cx_scheduler.py` | **CREATE** | Core new component |
| `cx/cx_pipeline.py` | **CREATE** | Embed + sentiment for cx_live |
| `cx/keywords.json` | **CREATE** | Keyword registry, tier data |
| `cx/cx_monitor.py` | **KEEP** | Useful for quick 1-off keyword watch |
| `cx/account_monitor.py` | **KEEP** | Logic absorbed but keep for reference |

### Reference code patterns when building

| When building | Read this first |
|---|---|
| cx_scheduler.py task execution | `cx/cx_monitor.py` — monitor_keyword(), rate limit handling |
| cx_scheduler.py account tasks | `cx/account_monitor.py` — fetch_batch(), state.json, asyncio.gather |
| cx_pipeline.py embed loop | `embeddings/embed_tweets.py` — embed_batch(), insert_rows() |
| cx_pipeline.py sentiment loop | `analytics/sentiment_analysis.py` — score_batch(), batch 30 items |
| brand_mentions extraction | `embeddings/brands_config.py` — extract_brands() |
| Which accounts are high/med/low | `analytics/reply_analysis_report.md` — real DB data |

---

## 14. Cost Tracker

All costs as of 2026-03-02.

### NeonDB

| Item | Cost |
|---|---|
| Free tier (0.5 GB) | $0 |
| Launch plan upgrade (needed after hitting free limit) | $0.07 billed so far |
| **Running estimate** | ~$5–10/month (Launch plan, based on compute hours) |

### OpenAI

| Operation | Items | Tokens | Cost |
|---|---|---|---|
| embed_tweets.py (text-embedding-3-small) | 39,425 tweets | ~2M tokens | $0.04 |
| embed_videos.py (text-embedding-3-small) | 9,146 videos | ~1.5M tokens | $0.03 |
| label_clusters.py (GPT-4o-mini) | 431 clusters | ~200k tokens | $0.10 |
| sentiment_analysis.py (GPT-4o-mini) | 48,571 items | ~5M tokens est. | ~$1.79 est. |
| **Total spent** | | | **~$1.96** |

### CX live pipeline (future ongoing cost)

```
Assumptions: 500 new tweets/day detected by scheduler
             Average ~80 tokens/tweet

Embedding:   500 × 80 = 40,000 tokens/day
             $0.02/1M tokens → $0.0008/day → ~$0.02/month

Sentiment:   500 items/day at 30 items/call = ~17 GPT-4o-mini calls/day
             GPT-4o-mini: $0.15/1M input + $0.60/1M output
             ~500 items × 60 tokens input + 10 tokens output = 35k input + 5k output/day
             = ~$0.005/day → ~$0.15/month

Cluster assignment: vector similarity query → NeonDB compute only, no OpenAI cost
```

**Estimated ongoing CX cost: ~$0.20/month in OpenAI + NeonDB compute**

---

## 15. Open Questions / Areas for Critique

These are honest open questions where our approach may have weaknesses.
A senior developer reviewing this should pay particular attention to these:

### Q1. No DB writes in current CX scripts

**Current state:** Both `cx_monitor.py` and `account_monitor.py` only print to terminal.
No data is persisted. If the process dies, all detection history is lost.

**Our plan:** cx_scheduler.py writes directly to NeonDB.

**Question:** Should we use a local SQLite queue first (buffer), then async flush to NeonDB?
This would handle NeonDB downtime gracefully. Or is direct write to NeonDB fine given
they have 99.9% uptime SLA?

### Q2. Seen_ids memory growth in keyword monitor

**Current state:** cx_monitor.py keeps all seen tweet IDs in memory (`seen_ids: set[str]`).
Never cleared. After 30 days of running, this set could have millions of IDs.

**Our plan:** `last_seen_id` in keywords.json — just save the most recent tweet ID,
use `id > last_seen_id` comparison (Twitter IDs are monotonically increasing snowflake IDs).
This is O(1) memory regardless of runtime.

**Question:** Twitter's search API may return tweets out of ID order when mixing pinned tweets,
"Top" vs "Latest" filter, etc. Is strict `id > last_seen_id` safe? Do we need a time-window
approach instead? (E.g., keep seen_ids for last 1 hour only.)

### Q3. Keyword search vs conversational context

**Current limitation:** Twitter search returns the tweet but not its parent context.
If someone replies "I also had the same issue with my car" to a complaint about @TataMotors,
our keyword search for "Tata Motors" won't catch it — no brand mention in the reply text.

**What we're not getting:** Reply chains where only the root tweet mentions the brand.

**Partial mitigation:** ReplyTask tracks replies to viral tweets — but only for tweets WE detect.
We miss reply chains on tweets we never detected.

**Question:** Is this an acceptable gap? The alternative (fetch all replies for all tweets)
would be cost-prohibitive. Or should we use a broader Tier 3 keyword approach?

### Q4. Twitter search reliability (unofficial API)

**We use twikit** — an unofficial Python client that simulates browser behavior.
This is not the official Twitter API v2.

**Risks:**
1. Twitter can change the API structure — twikit may break silently
2. Cookies expire every 3-6 weeks typically — need refresh process
3. Accounts can get flagged/suspended for scraping behavior
4. Rate limits are observed but not contractual — Twitter may change them

**We have 8 cookies across separate accounts** to mitigate single-account risk.

**Question:** Should we build a cookie health check / auto-rotation mechanism?
E.g., before using a cookie, test it with a cheap "get_user_by_id" call.
If it fails, skip and rotate to next available cookie.

### Q5. cx_live vs content table separation

**Our plan:** New real-time tweets go to `cx_live`, historical data stays in `content`.

**Potential issue:** Reports currently query `content`. For brand clients, they'll want
"last 30 days" which includes both historical and live data. Two queries on two tables
is messier than one.

**Option A (current plan):** Keep separate. Write a view: `CREATE VIEW all_content AS SELECT...UNION ALL...`

**Option B:** Write cx_live rows directly to `content` table (same schema, just different `source` value).
Pro: one table for everything. Con: live data (noisy, unprocessed) mixed with validated historical data.

**Question:** Which approach? View? Or just write everything to content?

### Q6. GPT-4o-mini for sentiment — batch 30 items per call

**Current implementation:** `sentiment_analysis.py` sends 30 items per GPT-4o-mini call.
System prompt asks for JSON array of {id, sentiment, score} for each item.

**Observed issue:** GPT-4o-mini occasionally returns fewer items than sent (drops some),
or returns them in wrong order. Current code handles this by re-processing dropped items.

**Question:** Is 30 items per call optimal? At 50 items, hallucination rate goes up.
At 10 items, cost goes up ~3x. Have you seen better batching strategies?

### Q7. UMAP + HDBSCAN clustering is a one-time batch operation

**Current state:** cluster_topics.py clusters the entire 48k dataset at once.
New data (cx_live) can't be re-clustered every 5 minutes — UMAP on 50k+ items takes 20-30 min.

**Our solution:** cx_pipeline.py Loop C — assign cluster_id to new cx_live items by
finding the nearest existing cluster centroid via vector cosine similarity:
```sql
SELECT cluster_id FROM cluster_labels ORDER BY embedding <=> $1 LIMIT 1
```
This is O(n clusters) = O(431) = instant.

**The catch:** New topics that don't fit existing 431 clusters will get assigned to the
"closest wrong cluster." We'll never detect truly new topics unless we re-cluster.

**Question:** How often should we re-cluster? Monthly? When cx_live has 10k new rows?
Is there an online clustering algorithm that handles this incrementally?
(BIRCH? Mini-batch K-means? BERTopic incremental mode?)

### Q8. Reply quality: Hindi vs English

**Indian Twitter is heavily bilingual.** Many consumer replies are in Hindi (Devanagari script)
or Hinglish (Hindi written in Roman script: "yaar ye car kitni bekar hai").

**Our embedding model (text-embedding-3-small)** handles multilingual text — it was trained
on multilingual data and produces reasonable embeddings for Hindi.

**GPT-4o-mini sentiment** also handles Hindi/Hinglish reasonably well.

**Potential gap:** Some regional language tweets (Tamil, Telugu, Marathi) may get poor
sentiment scores. We have no data yet on what % of replies are non-Hindi/non-English.

**Question:** Should we log the `lang` field from twikit per cx_live row and later
audit sentiment accuracy by language? Or is this over-engineering for v1?

---

## 16. File Tree

```
radarone-ai/
│
├── .env                         ← DATABASE_URL, OPENAI_API_KEY
│
├── PROJECT_PLAN.md              ← Full project status, always read first
│
├── docs/
│   └── radarone_technical_review.md   ← THIS DOCUMENT
│
├── analytics/
│   ├── cx_requirements.md       ✅ Full CX requirements doc (formal reference)
│   ├── reply_analysis_report.md ✅ Per-account reply stats from real DB data
│   ├── cluster_topics.py        ✅ UMAP + HDBSCAN clustering
│   ├── label_clusters.py        ✅ GPT-4o-mini cluster labels
│   ├── sentiment_analysis.py    🟡 GPT-4o-mini sentiment (RUNNING)
│   └── build_cluster_files.py   ✅ Per-cluster JSON for explorer UI
│
├── cx/
│   ├── cx_monitor.py            ✅ EXISTING: keyword search, 1 cookie/keyword, max 8
│   ├── account_monitor.py       ✅ EXISTING: 137 accounts, 30-min fixed cycle
│   ├── state.json               ← account_monitor state (last_tweet_id per account)
│   ├── keywords.json            ⬜ TO CREATE: full keyword registry (tier + interval)
│   ├── cx_scheduler.py          ⬜ TO BUILD: unified scheduler (main CX engine)
│   └── cx_pipeline.py           ⬜ TO BUILD: embed + sentiment on cx_live
│
├── embeddings/
│   ├── brands_config.py         ✅ 120+ brands/models — single source of truth
│   ├── embed_tweets.py          ✅ Tweets → NeonDB (39,425 rows)
│   ├── embed_videos.py          ✅ Videos → NeonDB (9,146 rows)
│   ├── retag_brands.py          ✅ Re-tags brand_mentions on demand
│   ├── embed_transcripts.py     ⬜ TO BUILD (after transcripts collected)
│   └── embed_comments.py        ⬜ TO BUILD (after comments collected)
│
├── twitter/Sementic/
│   ├── fetch_all_tweets.py      ✅ Historical timeline collection
│   ├── accounts_v2.json         ✅ 137 accounts + user_ids + categories
│   ├── cookies/                 ✅ 8 cookie JSON files
│   ├── all_tweets_data/         ✅ 39,425 tweets as per-handle JSON files
│   └── venv/                    ✅ Python 3.11 venv (twikit requires 3.11+)
│
├── Youtube/
│   ├── channels.tsv             ✅ 101 YouTube channels
│   ├── fetch_videos.py          ✅ 9,246 videos fetched
│   ├── enrich_videos.py         ✅ 7,978 enriched
│   ├── fetch_transcripts.py     ✅ Built, paused (rate limited)
│   ├── fetch_comments.py        ✅ Built, ready to run
│   └── videos_merged.json       ✅ 9,246 videos merged
│
├── reports/
│   ├── generate_report.py       ✅ Brand-level HTML report
│   ├── report_product.py        ✅ Product/model-level HTML report
│   ├── explore_clusters.py      ✅ Interactive cluster explorer
│   ├── report_sentiment.py      ⬜ TO BUILD (after sentiment done)
│   └── report_channel.py        ⬜ TO BUILD
│
└── news/                        ⬜ TO CREATE
    ├── fetch_rss.py             ⬜ TO BUILD
    └── scrape_news.py           ⬜ TO BUILD
```

---

## Summary for Reviewer

**What we have:** A solid historical analytics foundation. 48k items embedded, clustered,
partially sentiment-scored. Brand, product, and competitive intelligence reports already
working. The hard infrastructure (NeonDB + pgvector + embedding pipeline) is proven.

**What we're building:** An upgrade to the CX monitors from "print to terminal" to a
full 24/7 intelligence engine. The design is a shared cookie pool scheduler that replaces
the current 1-cookie-per-keyword model.

**Main architectural bet:** That twikit (unofficial Twitter client) is stable enough to
run 24/7. This is an unofficial scraping tool, not an official API. Acceptable risk for
a startup prototype, but production systems should eventually migrate to Twitter API v2
(which costs ~$100/month for the Basic tier + per-request charges).

**Current data gaps:**
1. No YouTube comments yet (script exists, not run)
2. No YouTube transcripts (rate limited)
3. No news source data (scripts not built)
4. No reply data from Twitter (the analysis was done, script not built)

**Estimated time to complete full CX engine:** 1-2 days of coding after sentiment finishes.
The design is fully specified. The implementation is basically plumbing known patterns
(asyncio priority queue + existing embed/sentiment code).
