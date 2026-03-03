"""
cx_monitor.py — Real-Time Brand Mention Monitor
================================================
Monitors one or multiple keywords on Twitter/X simultaneously.
Each keyword gets its OWN dedicated cookie and runs in parallel.

SINGLE KEYWORD:
  twitter/Sementic/venv/bin/python3 cx/cx_monitor.py --keywords "tata sierra"

MULTIPLE KEYWORDS:
  twitter/Sementic/venv/bin/python3 cx/cx_monitor.py \
      --keywords "tata sierra" "mahindra xuv700" "hyundai creta" "kia seltos"

OPTIONS:
  --keywords   One or more quoted keyword phrases to monitor
  --interval   Seconds between polls per keyword (default: 30)
  --results    Max tweets per poll per keyword (default: 20)
"""

import asyncio
import argparse
import sys
import os
import json
from datetime import datetime

# ── Absolute paths ─────────────────────────────────────────────────────────────
PROJECT_DIR = "/Users/macbookairm1/Documents/cc-works/radarone-ai"
VENV_SITE   = os.path.join(PROJECT_DIR, "twitter", "Sementic", "venv",
                            "lib", "python3.11", "site-packages")
COOKIE_DIR  = os.path.join(PROJECT_DIR, "twitter", "Sementic", "cookies")

if not os.path.exists(VENV_SITE):
    print(f"❌ venv not found at: {VENV_SITE}")
    sys.exit(1)
sys.path.insert(0, VENV_SITE)

try:
    from twikit import Client
except ImportError:
    print("❌ twikit not found. Check venv path.")
    sys.exit(1)


# ── Helpers ────────────────────────────────────────────────────────────────────

def load_cookies(path: str) -> dict:
    with open(path) as f:
        raw = json.load(f)
    return {c["name"]: c["value"] for c in raw} if isinstance(raw, list) else raw

def get_cookie_files() -> list[str]:
    return sorted([
        os.path.join(COOKIE_DIR, f)
        for f in os.listdir(COOKIE_DIR)
        if f.endswith(".json")
    ])

def now() -> str:
    return datetime.now().strftime("%H:%M:%S")


# ── Color output ───────────────────────────────────────────────────────────────

COLORS = ["\033[94m", "\033[92m", "\033[93m", "\033[95m", "\033[96m", "\033[91m",
          "\033[38;5;208m", "\033[38;5;171m"]
RESET  = "\033[0m"
BOLD   = "\033[1m"
SEP    = "─" * 70

def print_tweet(tweet, keyword: str, color: str):
    user      = tweet.user
    handle    = getattr(user, "screen_name", "unknown") if user else "unknown"
    name      = getattr(user, "name", "") if user else ""
    followers = getattr(user, "followers_count", 0) if user else 0
    verified  = getattr(user, "is_blue_verified", False) if user else False
    text      = tweet.text or ""
    likes     = getattr(tweet, "favorite_count", 0) or 0
    retweets  = getattr(tweet, "retweet_count", 0) or 0
    views     = getattr(tweet, "view_count", None)
    tweet_id  = tweet.id
    lang      = getattr(tweet, "lang", "") or ""
    created   = getattr(tweet, "created_at", "") or ""
    url       = f"https://x.com/{handle}/status/{tweet_id}"
    badge     = " ✅" if verified else ""

    print(f"\n{color}{SEP}{RESET}")
    print(f"{color}{BOLD}🔔  NEW TWEET  [{now()}]  keyword: \"{keyword}\"{RESET}")
    print(f"{color}{SEP}{RESET}")
    print(f"👤  @{handle}{badge}  ({name})  |  {followers:,} followers  |  lang: {lang}")
    print(f"🕐  {created}")
    print(f"")
    print(f"   {text}")
    print(f"")
    print(f"❤️  {likes:,}  🔁 {retweets:,}  👁️ {views if views else '—'}")
    print(f"🔗  {url}")
    print(f"{color}{SEP}{RESET}\n")


# ── Per-keyword monitor ────────────────────────────────────────────────────────

async def monitor_keyword(keyword: str, cookie_file: str, color: str,
                           interval: int, max_results: int):
    """
    Each keyword has ONE dedicated cookie file.
    Error handling:
      - 429 / rate limit → wait 15 min (Twitter's reset window), then continue
      - 404             → no results for this query this poll, skip quietly
      - other errors    → log and skip this poll
    We NEVER steal another keyword's cookie.
    """
    client = Client("en-US")
    client.set_cookies(load_cookies(cookie_file))
    cookie_name = os.path.basename(cookie_file)

    seen_ids: set[str] = set()
    poll_count = 0

    print(f"{color}  ▶ [{keyword}]  cookie: {cookie_name}{RESET}")

    while True:
        poll_count += 1

        try:
            results = await client.search_tweet(keyword, product="Latest", count=max_results)

            new_count = 0
            for tweet in results:
                tid = tweet.id
                if tid not in seen_ids:
                    seen_ids.add(tid)
                    if poll_count == 1:
                        continue   # seed silently on first poll
                    print_tweet(tweet, keyword, color)
                    new_count += 1

            if poll_count == 1:
                print(f"{color}  [{now()}] [{keyword}] ✅ Seeded {len(seen_ids)} tweets. Watching for new...{RESET}")
            elif new_count > 0:
                print(f"{color}  [{now()}] [{keyword}] ✨ {new_count} new tweet(s)!{RESET}")

            search_ok = True

        except Exception as e:
            err = str(e)
            search_ok = False

            if "429" in err or "rate limit" in err.lower():
                print(f"{color}  [{now()}] [{keyword}] ⏳ Rate limited. Waiting 15 min...{RESET}")
                await asyncio.sleep(900)
                continue

            elif "404" in err:
                # No results for this keyword this poll
                if poll_count == 1:
                    print(f"{color}  [{now()}] [{keyword}] ⚠️  No results on first poll (cookie may need refresh or keyword too specific). Will retry...{RESET}")
                elif poll_count % 10 == 0:
                    # Remind every 10 polls (~5 min) so user knows it's still failing
                    print(f"{color}  [{now()}] [{keyword}] ⚠️  Still no search results after {poll_count} polls. Cookie: {cookie_name}{RESET}")

            else:
                print(f"{color}  [{now()}] [{keyword}] ❌  {err[:80]}{RESET}")

        # Always print seeded message on poll 1, even if search failed
        if poll_count == 1 and not search_ok:
            print(f"{color}  [{now()}] [{keyword}] ⚠️  Seeded 0 tweets (search failed). Retrying every {interval}s...{RESET}")

        await asyncio.sleep(interval)


# ── Main ───────────────────────────────────────────────────────────────────────

async def main_async(keywords: list[str], interval: int, max_results: int):
    cookie_files = get_cookie_files()

    if len(keywords) > len(cookie_files):
        print(f"❌ You have {len(keywords)} keywords but only {len(cookie_files)} cookie files.")
        print(f"   Max simultaneous keywords: {len(cookie_files)}")
        sys.exit(1)

    print(f"\n{'='*70}")
    print(f"  🛰️  RadarOne CX Monitor — Multi-Keyword Watch")
    print(f"{'='*70}")
    for i, kw in enumerate(keywords):
        color = COLORS[i % len(COLORS)]
        cname = os.path.basename(cookie_files[i])
        print(f"  {color}● \"{kw}\"  →  {cname}{RESET}")
    print(f"  Polling  : every {interval}s per keyword")
    print(f"{'='*70}\n")

    # Each keyword gets its own dedicated cookie — no sharing
    await asyncio.gather(*[
        monitor_keyword(
            keyword    = kw,
            cookie_file= cookie_files[i],
            color      = COLORS[i % len(COLORS)],
            interval   = interval,
            max_results= max_results,
        )
        for i, kw in enumerate(keywords)
    ])


def main():
    parser = argparse.ArgumentParser(
        description="RadarOne CX Monitor — watch multiple brand keywords simultaneously"
    )
    parser.add_argument(
        "--keywords", nargs="+", required=True, metavar="KEYWORD",
        help='Keywords to monitor. Quote multi-word: --keywords "tata sierra" "mahindra xuv700"'
    )
    parser.add_argument("--interval", type=int, default=30,
                        help="Poll interval in seconds per keyword (default: 30)")
    parser.add_argument("--results",  type=int, default=20,
                        help="Max results per poll per keyword (default: 20)")
    args = parser.parse_args()

    try:
        asyncio.run(main_async(args.keywords, args.interval, args.results))
    except KeyboardInterrupt:
        print("\n\n  👋 Monitor stopped.")

if __name__ == "__main__":
    main()
