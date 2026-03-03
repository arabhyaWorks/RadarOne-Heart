#!/usr/bin/env bash
# ============================================================
# watchdog.sh — Auto-restart cx_scheduler.py when it zombies
# ============================================================
# The scheduler hits Python's recursion limit (twikit async bug)
# after 8–11 hours. This watchdog detects that and restarts.
#
# Usage:
#   bash cx/watchdog.sh             # run in foreground (ctrl+c to stop)
#   bash cx/watchdog.sh &           # run in background
#   nohup bash cx/watchdog.sh &     # survive terminal close
#
# What it does every 5 minutes:
#   1. Count "maximum recursion depth" errors in the last 3 min of log
#   2. If ≥ 5 errors → scheduler is zombied → kill + restart
#   3. If scheduler process is dead → restart immediately
#   4. Log everything to cx/logs/watchdog.log
# ============================================================

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$PROJECT_DIR/twitter/Sementic/venv/bin/python3"
SCHEDULER="$PROJECT_DIR/cx/cx_scheduler.py"
LOG_DIR="$PROJECT_DIR/cx/logs"
WATCHDOG_LOG="$LOG_DIR/watchdog.log"
STDOUT_LOG="$LOG_DIR/scheduler_stdout.log"

CHECK_INTERVAL=300        # check every 5 minutes
RECURSION_THRESHOLD=5     # restart if ≥ N recursion errors in last 3min of log
LOOK_BACK_LINES=200       # tail this many log lines to check for recent errors

mkdir -p "$LOG_DIR"

log() {
    echo "$(date '+%Y-%m-%d %H:%M:%S') | $1" | tee -a "$WATCHDOG_LOG"
}

get_scheduler_pid() {
    pgrep -f "python.*cx_scheduler.py" | head -1
}

start_scheduler() {
    log "▶ Starting cx_scheduler.py ..."
    nohup "$PYTHON" "$SCHEDULER" >> "$STDOUT_LOG" 2>&1 &
    NEW_PID=$!
    sleep 3
    if kill -0 "$NEW_PID" 2>/dev/null; then
        log "✓ Scheduler started — PID $NEW_PID"
    else
        log "✗ Scheduler failed to start! Check $STDOUT_LOG"
    fi
}

log "=========================================="
log "  RadarOne Watchdog started (PID $$)"
log "  Check interval: ${CHECK_INTERVAL}s"
log "  Recursion threshold: $RECURSION_THRESHOLD errors"
log "=========================================="

while true; do
    sleep "$CHECK_INTERVAL"

    SCHED_PID=$(get_scheduler_pid)
    TODAY_LOG="$LOG_DIR/scheduler_$(date '+%Y-%m-%d').log"

    # ── Check 1: Is the process alive? ──────────────────────────
    if [ -z "$SCHED_PID" ]; then
        log "⚠  Scheduler NOT running — restarting"
        start_scheduler
        continue
    fi

    # ── Check 2: Recursion errors in recent log tail ─────────────
    if [ -f "$TODAY_LOG" ]; then
        RECURSION_COUNT=$(tail -"$LOOK_BACK_LINES" "$TODAY_LOG" | grep -c "maximum recursion depth")
    else
        RECURSION_COUNT=0
    fi

    if [ "$RECURSION_COUNT" -ge "$RECURSION_THRESHOLD" ]; then
        log "⚠  Recursion errors detected ($RECURSION_COUNT in last $LOOK_BACK_LINES lines) — PID $SCHED_PID is zombie"
        log "   Killing PID $SCHED_PID ..."
        kill "$SCHED_PID" 2>/dev/null
        sleep 3
        # Force kill if still alive
        if kill -0 "$SCHED_PID" 2>/dev/null; then
            kill -9 "$SCHED_PID" 2>/dev/null
            sleep 2
        fi
        log "   Restarting ..."
        start_scheduler
    else
        log "✓ Scheduler OK — PID $SCHED_PID | recursion_errors_in_tail=$RECURSION_COUNT"
    fi
done
