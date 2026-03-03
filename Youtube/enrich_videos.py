"""
Narrative Intelligence Platform — Video Detail Enricher
========================================================
Takes the flat video list (videos_data.json) and fetches full metadata
for each video using yt-dlp with concurrent workers.

Extracts: upload_date, like_count, comment_count, tags, thumbnail,
          channel_id, channel_url, categories, language, etc.

Usage:
    python3 enrich_videos.py                                    # defaults
    python3 enrich_videos.py videos_data.json enriched.json 10  # custom
"""

import json
import sys
import os
import time
import yt_dlp
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime


def enrich_video(video: dict) -> dict:
    """Fetch full metadata for a single video and merge it into the dict."""
    vid_id = video.get("video_id")
    if not vid_id:
        return video

    url = f"https://www.youtube.com/watch?v={vid_id}"

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "no_check_certificates": True,
        "cookiesfrombrowser": ("chrome",),   # uses your Chrome cookies → bypasses bot check
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            if info is None:
                video["_enrich_error"] = "yt-dlp returned None"
                return video

            # Merge rich fields
            video["upload_date"]    = info.get("upload_date")        # YYYYMMDD
            video["like_count"]     = info.get("like_count")
            video["comment_count"]  = info.get("comment_count")
            video["view_count"]     = info.get("view_count")         # update with fresh count
            video["duration"]       = info.get("duration")
            video["description"]    = info.get("description")
            video["tags"]           = info.get("tags")
            video["categories"]     = info.get("categories")
            video["channel_id"]     = info.get("channel_id")
            video["channel_url"]    = info.get("channel_url")
            video["thumbnail"]      = info.get("thumbnail")
            video["language"]       = info.get("language")
            video["live_status"]    = info.get("live_status")
            video["age_limit"]      = info.get("age_limit")
            video["availability"]   = info.get("availability")
            video["_enriched"]      = True

    except Exception as e:
        video["_enrich_error"] = str(e)

    return video


def main():
    input_file  = sys.argv[1] if len(sys.argv) > 1 else "videos_data.json"
    output_file = sys.argv[2] if len(sys.argv) > 2 else "videos_enriched.json"
    workers     = int(sys.argv[3]) if len(sys.argv) > 3 else 5

    if not os.path.exists(input_file):
        print(f"❌ File {input_file} not found.")
        return

    with open(input_file, "r", encoding="utf-8") as f:
        videos = json.load(f)

    # Skip already enriched videos (for resume support)
    to_enrich = [v for v in videos if not v.get("_enriched")]
    already_done = len(videos) - len(to_enrich)

    print(f"📋 Total videos       : {len(videos)}")
    print(f"✅ Already enriched   : {already_done}")
    print(f"🔄 To enrich          : {len(to_enrich)}")
    print(f"👷 Workers            : {workers}")
    print(f"⏱  Estimated time     : ~{len(to_enrich) * 2 / workers / 60:.0f} minutes")
    print()

    # Build an index so we can update in-place
    video_index = {v["video_id"]: v for v in videos if v.get("video_id")}

    completed = 0
    errors = 0
    start_time = time.time()
    save_interval = 25  # save every N videos

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(enrich_video, v): v["video_id"]
            for v in to_enrich
        }

        for future in as_completed(futures):
            vid_id = futures[future]
            try:
                enriched = future.result()
                # Update the original list in-place
                if vid_id in video_index:
                    video_index[vid_id].update(enriched)
                completed += 1
                if enriched.get("_enrich_error"):
                    errors += 1

                # Progress
                elapsed = time.time() - start_time
                rate = completed / elapsed if elapsed > 0 else 0
                remaining = (len(to_enrich) - completed) / rate if rate > 0 else 0

                if completed % 10 == 0 or completed == len(to_enrich):
                    print(
                        f"  [{completed}/{len(to_enrich)}] "
                        f"{rate:.1f} vid/s | "
                        f"~{remaining/60:.0f}m left | "
                        f"errors: {errors}"
                    )

                # Incremental save
                if completed % save_interval == 0:
                    with open(output_file, "w", encoding="utf-8") as out_f:
                        json.dump(videos, out_f, indent=2, ensure_ascii=False)

            except Exception as e:
                errors += 1
                print(f"  ❌ {vid_id}: {e}")

    # Final save
    with open(output_file, "w", encoding="utf-8") as out_f:
        json.dump(videos, out_f, indent=2, ensure_ascii=False)

    elapsed = time.time() - start_time
    print()
    print("=" * 60)
    print(f"✅ Enrichment complete!")
    print(f"📊 Total enriched     : {completed}")
    print(f"❌ Errors             : {errors}")
    print(f"⏱  Time taken         : {elapsed/60:.1f} minutes")
    print(f"📄 Saved to           : {output_file}")
    print("=" * 60)


if __name__ == "__main__":
    main()
