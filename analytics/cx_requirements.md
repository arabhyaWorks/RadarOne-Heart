# RadarOne CX Real-Time Intelligence Engine — Requirements
**Written:** 2026-03-02
**Purpose:** Formal requirements for the expanded 24/7 CX monitoring system.
Read this before building `cx/cx_scheduler.py` or any CX component.

---

## 1. CURRENT STATE (as of 2026-03-02)

| Script | What it does | Limitation |
|---|---|---|
| `cx/cx_monitor.py` | Keyword search monitor | 1 dedicated cookie per keyword → hard cap of 8 keywords |
| `cx/account_monitor.py` | 137 account timeline monitor | Fixed 30-min cycle for all accounts regardless of activity |

**Key architectural problem:** `cx_monitor.py` uses 1 cookie per keyword — no sharing. With 8 cookies, max 8 simultaneous keywords. We need 100+.

---

## 2. MONITORING SOURCES (4 types)

### 2.1 — Keyword Search (~170 keywords, 4 tiers)

#### HOW TWITTER KEYWORD SEARCH WORKS (important — read before editing lists)

Twitter search is **substring match**, not exact phrase. When we search `Sierra`, Twitter finds
any tweet containing the word "Sierra" — whether written as:
- "Tata Sierra launch"
- "new sierra price"
- "sierra by tata looks good"
- "#TataSierra"

So we use the **shortest unique model name** as the keyword. We do NOT need "Tata Sierra" AND
"Sierra" — "Sierra" alone catches everything.

**Exception — ambiguous words:** Some model names are common English words. Use `Brand Model`
for these to avoid noise:
| Ambiguous model | Use this keyword | Why |
|---|---|---|
| City (Honda) | `Honda City` | "city" = any city |
| Safari (Tata) | `Tata Safari` | safari trips, Africa |
| Swift (Maruti) | `Maruti Swift` | Swift = Taylor Swift, swift bird |
| Jazz (Honda) | `Honda Jazz` | Jazz music |
| Carnival (Kia) | `Kia Carnival` | carnival events |
| Sonet (Kia) | `Sonet` | unique enough, keep as-is |
| Glanza (Toyota) | `Glanza` | unique, keep as-is |

For all other models (`XUV700`, `Thar`, `Seltos`, `Nexon`, `Sierra`, etc.) — single word is fine.

---

**Tier 1 — Critical models, high-velocity discussion → poll every 1 min (25 keywords):**
```
XUV700, Thar, BE6e, Creta EV, Nexon EV, Seltos, Syros, Thar Roxx, XUV 3XO,
Punch EV, Scorpio N, XEV 9e, Curvv EV, Harrier EV, Ioniq 5,
Windsor EV, Grand Vitara, Sierra, XUV 7XO, BE 6e,
Kylaq, Kushaq, BYD Atto 3, EV6, Nexon
```
Note: Sierra = Tata Sierra (upcoming high-buzz EV). XUV 7XO = new Mahindra launch.
XEV 9e, XUV 7XO moved to Tier 1 because these are active launch discussions.
**Spelling variants** of Tier 1 models are in Tier 2B below — polled every 5 min (sufficient
since the canonical spelling is caught every 1 min already).

---

**Tier 2A — Brand names + remaining models → poll every 5 min (70 keywords):**
```
Tata Motors, Hyundai India, Kia India, Maruti Suzuki, Toyota India,
Honda Cars India, MG Motor India, Volkswagen India, Skoda India, OLA Electric,
Mahindra Electric, Ather Energy, BYD India,

XUV400, XUV300, Bolero, Alturas, Scorpio Classic, Marazzo,
Tata Safari, Harrier, Punch, Altroz, Tiago, Curvv, Tigor,
Venue, Alcazar, Exter, Verna, i20, Tucson, Ioniq 6,
Carens, Kia Carnival, Sonet,
Brezza, Maruti Swift, Baleno, Fronx, Jimny, Ertiga, Wagon R, Dzire, Invicto,
Fortuner, Innova, Hyryder, Taisor,
Glanza, Honda City, Honda Jazz, Amaze, Elevate, City eHEV,
Virtus, Taigun, Tiguan,
Hector Plus, ZS EV, Astor, Comet EV, MG Windsor,
Jeep Compass, Jeep Meridian,
Renault Kiger, Renault Kwid, Nissan Magnite,
BYD Seal, Citroen Basalt,
Ola S1 Pro, iQube, Ather 450X, Royal Enfield Guerrilla
```

**Tier 2B — Spelling variants of Tier 1 models → poll every 5 min (~18 keywords):**
Twitter users commonly misspell or omit spaces. These are the highest-frequency variants.
```
XUV7OO, XUV 700, Xuv700,
ScorpioN, Scorpio-N,
NexonEV, Nexon ev,
CretaEV, Creta ev, Creta-EV,
HarrierEV, Harrier ev,
CurvvEV,
BE6, XEV9e, XEV9,
Thar roxx, Tharroxx
```
Note: Twitter search is case-insensitive so "xuv700" and "XUV700" both match Tier 1.
Add only spacing and character-substitution variants that Twitter would NOT catch with
the canonical Tier 1 keyword (e.g., "XUV7OO" with letter O, not digit 0).

**Tier 2C — CX complaint vocabulary (auto-specific terms) → poll every 5 min (~35 keywords):**
Purpose: surface multi-brand systemic problems WITHOUT requiring brand name in the tweet.
These are auto-specific enough to have low noise. Feed into sentiment + complaint clustering.

Service & dealership:
```
"panel gap", "paint peel", "steering pulls", "brake noise", "airbag light",
"engine check light", "job card", "service advisor",
"warranty denied", "extended warranty", "spare parts delay", "parts not available"
```
Mechanical + powertrain (specific to auto context):
```
DCT, AMT, CVT,
"clutch judder", "gearbox noise", "turbo lag", "DPF regeneration", "EPC light"
```
EV-specific pain:
```
"range drop", "battery warranty", "charging error", "BMS fault",
"fast charging not working", "regen braking", "SOC drop",
"charger not working", "V2L not working"
```
Delivery & pricing:
```
"waiting period", "delivery delay", "on-road price", "dealer markup",
"insurance forced", "accessories forced", "allocation issue"
```

**Tier 2D — Variant / trim codes → poll every 5 min (~20 keywords):**
Owners and prospective buyers discuss specific trims, not just base model names.
Catching trim-level conversation gives insight into which variants drive buzz vs complaints.
```
AX7L, MX5, MX9,
"N Line", "GT Line", "X Line",
"Dark Edition", "Kaziranga", "Fearless", "Adventure edition",
"GR Sport",
"Sportline", "Monte Carlo",
"HTX+", "SX O", "SX(O)",
ZXi, "ZXi Plus",
"Gold edition", "Gravity edition"
```

---

**Tier 3 — Twitter handles as search terms → poll every 15 min (~85 OEM + media handles):**
Purpose: catches tweets that TAG these accounts (e.g., "@TataMotors when will Sierra deliver?").
Different from account_monitor (which watches the accounts' OWN tweets).

OEM & brand handles:
```
@TataMotors, @TataMotors_Cars, @TataCompanies, @TataNexon, @tatapunch,
@MahindraAuto, @Mahindra_Auto, @anandmahindra, @MahindraElectric,
@KiaInd, @HyundaiIndia, @Maruti_Corp, @MarutiSuzukiIndia, @Toyota_India,
@ToyotaKirloskar, @HondaCarIndia, @MGMotorIn, @SkodaIndia, @volkswagenindia,
@bhash, @OlaElectric, @AtherEnergy, @AtherHQ, @RoyalEnfield, @HeroMotoCorp,
@TVSMotorCo, @BajajAuto, @GlobalNCAP, @nitin_gadkari, @NHAI_Official,
@PiyushGoyal, @MORTHIndia, @siamindia, @FADA_India
```

High-engagement media / journalist handles (people tag to get opinions):
```
@MotorOctane, @MotorBeam, @PowerDrift, @carandbike, @autocarindiamag,
@rushlane, @odmag, @hormazdsorabjee, @sidpatankar, @SirishChandran,
@BunnyPunia, @CyrusDhabhar, @Ganikgagan, @ashishmasih1, @FasBeam,
@autocarindiamag, @evoIndia, @91wheels, @CarWale, @CarDekho, @BikeWale,
@V3Cars, @drivespark, @Zigwheels, @carblogindia,
@amitabhk87, @manukumarjain, @GoenkaPk, @ParthJindal11,
@TeslaClubIN, @pluginindia, @EVReporter
```

**Tier 3 — Dealer group handles as search terms → poll every 15 min (~55 handles):**
Purpose: catch customer complaints DIRECTED AT dealers (e.g., "@AdvaithHyundai my car has
been at your workshop 3 weeks!"). These are ground-level CX signals — owner frustration
at the point of service, not just brand-level.

Maruti Suzuki dealers:
```
@saiserviceindia, @popularmaruti, @CompetentMaruti, @Kataria_Autos, @Varun_Motors,
@Pasco_Maruti, @PremMotors, @MyCarPune, @Rohan_Motors, @TRSawhneyMotors,
@KTL_Maruti, @JamkashMaruti, @Chowgule_Auto, @MandoviMotors, @Motorcraft_Maruti,
@ShivamAutozone, @SKWheels, @ExcellAutovista, @Velox_Mulund, @Vitesse_Mumbai,
@Singla_Agency, @Rana_Motors, @Saya_Auto, @Shreyash_Auto, @Autovista_Maruti
```
Multi-OEM dealers:
```
@SahSanghi, @JakheteGroup, @Star_Motors, @SireeshAuto, @GroupLandmark,
@PPSMotors, @KuttukaranGroup, @Bhandari_Auto
```
Tata dealers:
```
@ppstata, @KeyMotors
```
Toyota dealers:
```
@NandiToyota, @GalaxyToyota, @UttamToyota, @RajeshMotors_Toyota
```
Other OEM dealers:
```
@GlobalSkoda, @AdvaithHyundai, @Trident_Hyundai, @PopularHyundai,
@KunHyundai, @HansHyundai, @BlueHyundai, @LambaHyundai, @HimgiriHyundai,
@KonceptHyundai, @RamaaHyundai, @UnityHyundai, @BaggaLink_Hyundai,
@NavnitMotors, @TridentRenault
```

---

**Tier 4 — Generic auto industry terms → poll every 30 min (~28 keywords):**

Launch & market:
```
"Auto Expo India", "Bharat Mobility", "car launch India", "new car India",
"SIAM annual", "India auto sales", "Indian car market", "auto sector India"
```
EV & policy:
```
"EV charging India", "EV subsidy India", "FAME scheme", "PLI auto India",
"electric vehicle India", "EV range India", "charging station India",
"electric car India", "hybrid car India", "flex fuel India"
```
Consumer issues:
```
"car waiting period", "car delivery delay India", "service center complaint",
"car recall India", "car price hike", "road safety India", "NCAP India",
"car insurance India", "car finance India"
```
Competition:
```
"Tesla India", "BYD India", "China car India", "luxury EV India"
```

**Tier 4 additions — Generic complaint terms (high noise, low poll) → poll every 30 min (~12 keywords):**
These are common words that generate noise outside auto context. Low poll frequency
acceptable since we catch the specific version via Tier 2C already.
```
"car rust India", "car rattling", "car vibration problem",
"clutch slipping", "gearbox problem", "engine stall",
"battery drain phone" is noise — use: "12V battery drain",
"EV fire India", "car fire India", "car breakdown India"
```

**Tier 4 additions — Recall / safety triggers → poll every 30 min (~10 keywords):**
These create sharp spike moments with massive sentiment swings. Low volume normally
but extremely high value when they fire.
```
recall, BNCAP, GNCAP, "ASEAN NCAP", "crash test India",
"OTA update", "software recall", "airbag recall",
"car fire recall", "NHTSA India"
```

**Keyword registry file:** `cx/keywords.json` — editable without touching code.
Format:
```json
{
  "tier1": [
    {"keyword": "XUV700", "interval_sec": 60, "last_seen_id": null},
    {"keyword": "Sierra", "interval_sec": 60, "last_seen_id": null},
    ...
  ],
  "tier2": [...],
  "tier3": [...],
  "tier4": [...]
}
```

**Maintenance rule:** When a new model launches, add to Tier 1. After 3 months of declining
discussion, move to Tier 2. Update `cx/keywords.json` directly — no code change needed.

---

### 2.2 — Account Timeline Monitoring (137 accounts, smart frequency)

Based on DB analysis: tweets per account from Jan 2025–Mar 2026 (~15 months).
See `analytics/reply_analysis_report.md` for full per-account stats.

**High-activity (>2 posts/day) → poll every 15 min (~15 accounts):**
```
@rushlane, @MotorBeam, @CarDekho, @CarWale, @91wheels, @odmag, @autox,
@autocarpro, @ETAuto, @autocarindiamag, @JagranNews, @NavbharatTimes,
@Mathrubhumi, @htTweets, @bsindia
```

**Medium-activity (0.5–2 posts/day) → poll every 60 min (~65 accounts):**
```
@TataMotors_Cars, @HyundaiIndia, @nitin_gadkari, @PiyushGoyal, @MORTHIndia,
@NHAI_Official, @anandmahindra, @bhash, @MotorOctane, @carandbike,
@BunnyPunia, @sidpatankar, @SkodaIndia, @volkswagenindia, @KiaInd,
@MGMotorIn, @HondaCarIndia, @Mahindra_Auto, @Maruti_Corp, @Toyota_India,
@PowerDrift, @hormazdsorabjee, @SirishChandran, @CyrusDhabhar, @BunnyPunia,
@MotorBeam, @carandbike, and remaining mid-tier accounts
```

**Low-activity (<0.5 posts/day) → poll every 4 hours (~57 accounts):**
```
@manukumarjain, @ParthJindal11, @GoenkaPk, @vinkeshgulati, @ACMAIndia,
@FADA_India, @siamindia, @SCI_Official, @GlobalNCAP, @TeslaClubIN,
@pluginindia, @EVReporter, all remaining accounts
```

**Dealer group accounts → poll every 4 hours (~55 accounts):**
Purpose: watch dealer OWN posts (new stock, offers, delivery events) AND collect their
replies to customer complaints. Dealer replies to irate customers are the richest CX signal
at the point-of-service level.

| Dealer | Handle | OEM | Region |
|---|---|---|---|
| Sai Service | @saiserviceindia | Maruti Suzuki | Mumbai, Pune, Goa |
| Popular Maruti | @popularmaruti | Maruti Suzuki | Kerala, TN |
| Competent Automobiles | @CompetentMaruti | Maruti Suzuki | Delhi NCR |
| Kataria Automobiles | @Kataria_Autos | Maruti Suzuki | Gujarat |
| Varun Motors | @Varun_Motors | Maruti Suzuki | AP, Telangana |
| Pasco Group | @Pasco_Maruti | Maruti, Tata | North India |
| Prem Motors | @PremMotors | Maruti Suzuki | Gwalior, Jaipur, Agra |
| My Car Pune | @MyCarPune | Maruti Suzuki | Pune, Mumbai |
| Rohan Motors | @Rohan_Motors | Maruti Suzuki | Delhi NCR, UP |
| TR Sawhney Motors | @TRSawhneyMotors | Maruti Suzuki | Delhi NCR |
| KTL Maruti | @KTL_Maruti | Maruti Suzuki | North India |
| Jamkash Vehicles | @JamkashMaruti | Maruti Suzuki | J&K |
| Chowgule Industries | @Chowgule_Auto | Maruti Suzuki | Goa |
| Mandovi Motors | @MandoviMotors | Maruti Suzuki | Bengaluru |
| Motorcraft | @Motorcraft_Maruti | Maruti Suzuki | Mumbai |
| Shivam Autozone | @ShivamAutozone | Maruti Suzuki | Mumbai |
| SK Wheels | @SKWheels | Maruti Suzuki | Mumbai |
| Excell Autovista | @ExcellAutovista | Maruti Suzuki | Mumbai |
| Velox Motors | @Velox_Mulund | Maruti Suzuki | Mumbai |
| Vitesse | @Vitesse_Mumbai | Maruti Suzuki | Mumbai |
| Singla Link | @Singla_Agency | Maruti Suzuki | Delhi |
| Rana Motors | @Rana_Motors | Maruti Suzuki | Delhi |
| Saya Automobiles | @Saya_Auto | Maruti Suzuki | Delhi |
| Shreyash Auto | @Shreyash_Auto | Maruti Suzuki | Delhi |
| Autovista | @Autovista_Maruti | Maruti Suzuki | Mumbai |
| Sah & Sanghi | @SahSanghi | Maruti, Mahindra | Mumbai |
| Jakhete Group | @JakheteGroup | Mahindra, Honda, Kia | Maharashtra |
| Star Group | @Star_Motors | Mahindra, Tata, Honda | MP |
| Sireesh Auto | @SireeshAuto | Mahindra | Bengaluru |
| Group Landmark | @GroupLandmark | Mercedes, Honda, VW, MG, Mahindra | National |
| PPS Motors | @PPSMotors | VW, Skoda, MG, Renault, Mahindra | Multi-state |
| Kuttukaran Group | @KuttukaranGroup | Tata, Honda, JLR | South India |
| Bhandari Automobile | @Bhandari_Auto | Maruti, Tata | West Bengal |
| PPS Tata | @ppstata | Tata | Chennai, Hyderabad |
| Key Motors | @KeyMotors | Tata | Bengaluru |
| Nandi Toyota | @NandiToyota | Toyota | Bengaluru |
| Galaxy Toyota | @GalaxyToyota | Toyota | New Delhi |
| Uttam Toyota | @UttamToyota | Toyota | Delhi NCR |
| Rajesh Motors | @RajeshMotors_Toyota | Toyota, Kia, VW | Rajasthan |
| Global Motocorp | @GlobalSkoda | Skoda | Kolkata |
| Advaith Hyundai | @AdvaithHyundai | Hyundai | Bengaluru |
| Trident Hyundai | @Trident_Hyundai | Hyundai | Bengaluru |
| Popular Hyundai | @PopularHyundai | Hyundai | Kerala |
| Kun Hyundai | @KunHyundai | Hyundai | Chennai, Hyderabad |
| Hans Hyundai | @HansHyundai | Hyundai | New Delhi |
| Blue Hyundai | @BlueHyundai | Hyundai | Bengaluru |
| Lamba Hyundai | @LambaHyundai | Hyundai | Delhi |
| Himgiri Hyundai | @HimgiriHyundai | Hyundai | Delhi NCR |
| Koncept Hyundai | @KonceptHyundai | Hyundai | Delhi |
| Ramaa Hyundai | @RamaaHyundai | Hyundai | Delhi |
| Unity Hyundai | @UnityHyundai | Hyundai | Delhi |
| Bagga Link | @BaggaLink_Hyundai | Hyundai | Delhi |
| Navnit Motors | @NavnitMotors | BMW, Maruti, Honda, JLR | Mumbai |
| Trident Renault | @TridentRenault | Renault | Bengaluru |

**Smart polling logic:** Each account's poll interval is determined at startup by looking at
its historical posting rate from the DB. Accounts that post rarely don't need 30-min polling.
Dealer accounts default to 4-hour polling — they post a few times/week (offers, deliveries).
If any dealer proves high-activity, move to medium (60-min) tier.

---

### 2.3 — Reply Tracking on Viral Tweets (NEW)

**Two-tier trigger system:**

**Tier A — High-signal accounts (enqueue earlier, before full virality):**
For accounts where we know every tweet gets replies (from DB analysis):
`@bhash`, `@anandmahindra`, `@MotorOctane`, `@BunnyPunia`, `@nitin_gadkari`,
`@Ganikgagan` — use lower threshold:
- `replies >= 10` at detection, OR `likes >= 200`

Rationale: @bhash averages 452 replies/tweet. If we wait for 20 replies, we already
missed the first 15 minutes of conversation. Catch it early.

**Tier B — All other accounts (standard viral threshold):**
- `replies >= 20` at time of detection, OR
- `likes >= 500` at time of detection

**Polling schedule after a tweet enters reply_watch:**
- Every 30 min for first 24 hours (48 fetches max)
- Every 4 hours for hours 24–72 (12 fetches)
- Stop after 72 hours (replies plateau, cost not worth it)

**Conversation expansion for keyword-discovered tweets:**
When `KeywordTask` finds a tweet with `replies >= 20` OR `likes >= 200`:
1. If the tweet is itself a reply (`in_reply_to_tweet_id` is set), fetch the root tweet
   to get brand context (the original complaint may name the brand; the reply won't)
2. Add the ROOT tweet to reply_watch, not the detected reply
This ensures we track the full thread, not just a mid-thread entry point.

**Method:** `client.search_tweet(f"conversation_id:{tweet_id}", product='Latest', count=20)`

**Quality filter:**
- Keep replies with `len(text) > 25 chars` only (remove emoji-only noise)
- Skip replies from verified OEM accounts replying to themselves (internal marketing)
- Skip replies where author has < 10 followers (bot/spam accounts)

**Storage:** `cx_live` table with:
- `source_type = 'reply'`
- `parent_tweet_id = original_tweet_id`

---

### 2.4 — Engagement Delta Tracking (NEW)

#### KEY INSIGHT: Account polls give engagement snapshots FOR FREE

When `account_monitor` calls `user.get_tweets(count=20)`, twikit returns the **current
engagement data (likes, retweets, replies, views) for ALL 20 returned tweets** in that
single API call — not just new tweets.

This means:
- Each account poll cycle already captures a time-stamped engagement snapshot for the
  account's last ~20 tweets, at zero extra API cost
- @TataMotors_Cars polled every 60 min → we automatically get hourly engagement snapshots
  for their last 20 tweets, for FREE
- 137 accounts × 20 tweets = ~2,740 tweets with engagement tracked per cycle, no extra calls

**Two-track engagement system:**

**Track A — Account-monitored tweets (FREE, via account timeline poll):**
Every time `AccountTask` runs and fetches tweets, write engagement for ALL returned tweets
(not just new ones) to `cx_engagement_snapshots`. Snapshot_num derived from time elapsed
since first seen. This gives dense, free coverage of all OEM and media tweets.

```python
# Inside AccountTask execution:
for tweet in all_returned_tweets:          # all 20, not just new ones
    snapshot_num = classify_snapshot(tweet.detected_at, now())  # 0/1/2/3/4/5
    upsert cx_engagement_snapshots (tweet_id, snapshot_num, likes, retweets, replies, views)
```

**Track B — Keyword-discovered tweets from random users (separate API call needed):**
Keyword search surfaces tweets from users NOT in our 137 monitored accounts.
For these, we need a separate EngagementTask if the tweet is high-engagement enough.

**Threshold to create EngagementTask for keyword-discovered tweets:**
- likes >= 100 at time of detection, OR
- replies >= 20 at time of detection

**Snapshot schedule:**
| Snapshot | Time after detection | Purpose |
|---|---|---|
| 0 | T+0 (immediately) | Baseline |
| 1 | T+1 hour | Early viral detection |
| 2 | T+4 hours | Peak / acceleration |
| 3 | T+12 hours | Mid-term |
| 4 | T+24 hours | Daily peak |
| 5 | T+48 hours | 2-day tail |

**What to track per snapshot:** likes, retweets, replies, views

**Storage:** `cx_engagement_snapshots` table (see Section 4)

**Use cases:**
- Detect tweets blowing up (likes 10 → 5,000 between T+1h and T+4h)
- Measure organic vs aided virality (brand reply at T+2h — did it help or hurt?)
- Identify if brand responses slow down negative conversations
- Build engagement velocity scores for trending alerts

---

## 3. COOKIE BUDGET

**Each cookie:** 150 req / 15 min = **10 req/min**

### Current state (8 cookies):
- cx_monitor: 8 keywords × 1 req/30s = 16 req/min total across 8 cookies → 2 req/min each
- account_monitor: 137/30min = 4.6 req/min aggregate → <1 per cookie
- Total: ~20 req/min | Available: 80 req/min | **Utilization: 25%**

### Expanded system (full keyword set + dealer handles + free engagement insight):
| Task | Count | Interval | Req/min |
|---|---|---|---|
| Tier 1 keywords | 25 | 1 min | 25.0 |
| Tier 2A brand + model keywords | 70 | 5 min | 14.0 |
| Tier 2B spelling variants | 18 | 5 min | 3.6 |
| Tier 2C CX complaint vocabulary | 35 | 5 min | 7.0 |
| Tier 2D variant/trim codes | 20 | 5 min | 4.0 |
| Tier 3 OEM + media handles | 85 | 15 min | 5.7 |
| Tier 3 dealer handles (keyword search) | 55 | 15 min | 3.7 |
| Tier 4 generic terms (original) | 28 | 30 min | 0.9 |
| Tier 4 complaint + recall additions | 22 | 30 min | 0.7 |
| Account — high activity | 15 | 15 min | 1.0 |
| Account — medium | 65 | 60 min | 1.1 |
| Account — low (existing) | 57 | 4 hr | 0.2 |
| Account — dealer handles (new) | 55 | 4 hr | 0.2 |
| Reply tracking (avg 50 active threads) | 50 | 30 min | 1.7 |
| Engagement snapshots — keyword-discovered | ~100 staggered | varies | 0.5 |
| **TOTAL** | | | **~70 req/min** |
| Available (8 cookies × 10 req/min) | | | **80 req/min** |
| **Utilization** | | | **~87%** |

Note: Account-monitored tweets get engagement snapshots FREE with each AccountTask call.
Only keyword-discovered high-engagement tweets need separate EngagementTask calls.

### Cookie verdict:
- **8 cookies is marginal** at ~87% utilization — no headroom for bursts (3+ viral tweets
  simultaneously will cause 429s and missed detection windows)
- **16 cookies is now strongly recommended** given the full keyword expansion:
  - Safety buffer for burst spikes (OLA fire news, brand recall = 10x normal traffic)
  - Redundancy when cookies expire/get banned (typically every 3-6 weeks)
  - Headroom to add more keywords/dealers without touching architecture
  - Target utilization at 16 cookies: **~44% (comfortable)**
- **Minimum viable:** 10 cookies (75% safe utilization)
- **Extra cookies needed: 2 minimum → 8 strongly recommended**

---

## 4. NEW DB SCHEMA

Run these once against NeonDB before building the scheduler:

```sql
-- Real-time CX live feed (new tweets detected by any monitor)
CREATE TABLE IF NOT EXISTS cx_live (
    id              BIGSERIAL PRIMARY KEY,
    tweet_id        TEXT NOT NULL UNIQUE,
    source_type     TEXT,          -- 'keyword_match' | 'account_timeline' | 'reply'
    keyword         TEXT,          -- keyword that surfaced this (if keyword_match)
    parent_tweet_id TEXT,          -- original tweet (if source_type='reply')
    author          TEXT,
    text            TEXT,
    likes           INT DEFAULT 0,
    retweets        INT DEFAULT 0,
    replies         INT DEFAULT 0,
    views           INT,
    lang            TEXT,
    tweet_date      TIMESTAMPTZ,
    detected_at     TIMESTAMPTZ DEFAULT NOW(),
    embedding       vector(1536),
    sentiment       TEXT,
    sentiment_score FLOAT,
    brand_mentions  TEXT[],
    cluster_id      INT
);
CREATE INDEX IF NOT EXISTS cx_live_detected_at ON cx_live (detected_at DESC);
CREATE INDEX IF NOT EXISTS cx_live_brand ON cx_live USING gin (brand_mentions);
CREATE INDEX IF NOT EXISTS cx_live_embedding ON cx_live USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 50);

-- Engagement snapshots over time (tracks how each tweet's engagement changes)
CREATE TABLE IF NOT EXISTS cx_engagement_snapshots (
    id           BIGSERIAL PRIMARY KEY,
    tweet_id     TEXT NOT NULL,
    snapshot_num INT,             -- 0=T+0, 1=T+1h, 2=T+4h, 3=T+12h, 4=T+24h, 5=T+48h
    likes        INT DEFAULT 0,
    retweets     INT DEFAULT 0,
    replies      INT DEFAULT 0,
    views        INT,
    captured_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (tweet_id, snapshot_num)
);
CREATE INDEX IF NOT EXISTS cx_snap_tweet ON cx_engagement_snapshots (tweet_id);

-- Add parent_id to existing content table (for reply linking in historical data)
ALTER TABLE content ADD COLUMN IF NOT EXISTS parent_id TEXT;
```

---

## 5. NEW ARCHITECTURE: Cookie Pool Scheduler

### The problem with current cx_monitor.py:
1 dedicated cookie per keyword → adding 100 keywords requires 100 cookies. Impossible.

### New model — shared cookie pool with time-slotted scheduling:
```
All tasks (keywords + accounts + reply threads + engagement checks)
→ sorted in a priority queue by next_due_at timestamp

Cookie pool (N Client objects)
→ each tracks: req_count in current 15-min window, window_reset_at

Main scheduler loop (every 0.1s):
  1. Pop all tasks where next_due_at <= now()
  2. Assign each to the least-loaded cookie that has budget remaining
  3. Execute task (async, non-blocking)
  4. Reschedule: push task back with next_due_at += interval
  5. New tweets found → write to cx_live, add to engagement_queue, check viral threshold
```

### Rate limit enforcement per cookie:
```python
class CookieWorker:
    max_req_per_window = 150        # Twitter's limit
    window_seconds = 900            # 15 minutes

    def can_execute(self) -> bool:
        if time.time() > self.window_reset_at:
            self.req_count = 0
            self.window_reset_at = time.time() + self.window_seconds
        return self.req_count < self.max_req_per_window
```

### Task types:
```python
KeywordTask(keyword, tier, interval_sec, last_seen_id)
  → client.search_tweet(keyword, product='Latest', count=20)
  → diff against last_seen_id
  → new tweets → cx_live, engagement_queue, check viral

AccountTask(handle, user_id, interval_sec, last_seen_id)
  → client.get_user_by_id(user_id) → user.get_tweets(count=20)  ← count=20, not 5
  → NEW tweets (id > last_seen_id): write to cx_live, check viral threshold
  → ALL 20 tweets: write engagement snapshot to cx_engagement_snapshots (FREE)
  → state update: save newest_id as last_seen_id
  KEY: one API call = new tweet detection + engagement tracking for 20 tweets

ReplyTask(tweet_id, watch_until, last_seen_id)
  → client.search_tweet(f"conversation_id:{tweet_id}", count=20)
  → diff against last_seen_id, filter len > 25
  → new replies → cx_live with source_type='reply'

EngagementTask(tweet_id, snapshot_num, scheduled_at)
  → client.get_tweet_by_id(tweet_id)
  → record snapshot to cx_engagement_snapshots
```

---

## 6. CONTINUOUS PIPELINE: cx_pipeline.py

Runs as a separate process alongside the scheduler. Two loops:

**Loop A — Embed (every 5 min):**
```sql
SELECT id, text FROM cx_live WHERE embedding IS NULL ORDER BY detected_at LIMIT 500
```
→ batch embed via OpenAI text-embedding-3-small
→ also extract brand_mentions via extract_brands()
→ UPDATE cx_live SET embedding = $1, brand_mentions = $2 WHERE id = $3

**Loop B — Sentiment (every 30 min):**
```sql
SELECT id, text FROM cx_live WHERE sentiment IS NULL AND embedding IS NOT NULL LIMIT 300
```
→ batch score via GPT-4o-mini (30 items per call, same as sentiment_analysis.py)
→ UPDATE cx_live SET sentiment = $1, sentiment_score = $2 WHERE id = $3

**Loop C — Cluster assignment (every 4 hours):**
```sql
SELECT id, embedding FROM cx_live WHERE cluster_id IS NULL AND embedding IS NOT NULL
```
→ for each new item: find nearest cluster centroid via cosine similarity
→ `SELECT cluster_id FROM cluster_labels ORDER BY embedding <=> $1 LIMIT 1`
→ UPDATE cx_live SET cluster_id = $1 WHERE id = $2

---

## 7. FILES TO BUILD

| File | Purpose | Build when |
|---|---|---|
| `cx/keywords.json` | Keyword registry (tier + interval + last_seen_id) | Before scheduler |
| `cx/cx_scheduler.py` | Unified scheduler — cookie pool + all 4 task types | After sentiment done |
| `cx/cx_pipeline.py` | Continuous embed + sentiment for cx_live | After scheduler stable |

**Files to keep (not replace):**
- `cx/cx_monitor.py` — still useful for quick 1-off keyword monitoring (keep as utility)
- `cx/account_monitor.py` — logic absorbed into scheduler but keep for reference

---

## 8. BUILD SEQUENCE

```
Step 1 (NOW):   Create this requirements doc ✅
                Update PROJECT_PLAN.md Section 12 with reference

Step 2 (NEXT):  DB migration — run Section 4 SQL against NeonDB
                Takes 2 minutes, no data risk (all IF NOT EXISTS)

Step 3:         Create cx/keywords.json — full keyword registry

Step 4:         Build cx/cx_scheduler.py — cookie pool + task scheduler

Step 5:         Run scheduler with --dry-run (no API calls, just shows queue)
                Then run live, verify cx_live table populates

Step 6:         Build cx/cx_pipeline.py — embed + sentiment on cx_live

Step 7 (FUTURE): When we have 16 cookies, no code change needed — just add cookie files
                  Scheduler auto-detects cookies in COOKIE_DIR
```

---

## 9. REFERENCE FILES

When building the scheduler, read these first:
- `cx/cx_monitor.py` — `monitor_keyword()` function, rate limit handling, seen_ids pattern
- `cx/account_monitor.py` — `fetch_batch()`, state.json pattern, asyncio.gather usage
- `analytics/sentiment_analysis.py` — batch scoring pattern (reuse for cx_pipeline.py)
- `embeddings/brands_config.py` — `extract_brands()` function
- `analytics/reply_analysis_report.md` — which accounts are high/medium/low activity (from real DB data)
- `embeddings/embed_tweets.py` — `embed_batch()` pattern (reuse for cx_pipeline.py)
