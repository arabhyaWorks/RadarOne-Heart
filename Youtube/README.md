# 🎯 Narrative Intelligence Platform — YouTube Data Pipeline

> **Market Focus:** Indian Automobile & Automotive YouTube Ecosystem
> **Channels Tracked:** 102 channels across Hindi, English, Tamil, Telugu, Malayalam, Kannada, Marathi, Gujarati, Punjabi, Bengali & Odia

---

## 📐 Architecture Overview

```
┌──────────────┐      ┌──────────────────┐      ┌────────────────────┐
│ channels.tsv │─────▶│ fetch_videos.py  │─────▶│ videos_data.json   │
│ (102 channels)│      │ (Phase 1 — Fast) │      │ (basic metadata)   │
└──────────────┘      └──────────────────┘      └────────┬───────────┘
                                                         │
                                                         ▼
                                                ┌──────────────────────┐
                                                │ enrich_videos.py     │
                                                │ (Phase 2 — Detailed) │
                                                └────────┬─────────────┘
                                                         │
                                                         ▼
                                                ┌────────────────────────┐
                                                │ videos_enriched.json   │
                                                │ (full metadata per vid)│
                                                └────────────────────────┘
```

---

## 📁 File Structure

| File | Purpose |
|------|---------|
| `channels.tsv` | Master list of 102 YouTube channels (TSV: id, name, language, subscribers, URL) |
| `fetch_videos.py` | **Phase 1** — Fetches up to 100 recent videos per channel (fast, flat extraction) |
| `enrich_videos.py` | **Phase 2** — Enriches each video with full metadata (likes, comments, tags, etc.) |
| `channel_info.py` | Standalone script to fetch a single channel's profile info |
| `videos_data.json` | Output of Phase 1 — ~9,000+ videos with basic metadata |
| `videos_enriched.json` | Output of Phase 2 — same videos with full metadata |

---

## ⚙️ Setup

### Requirements

```bash
pip install yt-dlp
```

> **Note:** Python 3.10+ recommended. Works on 3.9 but shows deprecation warnings.

---

## 🚀 How to Run

### Phase 1 — Fetch Video List (Fast ~15 min)

Reads `channels.tsv` and extracts up to 100 recent videos per channel using **flat extraction** (reads channel page only, no individual video requests).

```bash
python3 fetch_videos.py
# or with custom files:
python3 fetch_videos.py channels.tsv videos_data.json
```

**What it does:**
1. Parses `channels.tsv` — handles both direct YouTube URLs and Google search wrapper URLs
2. Cleans URLs — always appends `/videos` to channel URLs to get the uploads list
3. Fetches video entries using `yt-dlp` with `extract_flat` mode
4. If a URL returns 404, **auto-fallback** searches YouTube for the channel name and resolves the correct URL
5. Saves incrementally after each channel (crash-safe)

**Output fields:** `channel_name`, `video_id`, `title`, `url`, `view_count`, `duration`, `description`

---

### Phase 2 — Enrich with Full Metadata (~60 min)

Visits each video's individual page to extract detailed metadata using **concurrent workers**.

```bash
python3 enrich_videos.py
# or with custom files and worker count:
python3 enrich_videos.py videos_data.json videos_enriched.json 5
```

**Arguments:**
| Arg | Default | Description |
|-----|---------|-------------|
| 1 | `videos_data.json` | Input file (from Phase 1) |
| 2 | `videos_enriched.json` | Output file |
| 3 | `5` | Number of concurrent workers |

**What it does:**
1. Loads the flat video list from Phase 1
2. Spawns N concurrent workers (ThreadPoolExecutor)
3. Each worker fetches full metadata for one video at a time via `yt-dlp`
4. Skips already-enriched videos (`_enriched: true`) — **supports resume**
5. Saves every 25 videos (crash-safe)

**Additional fields after enrichment:**

| Field | Example |
|-------|---------|
| `upload_date` | `20260223` (YYYYMMDD) |
| `like_count` | `5202` |
| `comment_count` | `361` |
| `tags` | `["motoroctane", "tata sierra", ...]` |
| `thumbnail` | `https://i.ytimg.com/vi_webp/.../maxresdefault.webp` |
| `categories` | `["Autos & Vehicles"]` |
| `channel_id` | `UCSXOsOIzeJqJb4h0QlimDww` |
| `channel_url` | `https://www.youtube.com/channel/...` |
| `language` | `hi` / `en` / `null` |
| `live_status` | `not_live` / `was_live` |
| `availability` | `public` / `unlisted` |

---

## 📊 Monitoring Progress

```bash
# Check enrichment progress
python3 -c "
import json
d = json.load(open('videos_enriched.json'))
enriched = sum(1 for v in d if v.get('_enriched'))
errors = sum(1 for v in d if v.get('_enrich_error'))
print(f'Enriched: {enriched}/{len(d)} | Errors: {errors}')
"

# Check if process is still running
ps aux | grep enrich_videos | grep -v grep
```

---

## 🧠 URL Handling Logic

Many channels in the master list have different URL formats. The pipeline handles all of them:

| URL Format | Example | Handling |
|------------|---------|----------|
| `@handle` | `youtube.com/@Biturbomedia` | Append `/videos` |
| `/c/` custom | `youtube.com/c/GaganChoudhary` | Append `/videos` |
| `/user/` legacy | `youtube.com/user/autocarindia1` | Append `/videos` |
| `/channel/` ID | `youtube.com/channel/UC...` | Append `/videos` |
| Google search wrapper | `google.com/search?q=https://youtube.com/...` | Extract real URL from `q` param, then append `/videos` |
| 404 / Dead URL | Old `/user/` links | Auto-fallback: search YouTube for channel name |

---

## 🗂️ Channel Coverage

**102 channels** across multiple categories and languages:

| Category | Channels | Languages |
|----------|----------|-----------|
| Car Reviews & News | ~40 | Hindi, English |
| Bikes & Motovlogs | ~10 | Hindi |
| Regional Auto Content | ~25 | Tamil, Telugu, Malayalam, Kannada, Marathi, Gujarati, Punjabi, Bengali, Odia |
| Used Car Dealers | ~8 | Hindi, English |
| Tech + Auto Crossover | ~5 | Hindi, English |
| EV / Electric Vehicles | ~4 | Hindi, English |
| Detailing / Mods / Mechanic | ~5 | Hindi |
| Trucking / Tractors / Offroad | ~5 | Hindi |

---

## 🔜 Next Steps

1. **Analyze** — Once enrichment is complete, filter & rank videos by views, engagement (likes/comments ratio), and recency
2. **Select videos** for deep narrative analysis based on the enriched data
3. **Transcript extraction** — Pull transcripts/subtitles for selected videos using `yt-dlp --write-subs`
4. **Narrative analysis** — Run NLP/LLM analysis on transcripts to identify key themes, brand mentions, sentiment patterns across the Indian automobile market
