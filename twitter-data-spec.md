# Twitter Data Collection — Technical Specification
**Project:** RadarOne.ai | **Module:** X (Twitter) Intelligence Pipeline
**Version:** 1.0 | **Audience:** Twitter Data Engineering Team

---

## 1. The Problem With What Was Done Earlier

The previous run fetched tweets by scrolling each handle's timeline from newest to oldest. This caused:

```
Handle: @MotorOctane
Jan 2024  →  12 tweets   ← almost nothing (API stopped going back)
Apr 2024  →  34 tweets
Aug 2024  →  891 tweets  ← most data here (most recent)
Jan 2025  →  2,847 tweets ← majority of data
```

**Result:** 40,000 tweets but 50% from the last 2 months. Useless for trend analysis.

**Root cause:** Fetching by timeline scroll = you always get recent data first, older data requires more API calls, and twikit stops or slows before going far back.

---

## 2. The Correct Strategy

Stop thinking **"fetch all tweets from a handle."**

Start thinking **"fetch tweets about a topic, from specific handles, in a specific time window."**

```
Wrong:  @handle → scroll back → collect everything
Right:  @handle + keyword + Jan 2024 → collect 200 tweets
        @handle + keyword + Apr 2024 → collect 200 tweets
        @handle + keyword + Jul 2024 → collect 200 tweets
        @handle + keyword + Oct 2024 → collect 200 tweets
```

This gives you **even temporal coverage by design.**

---

## 3. What to Collect

### 3.1 Source Handles
Use the full list from `x-data.md` — approximately 70 handles covering:
- Auto journalists and editors
- YouTube creators who are also active on X
- Car brand official accounts
- Automobile reviewers and influencers

### 3.2 Target Keywords (Filter by These)
Only collect tweets that contain at least one of these keywords:

```
# Brand names
Maruti, Suzuki, Grand Vitara, Brezza, Swift, Dzire, Alto, Wagon R,
Tata, Nexon, Harrier, Safari, Punch, Curvv, Sierra,
Mahindra, XUV700, XUV400, BE6e, Thar, Scorpio, Bolero,
Hyundai, Creta, Alcazar, Verna, i20, Aura,
Kia, Seltos, Carens, EV6,
Honda, Elevate, City, Amaze,
Toyota, Fortuner, Innova, Hyryder,
MG, Hector, Astor, Windsor,
Skoda, Kushaq, Slavia, Kodiaq,
Volkswagen, Virtus, Taigun,
Jeep, Compass, Meridian,
Renault, Kiger, Triber

# Industry terms (always relevant)
car launch, test drive, car review, road test, NCAP, recall,
service centre, after sales, EV India, electric car India,
car of the year, fuel efficiency, ADAS, safety rating,
car booking, waiting period, dealership, ex showroom, on road price,
automobile india, auto expo

# Event keywords
#AutoExpo, #BharatMobility, #EV, #ElectricVehicle, #NCAP,
#CarLaunch, #CarReview, #MadeInIndia
```

### 3.3 Time Range
Collect data for **January 2024 to December 2024** (full year, 4 quarters).

This gives a complete narrative arc you can show clients.

### 3.4 Volume Target Per Handle Per Quarter

| Handle Type | Tweets Per Quarter | Reason |
|---|---|---|
| High-frequency (posts 10+ times/day) | 300 tweets | Journalists, brand accounts |
| Medium-frequency (posts 2-5 times/day) | 200 tweets | Reviewers, YouTubers |
| Low-frequency (posts weekly) | All tweets | Niche experts |

**Total expected output:** ~50,000–70,000 tweets, evenly distributed across 12 months.

---

## 4. How to Fetch Using Twikit

### 4.1 The Two Approaches

**Approach A — Search API (Recommended)**
Use `client.search_tweet()` with date filters. This is the cleanest way.

```python
import twikit
import asyncio
from datetime import datetime

async def fetch_tweets_for_quarter(client, handle, keywords, start_date, end_date, limit=200):
    """
    Fetch tweets from a specific handle containing keywords in a date range.
    """
    query = f"from:{handle} ({' OR '.join(keywords)}) since:{start_date} until:{end_date}"

    tweets = []
    results = await client.search_tweet(query, product='Latest')

    while results and len(tweets) < limit:
        for tweet in results:
            tweets.append({
                "tweet_id":         tweet.id,
                "text":             tweet.text,
                "date":             tweet.created_at,
                "author_handle":    handle,
                "author_name":      tweet.user.name,
                "author_followers": tweet.user.followers_count,
                "likes":            tweet.favorite_count,
                "retweets":         tweet.retweet_count,
                "replies":          tweet.reply_count,
                "views":            tweet.view_count if hasattr(tweet, 'view_count') else None,
                "is_reply":         tweet.in_reply_to is not None,
                "is_retweet":       tweet.retweeted_tweet is not None,
                "conversation_id":  tweet.conversation_id,
                "lang":             tweet.lang,
                "hashtags":         [h.text for h in tweet.hashtags] if tweet.hashtags else [],
                "mentions":         [m.screen_name for m in tweet.user_mentions] if tweet.user_mentions else [],
                "media_urls":       [m.media_url for m in tweet.media] if tweet.media else [],
                "source":           "twitter",
                "fetched_at":       datetime.utcnow().isoformat()
            })

        # Paginate
        if len(tweets) < limit and results.next_cursor:
            await asyncio.sleep(2)  # polite delay
            results = await results.next()
        else:
            break

    return tweets[:limit]
```

**Approach B — User Timeline (Fallback)**
Use `client.get_user_tweets()` when search doesn't return enough results for a handle.

```python
async def fetch_user_timeline(client, user_id, keywords, start_date, end_date, limit=200):
    """
    Fallback: fetch from user timeline and filter by keyword + date.
    Use only when search approach returns < 20 results.
    """
    tweets = []
    results = await client.get_user_tweets(user_id, tweet_type='Tweets')

    start = datetime.strptime(start_date, "%Y-%m-%d")
    end   = datetime.strptime(end_date,   "%Y-%m-%d")

    keyword_set   = [k.lower() for k in keywords]
    stop_fetching = False

    while results and not stop_fetching and len(tweets) < limit:
        for tweet in results:
            tweet_date = datetime.strptime(tweet.created_at[:10], "%Y-%m-%d")

            # Stop if we've gone past our start date
            if tweet_date < start:
                stop_fetching = True
                break

            # Skip if outside our date range
            if tweet_date > end:
                continue

            # Keyword filter
            text_lower = tweet.text.lower()
            if not any(kw.lower() in text_lower for kw in keyword_set):
                continue

            tweets.append(build_tweet_dict(tweet, handle))

        if not stop_fetching and results.next_cursor:
            await asyncio.sleep(2)
            results = await results.next()
        else:
            break

    return tweets
```

---

## 5. The Quarter-by-Quarter Execution Plan

Run collection in 4 quarterly batches. Do not try to do all at once.

```
Quarter 1: since:2024-01-01 until:2024-03-31
Quarter 2: since:2024-04-01 until:2024-06-30
Quarter 3: since:2024-07-01 until:2024-09-30
Quarter 4: since:2024-10-01 until:2024-12-31
```

**Run one quarter per night.** Each run:
1. Loops through all 70 handles
2. For each handle, fetches tweets for that quarter with keyword filter
3. Saves to `tweets_q1_2024.json`, `tweets_q2_2024.json`, etc.
4. Sleeps between handles (see rate limit section)

---

## 6. Rate Limiting — Critical

Twikit is a scraper, not an official API. Twitter will block you if you hammer it.

**Safe delays:**

```python
# Between individual tweet fetches (pagination)
await asyncio.sleep(2)

# Between handles
await asyncio.sleep(10)

# After every 10 handles
await asyncio.sleep(60)   # 1 minute cooldown

# After every 500 tweets fetched total
await asyncio.sleep(120)  # 2 minute cooldown
```

**Session rotation:**
If you have multiple Twitter accounts (cookies), rotate them:

```python
sessions      = [client1, client2, client3]  # 3 accounts
current_session = 0

def get_client():
    global current_session
    client = sessions[current_session % len(sessions)]
    current_session += 1
    return client
```

**Signs you're being rate limited:**
- Empty results suddenly for a handle that should have data
- HTTP 429 errors
- Twikit throwing `TooManyRequests` exception

**What to do when rate limited:**

```python
async def safe_search(client, query, retries=3):
    for attempt in range(retries):
        try:
            return await client.search_tweet(query, product='Latest')
        except Exception as e:
            if '429' in str(e) or 'rate' in str(e).lower():
                wait = (attempt + 1) * 300  # 5 min, 10 min, 15 min
                print(f"Rate limited. Waiting {wait//60} minutes...")
                await asyncio.sleep(wait)
            else:
                raise e
    return None
```

---

## 7. Output Data Schema

Every tweet must be saved in this exact format. No variations.

```json
{
  "tweet_id":         "1843029384756283648",
  "text":             "Drove the new Mahindra XUV700 today. Build quality...",
  "date":             "2024-10-07T09:23:14+00:00",
  "quarter":          "Q4_2024",
  "author_handle":    "pratheekm",
  "author_name":      "Pratheek M",
  "author_followers": 284000,
  "author_verified":  true,
  "likes":            847,
  "retweets":         203,
  "replies":          91,
  "views":            142000,
  "is_reply":         false,
  "is_retweet":       false,
  "conversation_id":  "1843029384756283648",
  "lang":             "en",
  "hashtags":         ["XUV700", "Mahindra"],
  "mentions":         [],
  "media_urls":       ["https://pbs.twimg.com/media/..."],
  "source":           "twitter",
  "fetched_at":       "2025-03-01T04:12:33Z"
}
```

**Required fields — cannot be null:**
`tweet_id`, `text`, `date`, `quarter`, `author_handle`

**Allowed to be null:**
`views`, `media_urls`, `mentions`, `hashtags`

---

## 8. File Structure

```
twitter_data/
├── raw/
│   ├── tweets_Q1_2024.json      ← all handles, Jan–Mar 2024
│   ├── tweets_Q2_2024.json      ← all handles, Apr–Jun 2024
│   ├── tweets_Q3_2024.json      ← all handles, Jul–Sep 2024
│   └── tweets_Q4_2024.json      ← all handles, Oct–Dec 2024
├── logs/
│   ├── run_Q1_2024.log          ← which handles succeeded, failed, count
│   ├── run_Q2_2024.log
│   └── failed_handles.txt       ← handles that returned 0 results
└── combined/
    └── tweets_2024_all.json     ← merged after all 4 quarters done
```

---

## 9. What "Done" Looks Like

A successful collection is complete when:

```
✅ All 4 quarters covered: Jan 2024 – Dec 2024
✅ All 70 handles attempted (failures logged, not skipped silently)
✅ Minimum 50,000 tweets total across the year
✅ Monthly distribution: no single month has > 15% of total tweets
✅ Keyword filter applied: every tweet mentions at least one target brand/term
✅ Schema valid: all required fields present in every record
✅ Duplicates removed: no tweet_id appears twice across files
```

**Check monthly distribution like this:**

```python
import json
from collections import Counter

with open('tweets_2024_all.json') as f:
    tweets = json.load(f)

monthly = Counter(t['date'][:7] for t in tweets)
total   = len(tweets)

for month, count in sorted(monthly.items()):
    pct  = count / total * 100
    flag = "⚠️  TOO HIGH" if pct > 15 else "✅"
    print(f"{month}: {count:,} tweets ({pct:.1f}%) {flag}")
```

**Expected output:**
```
2024-01: 4,312 tweets (7.2%) ✅
2024-02: 3,891 tweets (6.5%) ✅
2024-03: 4,102 tweets (6.9%) ✅
2024-04: 4,567 tweets (7.6%) ✅
2024-05: 4,233 tweets (7.1%) ✅
2024-06: 4,891 tweets (8.2%) ✅
2024-07: 4,102 tweets (6.9%) ✅
2024-08: 5,012 tweets (8.4%) ✅
2024-09: 4,789 tweets (8.0%) ✅
2024-10: 5,102 tweets (8.5%) ✅
2024-11: 4,934 tweets (8.2%) ✅
2024-12: 5,203 tweets (8.7%) ✅
```

---

## 10. Common Mistakes to Avoid

| Mistake | Impact | Fix |
|---|---|---|
| Fetching all tweets from a handle without date filter | 80% data from last 2 months | Always use `since:` and `until:` in query |
| Not filtering by keyword | Irrelevant tweets about cricket, politics | Add keyword OR group to every search query |
| Fetching replies and retweets indiscriminately | Noisy data, duplicates | Set `is_reply: false` filter unless specifically needed |
| Running all 70 handles in one night | IP ban, rate limit | Split across 4 nights (one quarter per night) |
| Saving everything in one giant file | Hard to debug, slow to reload | One file per quarter |
| Not logging failures | Silent data gaps | Always log which handles returned 0 results |

---

## 11. Quick Start Checklist

```
□ twikit installed and Twitter session cookies configured
□ x-data.md parsed into list of 70 handles
□ Keywords list finalized (use Section 3.2 above)
□ Output folders created: twitter_data/raw/, logs/, combined/
□ Rate limit delays added to code (Section 6)
□ Schema matches Section 7 exactly
□ Test run: single handle, Q1 2024 only — verify output before full run
□ Run Q1 overnight → check log → run Q2 next night → and so on
□ After all 4 quarters: run deduplication + merge script
□ Validate monthly distribution (Section 9)
```

---

*This document covers everything needed to collect clean, usable, time-distributed Twitter data for RadarOne.ai. Once all 4 quarters are collected and validated, hand the combined file to the intelligence pipeline team for narrative analysis.*
