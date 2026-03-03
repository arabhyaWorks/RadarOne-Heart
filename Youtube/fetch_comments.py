"""
fetch_comments.py — YouTube Comment Fetcher
=============================================
Fetches top comments per video sorted by like_count (highest engagement first).
Consumer voice: real buyers posting opinions, questions, complaints.

Input  : videos_data.json (or videos_enriched.json)
Output : comments/{video_id}.json — one file per video

Usage:
    python3 fetch_comments.py                          # all videos, default settings
    python3 fetch_comments.py --min-views 50000        # only high-reach videos
    python3 fetch_comments.py --max-comments 200       # top 200 comments per video
    python3 fetch_comments.py --workers 3              # parallel workers (default: 3)
    python3 fetch_comments.py --resume                 # skip already-done videos
    python3 fetch_comments.py --video VIDEO_ID         # single video test
"""

import json
import os
import sys
import time
import argparse
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

import yt_dlp


# ── Config ────────────────────────────────────────────────────────────────────

OUTPUT_DIR   = "comments"
DEFAULT_MAX  = 150    # top comments per video
DEFAULT_WORKERS = 3


# ── Single video comment fetch ────────────────────────────────────────────────

def fetch_comments(video: dict, max_comments: int = DEFAULT_MAX) -> dict:
    """Fetch top comments for one video. Returns a result dict."""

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
        "comment_count_reported": video.get("comment_count"),
        "comments_fetched": 0,
        "comments":     [],
        "fetched_at":   datetime.now(timezone.utc).isoformat(),
        "error":        None,
    }

    ydl_opts = {
        "quiet":              True,
        "no_warnings":        True,
        "skip_download":      True,
        "no_check_certificates": True,
        "cookiesfrombrowser": ("chrome",),
        "getcomments":        True,
        # Format: [max_total, max_parents, max_replies_per_thread, sort_order]
        # "top" = sort by like_count (highest first)
        "extractor_args": {
            "youtube": {
                "max_comments": [f"{max_comments},all,{max_comments},0,top"]
            }
        },
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            if info is None:
                result["error"] = "yt-dlp returned None"
                return result

            raw_comments = info.get("comments") or []

            parsed = []
            for c in raw_comments:
                # Only top-level comments (parent == "root")
                if c.get("parent") not in (None, "root"):
                    continue

                parsed.append({
                    "comment_id":  c.get("id"),
                    "text":        c.get("text", "").strip(),
                    "like_count":  c.get("like_count") or 0,
                    "author":      c.get("author"),
                    "author_id":   c.get("author_id"),
                    "timestamp":   c.get("timestamp"),
                    "is_pinned":   c.get("is_pinned", False),
                })

            # Sort by like_count descending
            parsed.sort(key=lambda x: x["like_count"], reverse=True)

            result["comments"]         = parsed[:max_comments]
            result["comments_fetched"] = len(result["comments"])

    except Exception as e:
        result["error"] = str(e)

    return result


# ── Worker wrapper ────────────────────────────────────────────────────────────

def worker(video: dict, max_comments: int) -> dict:
    try:
        return fetch_comments(video, max_comments)
    except Exception as e:
        return {
            "video_id": video.get("video_id"),
            "error":    str(e),
            "comments": [],
            "comments_fetched": 0,
        }


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="YouTube comment fetcher")
    parser.add_argument("--input",        default="videos_data.json",
                        help="Input JSON with video list")
    parser.add_argument("--video",        default=None,
                        help="Single video ID (test mode)")
    parser.add_argument("--workers",      type=int, default=DEFAULT_WORKERS,
                        help=f"Parallel workers (default: {DEFAULT_WORKERS})")
    parser.add_argument("--max-comments", type=int, default=DEFAULT_MAX,
                        help=f"Top comments per video (default: {DEFAULT_MAX})")
    parser.add_argument("--min-views",    type=int, default=0,
                        help="Only fetch comments for videos with at least N views")
    parser.add_argument("--resume",       action="store_true",
                        help="Skip videos that already have a comments file")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(f"{OUTPUT_DIR}/logs", exist_ok=True)

    log_path = f"{OUTPUT_DIR}/logs/fetch_comments.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.FileHandler(log_path, mode="a"),
            logging.StreamHandler(),
        ],
    )
    logger = logging.getLogger("comments")

    # ── Single video test mode ──
    if args.video:
        logger.info(f"Single video test: {args.video}")
        result = fetch_comments({"video_id": args.video, "title": "test"}, args.max_comments)
        out_path = f"{OUTPUT_DIR}/{args.video}.json"
        with open(out_path, "w") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        if result.get("comments"):
            logger.info(f"  Comments  : {result['comments_fetched']}")
            logger.info(f"  Top comment ({result['comments'][0]['like_count']} likes): "
                        f"{result['comments'][0]['text'][:120]}")
            logger.info(f"  Saved     : {out_path}")
        else:
            logger.warning(f"  Error: {result.get('error')}")
        return

    # ── Load video list ──
    if not os.path.exists(args.input):
        logger.error(f"Input file not found: {args.input}")
        sys.exit(1)

    with open(args.input) as f:
        videos = json.load(f)

    logger.info("")
    logger.info("=" * 65)
    logger.info("  fetch_comments.py")
    logger.info(f"  Input       : {args.input} ({len(videos)} videos)")
    logger.info(f"  Output      : {OUTPUT_DIR}/{{video_id}}.json")
    logger.info(f"  Workers     : {args.workers}")
    logger.info(f"  Max comments: {args.max_comments} per video")
    logger.info(f"  Min views   : {args.min_views:,}")
    logger.info("=" * 65)

    # Filter by min views
    if args.min_views > 0:
        before = len(videos)
        videos = [v for v in videos if (v.get("view_count") or 0) >= args.min_views]
        logger.info(f"  After min-views filter: {len(videos)} / {before} videos")

    # Sort by view_count descending — highest reach first
    videos.sort(key=lambda v: v.get("view_count") or 0, reverse=True)

    # Resume: skip already-fetched
    if args.resume:
        before = len(videos)
        videos = [v for v in videos
                  if not os.path.exists(f"{OUTPUT_DIR}/{v.get('video_id')}.json")]
        logger.info(f"  Resume: {before - len(videos)} already done, {len(videos)} remaining")

    logger.info("=" * 65 + "\n")

    if not videos:
        logger.info("Nothing to fetch.")
        return

    start_time    = time.time()
    completed     = 0
    success       = 0
    empty         = 0   # no comments (disabled or 0 comments)
    errors        = 0
    total_comments = 0

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(worker, v, args.max_comments): v
            for v in videos
        }

        for future in as_completed(futures):
            video   = futures[future]
            vid_id  = video.get("video_id", "?")
            title   = video.get("title", "")[:55]

            try:
                result = future.result()
                completed += 1

                n = result.get("comments_fetched", 0)

                if n > 0:
                    success += 1
                    total_comments += n
                    out_path = f"{OUTPUT_DIR}/{vid_id}.json"
                    with open(out_path, "w") as f:
                        json.dump(result, f, ensure_ascii=False)

                    top_likes = result["comments"][0]["like_count"] if result["comments"] else 0
                    logger.info(
                        f"  [{completed}/{len(videos)}] ✓ {vid_id}"
                        f"  comments={n}  top={top_likes}L"
                        f"  | {title}"
                    )

                elif result.get("error"):
                    errors += 1
                    err_short = str(result["error"])[:80]
                    logger.warning(
                        f"  [{completed}/{len(videos)}] ✗ {vid_id}"
                        f"  error: {err_short}"
                        f"  | {title}"
                    )

                else:
                    empty += 1
                    logger.info(
                        f"  [{completed}/{len(videos)}] — {vid_id}"
                        f"  no comments  | {title}"
                    )

                # Periodic summary every 50 videos
                if completed % 50 == 0:
                    elapsed = (time.time() - start_time) / 60
                    rate    = completed / elapsed if elapsed > 0 else 0
                    left    = (len(videos) - completed) / rate if rate > 0 else 0
                    logger.info(
                        f"\n  --- {completed}/{len(videos)} done | "
                        f"success={success} empty={empty} errors={errors} | "
                        f"total comments={total_comments:,} | "
                        f"{elapsed:.0f}m elapsed | ~{left:.0f}m left ---\n"
                    )

            except Exception as e:
                errors += 1
                logger.error(f"  [{completed}/{len(videos)}] ✗ {vid_id}: {e}")

    elapsed = (time.time() - start_time) / 60
    logger.info("")
    logger.info("=" * 65)
    logger.info("  DONE")
    logger.info(f"  Videos processed : {len(videos)}")
    logger.info(f"  Got comments     : {success}  ({success/max(len(videos),1)*100:.0f}%)")
    logger.info(f"  No comments      : {empty}")
    logger.info(f"  Errors           : {errors}")
    logger.info(f"  Total comments   : {total_comments:,}")
    logger.info(f"  Time taken       : {elapsed:.1f} min")
    logger.info("=" * 65 + "\n")


if __name__ == "__main__":
    main()
