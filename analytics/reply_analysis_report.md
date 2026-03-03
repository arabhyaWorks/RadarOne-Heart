# Twitter Reply Analysis Report
**Generated:** 2026-03-02
**Purpose:** Determine which accounts and tweets to target for reply fetching (`fetch_replies.py`)
**Data source:** NeonDB `content` table — `metadata->>'replies'` field stored during `embed_tweets.py`

---

## Dataset Overview

| Metric | Count |
|---|---|
| Original tweets (is_reply=FALSE, is_retweet=FALSE) | 32,837 |
| Already-fetched replies (our accounts replying to others) | 339 |
| Retweets | 6,249 |
| **Total twitter rows in DB** | **39,425** |

---

## Likes Distribution (Original Tweets)

| Threshold | Count | % of total |
|---|---|---|
| likes >= 1 | 27,476 | 83.7% |
| likes >= 10 | 12,593 | 38.4% |
| likes >= 50 | 5,967 | 18.2% |
| likes >= 100 | 4,460 | 13.6% |
| likes >= 500 | 1,666 | 5.1% |
| likes >= 1000 | 979 | 3.0% |

---

## Reply Count Distribution (from `metadata->>'replies'`)

All 32,837 original tweets have reply count stored.

| Threshold | Count | % of total |
|---|---|---|
| reply_count >= 1 | 16,232 | 49.4% |
| reply_count >= 5 | 6,263 | 19.1% |
| reply_count >= 10 | 3,846 | 11.7% |
| reply_count >= 50 | 1,210 | 3.7% |
| reply_count >= 100 | 681 | 2.1% |

**Key decision:** Use `metadata->>'replies' >= 5` as the fetch threshold.
No need to guess via likes — reply count is already stored.

---

## Per-Account Analysis (by Category)

### OEM Accounts (15 accounts)

| Account | Tweets | AvgReplies | MaxReplies | AvgLikes | Tweets 5+ replies | Tweets 20+ replies |
|---|---|---|---|---|---|---|
| @bhash (OLA CEO) | 154 | **452.1** | 2,513 | 1,688 | 154 (100%) | 154 (100%) |
| @sajjanjindal (JSW) | 39 | **191.0** | 2,607 | 344 | 35 | 19 |
| @anandmahindra (Mahindra CMD) | 601 | **187.8** | 3,213 | 6,001 | 601 (100%) | 593 (99%) |
| @ParthJindal11 (JSW Steel) | 91 | 46.6 | 460 | 2,740 | 89 | 49 |
| @Maruti_Corp | 73 | 16.9 | 61 | 39 | 60 | 23 |
| @Mahindra_Auto | 170 | 12.4 | 273 | 197 | 83 | 20 |
| @HondaCarIndia | 373 | 10.5 | 422 | 48 | 174 | 14 |
| @volkswagenindia | 222 | 8.0 | 92 | 70 | 164 | 5 |
| @KiaInd | 202 | 7.1 | 133 | 39 | 73 | 10 |
| @MGMotorIn | 284 | 6.6 | 35 | 19 | 141 | 12 |
| @TataMotors_Cars | 797 | 6.0 | 110 | 47 | 352 | 35 |
| @SkodaIndia | 253 | 4.6 | 36 | 34 | 75 | 9 |
| @HyundaiIndia | 665 | 3.3 | 56 | 12 | 158 | 3 |
| @Toyota_India | 414 | 2.9 | 96 | 16 | 64 | 2 |

**Note:** @bhash and @anandmahindra are PERSONAL accounts of CEOs — every tweet generates replies.
Corporate OEM handles (@TataMotors_Cars, @HyundaiIndia) get fewer replies but consumer replies there are pure gold (real owners posting).

### Media Accounts (32 accounts — top by avg replies)

| Account | Tweets | AvgReplies | MaxReplies | AvgLikes | 5+ reply tweets |
|---|---|---|---|---|---|
| @hormazdsorabjee | 201 | 10.2 | 99 | 165 | 105 |
| @SirishChandran | 117 | 9.3 | 190 | 200 | 41 |
| @BunnyPunia | 549 | 8.4 | 360 | 107 | 211 |
| @sidpatankar | 414 | 4.6 | 89 | 38 | 116 |
| @CyrusDhabhar | 432 | 3.1 | 134 | 44 | 39 |
| @NavbharatTimes | 837 | 2.3 | 185 | 72 | 81 |
| (rest < 2 avg replies — skip) | — | — | — | — | — |

### Outlet Accounts (28 accounts — top by avg replies)

| Account | Tweets | AvgReplies | MaxReplies | AvgLikes | 5+ reply tweets | 20+ reply tweets |
|---|---|---|---|---|---|---|
| **@MotorOctane** | 338 | **21.2** | 737 | 226 | 215 | 82 |
| @MotorBeam | 767 | 6.7 | 755 | 94 | 228 | 56 |
| @carandbike | 545 | 4.5 | 203 | 66 | 120 | 36 |
| @PowerDrift | 200 | 3.3 | 58 | 59 | 38 | 8 |
| @rushlane | 845 | 2.7 | 319 | 75 | 128 | 14 |
| (rest < 2 avg replies — skip) | — | — | — | — | — | — |

### YouTube-on-Twitter Accounts

| Account | Tweets | AvgReplies | MaxReplies | 5+ reply tweets |
|---|---|---|---|---|
| @Ganikgagan | 47 | 37.9 | 565 | 38 |
| @FasBeam | 13 | 25.5 | 51 | 12 |
| @ashishmasih1 | 389 | 4.4 | 178 | 61 |

### Government / Policy Accounts

| Account | Tweets | AvgReplies | MaxReplies | 5+ reply tweets | 20+ reply tweets |
|---|---|---|---|---|---|
| @PiyushGoyal | 692 | 90.5 | 2,634 | 665 | 426 |
| @amitabhk87 | 421 | 49.9 | 6,698 | 252 | 108 |
| @nitin_gadkari | 660 | 28.2 | 280 | 654 | 343 |
| @NHAI_Official | 588 | 8.9 | 365 | 290 | 36 |

**Note:** Government accounts get high replies but content is often political. Filter by brand_mentions when ingesting.

---

## Top 20 Individual Tweets by Reply Count

| Account | Replies | Likes | Date | Preview |
|---|---|---|---|---|
| @amitabhk87 | 6,698 | 24,468 | 2025-09-20 | "Donald Trump's 100,000 H-1B fee will choke U.S. inn..." |
| @anandmahindra | 3,213 | 16,930 | 2025-04-12 | "It's time for a Shenzhen equivalent city in India…." |
| @PiyushGoyal | 2,634 | 19,654 | 2026-01-26 | (political content) |
| @sajjanjindal | 2,607 | 568 | 2025-03-20 | (birthday tweet) |
| @sajjanjindal | 2,547 | 188 | 2025-03-31 | (memorial tweet) |
| @bhash | 2,513 | 1,005 | 2025-11-06 | (OLA delivery) |
| @bhash | 2,410 | 2,403 | 2025-11-05 | "Delivered our first @OlaElectric S1 Pro+..." |
| @bhash | 2,074 | 3,707 | 2025-01-21 | "Exhilarated after riding the @OlaElectric Roadster!" |
| @anandmahindra | 2,221 | 34,667 | 2025-05-25 | "When I was in business school, the idea of India..." |
| @bhash | 1,930 | 1,943 | 2026-01-21 | "Shocking how little people understand the savings E..." |

---

## Final Account Tiers for `fetch_replies.py`

### Tier 1 — FETCH ALL TWEETS (every tweet has replies worth reading)
```
@anandmahindra   — 601 tweets, avg 188 replies → ~12,000 replies to collect
@bhash           — 154 tweets, avg 452 replies → ~7,000 replies to collect
@TataMotors_Cars — fetch tweets with reply_count >= 5 (352 tweets) → ~5,000 replies
@Mahindra_Auto   — fetch tweets with reply_count >= 5 (83 tweets) → ~1,200 replies
@MotorOctane     — fetch tweets with reply_count >= 5 (215 tweets) → ~3,000 replies
```

### Tier 2 — FETCH TWEETS with reply_count >= 5
```
OEM corporate:    @HondaCarIndia, @volkswagenindia, @KiaInd, @MGMotorIn, @HyundaiIndia,
                  @SkodaIndia, @Maruti_Corp, @Toyota_India
Media/journalist: @BunnyPunia, @hormazdsorabjee, @SirishChandran, @sidpatankar
Government:       @nitin_gadkari (road/EV infra policy — highly relevant)
YouTube:          @Ganikgagan, @FasBeam, @ashishmasih1
```

### Tier 3 — FETCH TWEETS with reply_count >= 20 only
```
@MotorBeam, @carandbike, @rushlane, @PowerDrift  — outlets with occasional big discussions
@amitabhk87, @PiyushGoyal  — mostly political, only very viral tweets worth fetching
@NHAI_Official  — roads infra, fetch only high-reply tweets
```

### Skip Entirely (avg replies < 1, nobody engages)
```
@autocarindiamag, @ETAuto, @CarWale, @CarDekho, @91wheels, @Zigwheels,
@autocarpro, @autox, @ETAuto, @FinancialXpress, @bsindia — pure broadcast publishers
```

---

## Estimated Total Scope

| Tier | Tweets to hit | Replies per tweet | Est. replies collected |
|---|---|---|---|
| Tier 1 | ~1,400 | top 20 | ~28,000 |
| Tier 2 | ~1,000 | top 15 | ~15,000 |
| Tier 3 | ~300 | top 10 | ~3,000 |
| After quality filter (len > 25 chars) | — | — | **~25,000–35,000** |

---

## DB Query for Target Tweets (use in fetch_replies.py)

```sql
SELECT source_id, author, likes, (metadata->>'replies')::int as reply_count
FROM content
WHERE source = 'twitter'
  AND is_reply = FALSE
  AND is_retweet = FALSE
  AND (
    -- Tier 1: always fetch
    author IN ('anandmahindra', 'bhash', 'TataMotors_Cars', 'Mahindra_Auto', 'MotorOctane')
    OR (
      -- Tier 2: 5+ replies
      author IN (
        'HondaCarIndia', 'volkswagenindia', 'KiaInd', 'MGMotorIn', 'HyundaiIndia',
        'SkodaIndia', 'Maruti_Corp', 'Toyota_India',
        'BunnyPunia', 'hormazdsorabjee', 'SirishChandran', 'sidpatankar',
        'nitin_gadkari', 'Ganikgagan', 'FasBeam', 'ashishmasih1'
      )
      AND (metadata->>'replies')::int >= 5
    )
    OR (metadata->>'replies')::int >= 20  -- Tier 3: any account, high-reply tweets
  )
ORDER BY (metadata->>'replies')::int DESC
```

---

## When to Build fetch_replies.py

**Recommendation:** Build AFTER `sentiment_analysis.py` completes.
Run one full pipeline batch (replies → embed → re-cluster → sentiment) together.
This avoids multiple re-cluster runs and keeps cost down.

**Script to build:** `twitter/Sementic/fetch_replies.py`
**Source:** `twikit` `client.search_tweet(f"conversation_id:{tweet_id}")` or tweet.replies
**Output:** `content` table with `source='twitter_reply'`, `parent_id=source_id`
**New DB column needed:** `parent_id TEXT` (links reply → original tweet)
