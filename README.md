# SSR AC Rally Leaderboard Bot

Keeps a leaderboard for every Assetto Corsa Rally stage in the South Sound Racing Discord. Members post a screenshot of the stage results screen, the bot reads it with free local OCR, and the time is logged once the member confirms it with a reaction.

It runs on GitHub Actions every 10 minutes, so no computer has to stay on and there's no cost. All data lives in this repo. Discord user IDs are encrypted with the `DATA_KEY` secret before they're saved, so the public data file never contains them.

## How a pass works

1. Sync stages from `stages.csv`. New rows get a forum post, and aliases rename or merge stages.
2. Read new messages in #submit-times. Screenshots get a confirm card, replies to a card fix misreads, and `!` commands run.
3. Check open cards for the poster's reactions: a conditions emoji, then ✅ to log or ❌ to cancel.
4. Expire cards older than 14 days.
5. Once a day, announce new AC Rally updates from Steam.
6. Redraw changed stage leaderboards and save `data/times.sql`.
7. Update the overall points standings in the leaderboard channel.

## Overall standings

If `LEADERBOARD_CHANNEL_ID` is set, the bot keeps one message in that channel with the overall points race: each stage's fastest three times (any car, any conditions) earn 3, 2 and 1 points. Ties on points go to more 1sts, then 2nds, then 3rds. The message also shows how many stages have times and the latest top three move. `STANDINGS_SIZE` (default 25) caps how many drivers it lists.

## Weather and time of day

Cards ask for the weather and the time of day as reactions. Which weather a stage offers comes from the `weather` column in `stages.csv` (`Dry|Wet|Snow`; blank means `Dry|Wet`). Stages the bot adds on its own offer all three until a mod trims the list.

## Full guide

Setup, maintenance, handoff and the member how-to are in the **SSR AC Rally Leaderboard Bot Guide** doc. The short version:

1. Put this repo in a club GitHub organization (public) and set Workflow permissions to Read and write.
2. Create the Discord app under a Discord Developer Team, turn on Message Content Intent, and invite the bot.
3. Add the `DISCORD_TOKEN`, `DATA_KEY` and `ALERT_WEBHOOK_URL` secrets (make the key with `python store.py --new-key`) and the `GUILD_ID`, `FORUM_CHANNEL_ID`, `SUBMIT_CHANNEL_ID` and `MOD_ROLE_IDS` variables.
4. Actions tab > Leaderboard bot > Run workflow.

## Alerts

Both workflows end with `tools/alert.py`, which posts to the officers channel through the `ALERT_WEBHOOK_URL` secret:

* **Tests** (`.github/workflows/tests.yml`) run on every pull request and every code push to main. A failure alerts right away, naming the commit and its author.
* **The live bot** counts any logged error as a failed run. Two failed runs in a row trigger an alert, and recovery triggers one more.

Set `ALERT_ROLE_ID` to ping a role (for example the officers role).

## Testing

```
python tests/test_end_to_end.py    # full scenario against a fake Discord (needs Tesseract)
python tests/test_discord_api.py   # REST client retries and request format
python tests/test_alerts.py        # when alerts fire and what they say
python screen_reader.py test_screens/*.png
```
