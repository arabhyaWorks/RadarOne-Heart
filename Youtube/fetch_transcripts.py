"""
fetch_transcripts.py — YouTube Transcript Fetcher
==================================================
Fetches auto-generated / manual captions for a list of videos using yt-dlp.
Supports English and Hindi. Saves one JSON file per video with full transcript text.

Input  : videos_data.json  (from fetch_videos.py)
Output : transcripts/{video_id}.json  (one file per video)

Usage:
    python3 fetch_transcripts.py                          # all videos from videos_data.json
    python3 fetch_transcripts.py --input filtered.json    # specific video list
    python3 fetch_transcripts.py --video VIDEO_ID         # single video test
    python3 fetch_transcripts.py --workers 4              # parallel workers (default: 3)
    python3 fetch_transcripts.py --resume                 # skip already-done videos
"""

import json
import os
import sys
import re
import time
import argparse
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import yt_dlp


# ── Config ─────────────────────────────────────────────────────────────────────

OUTPUT_DIR   = "transcripts"
LANGS        = ["en", "hi", "en-IN", "hi-IN"]   # preference order

# ── VTT / SRT parser ──────────────────────────────────────────────────────────

def clean_vtt(raw: str) -> str:
    """
    Strip VTT/SRT markup and timing lines, return plain readable text.
    Deduplicates consecutive identical lines (common in YouTube auto-captions).
    """
    # Remove WEBVTT header
    text = re.sub(r"WEBVTT.*?\n\n", "", raw, flags=re.DOTALL)
    # Remove timing lines  (00:00:01.000 --> 00:00:03.000)
    text = re.sub(r"\d{2}:\d{2}:\d{2}[.,]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[.,]\d{3}[^\n]*\n", "", text)
    # Remove SRT sequence numbers
    text = re.sub(r"^\d+\s*$", "", text, flags=re.MULTILINE)
    # Remove VTT tags like <00:00:01.000><c>word</c>
    text = re.sub(r"<[^>]+>", "", text)
    # Clean up extra whitespace
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    # Deduplicate consecutive identical lines (YouTube repeat captions)
    deduped = []
    for line in lines:
        if not deduped or line != deduped[-1]:
            deduped.append(line)
    return " ".join(deduped)


# ── Single video transcript fetch ─────────────────────────────────────────────

def fetch_transcript(video: dict) -> dict:
    """
    Fetch transcript for one video. Returns a result dict.
    """
    vid_id       = video.get("video_id") or video.get("id")
    channel_name = video.get("channel_name", "")
    title        = video.get("title", "")
    url          = f"https://www.youtube.com/watch?v={vid_id}"

    result = {
        "video_id":     vid_id,
        "channel_name": channel_name,
        "title":        title,
        "url":          url,
        "upload_date":  video.get("upload_date"),
        "view_count":   video.get("view_count"),
        "lang_used":    None,
        "transcript":   None,
        "word_count":   0,
        "source":       None,   # "manual" | "auto"
        "fetched_at":   datetime.utcnow().isoformat(),
        "error":        None,
    }

    ydl_opts = {
        "quiet":              True,
        "no_warnings":        True,
        "skip_download":      True,
        "writesubtitles":     True,       # manual captions
        "writeautomaticsub":  True,       # auto-generated
        "subtitleslangs":     LANGS,
        "subtitlesformat":    "vtt",
        "no_check_certificates": True,
        "cookiesfrombrowser": ("chrome",),  # bypass YouTube bot detection
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            if info is None:
                result["error"] = "yt-dlp returned None"
                return result

            # Check manual subtitles first, then auto-captions
            subtitles  = info.get("subtitles") or {}
            auto_caps  = info.get("automatic_captions") or {}

            chosen_lang = None
            chosen_data = None
            source      = None

            for lang in LANGS:
                if lang in subtitles and subtitles[lang]:
                    chosen_lang = lang
                    chosen_data = subtitles[lang]
                    source      = "manual"
                    break

            if not chosen_lang:
                for lang in LANGS:
                    if lang in auto_caps and auto_caps[lang]:
                        chosen_lang = lang
                        chosen_data = auto_caps[lang]
                        source      = "auto"
                        break

            if not chosen_lang:
                result["error"] = "no_transcript_available"
                return result

            # chosen_data is a list of format dicts with 'url' or 'data'
            # prefer vtt format
            vtt_url = None
            for fmt in chosen_data:
                if fmt.get("ext") == "vtt" or "vtt" in fmt.get("url", ""):
                    vtt_url = fmt.get("url")
                    break
            if not vtt_url and chosen_data:
                vtt_url = chosen_data[0].get("url")

            if not vtt_url:
                result["error"] = "no_vtt_url_found"
                return result

            # Download the VTT file content
            import urllib.request
            with urllib.request.urlopen(vtt_url, timeout=30) as resp:
                raw_vtt = resp.read().decode("utf-8", errors="ignore")

            transcript_text = clean_vtt(raw_vtt)

            result["lang_used"]  = chosen_lang
            result["transcript"] = transcript_text
            result["word_count"] = len(transcript_text.split())
            result["source"]     = source

    except Exception as e:
        result["error"] = str(e)

    return result


# ── Worker wrapper ─────────────────────────────────────────────────────────────

def worker(video: dict) -> dict:
    try:
        return fetch_transcript(video)
    except Exception as e:
        return {
            "video_id": video.get("video_id"),
            "error":    str(e),
        }


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="YouTube transcript fetcher")
    parser.add_argument("--input",   default="videos_data.json",
                        help="Input JSON file with video list")
    parser.add_argument("--video",   default=None,
                        help="Single video ID to test")
    parser.add_argument("--workers", type=int, default=3,
                        help="Parallel workers (default: 3)")
    parser.add_argument("--resume",  action="store_true",
                        help="Skip videos already in transcripts/ folder")
    parser.add_argument("--min-views", type=int, default=0,
                        help="Only fetch transcripts for videos with at least N views")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(f"{OUTPUT_DIR}/logs", exist_ok=True)

    log_path = f"{OUTPUT_DIR}/logs/fetch_transcripts.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.FileHandler(log_path, mode="a"),
            logging.StreamHandler(),
        ],
    )
    logger = logging.getLogger("transcripts")

    # ── Single video test mode ──
    if args.video:
        logger.info(f"Single video test: {args.video}")
        result = fetch_transcript({"video_id": args.video, "title": "test"})
        out_path = f"{OUTPUT_DIR}/{args.video}.json"
        with open(out_path, "w") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        if result.get("transcript"):
            preview = result["transcript"][:300]
            logger.info(f"  Lang   : {result['lang_used']} ({result['source']})")
            logger.info(f"  Words  : {result['word_count']:,}")
            logger.info(f"  Preview: {preview}...")
            logger.info(f"  Saved  : {out_path}")
        else:
            logger.warning(f"  Error: {result.get('error')}")
        return

    # ── Load video list ──
    if not os.path.exists(args.input):
        logger.error(f"Input file not found: {args.input}")
        sys.exit(1)

    with open(args.input) as f:
        videos = json.load(f)

    logger.info(f"")
    logger.info(f"{'='*65}")
    logger.info(f"  fetch_transcripts.py")
    logger.info(f"  Input    : {args.input} ({len(videos)} videos)")
    logger.info(f"  Output   : {OUTPUT_DIR}/{{video_id}}.json")
    logger.info(f"  Workers  : {args.workers}")
    logger.info(f"  Min views: {args.min_views:,}")
    logger.info(f"{'='*65}")

    # Filter by min views
    if args.min_views > 0:
        before = len(videos)
        videos = [v for v in videos if (v.get("view_count") or 0) >= args.min_views]
        logger.info(f"  After min-views filter: {len(videos)} / {before} videos")

    # Resume: skip already-fetched
    if args.resume:
        before = len(videos)
        videos = [v for v in videos
                  if not os.path.exists(f"{OUTPUT_DIR}/{v.get('video_id')}.json")]
        logger.info(f"  Resume: {before - len(videos)} already done, {len(videos)} remaining")

    logger.info(f"{'='*65}\n")

    if not videos:
        logger.info("Nothing to fetch.")
        return

    start_time   = time.time()
    completed    = 0
    success      = 0
    no_transcript = 0
    errors       = 0

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(worker, v): v for v in videos}

        for future in as_completed(futures):
            video   = futures[future]
            vid_id  = video.get("video_id", "?")
            title   = video.get("title", "")[:60]

            try:
                result = future.result()
                completed += 1

                if result.get("transcript"):
                    success += 1
                    out_path = f"{OUTPUT_DIR}/{vid_id}.json"
                    with open(out_path, "w") as f:
                        json.dump(result, f, ensure_ascii=False)
                    logger.info(
                        f"  [{completed}/{len(videos)}] ✓ {vid_id}"
                        f"  lang={result['lang_used']} ({result['source']})"
                        f"  words={result['word_count']:,}"
                        f"  | {title}"
                    )
                elif result.get("error") == "no_transcript_available":
                    no_transcript += 1
                    logger.info(
                        f"  [{completed}/{len(videos)}] — {vid_id}  no captions | {title}"
                    )
                else:
                    errors += 1
                    logger.warning(
                        f"  [{completed}/{len(videos)}] ✗ {vid_id}  error: {result.get('error')} | {title}"
                    )

                # Periodic summary every 50 videos
                if completed % 50 == 0:
                    elapsed = (time.time() - start_time) / 60
                    rate = completed / elapsed if elapsed > 0 else 0
                    left = (len(videos) - completed) / rate if rate > 0 else 0
                    logger.info(
                        f"\n  --- {completed}/{len(videos)} done | "
                        f"success={success} no_caption={no_transcript} error={errors} | "
                        f"{elapsed:.0f}m elapsed | ~{left:.0f}m left ---\n"
                    )

            except Exception as e:
                errors += 1
                logger.error(f"  [{completed}/{len(videos)}] ✗ {vid_id}: {e}")

    elapsed = (time.time() - start_time) / 60
    logger.info(f"")
    logger.info(f"{'='*65}")
    logger.info(f"  DONE")
    logger.info(f"  Total videos    : {len(videos)}")
    logger.info(f"  Transcripts got : {success}  ({success/len(videos)*100:.0f}%)")
    logger.info(f"  No captions     : {no_transcript}")
    logger.info(f"  Errors          : {errors}")
    logger.info(f"  Time taken      : {elapsed:.1f} min")
    logger.info(f"{'='*65}\n")


if __name__ == "__main__":
    main()
