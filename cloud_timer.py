"""A GitHub environment timer wakes this job. No runner sleeps between checks."""
from datetime import datetime, timezone
import json
import os
import subprocess
from zoneinfo import ZoneInfo

UK = ZoneInfo("Europe/London")
DELAYS = {"trevor-15m": 15, "trevor-12h": 720}


def age(now, stamp):
    return (now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds() / 60


def next_timer(now):
    local = now.astimezone(UK)
    if local.weekday() == 6 or (local.weekday() == 0 and local.hour < 12):
        return "trevor-12h"
    return "trevor-15m"


def refresh_due(now, feed, runs):
    local = now.astimezone(UK)
    if local.weekday() not in range(1, 6):
        return False
    if any(r["status"] != "completed" or age(now, r["created_at"]) < 13 for r in runs):
        return False
    denied = any(day.get("detail") == "Access denied" for day in feed.get("days", []))
    if denied and age(now, feed["checked_at"]) < 60:
        return False
    return (feed.get("date") != local.date().isoformat() or not feed.get("ok")
            or age(now, feed["checked_at"]) >= 12)


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True, timeout=40).strip()


def runs(name):
    return json.loads(gh("api", f"repos/{{owner}}/{{repo}}/actions/workflows/{name}.yml/runs?per_page=10"))["workflow_runs"]


def main():
    now = datetime.now(timezone.utc)
    current = int(os.environ["GITHUB_RUN_ID"])
    timer = os.environ.get("TIMER")
    if timer in DELAYS:
        run = json.loads(gh("api", f"repos/{{owner}}/{{repo}}/actions/runs/{current}"))
        if age(now, run["created_at"]) < DELAYS[timer] - 0.5:
            raise RuntimeError("Wait timer missing or bypassed. Stopping to prevent a rapid dispatch loop.")
    # A watchdog can restart a broken chain. Never start a second timer.
    for run in runs("backup"):
        if run["id"] == current or run["status"] == "completed":
            continue
        if run["display_title"] in ("Cloud backup (trevor-15m)", "Cloud backup (trevor-12h)"):
            if timer not in DELAYS or run["id"] < current or run["status"] == "waiting":
                print("A cloud timer is already active.")
                return
    delay = next_timer(now)
    print("Next timer:", delay, gh("workflow", "run", "backup.yml", "--ref", "main", "-f", "timer=" + delay))
    with open("status.json", encoding="utf-8") as stream:
        feed = json.load(stream)
    if refresh_due(now, feed, runs("update")):
        print("Refresh:", gh("workflow", "run", "update.yml", "--ref", "main"))
    else:
        print("No refresh due.")


if __name__ == "__main__":
    main()

