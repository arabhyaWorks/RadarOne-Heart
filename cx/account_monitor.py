"""
account_monitor.py — Account Timeline Monitor
=============================================
Watches 137 automotive journalists, influencers, OEM handles, and media
outlets for new tweets. Only surfaces NEW tweets since last run.

How it works:
  Run 1 (seed): fetch latest tweet per account → save last_tweet_id → silent
  Run 2+       : fetch latest tweets → show only IDs > last_tweet_id → update state

Batching across 8 cookies:
  137 accounts ÷ 8 cookies = ~18 accounts per cookie per cycle
  All 8 batches run in parallel → ~30–60s total per cycle
  137 req / 30 min = well under Twitter rate limits

State file:
  cx/state.json — persists {"handle": "last_tweet_id"} across runs

Usage:
    twitter/Sementic/venv/bin/python3 cx/account_monitor.py
    twitter/Sementic/venv/bin/python3 cx/account_monitor.py --loop 30
    twitter/Sementic/venv/bin/python3 cx/account_monitor.py --category Outlet
    twitter/Sementic/venv/bin/python3 cx/account_monitor.py --min-followers 10000
    twitter/Sementic/venv/bin/python3 cx/account_monitor.py --category OEM --loop 15
"""

import asyncio
import argparse
import sys
import os
import json
import math
from datetime import datetime

# ── Absolute paths ─────────────────────────────────────────────────────────────
PROJECT_DIR = "/Users/macbookairm1/Documents/cc-works/radarone-ai"
VENV_SITE   = os.path.join(PROJECT_DIR, "twitter", "Sementic", "venv",
                            "lib", "python3.11", "site-packages")
COOKIE_DIR  = os.path.join(PROJECT_DIR, "twitter", "Sementic", "cookies")
ACCOUNTS_FILE = os.path.join(PROJECT_DIR, "twitter", "Sementic", "accounts_v2.json")
STATE_FILE    = os.path.join(PROJECT_DIR, "cx", "state.json")

if not os.path.exists(VENV_SITE):
    print(f"❌ venv not found at: {VENV_SITE}")
    sys.exit(1)
sys.path.insert(0, VENV_SITE)

try:
    from twikit import Client
except ImportError:
    print("❌ twikit not found. Check venv path.")
    sys.exit(1)


# ── Color output ───────────────────────────────────────────────────────────────

COLORS = ["\033[94m", "\033[92m", "\033[93m", "\033[95m", "\033[96m", "\033[91m",
          "\033[38;5;208m", "\033[38;5;171m"]
RESET  = "\033[0m"
BOLD   = "\033[1m"
SEP    = "─" * 70

# Category color map
CAT_COLORS = {
    "OEM":        "\033[91m",    # red
    "Outlet":     "\033[94m",    # blue
    "Media":      "\033[92m",    # green
    "YouTube":    "\033[91m",    # red (YouTube brand color)
    "Social":     "\033[95m",    # magenta
    "Government": "\033[93m",    # yellow
    "Industry Body": "\033[96m", # cyan
}

def now() -> str:
    return datetime.now().strftime("%H:%M:%S")


def cat_color(category: str) -> str:
    return CAT_COLORS.get(category, COLORS[0])


def print_tweet(tweet, account: dict, is_new: bool = True):
    user      = tweet.user
    handle    = getattr(user, "screen_name", account["handle"]) if user else account["handle"]
    name      = account.get("name", "")
    followers = account.get("followers_count", 0)
    category  = account.get("category", "")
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
    color     = cat_color(category)
    cat_tag   = f"[{category}]" if category else ""

    print(f"\n{color}{SEP}{RESET}")
    print(f"{color}{BOLD}🔔  NEW TWEET  [{now()}]  {cat_tag}{RESET}")
    print(f"{color}{SEP}{RESET}")
    print(f"👤  @{handle}{badge}  ({name})  |  {followers:,} followers  |  {category}  |  lang: {lang}")
    print(f"🕐  {created}")
    print(f"")
    print(f"   {text}")
    print(f"")
    print(f"❤️  {likes:,}  🔁 {retweets:,}  👁️ {views if views else '—'}")
    print(f"🔗  {url}")
    print(f"{color}{SEP}{RESET}\n")


# ── State management ───────────────────────────────────────────────────────────

def load_state() -> dict:
    """Load {handle: last_tweet_id_str} from state.json."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_state(state: dict):
    """Persist state atomically."""
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)


# ── Per-batch monitor ──────────────────────────────────────────────────────────

async def fetch_batch(accounts: list, cookie_file: str, state: dict,
                      state_lock: asyncio.Lock, is_seed: bool) -> int:
    """
    Fetch latest tweets for a batch of accounts using one cookie.
    Returns count of new tweets shown.
    """
    client = Client("en-US")
    try:
        cookies_raw = json.load(open(cookie_file))
        cookies = {c["name"]: c["value"] for c in cookies_raw} \
                  if isinstance(cookies_raw, list) else cookies_raw
        client.set_cookies(cookies)
    except Exception as e:
        print(f"  ❌ Failed to load cookie {os.path.basename(cookie_file)}: {e}")
        return 0

    new_total = 0
    state_updates = {}

    for account in accounts:
        handle  = account["handle"]
        user_id = account.get("user_id", "")
        if not user_id:
            continue

        # Small per-account delay to be gentle with rate limits
        await asyncio.sleep(0.5)

        try:
            # Get latest 5 tweets for this user
            user = await client.get_user_by_id(user_id)
            tweets = await user.get_tweets("Tweets", count=5)

            if not tweets:
                continue

            # Sort by ID descending (newest first)
            tweets_sorted = sorted(
                [t for t in tweets if t.id],
                key=lambda t: int(t.id),
                reverse=True
            )

            newest_id = tweets_sorted[0].id

            if is_seed:
                # First run — just save the latest tweet ID, no output
                state_updates[handle] = newest_id
                continue

            # Compare against last seen tweet
            last_id = state.get(handle)
            if not last_id:
                # Never seen this account before — seed silently
                state_updates[handle] = newest_id
                continue

            new_tweets = [
                t for t in tweets_sorted
                if int(t.id) > int(last_id)
            ]

            for tweet in reversed(new_tweets):  # chronological order
                print_tweet(tweet, account)
                new_total += 1

            # Update state to newest seen
            if newest_id and (not last_id or int(newest_id) > int(last_id)):
                state_updates[handle] = newest_id

        except Exception as e:
            err = str(e)
            if "429" in err or "rate limit" in err.lower():
                print(f"  [{now()}] [@{handle}] ⏳ Rate limited — waiting 10 min...")
                await asyncio.sleep(600)
            elif "404" in err or "not found" in err.lower():
                pass  # account suspended or private — skip silently
            else:
                # Only log non-trivial errors, not every DNS blip
                if "nodename" not in err and "Errno" not in err:
                    print(f"  [{now()}] [@{handle}] ❌ {err[:80]}")

    # Merge state updates (thread-safe via lock)
    if state_updates:
        async with state_lock:
            state.update(state_updates)

    return new_total


# ── Main run cycle ─────────────────────────────────────────────────────────────

async def run_once(accounts: list, cookie_files: list, state: dict,
                   state_lock: asyncio.Lock, is_seed: bool) -> int:
    """
    Split accounts across cookie files, run all batches in parallel.
    Returns total new tweets found.
    """
    n_cookies  = len(cookie_files)
    chunk_size = math.ceil(len(accounts) / n_cookies)
    batches    = [accounts[i:i+chunk_size] for i in range(0, len(accounts), chunk_size)]

    # Pad batches list to match cookie_files length
    while len(batches) < n_cookies:
        batches.append([])

    tasks = [
        fetch_batch(batches[i], cookie_files[i], state, state_lock, is_seed)
        for i in range(n_cookies)
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    return sum(r for r in results if isinstance(r, int))


async def main_async(accounts: list, interval_min: int):
    cookie_files = sorted([
        os.path.join(COOKIE_DIR, f)
        for f in os.listdir(COOKIE_DIR)
        if f.endswith(".json")
    ])
    if not cookie_files:
        print("❌ No cookie files found in", COOKIE_DIR)
        sys.exit(1)

    n_cookies = len(cookie_files)
    state      = load_state()
    state_lock = asyncio.Lock()

    # Determine how many accounts are already seeded
    seeded     = sum(1 for a in accounts if a["handle"] in state)
    needs_seed = len(accounts) - seeded

    print(f"\n{'='*70}")
    print(f"  🛰️  RadarOne Account Monitor — {len(accounts)} accounts")
    print(f"{'='*70}")
    print(f"  Accounts    : {len(accounts)}")
    print(f"  Cookies     : {n_cookies} (8 batches of ~{math.ceil(len(accounts)/n_cookies)} accounts)")
    print(f"  Already seeded : {seeded}  |  Need seed : {needs_seed}")
    print(f"  Interval    : every {interval_min} min" if interval_min else "  Mode        : one-shot")
    print(f"  State file  : {STATE_FILE}")
    print(f"{'='*70}\n")

    cycle = 0
    while True:
        cycle += 1
        is_seed = needs_seed > 0

        if is_seed:
            unseeded = [a for a in accounts if a["handle"] not in state]
            print(f"  [{now()}] Seeding {len(unseeded)} new accounts silently...")
            await run_once(unseeded, cookie_files, state, state_lock, is_seed=True)
            async with state_lock:
                save_state(state)
            needs_seed = 0
            seeded = len(accounts)
            print(f"  [{now()}] ✅ Seeded. State saved. Watching for new tweets...\n")
        else:
            t_start = datetime.now()
            new_count = await run_once(accounts, cookie_files, state, state_lock, is_seed=False)
            elapsed = (datetime.now() - t_start).total_seconds()

            async with state_lock:
                save_state(state)

            if new_count == 0:
                print(f"  [{now()}] Cycle {cycle} — {len(accounts)} accounts checked"
                      f"  ({elapsed:.0f}s)  — no new tweets")
            else:
                print(f"  [{now()}] Cycle {cycle} — {new_count} new tweet(s) found"
                      f"  ({elapsed:.0f}s)")

        if not interval_min:
            break   # one-shot mode

        print(f"  [{now()}] Next check in {interval_min} min...\n")
        await asyncio.sleep(interval_min * 60)


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="RadarOne Account Monitor — watch 137 auto accounts for new tweets"
    )
    parser.add_argument("--loop", type=int, default=0, metavar="MINUTES",
                        help="Loop every N minutes. Omit for one-shot run.")
    parser.add_argument("--category", default="",
                        help="Filter by category: Media | Outlet | OEM | YouTube | Social | Government | ...")
    parser.add_argument("--min-followers", type=int, default=0, metavar="N",
                        help="Only watch accounts with >= N followers")
    parser.add_argument("--reset", action="store_true",
                        help="Delete state.json and re-seed all accounts")
    args = parser.parse_args()

    if args.reset and os.path.exists(STATE_FILE):
        os.remove(STATE_FILE)
        print(f"  🗑  State reset. Will re-seed all accounts on next run.")

    # Load accounts
    with open(ACCOUNTS_FILE) as f:
        all_accounts = json.load(f)

    # Apply filters
    accounts = all_accounts
    if args.category:
        accounts = [a for a in accounts if a.get("category", "").lower() == args.category.lower()]
        if not accounts:
            print(f"❌ No accounts found with category='{args.category}'")
            print(f"   Available categories: {sorted(set(a.get('category','') for a in all_accounts))}")
            sys.exit(1)

    if args.min_followers:
        accounts = [a for a in accounts if (a.get("followers_count") or 0) >= args.min_followers]

    if not accounts:
        print("❌ No accounts match the filters.")
        sys.exit(1)

    try:
        asyncio.run(main_async(accounts, args.loop))
    except KeyboardInterrupt:
        print("\n\n  👋 Monitor stopped.")


if __name__ == "__main__":
    main()
