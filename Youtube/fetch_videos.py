"""
Narrative Intelligence Platform — YouTube Video Fetcher
========================================================
Fetches up to 100 recent videos per channel from a TSV list of channels.
Extracts: video_id, title, view_count, duration, upload_date, description,
          like_count, comment_count, thumbnail, tags, etc.

Usage:
    python3 fetch_videos.py                          # uses channels.tsv → videos_data.json
    python3 fetch_videos.py channels.tsv output.json # custom files
"""

import json
import urllib.parse
import re
import yt_dlp
import time
import os
import sys
from datetime import datetime


# ─── URL helpers ────────────────────────────────────────────────────────────────

def clean_url(raw_url: str) -> str:
    """
    1. Extract the real YouTube URL from a Google search wrapper.
    2. Always append /videos so yt-dlp fetches the uploads playlist,
       not just the channel tabs.
    """
    url = raw_url.strip()

    # Unwrap Google search redirect
    if "google.com/search" in url:
        parsed = urllib.parse.urlparse(url)
        query_params = urllib.parse.parse_qs(parsed.query)
        if "q" in query_params:
            url = urllib.parse.unquote(query_params["q"][0])

    url = url.rstrip("/")

    # Strip any existing tab suffix so we can re-append /videos cleanly
    tab_pattern = re.compile(r"/(videos|shorts|streams|live|playlists|community|about|featured)$", re.I)
    url = tab_pattern.sub("", url)

    # Always point to /videos tab for full uploads listing
    url += "/videos"

    return url


# ─── Channel video fetcher ──────────────────────────────────────────────────────

def get_channel_videos(channel_name: str, channel_url: str,
                       max_videos: int = 100, is_fallback: bool = False) -> list:
    """Fetch up to *max_videos* from the given YouTube channel URL."""

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",   # keep it flat — no full video download
        "playlistend": max_videos,
        "skip_download": True,
        "ignoreerrors": True,            # skip unavailable videos silently
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(channel_url, download=False)

            if info is None:
                raise RuntimeError("yt-dlp returned None")

            videos = []
            entries = info.get("entries") or []
            for entry in entries:
                if not entry:
                    continue
                vid_id = entry.get("id")
                if not vid_id:
                    continue
                # Skip non-video entries (tabs, playlists, etc.)
                if entry.get("_type") == "playlist" or entry.get("ie_key") == "YoutubeTab":
                    continue

                video_data = {
                    "channel_name": channel_name,
                    "video_id": vid_id,
                    "title": entry.get("title"),
                    "url": entry.get("url") or f"https://www.youtube.com/watch?v={vid_id}",
                    "view_count": entry.get("view_count"),
                    "duration": entry.get("duration"),
                    "upload_date": entry.get("upload_date"),           # YYYYMMDD
                    "description": entry.get("description"),
                    "like_count": entry.get("like_count"),
                    "comment_count": entry.get("comment_count"),
                    "channel_id": entry.get("channel_id"),
                    "channel_url": entry.get("channel_url"),
                    "thumbnail": entry.get("thumbnail"),
                    "tags": entry.get("tags"),
                    "live_status": entry.get("live_status"),
                }
                videos.append(video_data)

            return videos

    except Exception as e:
        print(f"  ⚠  Error: {e}")

        # ── Fallback: search YouTube for the channel name, get its URL ──
        if not is_fallback:
            print(f"  🔄 Trying YouTube search fallback for '{channel_name}'…")
            search_opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "playlistend": 1,
            }
            try:
                with yt_dlp.YoutubeDL(search_opts) as search_ydl:
                    res = search_ydl.extract_info(
                        f"ytsearch1:{channel_name} youtube channel", download=False
                    )
                    if res and "entries" in res and res["entries"]:
                        hit = res["entries"][0]
                        new_url = hit.get("channel_url")
                        if new_url:
                            new_url = new_url.rstrip("/") + "/videos"
                            print(f"  ✅ Fallback found: {new_url}")
                            return get_channel_videos(
                                channel_name, new_url, max_videos, is_fallback=True
                            )
            except Exception as e2:
                print(f"  ❌ Fallback also failed: {e2}")

        return []


# ─── Main ────────────────────────────────────────────────────────────────────────

def main():
    channels_file = sys.argv[1] if len(sys.argv) > 1 else "channels.tsv"
    output_file   = sys.argv[2] if len(sys.argv) > 2 else "videos_data.json"

    if not os.path.exists(channels_file):
        print(f"❌ File {channels_file} not found.")
        return

    # ── Parse channels TSV ──
    channels = []
    with open(channels_file, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 5:
                channels.append((parts[1].strip(), parts[4].strip()))
            elif len(parts) >= 2:
                channels.append((parts[1].strip(), parts[-1].strip()))

    print(f"📋 Loaded {len(channels)} channels from {channels_file}")

    # ── Resume: load existing data and find already-fetched channels ──
    all_videos = []
    done_channels = set()

    if os.path.exists(output_file):
        with open(output_file, "r", encoding="utf-8") as f:
            all_videos = json.load(f)
        done_channels = {v["channel_name"] for v in all_videos if v.get("channel_name")}
        print(f"▶  Resuming — {len(done_channels)} channels already done, {len(all_videos)} videos loaded")
    print()

    failed_channels = []

    for i, (name, raw_url) in enumerate(channels):
        if name in done_channels:
            print(f"[{i+1}/{len(channels)}] {name}  ⏭  already done, skipping")
            continue

        url = clean_url(raw_url)
        print(f"[{i+1}/{len(channels)}] {name}")
        print(f"  URL → {url}")

        videos = get_channel_videos(name, url, max_videos=100)
        if videos:
            all_videos.extend(videos)
            done_channels.add(name)
            print(f"  ✅ {len(videos)} videos extracted.  [total: {len(all_videos)}]\n")
        else:
            failed_channels.append(name)
            print(f"  ❌ 0 videos extracted.\n")

        # Save incrementally after each channel
        with open(output_file, "w", encoding="utf-8") as out_f:
            json.dump(all_videos, out_f, indent=2, ensure_ascii=False)

        time.sleep(1)  # polite delay

    # ── Summary ──
    print("=" * 60)
    print(f"✅ Total videos extracted : {len(all_videos)}")
    print(f"📄 Data saved to          : {output_file}")
    if failed_channels:
        print(f"⚠  Failed channels ({len(failed_channels)}):")
        for ch in failed_channels:
            print(f"   - {ch}")
    print("=" * 60)


if __name__ == "__main__":
    main()
