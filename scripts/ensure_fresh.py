#!/usr/bin/env python3
"""Backup trigger for the events feed. Runs from WSL cron before the US open.

GitHub cron is best effort: on 2026-12-01 it dropped all 13 scheduled slots and
the feed served the 11-30 row through the open. The bot does not check the date.

This script reads the live events.json. If its date is not today (UTC, the same
date process-data.js uses), it dispatches the workflow and waits for the fix.
If the feed is still stale after the wait, it posts a Discord alert.
Stdlib only, so cron's bare python3 can run it.
"""
import datetime as dt
import json
import subprocess
import sys
import time
import urllib.request

FEED = "https://405vzfe.github.io/events/events.json"
REPO = "405vzfe/events"
WORKFLOW = "update-data.yml"
WAIT_S = 900   # Pages CDN can serve a cached copy for up to 10 min
POLL_S = 30

sys.path.insert(0, "/home/nicholas/programs/trading/research/scripts/nightly")


def log(msg: str) -> None:
    print(f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}", flush=True)


def live_date() -> str:
    url = f"{FEED}?t={int(time.time())}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return json.load(r).get("date", "")
    except Exception as e:  # noqa: BLE001 - report and treat as stale
        log(f"fetch failed: {e}")
        return ""


def alert(msg: str) -> None:
    try:
        from discord_lib import post_content
        post_content(msg, ua="events-feed-check/1.0")
    except Exception as e:  # noqa: BLE001
        log(f"alert failed: {e}")


def main() -> int:
    want = dt.datetime.now(dt.timezone.utc).date().isoformat()
    got = live_date()
    if got == want:
        log(f"OK feed date {got}")
        return 0

    log(f"STALE feed date {got!r}, want {want}; dispatching {WORKFLOW}")
    res = subprocess.run(["gh", "workflow", "run", WORKFLOW, "-R", REPO, "--ref", "main"],
                         capture_output=True, text=True)
    if res.returncode != 0:
        log(f"dispatch failed: {res.stderr.strip()}")
        alert(f"⚠ events feed STALE ({got or 'unreadable'}, want {want}) and "
              f"workflow dispatch FAILED: {res.stderr.strip()[:300]}")
        return 1

    deadline = time.time() + WAIT_S
    while time.time() < deadline:
        time.sleep(POLL_S)
        got = live_date()
        if got == want:
            log(f"FIXED feed date {got}")
            return 0

    log(f"still STALE after {WAIT_S}s: {got!r}")
    alert(f"⚠ events feed still STALE after manual dispatch: date={got or 'unreadable'}, "
          f"want {want}. The bot does not check the date. Check "
          f"https://github.com/{REPO}/actions")
    return 1


if __name__ == "__main__":
    sys.exit(main())
