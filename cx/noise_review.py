"""
noise_review.py — Daily noise review for RadarOne CX
=====================================================
Shows what the relevance filter blocked, language distribution,
top rejected keywords, and flags potential false positives
(high-engagement tweets that were filtered — these need human review).

Usage:
    python3 cx/noise_review.py                     # today's noise
    python3 cx/noise_review.py --date 2026-03-03   # specific date
    python3 cx/noise_review.py --samples 20        # show N random samples
    python3 cx/noise_review.py --fp-only           # only show false positive candidates
"""

import argparse
import json
import random
from collections import Counter
from datetime import datetime
from pathlib import Path

NOISE_DIR = Path(__file__).parent / "noise"

GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"


def load_noise(date_str: str) -> list[dict]:
    path = NOISE_DIR / f"noise_{date_str}.jsonl"
    if not path.exists():
        files = sorted(NOISE_DIR.glob("noise_*.jsonl"))
        print(f"  No noise file for {date_str}")
        if files:
            print(f"  Available: {', '.join(f.stem.replace('noise_','') for f in files[-5:])}")
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def bar(pct: float, width: int = 30) -> str:
    filled = int(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def main():
    parser = argparse.ArgumentParser(description="RadarOne CX — Daily Noise Review")
    parser.add_argument("--date",    default=datetime.now().strftime("%Y-%m-%d"),
                        help="Date to review (YYYY-MM-DD)")
    parser.add_argument("--samples", type=int, default=15,
                        help="Number of random noise samples to show")
    parser.add_argument("--fp-only", action="store_true",
                        help="Only show false positive candidates (high-engagement filtered tweets)")
    args = parser.parse_args()

    rows = load_noise(args.date)
    if not rows:
        return

    total = len(rows)

    if not args.fp_only:
        print(f"\n{BOLD}{'='*65}{RESET}")
        print(f"{BOLD}  RadarOne CX — Noise Review  [{args.date}]{RESET}")
        print(f"  Total filtered: {total:,} tweets")
        print(f"{BOLD}{'='*65}{RESET}\n")

        # ── Language distribution ───────────────────────────────────────────
        print(f"{BOLD}LANGUAGE DISTRIBUTION:{RESET}")
        lang_counts = Counter(r.get("lang") or "und" for r in rows)
        for lang, cnt in lang_counts.most_common(12):
            pct = 100 * cnt / total
            print(f"  {lang:<8}  {bar(pct, 25)}  {cnt:>5} ({pct:.1f}%)")

        # ── Rejection reasons ───────────────────────────────────────────────
        print(f"\n{BOLD}REJECTION REASONS:{RESET}")
        reason_counts = Counter(r.get("reason", "unknown") for r in rows)
        for reason, cnt in reason_counts.most_common(12):
            pct = 100 * cnt / total
            print(f"  {reason:<40}  {cnt:>5} ({pct:.1f}%)")

        # ── Top filtered keywords ───────────────────────────────────────────
        print(f"\n{BOLD}TOP FILTERED KEYWORDS:{RESET}")
        kw_counts = Counter(r.get("keyword", "?") for r in rows)
        for kw, cnt in kw_counts.most_common(20):
            pct = 100 * cnt / total
            print(f"  {kw:<35}  {cnt:>5} ({pct:.1f}%)")

        # ── Random samples ──────────────────────────────────────────────────
        print(f"\n{BOLD}RANDOM SAMPLES ({args.samples}):{RESET}")
        samples = random.sample(rows, min(args.samples, total))
        for r in samples:
            print(f"  {CYAN}[{r.get('keyword')}]{RESET} "
                  f"@{r.get('author')} "
                  f"(lang={r.get('lang')}, likes={r.get('likes',0)}) "
                  f"→ {YELLOW}{r.get('reason')}{RESET}")
            snippet = (r.get("text") or "")[:120].replace("\n", " ")
            print(f"    {snippet}")
            print()

    # ── False positive candidates (high-engagement filtered) ────────────────
    fp_threshold = 50
    high_eng = sorted(
        [r for r in rows if (r.get("likes", 0) or 0) >= fp_threshold],
        key=lambda x: x.get("likes", 0),
        reverse=True
    )

    print(f"\n{BOLD}{'='*65}{RESET}")
    print(f"{RED}{BOLD}⚠  FALSE POSITIVE CANDIDATES (≥{fp_threshold} likes){RESET} — "
          f"{len(high_eng)} tweets")
    print(f"  These were filtered but have high engagement — REVIEW MANUALLY")
    print(f"{BOLD}{'='*65}{RESET}\n")

    if not high_eng:
        print(f"  {GREEN}✓ None found — filter looks clean{RESET}\n")
    else:
        for r in high_eng[:20]:
            print(f"  {RED}[{r.get('keyword')}]{RESET} "
                  f"@{r.get('author')} "
                  f"lang={r.get('lang')} "
                  f"{YELLOW}likes={r.get('likes',0)}{RESET}")
            print(f"  reason: {r.get('reason')}")
            snippet = (r.get("text") or "")[:200].replace("\n", " ")
            print(f"  {snippet}")
            print()

    # ── Summary ─────────────────────────────────────────────────────────────
    fp_pct = 100 * len(high_eng) / total if total else 0
    print(f"{'─'*65}")
    print(f"  Total noise blocked : {total:,}")
    print(f"  Potential FP (≥{fp_threshold} likes) : {len(high_eng)} ({fp_pct:.1f}%)")
    print(f"  Filter confidence   : {'HIGH ✓' if fp_pct < 2 else 'REVIEW NEEDED ⚠'}")
    print(f"{'='*65}\n")


if __name__ == "__main__":
    main()
