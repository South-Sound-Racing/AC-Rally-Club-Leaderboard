"""
Entry point: one pass of the leaderboard bot, then exit.

GitHub Actions runs this every few minutes (see .github/workflows/leaderboard.yml).
You can also run it by hand to test:

    DISCORD_TOKEN=... DATA_KEY=... GUILD_ID=... FORUM_CHANNEL_ID=... SUBMIT_CHANNEL_ID=... MOD_ROLE_IDS=... python run.py
"""

import logging
import os
import sys

from discord_api import DiscordAPI
from leaderboard import Config, Leaderboard
from store import KeyError_, Store

DATA_FILE = os.getenv("DATA_FILE", "data/times.sql")


class ErrorCounter(logging.Handler):
    """Counts errors logged during the pass. The bot keeps going past errors so one bad
    message can't block the rest, but the run still has to show up as failed on GitHub
    (and trigger the Discord alert) when something went wrong."""

    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.count = 0

    def emit(self, record):
        self.count += 1


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    errors = ErrorCounter()
    logging.getLogger().addHandler(errors)
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        print("Missing setting: DISCORD_TOKEN", file=sys.stderr)
        return 1
    cfg = Config.from_env()
    try:
        store = Store(DATA_FILE, key=os.getenv("DATA_KEY", ""))
    except KeyError_ as e:
        print(e, file=sys.stderr)
        return 1
    try:
        Leaderboard(DiscordAPI(token), store, cfg, checkpoint=store.save).run()
    finally:
        store.save()  # always save, so a crash halfway never repeats work already posted to Discord
    if errors.count:
        print(f"Pass finished with {errors.count} error(s). See the log above.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
