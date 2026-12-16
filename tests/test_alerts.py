"""
Checks the alerting: when to alert, what the message says, and that a bot pass with
logged errors exits as failed. Run: python tests/test_alerts.py
"""

import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools"), HERE]

import alert  # noqa: E402


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        raise SystemExit(1)


# ------------------------------------------------------------------ when to alert
S, F = "success", "failure"
check("tests: any failure alerts", alert.decide("tests", F, [S, S]) == "broken")
check("tests: failing again still alerts (each push is a new change)", alert.decide("tests", F, [F]) == "broken")
check("tests: passing after a failure says fixed", alert.decide("tests", S, [F, S]) == "fixed")
check("tests: passing normally stays quiet", alert.decide("tests", S, [S, F]) == "")
check("bot: one failure stays quiet (likely a hiccup)", alert.decide("bot", F, [S, S]) == "")
check("bot: second failure in a row alerts", alert.decide("bot", F, [F, S]) == "broken")
check("bot: still failing stays quiet (no spam every 10 minutes)", alert.decide("bot", F, [F, F, S]) == "")
check("bot: recovery after the alert says fixed", alert.decide("bot", S, [F, F, S]) == "fixed")
check("bot: recovery after a single hiccup stays quiet", alert.decide("bot", S, [F, S]) == "")
check("bot: first ever run failing stays quiet", alert.decide("bot", F, []) == "")

# ------------------------------------------------------------------ scheduler token reminder
from datetime import datetime  # noqa: E402
at = lambda d, h=17, m=3: datetime(2027, 1, d, h, m)
check("reminds 30 days out", "in 30 days" in alert.token_reminder("2027-01-31", at(1)))
check("reminds the day before", "tomorrow" in alert.token_reminder("2027-01-31", at(30)))
check("quiet on other days", alert.token_reminder("2027-01-31", at(2)) == "")
check("only once a day (first run after 17:00 UTC)", alert.token_reminder("2027-01-31", at(1, 17, 13)) == ""
      and alert.token_reminder("2027-01-31", at(1, 9)) == "")
check("no reminder without an expiry date set", alert.token_reminder("", at(1)) == "")

# ------------------------------------------------------------------ the full send path, with GitHub and Discord faked
COMMITS = {
    "abc1234def": {"sha": "abc1234def", "html_url": "https://github.com/club/repo/commit/abc1234def",
                   "author": {"login": "new-officer"}, "commit": {"author": {"name": "New Officer"},
                                                                    "message": "Tweak card text\n\ndetails"}},
    "data999": {"sha": "data999", "html_url": "u", "author": None,
                "commit": {"author": {"name": "leaderboard-bot"}, "message": "Leaderboard data update"}},
}


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


class FakeHTTP:
    def __init__(self, runs):
        self.runs, self.posts = runs, []

    def get(self, url, params=None, timeout=None, headers=None):
        if url.endswith("/runs"):
            return FakeResponse({"workflow_runs": self.runs})
        if "/commits/" in url:
            return FakeResponse(COMMITS[url.rsplit("/", 1)[1]])
        return FakeResponse([COMMITS["data999"], COMMITS["abc1234def"]])  # newest first

    def post(self, url, json=None, timeout=None):
        self.posts.append(json)
        return FakeResponse({})


def send(kind, status, runs, event="push", branch="main", role="555", expires="", now="2027-01-01T09:00:00+00:00"):
    http = FakeHTTP([{"id": 1, "conclusion": "in_progress"}, *({"id": i + 2, "conclusion": c} for i, c in enumerate(runs))])
    alert.requests = http
    os.environ.update(ALERT_KIND=kind, JOB_STATUS=status, ALERT_WEBHOOK_URL="https://discord.test/hook",
                      ALERT_ROLE_ID=role, GITHUB_REPOSITORY="club/repo", ALERT_BRANCH=branch, ALERT_SHA="abc1234def",
                      GITHUB_EVENT_NAME=event, GITHUB_SERVER_URL="https://github.com", GITHUB_RUN_ID="1",
                      ALERT_WORKFLOW=f"{kind}.yml", GH_TOKEN="t", TRIGGER_TOKEN_EXPIRES=expires, ALERT_NOW=now)
    alert.main()
    return http.posts


posts = send("tests", "failure", [S], event="push")
check("failed push alerts in Discord with the commit and author",
      len(posts) == 1 and "abc1234" in posts[0]["content"] and "new-officer" in posts[0]["content"]
      and "Revert that commit" in posts[0]["content"])
check("alert pings the alert role", posts[0]["content"].startswith("<@&555>") and posts[0]["allowed_mentions"] == {"roles": ["555"]})
posts = send("tests", "failure", [S], event="pull_request", branch="new-card-text", role="")
check("failed pull request says not to merge, no ping without a role",
      "Don't merge" in posts[0]["content"] and posts[0]["allowed_mentions"] == {"parse": []})
posts = send("bot", "failure", [F, S])
check("bot alert names the last real code change, not the bot's own data commits",
      "The leaderboard bot is failing" in posts[0]["content"] and "Tweak card text" in posts[0]["content"])
check("bot recovering posts a fixed message", "working again" in send("bot", "success", [F, F])[0]["content"])
check("nothing sent when no alert is needed", send("bot", "success", [S, S]) == [])
posts = send("bot", "success", [S, S], expires="2027-01-08", now="2027-01-01T17:03:00+00:00")
check("bot run posts the token reminder on a reminder day", len(posts) == 1 and "expires in 7 days" in posts[0]["content"])
os.environ["ALERT_WEBHOOK_URL"] = ""
check("no webhook configured: skips quietly", alert.main() == 0)

# ------------------------------------------------------------------ a pass with errors exits as failed
from fake_discord import FakeDiscord  # noqa: E402
import run  # noqa: E402
from store import new_key  # noqa: E402

work = tempfile.mkdtemp()
shutil.copy(os.path.join(ROOT, "stages.csv"), os.path.join(work, "stages.csv"))
os.environ.update(DISCORD_TOKEN="t", DATA_KEY=new_key(), GUILD_ID="1", FORUM_CHANNEL_ID="2", SUBMIT_CHANNEL_ID="3",
                  MOD_ROLE_IDS="", CHECK_GAME_UPDATES="false", STAGES_CSV=os.path.join(work, "stages.csv"))
run.DATA_FILE = os.path.join(work, "times.sql")
fake = FakeDiscord(2, 3, 1)
run.DiscordAPI = lambda token: fake
check("clean pass exits 0", run.main() == 0)


def broken(*a, **k):
    raise RuntimeError("simulated bug")


fake.get_messages_after = broken
check("pass with a logged error exits 1, so GitHub marks it failed", run.main() == 1)
print("\nAll alert checks passed.")
