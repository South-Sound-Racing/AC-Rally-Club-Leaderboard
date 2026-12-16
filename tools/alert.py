"""
Posts a Discord alert when the bot or its tests break, and again when they're fixed.

Runs as the last step of both workflows. It sends to a Discord webhook (the
ALERT_WEBHOOK_URL secret), so alerts work even when the bot itself is broken.

  Tests workflow: alerts on every failed push or pull request, naming the commit and
                  who made it. Alerts once more when tests pass again on that branch.
  Bot workflow:   alerts on the 2nd failed run in a row (a single failure is usually a
                  passing Discord or GitHub hiccup), then once more when it recovers.
                  Also reminds officers before the scheduler token expires (see token_reminder).
"""

import os
import sys
from datetime import date, datetime, timezone

import requests

GITHUB_API = "https://api.github.com"
BOT_COMMITTER = "leaderboard-bot"


def decide(kind: str, current: str, previous: list) -> str:
    """Whether to alert.

    kind:     "tests" or "bot"
    current:  this run's result, "success" or "failure"
    previous: results of earlier finished runs, newest first (success/failure only)
    Returns "broken", "fixed" or "" (stay quiet).
    """
    streak = 0
    for result in previous:
        if result != "failure":
            break
        streak += 1
    if kind == "tests":
        if current == "failure":
            return "broken"
        return "fixed" if streak >= 1 else ""
    if current == "failure":
        return "broken" if streak == 1 else ""      # exactly the 2nd failure in a row
    return "fixed" if streak >= 2 else ""            # recovering after we raised the alarm


REMIND_DAYS = {30, 14, 7, 3, 2, 1}
REMIND_HOUR_UTC = 17   # 9 or 10 AM Pacific


def token_reminder(expires: str, now: datetime) -> str:
    """Message to post if the outside scheduler's GitHub token is about to expire, else "".

    The bot runs about every 10 minutes and keeps no memory between runs, so it posts only
    from the first run after 17:00 UTC (minute < 10) on the reminder days. A missed day is
    fine: the next reminder day catches it.
    """
    try:
        expiry = date.fromisoformat((expires or "").strip())
    except ValueError:
        return ""
    if now.hour != REMIND_HOUR_UTC or now.minute >= 10:
        return ""
    days_left = (expiry - now.date()).days
    if days_left not in REMIND_DAYS:
        return ""
    when = "tomorrow" if days_left == 1 else f"in {days_left} days"
    return (f"🔑 **The leaderboard bot's scheduler token expires {when}** ({expiry.isoformat()}).\n"
            "Without it the bot stops running on its own, silently. Make a new token, paste it into the "
            "cron-job.org job, and update the TRIGGER_TOKEN_EXPIRES variable in the repo. "
            "Steps are in the bot guide under Running it > The outside scheduler.")


def post(webhook: str, text: str, role: str):
    body = {"content": f"<@&{role}> {text}" if role else text,
            "allowed_mentions": {"roles": [role]} if role else {"parse": []}}
    requests.post(webhook, json=body, timeout=30).raise_for_status()


def github(path: str, **params):
    r = requests.get(GITHUB_API + path, params=params, timeout=30, headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    return r.json()


def previous_results(repo: str, workflow: str, branch: str, this_run: str) -> list:
    runs = github(f"/repos/{repo}/actions/workflows/{workflow}/runs",
                  branch=branch, status="completed", per_page=20)["workflow_runs"]
    return [r["conclusion"] for r in runs
            if str(r["id"]) != this_run and r["conclusion"] in ("success", "failure")]


def describe_commit(repo: str, sha: str) -> str:
    c = github(f"/repos/{repo}/commits/{sha}")
    who = (c.get("author") or {}).get("login") or c["commit"]["author"]["name"]
    title = c["commit"]["message"].splitlines()[0][:100]
    return f"`{sha[:7]}` \"{title}\" by **{who}** (<{c['html_url']}>)"


def last_code_change(repo: str, branch: str) -> str:
    """The newest commit that wasn't the bot saving its own data."""
    for c in github(f"/repos/{repo}/commits", sha=branch, per_page=30):
        if c["commit"]["author"]["name"] != BOT_COMMITTER:
            return describe_commit(repo, c["sha"])
    return "unknown"


def build_message(kind, verdict, ctx) -> str:
    if kind == "tests" and verdict == "broken":
        where = ("This code is already on main, so the live bot runs it on its next pass. "
                 "Revert that commit or push a fix." if ctx["event"] == "push"
                 else "Don't merge this pull request until the tests pass.")
        return (f"🧪❌ **Bot tests failed** on `{ctx['branch']}`\n"
                f"Commit: {describe_commit(ctx['repo'], ctx['sha'])}\n{where}\n"
                f"What failed: <{ctx['run_url']}>")
    if kind == "tests":
        return f"🧪✅ **Bot tests pass again** on `{ctx['branch']}`. <{ctx['run_url']}>"
    if verdict == "broken":
        return ("🚨 **The leaderboard bot is failing** (2 runs in a row).\n"
                "Screenshots are safe. They wait in the submissions channel and get processed once it's fixed.\n"
                f"Last code change: {last_code_change(ctx['repo'], ctx['branch'])}\n"
                "If that change is yours, revert it or push a fix. If no code changed, check the log for a "
                "settings or permissions problem.\n"
                f"Log: <{ctx['run_url']}>")
    return f"✅ **The leaderboard bot is working again.** <{ctx['run_url']}>"


def main() -> int:
    kind = os.environ["ALERT_KIND"]                      # tests | bot
    current = "success" if os.environ["JOB_STATUS"] == "success" else "failure"
    webhook = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if not webhook:
        print("ALERT_WEBHOOK_URL isn't set, so no Discord alert was sent.")
        return 0
    role = os.getenv("ALERT_ROLE_ID", "").strip()
    if kind == "bot":
        now = (datetime.fromisoformat(os.environ["ALERT_NOW"]) if os.getenv("ALERT_NOW")
               else datetime.now(timezone.utc))
        reminder = token_reminder(os.getenv("TRIGGER_TOKEN_EXPIRES", ""), now)
        if reminder:
            post(webhook, reminder, role)
            print("Sent token expiry reminder.")
    ctx = {
        "repo": os.environ["GITHUB_REPOSITORY"],
        "branch": os.environ["ALERT_BRANCH"],
        "sha": os.environ["ALERT_SHA"],
        "event": os.environ.get("GITHUB_EVENT_NAME", ""),
        "run_url": f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
                   f"/actions/runs/{os.environ['GITHUB_RUN_ID']}",
    }
    previous = previous_results(ctx["repo"], os.environ["ALERT_WORKFLOW"], ctx["branch"], os.environ["GITHUB_RUN_ID"])
    verdict = decide(kind, current, previous)
    if not verdict:
        print(f"No alert needed ({kind}: {current}, earlier runs: {previous[:3]}).")
        return 0
    post(webhook, build_message(kind, verdict, ctx), role)
    print(f"Sent '{verdict}' alert to Discord.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
