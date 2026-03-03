# RadarOne — Twitter CX Monitor
**Module:** `cx/cx_monitor.py`  
**Purpose:** Real-time detection of brand mentions on Twitter/X, across multiple keywords simultaneously.

---

## What This Does

Any tweet mentioning a tracked brand keyword (e.g. `"tata sierra"`) is detected and printed within **30–60 seconds** of posting. Supports monitoring up to 8 brands simultaneously, each color-coded.

**Proven in live test (Mar 2, 2026):**
- `@animesh_creaton` — "Tata sierra is worst car..." → detected in 30s ✅
- `@BindArun10335` — "Kia seltos is now running smooth" → detected in 30s ✅
- `@grok` (8.1M followers) — Tata Sierra analysis → detected in 30s ✅
- `@cqnow_` — Hyundai Creta sales data → detected in 30s ✅

---

## How to Run

```bash
cd /Users/macbookairm1/Documents/cc-works/radarone-ai

# Single keyword
twitter/Sementic/venv/bin/python3 cx/cx_monitor.py --keywords "tata sierra"

# Multiple keywords simultaneously (recommended)
twitter/Sementic/venv/bin/python3 cx/cx_monitor.py \
  --keywords "tata sierra" "mahindra xuv700" "hyundai creta" "kia seltos" "maruti breza" \
  --interval 30

# Faster polling (15s) with more results per poll
twitter/Sementic/venv/bin/python3 cx/cx_monitor.py \
  --keywords "tata sierra" "mahindra xuv700" \
  --interval 15 --results 50

# Stop: Ctrl+C
```

> ⚠️ Use `--keywords` (plural), not `--keyword`.

---

## Sample Output

```
======================================================================
  🛰️  RadarOne CX Monitor — Multi-Keyword Watch
======================================================================
  ● "tata sierra"     →  cookies.json
  ● "mahindra xuv700" →  cookies2.json
  ● "hyundai creta"   →  cookies3.json
  Polling  : every 30s per keyword
======================================================================

  [14:06:51] [tata sierra]     ✅ Seeded 20 tweets. Watching for new...
  [14:06:51] [mahindra xuv700] ✅ Seeded 20 tweets. Watching for new...
  [14:06:51] [hyundai creta]   ✅ Seeded 20 tweets. Watching for new...

──────────────────────────────────────────────────────────────────────
🔔  NEW TWEET  [14:12:02]  keyword: "kia seltos"
──────────────────────────────────────────────────────────────────────
👤  @BindArun10335  (Arun Bind)  |  0 followers  |  lang: en
🕐  Mon Mar 02 08:40:32 +0000 2026

   Kia seltos is now running smooth

❤️  0  🔁 0  👁️ —
🔗  https://x.com/BindArun10335/status/2028389982952624444
──────────────────────────────────────────────────────────────────────
```

---

## Technical Architecture

```
Twitter/X (public tweets)
        │
        │  twikit search_tweet(keyword, product="Latest")
        │  ← polls every 30s using authenticated cookie session
        ▼
  ┌─────────────────────────────────────────────┐
  │  Keyword 1 "tata sierra"  → cookies.json   │
  │  Keyword 2 "mahindra"     → cookies2.json  │  asyncio.gather()
  │  Keyword 3 "hyundai"      → cookies3.json  │  (all run in parallel)
  │  Keyword 4 "kia seltos"   → cookies4.json  │
  │  Keyword 5 "maruti breza" → cookies5.json  │
  └─────────────────────────────────────────────┘
        │
        ▼
  Seen-IDs Set (per keyword, in-memory)
  — first poll: silently seed existing tweets
  — subsequent polls: only show NEW tweet IDs
        │
        ▼
  Terminal Output (color-coded per keyword)
```

### Key Design Decisions

| Decision | Reason |
|---|---|
| `product="Latest"` | Chronological order — newest tweets first, not algorithmic |
| One dedicated cookie per keyword | No cross-keyword interference, no rate-limit sharing |
| First-poll seeding | Avoids flooding terminal with old tweets on startup |
| 404 → skip poll silently | Twitter returns 404 for no-results, not an auth error |
| 429 → wait 15 min | Twitter's rate-limit window is 15 min; wait it out |
| Visible error on poll #1 failure | Know immediately if a keyword/cookie is broken |
| Periodic warning every 10 polls | ~5 min reminder if a keyword keeps failing |

---

## Cookie Assignment & Troubleshooting

Keywords are assigned cookies **in the order listed**:

```bash
--keywords "A" "B" "C" "D" "E"
#            ↓    ↓    ↓    ↓    ↓
#       cookies  cookies2  cookies3  cookies4  cookies5
```

**If a keyword shows `⚠️ No results on first poll`:**

The assigned cookie may be search-rate-limited from a previous run. Fix: move that keyword to a later position in the list so it gets a fresh cookie.

```bash
# "tata sierra" was on cookies.json (exhausted) — move it last to get cookies6.json
--keywords "maruti breza" "mahindra xuv700" "hyundai creta" "kia seltos" "tata sierra"
```

---

## Rate Limit Math (Safe for Overnight)

| Keywords | Interval | Requests per 15min per cookie | Limit | Safe? |
|---|---|---|---|---|
| 1 | 30s | 30 | 150 | ✅ 20% used |
| 5 | 30s | 30 each (different cookies) | 150 | ✅ 20% used |
| 8 | 30s | 30 each (different cookies) | 150 | ✅ 20% used |
| 1 | 6s | 150 | 150 | ⚠️ At limit |

At 30s interval: each cookie uses **20% of its allowance**. Safe to run all night with up to 8 keywords.

---

## Limitations

### 1. Coverage ~70–80%, not 100%
Twitter's search API filters low-follower / new accounts from results. This is Twitter's spam filter — not fixable without the paid Firehose API (`$50k+/yr`).

### 2. Polling latency, not true streaming
Poll-every-N-seconds approach. Min practical interval = 15s.

### 3. Session-based (no API key)
Uses browser cookies via `twikit`. Cookies expire after a few weeks. Update files in `twitter/Sementic/cookies/` when they do.

### 4. No persistence
Detected tweets print to terminal only — not saved to DB yet. Next step: write to NeonDB `cx_alerts` table.

### 5. Twitter only
Reddit and YouTube comments require separate polling scripts.

---

## Competitive Context

| Platform | Tech | Coverage | Cost |
|---|---|---|---|
| **RadarOne (current)** | twikit cookie sessions | ~70–80% | $0 |
| Twitter Basic API | Official search API | ~75–85% | $100/mo |
| Brandwatch / Meltwater | Twitter Firehose | 100% | $50k+/yr |

---

## Files

```
cx/
├── cx_monitor.py        ← the live monitor script
└── TWITTER_CX_DOC.md   ← this file
```

---

## Next Steps

- [ ] Save detected tweets to NeonDB `cx_alerts` table
- [ ] Add AI classifier: complaint / praise / neutral
- [ ] Streamlit live dashboard reading from `cx_alerts`
- [ ] Slack webhook alert for high-follower tweets
- [ ] Reddit and YouTube comments monitoring
