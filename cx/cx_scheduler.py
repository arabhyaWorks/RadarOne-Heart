"""
cx_scheduler.py — RadarOne CX Intelligence Engine
==================================================
Unified 24/7 scheduler for all monitoring sources:
  • Keyword search  (358 keywords across 4 tiers)
  • Account timelines (137 accounts + 55 dealer groups)
  • Reply tracking on viral tweets
  • Engagement snapshots for keyword-discovered tweets

Cookie pool: shared among all tasks, rate-limit tracked per cookie.

Usage:
    twitter/Sementic/venv/bin/python3 cx/cx_scheduler.py
    twitter/Sementic/venv/bin/python3 cx/cx_scheduler.py --dry-run
    twitter/Sementic/venv/bin/python3 cx/cx_scheduler.py --keywords-only
    twitter/Sementic/venv/bin/python3 cx/cx_scheduler.py --tiers 1,2a,2b
    twitter/Sementic/venv/bin/python3 cx/cx_scheduler.py --no-accounts
"""

import asyncio
import argparse
import heapq
import json
import logging
import logging.handlers
import os
import sys
import time
import signal
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# ── paths ──────────────────────────────────────────────────────────────────────
PROJECT_DIR  = Path(__file__).parent.parent
VENV_SITE    = PROJECT_DIR / "twitter" / "Sementic" / "venv" / "lib" / "python3.11" / "site-packages"
COOKIE_DIR   = PROJECT_DIR / "twitter" / "Sementic" / "cookies"
ACCOUNTS_FILE= PROJECT_DIR / "twitter" / "Sementic" / "accounts_v2.json"
KEYWORDS_FILE= PROJECT_DIR / "cx" / "keywords.json"
STATE_FILE   = PROJECT_DIR / "cx" / "scheduler_state.json"
STATS_FILE   = PROJECT_DIR / "cx" / "stats.json"
LOG_DIR      = PROJECT_DIR / "cx" / "logs"

sys.path.insert(0, str(VENV_SITE))
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "embeddings"))

LOG_DIR.mkdir(exist_ok=True)

try:
    from twikit import Client
except ImportError:
    print("❌  twikit not found — run from: twitter/Sementic/venv/bin/python3")
    sys.exit(1)

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv(dotenv_path=PROJECT_DIR / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

try:
    from brands_config import extract_brands
except ImportError:
    def extract_brands(text): return []

from cx_relevance import classify as relevance_classify, save_noise


# ── logging ────────────────────────────────────────────────────────────────────
BOLD  = "\033[1m"
RESET = "\033[0m"
C = {
    "green":  "\033[92m",
    "yellow": "\033[93m",
    "red":    "\033[91m",
    "blue":   "\033[94m",
    "cyan":   "\033[96m",
    "grey":   "\033[90m",
    "white":  "\033[97m",
}

def setup_logging() -> logging.Logger:
    log = logging.getLogger("cx_scheduler")
    log.setLevel(logging.DEBUG)

    today = datetime.now().strftime("%Y-%m-%d")
    fh = logging.handlers.TimedRotatingFileHandler(
        LOG_DIR / f"scheduler_{today}.log",
        when="midnight", backupCount=30, encoding="utf-8"
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))
    log.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(logging.INFO)

    class ColorFormatter(logging.Formatter):
        COLORS = {
            logging.DEBUG:   C["grey"],
            logging.INFO:    C["white"],
            logging.WARNING: C["yellow"],
            logging.ERROR:   C["red"],
        }
        def format(self, record):
            color = self.COLORS.get(record.levelno, "")
            msg = super().format(record)
            return f"{color}{msg}{RESET}"

    sh.setFormatter(ColorFormatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
    log.addHandler(sh)
    return log

logger = setup_logging()


# ── constants ──────────────────────────────────────────────────────────────────
TWITTER_DATE_FMT = "%a %b %d %H:%M:%S +0000 %Y"

# Accounts where every tweet gets replies — use lower viral threshold
HIGH_SIGNAL_ACCOUNTS = {
    "bhash", "anandmahindra", "MotorOctane", "BunnyPunia",
    "nitin_gadkari", "Ganikgagan", "sajjanjindal", "PiyushGoyal",
}

# Account polling intervals by activity tier
ACCOUNT_INTERVALS = {
    # high activity (>2 posts/day) — 15 min
    "high": {
        "rushlane", "MotorBeam", "CarDekho", "CarWale", "91wheels", "odmag", "autox",
        "autocarpro", "ETAuto", "autocarindiamag", "JagranNews", "NavbharatTimes",
        "Mathrubhumi", "htTweets", "bsindia",
    },
    # medium activity (0.5–2 posts/day) — 60 min
    "medium": {
        "TataMotors_Cars", "HyundaiIndia", "nitin_gadkari", "PiyushGoyal", "MORTHIndia",
        "NHAI_Official", "anandmahindra", "bhash", "MotorOctane", "carandbike",
        "BunnyPunia", "sidpatankar", "SkodaIndia", "volkswagenindia", "KiaInd",
        "MGMotorIn", "HondaCarIndia", "Mahindra_Auto", "Maruti_Corp", "Toyota_India",
        "PowerDrift", "hormazdsorabjee", "SirishChandran", "CyrusDhabhar",
        "sajjanjindal", "ParthJindal11", "Ganikgagan", "FasBeam", "ashishmasih1",
    },
}

def account_interval(handle: str) -> int:
    h = handle.lstrip("@")
    if h in ACCOUNT_INTERVALS["high"]:   return 900    # 15 min
    if h in ACCOUNT_INTERVALS["medium"]: return 3600   # 60 min
    return 14400  # 4 hours (default / low-activity / dealers)


# ── task dataclasses ───────────────────────────────────────────────────────────
@dataclass
class Task:
    next_due_at: float
    priority: int = 0  # lower = higher priority (Tier 1 = 0, Tier 2 = 1, etc.)

    def __lt__(self, other):
        return (self.next_due_at, self.priority) < (other.next_due_at, other.priority)

@dataclass
class KeywordTask(Task):
    keyword: str = ""
    tier: str = ""        # "1", "2a", "2b", "2c", "2d", "3_oem", "3_media", "3_dealer", "4"
    interval_sec: int = 60
    last_seen_id: str | None = None

@dataclass
class AccountTask(Task):
    handle: str = ""
    user_id: str = ""
    interval_sec: int = 3600
    last_seen_id: str | None = None

@dataclass
class ReplyTask(Task):
    tweet_id: str = ""
    parent_author: str = ""
    watch_until: float = 0.0
    interval_sec: int = 1800   # 30 min for first 24h, becomes 14400 after
    last_seen_id: str | None = None

@dataclass
class EngagementTask(Task):
    tweet_id: str = ""
    snapshot_num: int = 0


# ── cookie worker ──────────────────────────────────────────────────────────────
class CookieWorker:
    MAX_REQ = 145          # Twitter hard limit is 150; leave 5 as buffer
    WINDOW  = 900          # 15-minute rolling window

    def __init__(self, cookie_file: Path, client: "Client"):
        self.name    = cookie_file.name
        self.client  = client
        self.is_busy = False
        self.req_count          = 0
        self.window_reset       = time.time() + self.WINDOW
        self.rate_limited_until = 0.0   # non-zero when cookie is rate-limited
        self.total_reqs    = 0
        self.errors_429    = 0
        self.errors_other  = 0

    def refresh_window(self):
        now = time.time()
        if now >= self.window_reset:
            self.req_count    = 0
            self.window_reset = now + self.WINDOW

    def can_execute(self) -> bool:
        if time.time() < self.rate_limited_until:
            return False
        self.refresh_window()
        return self.req_count < self.MAX_REQ

    def use(self):
        self.req_count  += 1
        self.total_reqs += 1

    def window_reset_in(self) -> float:
        return max(0.0, self.window_reset - time.time())


# ── stats ──────────────────────────────────────────────────────────────────────
class Stats:
    def __init__(self):
        self.started_at = time.time()
        self.tasks_run    = defaultdict(int)   # by task type
        self.tweets_found = defaultdict(int)   # by source_type
        self.errors_429   = 0
        self.errors_other = 0
        self.reply_watch_added = 0
        self.eng_tasks_added   = 0
        self.top_keywords = defaultdict(int)   # keyword → count this hour
        self._last_hourly_reset = time.time()
        # noise tracking
        self.noise_total   = 0
        self.noise_reasons = defaultdict(int)  # reason → count

    def hourly_reset(self):
        if time.time() - self._last_hourly_reset > 3600:
            self.top_keywords.clear()
            self._last_hourly_reset = time.time()

    def to_dict(self, workers, queue_depth, reply_watch_count) -> dict:
        return {
            "started_at":   datetime.fromtimestamp(self.started_at, tz=timezone.utc).isoformat(),
            "last_updated": datetime.now(tz=timezone.utc).isoformat(),
            "uptime_seconds": int(time.time() - self.started_at),
            "tasks": {k: v for k, v in self.tasks_run.items()},
            "tweets": {k: v for k, v in self.tweets_found.items()},
            "errors": {"429": self.errors_429, "other": self.errors_other},
            "reply_watch_added": self.reply_watch_added,
            "engagement_tasks_added": self.eng_tasks_added,
            "noise": {
                "total": self.noise_total,
                "top_reasons": dict(sorted(
                    self.noise_reasons.items(), key=lambda x: -x[1])[:8]),
            },
            "top_keywords_this_hour": dict(sorted(
                self.top_keywords.items(), key=lambda x: -x[1])[:20]),
            "queue_depth": queue_depth,
            "reply_watch_active": reply_watch_count,
            "cookies": [
                {
                    "name":    w.name,
                    "req_count": w.req_count,
                    "window_reset_in_sec": round(w.window_reset_in()),
                    "rate_limited_for_sec": max(0, round(w.rate_limited_until - time.time())),
                    "total_reqs": w.total_reqs,
                    "errors_429": w.errors_429,
                    "errors_other": w.errors_other,
                    "busy": w.is_busy,
                }
                for w in workers
            ],
        }


# ── DB helpers ─────────────────────────────────────────────────────────────────
def parse_tweet_date(date_str: str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, TWITTER_DATE_FMT).replace(tzinfo=timezone.utc)
    except Exception:
        return None


def db_connect():
    return psycopg2.connect(DATABASE_URL)


def insert_cx_live(conn, rows: list[dict]):
    if not rows:
        return 0
    psycopg2.extras.execute_values(
        conn.cursor(),
        """
        INSERT INTO cx_live
            (tweet_id, source_type, keyword, parent_tweet_id, author, text,
             likes, retweets, replies, views, lang, tweet_date, brand_mentions)
        VALUES %s
        ON CONFLICT (tweet_id) DO NOTHING
        """,
        [
            (
                r["tweet_id"], r["source_type"], r.get("keyword"), r.get("parent_tweet_id"),
                r["author"], r["text"], r["likes"], r["retweets"], r["replies"],
                r.get("views"), r.get("lang"), r.get("tweet_date"),
                r.get("brand_mentions", []),
            )
            for r in rows
        ],
    )
    conn.commit()
    return len(rows)


def upsert_engagement(conn, tweet_id: str, snapshot_num: int,
                      likes: int, retweets: int, replies: int, views):
    try:
        conn.cursor().execute(
            """
            INSERT INTO cx_engagement_snapshots (tweet_id, snapshot_num, likes, retweets, replies, views)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (tweet_id, snapshot_num) DO NOTHING
            """,
            (tweet_id, snapshot_num, likes, retweets, replies, views)
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.debug(f"engagement upsert failed {tweet_id}: {e}")


def estimate_snapshot_num(detected_ts: float) -> int:
    elapsed = time.time() - detected_ts
    if elapsed < 3600:    return 0
    if elapsed < 14400:   return 1
    if elapsed < 43200:   return 2
    if elapsed < 86400:   return 3
    if elapsed < 172800:  return 4
    return 5


def tweet_to_row(tweet, source_type: str, keyword: str = None,
                 parent_tweet_id: str = None) -> dict:
    user      = tweet.user
    handle    = getattr(user, "screen_name", "") if user else ""
    text      = tweet.text or ""
    return {
        "tweet_id":       str(tweet.id),
        "source_type":    source_type,
        "keyword":        keyword,
        "parent_tweet_id":parent_tweet_id,
        "author":         handle,
        "text":           text,
        "likes":          getattr(tweet, "favorite_count", 0) or 0,
        "retweets":       getattr(tweet, "retweet_count",  0) or 0,
        "replies":        getattr(tweet, "reply_count",    0) or 0,
        "views":          getattr(tweet, "view_count",     None),
        "lang":           getattr(tweet, "lang",           None),
        "tweet_date":     parse_tweet_date(getattr(tweet, "created_at", None)),
        "brand_mentions": extract_brands(text),
    }


# ── viral threshold check ──────────────────────────────────────────────────────
def should_watch_replies(tweet, handle: str = None) -> bool:
    likes   = getattr(tweet, "favorite_count", 0) or 0
    replies = getattr(tweet, "reply_count",    0) or 0
    h = (handle or "").lstrip("@")
    if h in HIGH_SIGNAL_ACCOUNTS:
        return replies >= 10 or likes >= 200
    return replies >= 20 or likes >= 500


def should_track_engagement(tweet) -> bool:
    likes   = getattr(tweet, "favorite_count", 0) or 0
    replies = getattr(tweet, "reply_count",    0) or 0
    return likes >= 100 or replies >= 20


# ── task execution ─────────────────────────────────────────────────────────────
async def run_keyword_task(task: KeywordTask, worker: CookieWorker) -> list:
    worker.use()
    results = await worker.client.search_tweet(task.keyword, product="Latest", count=20)
    tweets  = list(results) if results else []
    if not tweets:
        return []
    tweets.sort(key=lambda t: int(t.id), reverse=True)
    if task.last_seen_id:
        new = [t for t in tweets if int(t.id) > int(task.last_seen_id)]
    else:
        new = tweets  # first run — seed all, return for storage (won't print)
    if new:
        task.last_seen_id = str(max(int(t.id) for t in new))
    elif tweets:
        task.last_seen_id = str(tweets[0].id)
    return new


async def run_account_task(task: AccountTask, worker: CookieWorker) -> tuple[list, list]:
    """Returns (new_tweets, all_tweets). all_tweets used for engagement snapshots."""
    worker.use()  # get_user_by_id
    user = await worker.client.get_user_by_id(task.user_id)
    worker.use()  # get_tweets
    tweets = await user.get_tweets("Tweets", count=20)
    if not tweets:
        return [], []
    tweets = sorted(tweets, key=lambda t: int(t.id), reverse=True)
    if task.last_seen_id:
        new = [t for t in tweets if int(t.id) > int(task.last_seen_id)]
    else:
        new = tweets  # seed run
    if new:
        task.last_seen_id = str(max(int(t.id) for t in new))
    elif tweets:
        task.last_seen_id = str(tweets[0].id)
    return new, tweets


async def run_reply_task(task: ReplyTask, worker: CookieWorker) -> list:
    worker.use()
    results = await worker.client.search_tweet(
        f"conversation_id:{task.tweet_id}", product="Latest", count=20
    )
    tweets = list(results) if results else []
    if not tweets:
        return []
    # quality filter: len > 25, not a low-follower account
    filtered = []
    for t in tweets:
        if len(t.text or "") <= 25:
            continue
        user = t.user
        if user and (getattr(user, "followers_count", 0) or 0) < 10:
            continue
        if task.last_seen_id and int(t.id) <= int(task.last_seen_id):
            continue
        filtered.append(t)
    if filtered:
        task.last_seen_id = str(max(int(t.id) for t in filtered))
    return filtered


async def run_engagement_task(task: EngagementTask, worker: CookieWorker):
    worker.use()
    try:
        tweet = await worker.client.get_tweet_by_id(task.tweet_id)
        return tweet
    except AttributeError:
        # twikit version may not have get_tweet_by_id — use search fallback
        results = await worker.client.search_tweet(f"id:{task.tweet_id}", product="Latest", count=1)
        tweets = list(results) if results else []
        return tweets[0] if tweets else None


# ── scheduler ──────────────────────────────────────────────────────────────────
class Scheduler:

    def __init__(self, workers: list[CookieWorker], args):
        self._workers = workers
        self._args    = args
        self._queue: list[Task] = []
        self._reply_watch: list[ReplyTask] = []   # active reply watches
        self._first_seen: dict[str, float] = {}   # tweet_id → time first detected
        self._stats   = Stats()
        self._stop    = False
        self._last_save  = time.time()
        self._last_stats = time.time()
        self._conn    = db_connect()
        signal.signal(signal.SIGINT,  self._handle_exit)
        signal.signal(signal.SIGTERM, self._handle_exit)

    def _handle_exit(self, *_):
        logger.info("[SHUTDOWN] Saving state and exiting...")
        self._stop = True

    def _get_worker(self) -> CookieWorker | None:
        available = [w for w in self._workers if not w.is_busy and w.can_execute()]
        if not available:
            return None
        return min(available, key=lambda w: w.req_count)

    # ── state ──────────────────────────────────────────────────────────────────
    def _save_state(self):
        keyword_state, account_state = {}, {}
        reply_list, eng_list = [], []
        for task in self._queue:
            if isinstance(task, KeywordTask):
                keyword_state[task.keyword] = {
                    "last_seen_id": task.last_seen_id,
                    "next_due_at":  task.next_due_at,
                    "tier":         task.tier,
                    "interval_sec": task.interval_sec,
                }
            elif isinstance(task, AccountTask):
                account_state[task.handle] = {
                    "last_seen_id": task.last_seen_id,
                    "next_due_at":  task.next_due_at,
                }
            elif isinstance(task, ReplyTask):
                reply_list.append({
                    "tweet_id":    task.tweet_id,
                    "watch_until": task.watch_until,
                    "interval_sec":task.interval_sec,
                    "last_seen_id":task.last_seen_id,
                    "next_due_at": task.next_due_at,
                })
            elif isinstance(task, EngagementTask):
                eng_list.append({
                    "tweet_id":    task.tweet_id,
                    "snapshot_num":task.snapshot_num,
                    "next_due_at": task.next_due_at,
                })
        state = {
            "saved_at": time.time(),
            "keywords": keyword_state,
            "accounts": account_state,
            "reply_watch": reply_list,
            "engagement_queue": eng_list,
        }
        tmp = str(STATE_FILE) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, STATE_FILE)

    def _load_state(self) -> dict:
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE) as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_stats(self):
        data = self._stats.to_dict(
            self._workers,
            len(self._queue),
            len([t for t in self._queue if isinstance(t, ReplyTask)])
        )
        tmp = str(STATS_FILE) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, STATS_FILE)

    # ── queue builder ──────────────────────────────────────────────────────────
    def build_queue(self):
        state = self._load_state()
        kw_state = state.get("keywords", {})
        ac_state = state.get("accounts", {})
        now = time.time()

        # ── keywords ──
        if not self._args.no_keywords:
            with open(KEYWORDS_FILE) as f:
                kw_data = json.load(f)

            tier_priority = {"1": 0, "2a": 1, "2b": 1, "2c": 1, "2d": 1,
                             "3_oem": 2, "3_media": 2, "3_dealer": 2, "4": 3}
            active_tiers = set(self._args.tiers.split(",")) if self._args.tiers else None

            for tier_key, entries in kw_data.items():
                if tier_key.startswith("_"):
                    continue
                tier_name = tier_key.replace("tier", "").lstrip("_")
                if active_tiers and tier_name not in active_tiers:
                    continue
                for entry in entries:
                    kw   = entry["keyword"]
                    interval = entry["interval_sec"]
                    saved = kw_state.get(kw, {})
                    # Stagger initial due times to avoid burst
                    stagger = (hash(kw) % max(1, interval)) * 0.1
                    due = saved.get("next_due_at", now + stagger)
                    if due < now - interval:  # overdue, schedule soon
                        due = now + stagger
                    heapq.heappush(self._queue, KeywordTask(
                        next_due_at  = due,
                        priority     = tier_priority.get(tier_name, 3),
                        keyword      = kw,
                        tier         = tier_name,
                        interval_sec = interval,
                        last_seen_id = saved.get("last_seen_id") or entry.get("last_seen_id"),
                    ))

        # ── accounts ──
        if not self._args.no_accounts:
            with open(ACCOUNTS_FILE) as f:
                accounts = json.load(f)
            for acc in accounts:
                handle  = acc.get("handle", "")
                user_id = acc.get("user_id", "")
                if not user_id:
                    continue
                interval = account_interval(handle)
                saved    = ac_state.get(handle, {})
                stagger  = (hash(handle) % max(1, interval)) * 0.1
                due      = saved.get("next_due_at", now + stagger)
                if due < now - interval:
                    due = now + stagger
                heapq.heappush(self._queue, AccountTask(
                    next_due_at  = due,
                    priority     = 1,
                    handle       = handle,
                    user_id      = str(user_id),
                    interval_sec = interval,
                    last_seen_id = saved.get("last_seen_id"),
                ))

        # ── restore reply watch ──
        for r in state.get("reply_watch", []):
            if r["watch_until"] > now:
                heapq.heappush(self._queue, ReplyTask(
                    next_due_at  = r["next_due_at"],
                    priority     = 0,
                    tweet_id     = r["tweet_id"],
                    watch_until  = r["watch_until"],
                    interval_sec = r["interval_sec"],
                    last_seen_id = r.get("last_seen_id"),
                ))

        # ── restore engagement queue ──
        for e in state.get("engagement_queue", []):
            if e["next_due_at"] > now:
                heapq.heappush(self._queue, EngagementTask(
                    next_due_at  = e["next_due_at"],
                    priority     = 2,
                    tweet_id     = e["tweet_id"],
                    snapshot_num = e["snapshot_num"],
                ))

        total_kw  = sum(1 for t in self._queue if isinstance(t, KeywordTask))
        total_acc = sum(1 for t in self._queue if isinstance(t, AccountTask))
        logger.info(f"Queue built: {len(self._queue)} tasks "
                    f"({total_kw} keywords, {total_acc} accounts)")

    # ── virality helpers ───────────────────────────────────────────────────────
    def _add_reply_watch(self, tweet, author: str = ""):
        now = time.time()
        tid = str(tweet.id)
        if any(t.tweet_id == tid for t in self._queue if isinstance(t, ReplyTask)):
            return  # already watching
        task = ReplyTask(
            next_due_at  = now + 60,     # first fetch in 1 min
            priority     = 0,
            tweet_id     = tid,
            parent_author= author,
            watch_until  = now + 72 * 3600,
            interval_sec = 1800,
            last_seen_id = None,
        )
        heapq.heappush(self._queue, task)
        self._stats.reply_watch_added += 1
        likes   = getattr(tweet, "favorite_count", 0) or 0
        replies = getattr(tweet, "reply_count", 0) or 0
        logger.info(
            f"{C['cyan']}★ REPLY_WATCH{RESET} +1 → tweet={tid} "
            f"by @{author} | {likes:,}♥ {replies:,}replies"
        )

    def _add_engagement_tasks(self, tweet):
        now = time.time()
        tid = str(tweet.id)
        for snap_num, delay in [(1, 3600), (2, 14400), (3, 43200), (4, 86400), (5, 172800)]:
            heapq.heappush(self._queue, EngagementTask(
                next_due_at  = now + delay,
                priority     = 3,
                tweet_id     = tid,
                snapshot_num = snap_num,
            ))
        self._stats.eng_tasks_added += 1

    # ── execute one task ───────────────────────────────────────────────────────
    async def _execute(self, task: Task, worker: CookieWorker):
        worker.is_busy = True
        retry_delay = 0
        try:
            await self._dispatch(task, worker)
        except Exception as e:
            err = str(e)
            if "429" in err or "rate limit" in err.lower():
                worker.errors_429 += 1
                self._stats.errors_429 += 1
                wait = worker.window_reset_in() + 5
                worker.rate_limited_until = time.time() + wait
                logger.warning(f"⏳ 429 [{worker.name}] rate-limited for {wait:.0f}s")
                retry_delay = 30  # retry task after 30s on a different cookie
            elif "404" in err or "not found" in err.lower():
                pass  # no results — skip silently
            else:
                worker.errors_other += 1
                self._stats.errors_other += 1
                label = self._task_label(task)
                logger.error(f"❌ {label} | {err[:100]}")
        finally:
            worker.is_busy = False
            # one-shot tasks (EngagementTask, expired ReplyTask) set interval_sec=0
            # as a signal to NOT reschedule — drop them here
            interval = getattr(task, "interval_sec", 3600)
            if interval == 0:
                return
            # On 429, reschedule soon so another cookie can handle it
            next_in = retry_delay if retry_delay else interval
            task.next_due_at = time.time() + next_in
            heapq.heappush(self._queue, task)

    async def _dispatch(self, task: Task, worker: CookieWorker):
        if isinstance(task, KeywordTask):
            await self._handle_keyword(task, worker)
        elif isinstance(task, AccountTask):
            await self._handle_account(task, worker)
        elif isinstance(task, ReplyTask):
            await self._handle_reply(task, worker)
        elif isinstance(task, EngagementTask):
            await self._handle_engagement(task, worker)

    async def _handle_keyword(self, task: KeywordTask, worker: CookieWorker):
        is_seed = task.last_seen_id is None
        new_tweets = await run_keyword_task(task, worker)
        self._stats.tasks_run["keyword"] += 1
        if not new_tweets:
            return
        if is_seed:
            # On first run, just save last_seen_id silently (don't store seed tweets)
            logger.debug(f"[SEED] keyword={task.keyword!r} seen_id={task.last_seen_id}")
            return
        # ── relevance filter: classify each tweet before DB write ─────────────
        rows, noise_rows = [], []
        for t in new_tweets:
            row = tweet_to_row(t, "keyword_match", keyword=task.keyword)
            is_relevant, reason = relevance_classify(
                row["text"], row["lang"], task.keyword, "keyword_match"
            )
            if is_relevant:
                rows.append((t, row))
            else:
                noise_rows.append((row, reason))

        # save noise to local JSONL (never to DB)
        for row, reason in noise_rows:
            save_noise(row, reason)
            self._stats.noise_total += 1
            self._stats.noise_reasons[reason] += 1

        if not rows:
            n_noise = len(noise_rows)
            if n_noise:
                logger.debug(
                    f"[NOISE] {task.keyword!r} all {n_noise} tweets filtered"
                )
            return

        db_rows = [row for _, row in rows]
        await asyncio.to_thread(insert_cx_live, self._conn, db_rows)
        n       = len(db_rows)
        n_noise = len(noise_rows)
        self._stats.tweets_found["keyword"] += n
        self._stats.top_keywords[task.keyword] += n
        tier_color = C["green"] if task.tier == "1" else C["blue"]
        noise_tag  = f" {C['yellow']}(-{n_noise}🔇){RESET}" if n_noise else ""
        logger.info(
            f"{tier_color}✓ KEYWORD{RESET} {task.keyword!r:<30} "
            f"{C['green']}+{n}{RESET} tweets{noise_tag} | tier={task.tier} | {worker.name}"
        )
        new_tweets = [t for t, _ in rows]   # only iterate relevant tweets below
        for tweet in new_tweets:
            handle = getattr(tweet.user, "screen_name", "") if tweet.user else ""
            if should_watch_replies(tweet, handle):
                self._add_reply_watch(tweet, handle)
            if should_track_engagement(tweet):
                self._first_seen[str(tweet.id)] = time.time()
                self._add_engagement_tasks(tweet)

    async def _handle_account(self, task: AccountTask, worker: CookieWorker):
        is_seed = task.last_seen_id is None
        new_tweets, all_tweets = await run_account_task(task, worker)
        self._stats.tasks_run["account"] += 1
        if not is_seed and new_tweets:
            rows = [tweet_to_row(t, "account_timeline") for t in new_tweets]
            await asyncio.to_thread(insert_cx_live, self._conn, rows)
            n = len(new_tweets)
            self._stats.tweets_found["account"] += n
            logger.info(
                f"{C['blue']}✓ ACCOUNT{RESET} @{task.handle:<25} "
                f"{C['green']}+{n}{RESET} tweets | eng={len(all_tweets)} | {worker.name}"
            )
            for tweet in new_tweets:
                if should_watch_replies(tweet, task.handle):
                    self._add_reply_watch(tweet, task.handle)
        elif is_seed:
            logger.debug(f"[SEED] @{task.handle} last_id={task.last_seen_id}")

        # Engagement snapshots for ALL returned tweets (free)
        if all_tweets and not self._args.dry_run:
            now = time.time()
            for tweet in all_tweets:
                tid = str(tweet.id)
                if tid not in self._first_seen:
                    self._first_seen[tid] = now
                snap_num = estimate_snapshot_num(self._first_seen[tid])
                await asyncio.to_thread(
                    upsert_engagement, self._conn, tid, snap_num,
                    getattr(tweet, "favorite_count", 0) or 0,
                    getattr(tweet, "retweet_count",  0) or 0,
                    getattr(tweet, "reply_count",    0) or 0,
                    getattr(tweet, "view_count",     None),
                )

    async def _handle_reply(self, task: ReplyTask, worker: CookieWorker):
        if task.watch_until < time.time():
            logger.debug(f"[REPLY_WATCH] expired tweet={task.tweet_id} — not rescheduling")
            # Don't reschedule: remove from queue by not adding back (handled in _execute)
            task.interval_sec = 0  # signal to _execute to skip reschedule
            return
        replies = await run_reply_task(task, worker)
        self._stats.tasks_run["reply"] += 1
        if replies:
            rows = [tweet_to_row(t, "reply", parent_tweet_id=task.tweet_id) for t in replies]
            await asyncio.to_thread(insert_cx_live, self._conn, rows)
            n = len(replies)
            self._stats.tweets_found["reply"] += n
            logger.info(
                f"{C['cyan']}✓ REPLIES{RESET} tweet={task.tweet_id[:12]}… "
                f"{C['green']}+{n}{RESET} | @{task.parent_author} | {worker.name}"
            )
        # Adjust interval: after 24h switch to 4-hour polling
        elapsed = time.time() - (task.watch_until - 72 * 3600)
        if elapsed > 86400:
            task.interval_sec = 14400  # 4 hours for hours 24-72

    async def _handle_engagement(self, task: EngagementTask, worker: CookieWorker):
        tweet = await run_engagement_task(task, worker)
        self._stats.tasks_run["engagement"] += 1
        if tweet:
            await asyncio.to_thread(
                upsert_engagement, self._conn,
                task.tweet_id, task.snapshot_num,
                getattr(tweet, "favorite_count", 0) or 0,
                getattr(tweet, "retweet_count",  0) or 0,
                getattr(tweet, "reply_count",    0) or 0,
                getattr(tweet, "view_count",     None),
            )
            logger.debug(f"[ENG] tweet={task.tweet_id} snap={task.snapshot_num}")
        # Don't reschedule engagement tasks (each snapshot_num is one-shot)
        task.interval_sec = 0  # skip reschedule signal

    @staticmethod
    def _task_label(task: Task) -> str:
        if isinstance(task, KeywordTask):  return f"KEYWORD {task.keyword!r}"
        if isinstance(task, AccountTask):  return f"ACCOUNT @{task.handle}"
        if isinstance(task, ReplyTask):    return f"REPLY tweet={task.tweet_id}"
        if isinstance(task, EngagementTask): return f"ENG tweet={task.tweet_id} snap={task.snapshot_num}"
        return type(task).__name__

    # ── stats print ────────────────────────────────────────────────────────────
    def _print_stats(self):
        self._stats.hourly_reset()
        now = datetime.now().strftime("%H:%M:%S")
        uptime = int(time.time() - self._stats.started_at)
        h, m = divmod(uptime // 60, 60)
        queue_kw  = sum(1 for t in self._queue if isinstance(t, KeywordTask))
        queue_acc = sum(1 for t in self._queue if isinstance(t, AccountTask))
        queue_rep = sum(1 for t in self._queue if isinstance(t, ReplyTask))
        queue_eng = sum(1 for t in self._queue if isinstance(t, EngagementTask))
        cookie_status = " | ".join(
            f"{w.name.replace('.json','')}:{w.req_count}/{self._workers[0].MAX_REQ}"
            f"{'🔴' if w.errors_429 > 0 else '🟢'}"
            for w in self._workers
        )
        top = sorted(self._stats.top_keywords.items(), key=lambda x: -x[1])[:5]
        top_str = " | ".join(f"{kw}({n})" for kw, n in top)
        logger.info(
            f"{BOLD}[STATS {now}]{RESET} uptime={h}h{m:02d}m | "
            f"queue={len(self._queue)}(kw={queue_kw} acc={queue_acc} rep={queue_rep} eng={queue_eng}) | "
            f"found={self._stats.tweets_found['keyword']}kw+"
            f"{self._stats.tweets_found['account']}acc+"
            f"{self._stats.tweets_found['reply']}rep | "
            f"noise={self._stats.noise_total} | "
            f"429s={self._stats.errors_429} other={self._stats.errors_other} | "
            f"reply_watch={self._stats.reply_watch_added}"
        )
        logger.info(f"  cookies: {cookie_status}")
        if top_str:
            logger.info(f"  top this hour: {top_str}")

    # ── main run loop ──────────────────────────────────────────────────────────
    async def run(self):
        if self._args.dry_run:
            logger.info(f"{C['yellow']}[DRY RUN]{RESET} Queue preview — no API calls made")
            queue_copy = list(self._queue)
            for task in sorted(queue_copy)[:30]:
                label   = self._task_label(task)
                due_in  = max(0, task.next_due_at - time.time())
                logger.info(f"  {label:<50} due_in={due_in:.0f}s")
            logger.info(f"  ... total={len(self._queue)} tasks")
            return

        logger.info(
            f"\n{'='*65}\n"
            f"  RadarOne CX Scheduler  |  {len(self._workers)} cookies  "
            f"|  {len(self._queue)} tasks\n{'='*65}"
        )

        while not self._stop:
            now = time.time()

            # pop all due tasks
            due: list[Task] = []
            while self._queue and self._queue[0].next_due_at <= now:
                due.append(heapq.heappop(self._queue))

            if due:
                deferred = []
                for task in due:
                    worker = self._get_worker()
                    if worker:
                        # Fire-and-forget — don't block the main loop
                        asyncio.create_task(self._execute(task, worker))
                    else:
                        # no worker free — push back slightly delayed
                        task.next_due_at = now + 1.0
                        deferred.append(task)

                for task in deferred:
                    heapq.heappush(self._queue, task)

            # skip reschedule for one-shot tasks (interval_sec = 0)
            # (handled inside _execute via not pushing back)

            # periodic save + stats
            if now - self._last_save > 30:
                self._save_state()
                self._save_stats()
                self._last_save = now

            if now - self._last_stats > 60:
                self._print_stats()
                self._last_stats = now

            await asyncio.sleep(0.1)

        # clean shutdown
        self._save_state()
        self._save_stats()
        self._print_stats()
        logger.info("👋  Scheduler stopped. State saved.")


# ── cookie loader ──────────────────────────────────────────────────────────────
def load_workers() -> list[CookieWorker]:
    cookie_files = sorted(COOKIE_DIR.glob("*.json"))
    if not cookie_files:
        logger.error(f"No cookie files found in {COOKIE_DIR}")
        sys.exit(1)
    workers = []
    for cf in cookie_files:
        try:
            with open(cf) as f:
                raw = json.load(f)
            cookies = {c["name"]: c["value"] for c in raw} if isinstance(raw, list) else raw
            client = Client("en-US")
            client.set_cookies(cookies)
            workers.append(CookieWorker(cf, client))
            logger.debug(f"  loaded cookie {cf.name}")
        except Exception as e:
            logger.warning(f"  ⚠ skipped {cf.name}: {e}")
    logger.info(f"  Loaded {len(workers)} cookies from {COOKIE_DIR}")
    return workers


# ── main ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="RadarOne CX Scheduler")
    parser.add_argument("--dry-run",       action="store_true",
                        help="Preview task queue only — no API calls")
    parser.add_argument("--no-accounts",   action="store_true",
                        help="Skip account timeline monitoring")
    parser.add_argument("--no-keywords",   action="store_true",
                        help="Skip keyword monitoring (account-only mode)")
    parser.add_argument("--tiers",         type=str, default="",
                        metavar="T",
                        help="Only run these keyword tiers, comma-separated: 1,2a,2b,2c,2d,3_oem,4")
    args = parser.parse_args()

    workers = load_workers()
    sched   = Scheduler(workers, args)
    sched.build_queue()

    try:
        asyncio.run(sched.run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
