"""
cx_status.py — RadarOne CX System Dashboard
============================================
Terminal dashboard showing live KPIs for the scheduler + pipeline.
Reads from:
  • cx/stats.json         — written by cx_scheduler.py every 60s
  • cx/scheduler_state.json — task queue state
  • NeonDB cx_live table  — data metrics

Usage:
    twitter/Sementic/venv/bin/python3 cx/cx_status.py           # one-shot snapshot
    twitter/Sementic/venv/bin/python3 cx/cx_status.py --watch   # refresh every 10s
    twitter/Sementic/venv/bin/python3 cx/cx_status.py --tweets  # show last 20 detected tweets
    twitter/Sementic/venv/bin/python3 cx/cx_status.py --logs 50 # tail last 50 log lines
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.parent
VENV_SITE   = PROJECT_DIR / "twitter" / "Sementic" / "venv" / "lib" / "python3.11" / "site-packages"

sys.path.insert(0, str(VENV_SITE))

import psycopg2
from dotenv import load_dotenv

load_dotenv(dotenv_path=PROJECT_DIR / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

STATS_FILE = PROJECT_DIR / "cx" / "stats.json"
STATE_FILE = PROJECT_DIR / "cx" / "scheduler_state.json"
LOG_DIR    = PROJECT_DIR / "cx" / "logs"

# ── ANSI colors ────────────────────────────────────────────────────────────────
BOLD  = "\033[1m"
RESET = "\033[0m"
GREEN = "\033[92m"
YELLOW= "\033[93m"
RED   = "\033[91m"
BLUE  = "\033[94m"
CYAN  = "\033[96m"
GREY  = "\033[90m"
WHITE = "\033[97m"
SEP   = "─" * 68


def c(color, text):
    return f"{color}{text}{RESET}"


# ── DB queries ─────────────────────────────────────────────────────────────────
def db_stats() -> dict:
    try:
        conn = psycopg2.connect(DATABASE_URL, connect_timeout=5)
        cur  = conn.cursor()

        def q(sql, *params):
            try:
                cur.execute(sql, params or None)
                row = cur.fetchone()
                return row[0] if row else 0
            except Exception:
                conn.rollback()
                return -1

        stats = {
            "cx_live_total":     q("SELECT COUNT(*) FROM cx_live"),
            "pending_embed":     q("SELECT COUNT(*) FROM cx_live WHERE embedding IS NULL"),
            "pending_sentiment": q("SELECT COUNT(*) FROM cx_live WHERE sentiment IS NULL AND embedding IS NOT NULL"),
            "pending_cluster":   q("SELECT COUNT(*) FROM cx_live WHERE cluster_id IS NULL AND embedding IS NOT NULL"),
            "last_1h_keyword":   q("SELECT COUNT(*) FROM cx_live WHERE source_type='keyword_match' AND detected_at > NOW()-INTERVAL'1 hour'"),
            "last_1h_account":   q("SELECT COUNT(*) FROM cx_live WHERE source_type='account_timeline' AND detected_at > NOW()-INTERVAL'1 hour'"),
            "last_1h_reply":     q("SELECT COUNT(*) FROM cx_live WHERE source_type='reply' AND detected_at > NOW()-INTERVAL'1 hour'"),
            "last_24h_total":    q("SELECT COUNT(*) FROM cx_live WHERE detected_at > NOW()-INTERVAL'24 hours'"),
            "sentiment_pos":     q("SELECT COUNT(*) FROM cx_live WHERE sentiment='positive'"),
            "sentiment_neg":     q("SELECT COUNT(*) FROM cx_live WHERE sentiment='negative'"),
            "sentiment_neu":     q("SELECT COUNT(*) FROM cx_live WHERE sentiment='neutral'"),
            "eng_snapshots":     q("SELECT COUNT(*) FROM cx_engagement_snapshots"),
        }

        # top brands last 24h
        try:
            cur.execute("""
                SELECT b, COUNT(*) as cnt
                FROM cx_live, unnest(brand_mentions) b
                WHERE detected_at > NOW()-INTERVAL'24 hours'
                GROUP BY b ORDER BY cnt DESC LIMIT 8
            """)
            stats["top_brands"] = cur.fetchall()
        except Exception:
            conn.rollback()
            stats["top_brands"] = []

        # top keywords last 1h
        try:
            cur.execute("""
                SELECT keyword, COUNT(*) as cnt FROM cx_live
                WHERE source_type='keyword_match'
                  AND detected_at > NOW()-INTERVAL'1 hour'
                  AND keyword IS NOT NULL
                GROUP BY keyword ORDER BY cnt DESC LIMIT 8
            """)
            stats["top_keywords_1h"] = cur.fetchall()
        except Exception:
            conn.rollback()
            stats["top_keywords_1h"] = []

        cur.close()
        conn.close()
        return stats
    except Exception as e:
        return {"error": str(e)}


def recent_tweets(limit: int = 20) -> list[dict]:
    try:
        conn = psycopg2.connect(DATABASE_URL, connect_timeout=5)
        cur  = conn.cursor()
        cur.execute("""
            SELECT tweet_id, source_type, keyword, author, text,
                   likes, replies, tweet_date, detected_at, sentiment
            FROM cx_live
            ORDER BY detected_at DESC
            LIMIT %s
        """, (limit,))
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return [
            {
                "tweet_id":    r[0],
                "source_type": r[1],
                "keyword":     r[2],
                "author":      r[3],
                "text":        r[4],
                "likes":       r[5],
                "replies":     r[6],
                "tweet_date":  r[7],
                "detected_at": r[8],
                "sentiment":   r[9],
            }
            for r in rows
        ]
    except Exception as e:
        print(f"DB error: {e}")
        return []


# ── File readers ───────────────────────────────────────────────────────────────
def read_stats() -> dict:
    if STATS_FILE.exists():
        try:
            with open(STATS_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def read_state() -> dict:
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def read_log_tail(n: int = 50) -> list[str]:
    today = datetime.now().strftime("%Y-%m-%d")
    log_file = LOG_DIR / f"scheduler_{today}.log"
    if not log_file.exists():
        return ["(no log file found for today)"]
    try:
        with open(log_file, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            # read last ~10KB
            f.seek(max(0, size - 10240))
            content = f.read().decode("utf-8", errors="replace")
        lines = content.splitlines()
        return lines[-n:] if len(lines) > n else lines
    except Exception as e:
        return [f"(error reading log: {e})"]


# ── Format helpers ─────────────────────────────────────────────────────────────
def fmt_num(n) -> str:
    if n < 0:  return c(RED, "err")
    if n == 0: return c(GREY, "0")
    return f"{n:,}"


def fmt_uptime(seconds: int) -> str:
    h, rem = divmod(seconds, 3600)
    m, s   = divmod(rem, 60)
    if h > 0:  return f"{h}h {m:02d}m"
    if m > 0:  return f"{m}m {s:02d}s"
    return f"{s}s"


def sentiment_bar(pos: int, neg: int, neu: int) -> str:
    total = pos + neg + neu or 1
    p = int((pos / total) * 20)
    n = int((neg / total) * 20)
    u = 20 - p - n
    bar = f"{GREEN}{'█' * p}{RESET}{GREY}{'░' * u}{RESET}{RED}{'▓' * n}{RESET}"
    return (f"{bar} "
            f"{GREEN}+{pos/total*100:.0f}%{RESET} "
            f"{GREY}~{neu/total*100:.0f}%{RESET} "
            f"{RED}-{neg/total*100:.0f}%{RESET}")


def tweet_sentiment_icon(s) -> str:
    if s == "positive": return f"{GREEN}+{RESET}"
    if s == "negative": return f"{RED}-{RESET}"
    return f"{GREY}~{RESET}"


# ── Dashboard renderer ─────────────────────────────────────────────────────────
def render(args):
    if args.tweets:
        render_tweets()
        return
    if args.logs:
        render_logs(args.logs)
        return
    render_dashboard()


def render_dashboard():
    stats   = read_stats()
    state   = read_state()
    db      = db_stats()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print(f"\n{BOLD}{'='*68}{RESET}")
    print(f"{BOLD}  RadarOne CX Scheduler — Status Dashboard  [{now_str}]{RESET}")
    print(f"{BOLD}{'='*68}{RESET}")

    # ── Scheduler health ──────────────────────────────────────────────────────
    if stats:
        uptime  = stats.get("uptime_seconds", 0)
        started = stats.get("started_at", "?")
        updated = stats.get("last_updated", "?")

        # Age of stats (staleness check)
        try:
            updated_dt = datetime.fromisoformat(updated)
            age = (datetime.now(timezone.utc) - updated_dt).total_seconds()
            age_str = fmt_uptime(int(age))
            age_color = RED if age > 120 else GREY
        except Exception:
            age_str = "?"
            age_color = GREY

        print(f"\n{BOLD}  SCHEDULER{RESET}")
        print(f"  Uptime : {fmt_uptime(uptime)}  |  "
              f"Last update: {c(age_color, age_str + ' ago')}")

        # Tasks run
        tasks = stats.get("tasks", {})
        print(f"  Tasks  : kw={tasks.get('keyword',0):,} "
              f"| acc={tasks.get('account',0):,} "
              f"| rep={tasks.get('reply',0):,} "
              f"| eng={tasks.get('engagement',0):,}")

        # Error stats
        errors = stats.get("errors", {})
        err429 = errors.get("429", 0)
        errot  = errors.get("other", 0)
        err_color = RED if err429 > 10 else (YELLOW if err429 > 0 else GREEN)
        print(f"  Errors : {c(err_color, f'429={err429}')} | other={errot}")

        # Reply watch
        rw = stats.get("reply_watch_added", 0)
        print(f"  Reply watch added (total): {rw}")

        # Queue depth from state
        kw_count  = len(state.get("keywords", {}))
        acc_count = len(state.get("accounts", {}))
        rep_count = len(state.get("reply_watch", []))
        eng_count = len(state.get("engagement_queue", []))
        print(f"  Queue  : {kw_count} keywords | {acc_count} accounts "
              f"| {rep_count} reply threads | {eng_count} eng tasks")

        # Cookies
        cookies = stats.get("cookies", [])
        if cookies:
            print(f"\n{BOLD}  COOKIES ({len(cookies)} total){RESET}")
            for ck in cookies:
                used      = ck.get("req_count", 0)
                limit     = 145
                reset_in  = ck.get("window_reset_in_sec", 0)
                rl_for    = ck.get("rate_limited_for_sec", 0)
                busy      = ck.get("busy", False)
                errs429   = ck.get("errors_429", 0)
                total_r   = ck.get("total_reqs", 0)
                pct       = used / limit * 100
                bar_len   = int(pct / 5)
                bar_color = RED if rl_for > 0 else GREEN
                bar = f"{bar_color}{'█' * bar_len}{'░' * (20 - bar_len)}{RESET}"
                if rl_for > 0:
                    status = f"{RED}RATE-LIMITED {rl_for}s{RESET}"
                elif busy:
                    status = f"{YELLOW}BUSY{RESET}"
                else:
                    status = f"{GREEN}free{RESET}"
                err_s = f" {RED}429x{errs429}{RESET}" if errs429 else ""
                print(
                    f"  {ck['name']:<18} {bar} {used:>3}/{limit} "
                    f"[reset {reset_in:>4}s] {status}{err_s} | total={total_r:,}"
                )
    else:
        print(f"\n  {YELLOW}⚠  Scheduler stats not found — is cx_scheduler.py running?{RESET}")
        print(f"     Expected: {STATS_FILE}")

    # ── DB stats ──────────────────────────────────────────────────────────────
    print(f"\n{BOLD}  DATABASE (NeonDB · cx_live){RESET}")
    if "error" in db:
        print(f"  {RED}DB error: {db['error']}{RESET}")
    else:
        total     = db.get("cx_live_total", 0)
        last_1h   = (db.get("last_1h_keyword", 0) + db.get("last_1h_account", 0)
                     + db.get("last_1h_reply", 0))
        last_24h  = db.get("last_24h_total", 0)
        p_embed   = db.get("pending_embed", 0)
        p_senti   = db.get("pending_sentiment", 0)
        p_clust   = db.get("pending_cluster", 0)
        eng_snaps = db.get("eng_snapshots", 0)

        print(f"  cx_live total : {c(WHITE, fmt_num(total))} rows")
        print(f"  Last 1h       : {c(GREEN, fmt_num(last_1h))} new "
              f"(kw={fmt_num(db.get('last_1h_keyword',0))} "
              f"acc={fmt_num(db.get('last_1h_account',0))} "
              f"rep={fmt_num(db.get('last_1h_reply',0))})")
        print(f"  Last 24h      : {fmt_num(last_24h)} new")
        print(f"  Pending embed : "
              f"{c(YELLOW if p_embed > 0 else GREY, fmt_num(p_embed))} rows")
        print(f"  Pending senti : "
              f"{c(YELLOW if p_senti > 0 else GREY, fmt_num(p_senti))} rows")
        print(f"  Pending cluster: "
              f"{c(YELLOW if p_clust > 0 else GREY, fmt_num(p_clust))} rows")
        print(f"  Eng snapshots : {fmt_num(eng_snaps)}")

        # Sentiment breakdown
        pos = db.get("sentiment_pos", 0)
        neg = db.get("sentiment_neg", 0)
        neu = db.get("sentiment_neu", 0)
        if pos + neg + neu > 0:
            print(f"\n{BOLD}  SENTIMENT DISTRIBUTION{RESET}")
            print(f"  {sentiment_bar(pos, neg, neu)}")
            print(f"  Scored: {pos+neg+neu:,} / {total:,} total ({(pos+neg+neu)/max(1,total)*100:.0f}%)")

        # Top brands
        top_brands = db.get("top_brands", [])
        if top_brands:
            print(f"\n{BOLD}  TOP BRANDS (last 24h){RESET}")
            brand_parts = " | ".join(
                f"{CYAN}{b}{RESET}({n:,})" for b, n in top_brands
            )
            print(f"  {brand_parts}")

        # Top keywords
        top_kw = db.get("top_keywords_1h", [])
        if top_kw:
            print(f"\n{BOLD}  TOP KEYWORDS (last 1h){RESET}")
            kw_parts = " | ".join(
                f"{GREEN}{kw!r}{RESET}({n})" for kw, n in top_kw
            )
            print(f"  {kw_parts}")

    print(f"\n{BOLD}{'='*68}{RESET}")
    print(f"  Commands: --tweets | --logs N | --watch (auto-refresh)")
    print(f"{BOLD}{'='*68}{RESET}\n")


def render_tweets():
    tweets = recent_tweets(20)
    print(f"\n{BOLD}{'='*68}{RESET}")
    print(f"{BOLD}  Last 20 detected tweets — cx_live{RESET}")
    print(f"{BOLD}{'='*68}{RESET}\n")
    if not tweets:
        print("  (no tweets found in cx_live)")
        return
    for t in tweets:
        det = t["detected_at"]
        det_str = det.strftime("%m-%d %H:%M") if det else "?"
        stype = t["source_type"] or "?"
        kw    = f" [{t['keyword']!r}]" if t.get("keyword") else ""
        senti = tweet_sentiment_icon(t.get("sentiment"))
        text  = (t["text"] or "")[:100].replace("\n", " ")
        likes = t.get("likes", 0) or 0
        reps  = t.get("replies", 0) or 0
        src_color = GREEN if stype == "keyword_match" else (BLUE if stype == "account_timeline" else CYAN)
        print(
            f"  {c(GREY, det_str)}  {c(src_color, stype[:3].upper())}{kw}  "
            f"{senti}  @{t['author'] or '?':<18}  "
            f"♥{likes:<5} 💬{reps}"
        )
        print(f"  {GREY}{text}{RESET}")
        print()


def render_logs(n: int):
    lines = read_log_tail(n)
    print(f"\n{BOLD}  Last {n} log lines — scheduler_{datetime.now().strftime('%Y-%m-%d')}.log{RESET}\n")
    for line in lines:
        # colorize key patterns
        if "ERROR" in line or "❌" in line:
            print(f"{RED}{line}{RESET}")
        elif "WARN" in line or "429" in line or "⏳" in line:
            print(f"{YELLOW}{line}{RESET}")
        elif "STATS" in line or "★" in line:
            print(f"{CYAN}{line}{RESET}")
        elif "✓" in line:
            print(f"{GREEN}{line}{RESET}")
        else:
            print(f"{GREY}{line}{RESET}")
    print()


# ── main ───────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="cx_status.py — CX system dashboard")
    parser.add_argument("--watch",  action="store_true",
                        help="Auto-refresh every 10 seconds (Ctrl+C to stop)")
    parser.add_argument("--tweets", action="store_true",
                        help="Show last 20 detected tweets from cx_live")
    parser.add_argument("--logs",   type=int, metavar="N", default=0,
                        help="Tail last N lines of today's scheduler log")
    args = parser.parse_args()

    if args.watch:
        try:
            while True:
                os.system("clear")
                render(args)
                print(f"  {GREY}Auto-refreshing every 10s — Ctrl+C to stop{RESET}\n")
                time.sleep(10)
        except KeyboardInterrupt:
            print("\n  Stopped.\n")
    else:
        render(args)


if __name__ == "__main__":
    main()
