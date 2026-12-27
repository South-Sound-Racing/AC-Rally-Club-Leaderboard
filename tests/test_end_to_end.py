"""
End-to-end test of the leaderboard bot against a fake Discord.

Each "run" builds a fresh Store from the saved data file and a fresh bot, exactly like
GitHub Actions does every few minutes. Run from the project folder:

    python tests/test_end_to_end.py

Needs Tesseract installed (it reads the real screenshot in test_screens/).
"""

import csv
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]

from fake_discord import BOT_ID, FakeDiscord  # noqa: E402
from leaderboard import Config, Leaderboard  # noqa: E402
from screen_reader import ScreenResult, read_results_screen  # noqa: E402
from store import KeyError_, Store, new_key  # noqa: E402

KEY = new_key()

GUILD, FORUM, SUBMIT, MOD_ROLE, LB = 1, 2, 3, 77, 4
ALICE, BOB, CARL, DAVE, ERIN, MIA, GUS, HANK = (284920571234567811, 302118640987654312, 411209874561230013, 512398760012345614,
                                                613498760012345615, 714598760012345616, 815698760012345617, 916798760012345618)
PEOPLE = (ALICE, BOB, CARL, DAVE, ERIN, MIA, GUS, HANK)

with open(os.path.join(ROOT, "test_screens", "greece_elatia_zeli_1440p.png"), "rb") as f:
    GREECE_SHOT = f.read()
with open(os.path.join(ROOT, "test_screens", "greece_elatia_zeli_offline_1080p.png"), "rb") as f:
    OFFLINE_SHOT = f.read()  # no Class column, menu cursor on another driver's row
with open(os.path.join(ROOT, "stages.csv"), encoding="utf-8") as _f:
    N_STAGES = sum(1 for _ in csv.DictReader(_f))

FAKE_SHOTS = {  # stand-ins for screenshots we don't have, decoded by fake_reader
    b"GREECE_SHORT": ScreenResult(True, "Greece", "Elatia", "Alpine - A110 1.8 - 1973", "H2", None, "07:05.495"),
    b"PORTUGAL_SPRINT": ScreenResult(True, "Portugal", "Fafe Sprint", "Lancia - Delta S4 - 1986", "B", None, "03:01.250"),
    b"PORTUGAL_TYPO": ScreenResult(True, "Portugal", "Fafe Sprlnt", "Lancia - Delta S4 - 1986", "B", None, "02:59.100"),
    b"PORTUGAL_LONG": ScreenResult(True, "Portugal", "Fafe Sprint Long", "Lancia - Delta S4 - 1986", "B", None, "05:10.000"),
    b"GREECE_FAST": ScreenResult(True, "Greece", "Elatia - Zeli", "Fiat - 124 Abarth Rally 16V - 1974", "H2", None, "07:01.000"),
    b"NOT_RESULTS": ScreenResult(False),
}
_ocr_cache = {}


def fake_reader(data):
    if data in FAKE_SHOTS:
        return FAKE_SHOTS[data]
    if data not in _ocr_cache:
        _ocr_cache[data] = read_results_screen(data)
    return _ocr_cache[data]


class FakeSteam:
    def __init__(self):
        self.items = [{"gid": "1", "title": "Update 0.7 is out now", "date": 1_763_000_000,
                       "url": "https://store.steampowered.com/news/1", "contents": "Rally Sweden stages"}]

    def get(self, url, timeout=None, params=None):
        items = self.items

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return {"appnews": {"newsitems": items}}
        return R()


def check(label, condition):
    print(("PASS " if condition else "FAIL ") + label)
    if not condition:
        raise SystemExit(1)


def main():
    work = tempfile.mkdtemp()
    data_file = os.path.join(work, "times.sql")
    csv_file = os.path.join(work, "stages.csv")
    shutil.copy(os.path.join(ROOT, "stages.csv"), csv_file)
    cars_file = os.path.join(work, "cars.csv")
    shutil.copy(os.path.join(ROOT, "cars.csv"), cars_file)

    api = FakeDiscord(FORUM, SUBMIT, GUILD, tags=["Greece", "Gravel", "Sweden"])
    api.members[MIA] = [MOD_ROLE]
    api.channels[LB] = {"id": LB, "messages": {}}
    steam = FakeSteam()
    cfg = Config(guild_id=GUILD, forum_id=FORUM, submit_id=SUBMIT, mod_role_ids=frozenset({MOD_ROLE}), standings_channel_id=LB,
                 stages_csv=csv_file, cars_csv=cars_file)

    def run():
        store = Store(data_file, key=KEY)
        Leaderboard(api, store, cfg, reader=fake_reader, http=steam, checkpoint=store.save).run()
        store.save()
        return Store(data_file, key=KEY)  # reopened from disk, like the next GitHub run

    def card_for(message):
        return next(m for m in api.messages(SUBMIT)
                    if (m.get("message_reference") or {}).get("message_id") == message["id"] and m["embeds"])

    def thread_named(name):
        return next(t for t, info in api.threads.items() if info["name"] == name)

    def board_text(thread):
        return api.channels[thread]["messages"][thread]["embeds"][0]["description"]

    # ---------------------------------------------------------------- run 1: first ever run
    s = run()
    check(f"first run creates one forum post per stage in stages.csv ({N_STAGES})", len(api.threads) == N_STAGES)
    elatia = thread_named("Greece · Elatia - Zeli")
    check("Greece post gets the Greece and Gravel tags", len(api.threads[elatia]["applied_tags"]) == 2)
    check("first Steam check records the latest news without announcing it",
          s.get_meta("updates_seen_date") == "1763000000" and not api.messages(SUBMIT))

    # ---------------------------------------------------------------- run 2: posted while nothing was running
    alice_shot = api.user_posts(ALICE, image=GREECE_SHOT)
    bob_shot = api.user_posts(BOB, image=b"NOT_RESULTS")
    api.user_posts(CARL, content="anyone want to run Greece tonight?")
    s = run()
    card = card_for(alice_shot)
    fields = {f["name"]: f["value"] for f in card["embeds"][0]["fields"]}
    check("screenshot read: stage, time, car, class",
          fields["Stage"] == "Greece · Elatia - Zeli" and fields["Time"] == "7:05.495"
          and fields["Car"] == "Alpine - A110 1.8 - 1973" and fields["Class"] == "H2")
    check("card pings the poster", card["mention_users"] == [str(ALICE)] and f"<@{ALICE}>" in card["content"])
    check("Greece card offers Dry and Wet, day and night, but no snow",
          sorted(r["emoji"]["name"] for r in card["reactions"]) == sorted(["🌵", "💧", "🌞", "🌙", "✅", "❌"]))
    bob_reply = [m for m in api.messages(SUBMIT) if (m.get("message_reference") or {}).get("message_id") == bob_shot["id"]]
    check("non-results image gets a polite rejection", len(bob_reply) == 1 and "results screen" in bob_reply[0]["content"])
    check("plain chat is ignored", len(api.messages(SUBMIT)) == 5)

    # ---------------------------------------------------------------- run 3: fixes by reply, others' reactions ignored
    fix = api.user_posts(ALICE, content="car Alpine A110\nclass H2", reply_to=card["id"])
    api.user_reacts(ALICE, card["id"], "🌵")
    api.user_reacts(ALICE, card["id"], "🌙")
    api.user_reacts(BOB, card["id"], "✅")  # not Bob's card
    s = run()
    fields = {f["name"]: f["value"] for f in card_for(alice_shot)["embeds"][0]["fields"]}
    check("reply fix applied to the card", fields["Car"] == "Alpine A110")
    check("weather and time of day taken from the poster's reactions",
          fields["Weather"] == "Dry" and fields["Time of day"] == "Night")
    check("fix reply gets a 👍", any(r["emoji"]["name"] == "👍" for r in api.channels[SUBMIT]["messages"][int(fix["id"])]["reactions"]))
    check("someone else's ✅ doesn't log it", s._one("SELECT status FROM submissions WHERE message_id=?", int(alice_shot["id"]))["status"] == "pending")

    # ---------------------------------------------------------------- run 4: confirm, into an archived thread
    card_id = int(card["id"])
    api.threads[elatia]["archived"] = True
    api.user_reacts(ALICE, card_id, "✅")
    s = run()
    proofs = [m for m in api.messages(elatia) if m["attachments"]]
    check("✅ logs the time and posts the screenshot as proof",
          len(proofs) == 1 and "7:05.495" in proofs[0]["content"] and "Dry · Night" in proofs[0]["content"])
    check("leaderboard shows the time (archived thread reopened)", "7:05.495" in board_text(elatia) and f"<@{ALICE}>" in board_text(elatia))
    done = api.channels[SUBMIT]["messages"][card_id]
    check("card turns into the summary", "Logged **7:05.495**" in done["content"] and "P1 of 1" in done["content"] and not done["embeds"])
    standings = api.messages(LB)
    st = standings[0]["embeds"][0] if standings else {}
    check("overall standings posted in the leaderboard channel", len(standings) == 1
          and f"` 1.` **3 pts** <@{ALICE}> · 🥇1" in st["description"])
    check("standings show how many stages have times", st["footer"]["text"].startswith(f"1 of {N_STAGES} stages have times posted"))
    check("latest change line names the driver, place, stage and points",
          st["fields"][0]["value"] == f"<@{ALICE}> took P1 on Greece · Elatia - Zeli (+3 points)")
    before = len(api.messages(elatia))
    s = run()
    check("standings message edited in place, never reposted", len(api.messages(LB)) == 1)
    check("next run doesn't log it again", len(api.messages(elatia)) == before and s._one("SELECT COUNT(*) n FROM entries")["n"] == 1)

    # ---------------------------------------------------------------- runs 5-6: a stage that isn't on the list yet
    dave_shot = api.user_posts(DAVE, image=b"PORTUGAL_SPRINT")
    s = run()
    dave_card = int(card_for(dave_shot)["id"])
    fields = {f["name"]: f["value"] for f in card_for(dave_shot)["embeds"][0]["fields"]}
    check("a title that matches no known stage never becomes a stage by itself",
          "Couldn't tell which stage" in fields.get("Notes", "") and "Fafe" not in fields["Stage"]
          and len(api.threads) == N_STAGES)
    api.user_posts(DAVE, content="stage Portugal · Fafe Sprint", reply_to=dave_card)
    s = run()
    check("typing an unknown stage name marks it as new on the card",
          "New stage" in card_for(dave_shot)["embeds"][0]["fields"][0]["value"])
    check("a stage nobody has listed yet offers snow too",
          "⛄" in [r["emoji"]["name"] for r in card_for(dave_shot)["reactions"]])
    api.user_reacts(DAVE, dave_card, "⛄")
    api.user_reacts(DAVE, dave_card, "🌞")
    api.user_reacts(DAVE, dave_card, "✅")
    s = run()
    fafe = thread_named("Portugal · Fafe Sprint")
    check("confirming creates the new stage's leaderboard", "3:01.250" in board_text(fafe))
    with open(csv_file, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    check("new stage written back to stages.csv, offering every weather",
          rows[-1]["stage"] == "Fafe Sprint" and rows[-1]["weather"] == "Dry|Wet|Snow" and len(rows) == N_STAGES + 1)

    # Someone beats Alice on Greece: she drops to 2nd, the newcomer takes 1st.
    bob_fast = api.user_posts(BOB, image=b"GREECE_FAST")
    s = run()
    bob_card = int(card_for(bob_fast)["id"])
    for emoji in ("💧", "🌞", "✅"):
        api.user_reacts(BOB, bob_card, emoji)
    s = run()
    st = api.messages(LB)[0]["embeds"][0]
    lines = st["description"].splitlines()
    check("equal points and medals share 1st place",
          any(f"` 1.` **3 pts** <@{BOB}>" in l for l in lines) and any(f"` 1.` **3 pts** <@{DAVE}>" in l for l in lines))
    check("a driver pushed down the stage board loses points",
          any(f"` 3.` **2 pts** <@{ALICE}> · 🥈1" in l for l in lines))
    check("latest change follows the newest top three move",
          st["fields"][0]["value"] == f"<@{BOB}> took P1 on Greece · Elatia - Zeli (+3 points)")
    check("standings footer counts both stages", st["footer"]["text"].startswith(f"2 of {N_STAGES + 1} stages have times posted"))

    erin_shot = api.user_posts(ERIN, image=b"PORTUGAL_TYPO")        # OCR misread of the same stage
    gus_shot = api.user_posts(GUS, image=b"PORTUGAL_LONG")          # a different, longer layout
    s = run()
    check("misread name matches the existing stage", card_for(erin_shot)["embeds"][0]["fields"][0]["value"] == "Portugal · Fafe Sprint")
    gus_fields = {f["name"]: f["value"] for f in card_for(gus_shot)["embeds"][0]["fields"]}
    check("a longer, unknown layout name gets a 'new stage?' note instead of silently matching",
          "seemed to say more than Fafe Sprint" in gus_fields.get("Notes", ""))

    # ---------------------------------------------------------------- run 7: problems the card catches
    erin_card = int(card_for(erin_shot)["id"])
    api.user_reacts(ERIN, erin_card, "✅")               # forgot conditions
    s = run()
    check("✅ without weather and time of day asks for them",
          "Pick the weather and the time of day" in str(card_for(erin_shot)["embeds"][0]["fields"]))
    api.user_reacts(ERIN, erin_card, "🌵")
    api.user_reacts(ERIN, erin_card, "💧")              # two weathers
    s = run()
    check("two weathers asks to remove one", "more than one weather" in str(card_for(erin_shot)["embeds"][0]["fields"]))
    bad = api.user_posts(ERIN, content="time banana", reply_to=erin_card)
    s = run()
    check("unreadable fix gets an explanation", any("isn't a time" in m["content"] for m in api.messages(SUBMIT)
                                                   if (m.get("message_reference") or {}).get("message_id") == bad["id"]))
    gus_card = int(card_for(gus_shot)["id"])
    api.user_reacts(GUS, gus_card, "❌")
    s = run()
    check("❌ cancels", "cancelled" in api.channels[SUBMIT]["messages"][gus_card]["content"])

    # ---------------------------------------------------------------- run 8: rename and merge via stages.csv
    with open(csv_file, encoding="utf-8") as f:
        text = f.read()
    text = text.replace("Portugal,Fafe Sprint,,Dry|Wet|Snow,", "Portugal,Fafé Sprint,Snow,Dry|Snow,Fafe Sprint")
    with open(csv_file, "w", encoding="utf-8") as f:
        f.write(text)
    s = run()
    check("alias in stages.csv renames the stage in place", api.threads[fafe]["name"] == "Portugal · Fafé Sprint"
          and len(api.threads) == N_STAGES + 1)
    # A duplicate post: a mod added the same stage under a misspelled name...
    with open(csv_file, "a", encoding="utf-8") as f:
        f.write("Portugal,Fafe Sprnt,Snow,,\n")
    s = run()
    dup = thread_named("Portugal · Fafe Sprnt")
    # ...then fixes it: delete that row, list the misspelling as an alias.
    with open(csv_file, encoding="utf-8") as f:
        text = f.read().replace("Portugal,Fafe Sprnt,Snow,,\n", "")
    text = text.replace("Portugal,Fafé Sprint,Snow,Dry|Snow,Fafe Sprint",
                        "Portugal,Fafé Sprint,Snow,Dry|Snow,Fafe Sprint|Fafe Sprnt")
    with open(csv_file, "w", encoding="utf-8") as f:
        f.write(text)
    s = run()
    check("alias pointing at a second stage merges it and locks its post",
          api.threads[dup]["locked"] and len(s.all_stages()) == N_STAGES + 1)
    check("weather list from stages.csv applied to the stage",
          next(x for x in s.all_stages() if x["stage"] == "Fafé Sprint")["weather"] == "Dry|Snow")
    wet_fix = api.user_posts(ERIN, content="weather wet\ntime night", reply_to=erin_card)
    s = run()
    erin_fields = {f["name"]: f["value"] for f in card_for(erin_shot)["embeds"][0]["fields"]}
    check("'time night' sets time of day, not the lap time",
          erin_fields["Time of day"] == "Night" and erin_fields["Time"] == "2:59.100")
    check("weather the stage can't have is flagged", any("Wet isn't possible" in m["content"] for m in api.messages(SUBMIT)
          if (m.get("message_reference") or {}).get("message_id") == wet_fix["id"]))

    # ---------------------------------------------------------------- run 9: commands
    api.user_posts(BOB, content="!remove 1")
    api.user_posts(ALICE, content="!mytimes")
    api.user_posts(MIA, content="!remove 2")
    api.threads[elatia]["archived"] = True
    api.user_posts(MIA, content="!refresh")
    s = run()
    replies = [m["content"] + str(m.get("embeds")) for m in api.messages(SUBMIT)][-8:]
    check("non-mod can't remove", any("only mods" in r for r in replies))
    check("!mytimes lists PBs", any("Greece · Elatia - Zeli" in r and "7:05.495" in r for r in replies))
    check("mod !remove deletes the entry and its proof post", s.get_entry(2) is None and "3:01.250" not in board_text(fafe))
    check("!refresh redraws boards even in archived threads", not api.threads[elatia]["archived"])

    # ---------------------------------------------------------------- run 10: expiry, deleted screenshot, crash recovery
    hank_shot = api.user_posts(HANK, image=GREECE_SHOT)
    old_shot = api.user_posts(CARL, image=GREECE_SHOT)
    s = run()
    old_card = int(card_for(old_shot)["id"])
    s._write("UPDATE submissions SET created_at = ? WHERE message_id = ?", int(time.time()) - 20 * 86400, int(old_shot["id"]))
    s.save()
    hank_card = int(card_for(hank_shot)["id"])
    del api.channels[SUBMIT]["messages"][int(hank_shot["id"])]
    api.user_reacts(HANK, hank_card, "🌵")
    api.user_reacts(HANK, hank_card, "🌞")
    api.user_reacts(HANK, hank_card, "✅")
    s = run()
    check("old unconfirmed card expires", "expired" in api.channels[SUBMIT]["messages"][old_card]["content"])
    check("deleted screenshot cancels instead of logging without proof",
          "deleted" in api.channels[SUBMIT]["messages"][hank_card]["content"])

    flaky = api.user_posts(CARL, image=GREECE_SHOT)
    real_send = api.send_message
    api.send_message = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Discord hiccup"))
    s = run()
    api.send_message = real_send
    check("a failed screenshot is left for a retry", s._one("SELECT status FROM submissions WHERE message_id=?", int(flaky["id"]))["status"] == "processing")
    s = run()
    check("next run retries it and posts the card", s._one("SELECT status FROM submissions WHERE message_id=?", int(flaky["id"]))["status"] == "pending")

    # ---------------------------------------------------------------- run 11: AC Rally update announcements
    s = Store(data_file, key=KEY)
    s.set_meta("updates_checked_at", 0)
    s.save()
    steam.items = steam.items + [
        {"gid": "2", "title": "Winter sale: 30% off", "date": 1_766_000_000, "url": "u2", "contents": "Big discounts"},
        {"gid": "3", "title": "Update 0.8 is out now", "date": 1_766_100_000, "url": "https://store.steampowered.com/news/3",
         "contents": "Two new stages in Rally Portugal"}]
    s = run()
    news = [m["content"] for m in api.messages(SUBMIT) if m["content"].startswith("📣")]
    check("new update announced once, sale skipped", len(news) == 1 and "Update 0.8" in news[0] and "mentions stages" in news[0])
    s = run()
    check("daily throttle: no repeat announcement", len([m for m in api.messages(SUBMIT) if m["content"].startswith("📣")]) == 1)

    # ---------------------------------------------------------------- the data file
    with open(data_file, encoding="utf-8") as f:
        dump = f.read()
    check("data saved as readable SQL text", dump.startswith("BEGIN TRANSACTION;") and "INSERT INTO \"entries\"" in dump)
    check("no Discord user ID appears anywhere in the saved file", not any(str(p) in dump for p in PEOPLE))
    check("same member always gets the same token (best-per-member still works)",
          len({r["user_id"] for r in Store(data_file, key=KEY).board(s.get_stage(1)["id"])}) <= 1)
    try:
        Store(data_file, key=new_key()).get_entry(1)
        check("wrong key is refused", False)
    except KeyError_ as e:
        check("wrong key is refused with a clear message", "doesn't match" in str(e))
    try:
        Store(data_file, key="")
        check("missing key is refused", False)
    except KeyError_ as e:
        check("missing key is refused with a clear message", "Missing DATA_KEY" in str(e))

    # ---------------------------------------------------------------- data saved by an older version
    # The first release had no weather columns. Its saved data has to load and upgrade cleanly.
    import sqlite3
    old_db = sqlite3.connect(":memory:")
    old_db.executescript("""
        CREATE TABLE stages (id INTEGER PRIMARY KEY, rally TEXT NOT NULL, stage TEXT NOT NULL,
                             surface TEXT, aliases TEXT, thread_id INTEGER NOT NULL);
        CREATE TABLE submissions (id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL UNIQUE, author_id TEXT NOT NULL,
            status TEXT NOT NULL, card_id INTEGER, card_hash TEXT, note TEXT, stage_id INTEGER, rally TEXT, stage TEXT,
            time_ms INTEGER, car TEXT, car_class TEXT, conditions TEXT, ocr_notes TEXT, entry_id INTEGER,
            created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
        INSERT INTO stages VALUES (1, 'Greece', 'Elatia - Zeli', 'Gravel', NULL, 555);
    """)
    old_file = os.path.join(work, "old.sql")
    with open(old_file, "w", encoding="utf-8") as f:
        f.write("\n".join(old_db.iterdump()))
    upgraded = Store(old_file, key=KEY)
    greece = upgraded.get_stage(1)
    check("old data loads and gains the new weather columns",
          greece["stage"] == "Elatia - Zeli" and "weather" in greece and greece["weather"] is None)
    from leaderboard import stage_weathers
    check("a stage without a weather list defaults to Dry and Wet", stage_weathers(greece) == ("Dry", "Wet"))
    car_class_scenario()
    stage_matching_checks()
    print(f"\nAll checks passed. {len(api.calls)} fake API calls, data file {len(dump) // 1024} KB.")


def car_class_scenario():
    """Classes come from cars.csv when the screen has no Class column, and the list learns new cars."""
    work = tempfile.mkdtemp()
    data_file, csv_file, cars_file = (os.path.join(work, n) for n in ("times.sql", "stages.csv", "cars.csv"))
    shutil.copy(os.path.join(ROOT, "stages.csv"), csv_file)
    with open(cars_file, "w", encoding="utf-8") as f:
        f.write("car,class\n")
    api = FakeDiscord(FORUM, SUBMIT, GUILD, tags=["Greece", "Gravel"])
    cfg = Config(guild_id=GUILD, forum_id=FORUM, submit_id=SUBMIT, mod_role_ids=frozenset({MOD_ROLE}),
                 stages_csv=csv_file, cars_csv=cars_file, check_updates=False)

    def run():
        store = Store(data_file, key=KEY)
        Leaderboard(api, store, cfg, reader=fake_reader, checkpoint=store.save).run()
        store.save()

    def card_fields(message):
        card = next(m for m in api.messages(SUBMIT)
                    if (m.get("message_reference") or {}).get("message_id") == message["id"] and m["embeds"])
        return card, {f["name"]: f["value"] for f in card["embeds"][0]["fields"]}

    run()
    gus = api.user_posts(GUS, image=OFFLINE_SHOT)
    run()
    card, fields = card_fields(gus)
    check("offline screen read: right row despite the cursor bar, no class shown",
          fields["Stage"] == "Greece · Elatia - Zeli" and fields["Time"] == "8:03.297"
          and fields["Car"] == "Subaru - Impreza S3 - 1993" and fields["Class"] == "Not found")
    api.user_posts(GUS, content="class A", reply_to=card["id"])
    for emoji in ("🌵", "🌞", "✅"):
        api.user_reacts(GUS, card["id"], emoji)
    run()
    run()
    with open(cars_file, encoding="utf-8") as f:
        learned = f.read()
    check("a confirmed car and class is added to cars.csv", "Subaru - Impreza S3 - 1993,A" in learned)

    hank = api.user_posts(HANK, image=OFFLINE_SHOT)
    run()
    _, fields = card_fields(hank)
    check("the next member's card gets the class from cars.csv", fields["Class"] == "A")

    short = api.user_posts(HANK, image=b"GREECE_SHORT")
    run()
    _, fields = card_fields(short)
    check("a title read as just 'Elatia' warns that Elatia - Zeli is a different stage",
          fields["Stage"] == "Greece · Elatia" and "`stage Greece · Elatia - Zeli`" in fields.get("Notes", ""))


def stage_matching_checks():
    """Reads snap to the closest real stage; only reads far from every stage count as new."""
    work = tempfile.mkdtemp()
    cfg = Config(guild_id=GUILD, forum_id=FORUM, submit_id=SUBMIT, mod_role_ids=frozenset(),
                 stages_csv=os.path.join(ROOT, "stages.csv"), cars_csv=os.path.join(work, "cars.csv"), check_updates=False)
    bot = Leaderboard(FakeDiscord(FORUM, SUBMIT, GUILD, tags=[]), Store(os.path.join(work, "t.sql"), key=KEY), cfg)
    bot.sync_stages()
    for rally, read, expected in [
        ("Greece", "Elctia - Zeli", "Elatia - Zeli"),          # misread letter, from a real 819p screenshot
        ("Greece", "Elatia - Zeli cat", "Elatia - Zeli"),      # scenery scraps after the name
        ("Greece", "Elatia - ze", "Elatia - Zeli"),            # end of the name half read
        ("Greece", "Elatia", "Elatia"),                        # the shorter stage is still its own stage
        ("Grecce", "Zeli - Elatia", "Zeli - Elatia"),
        ("Monte Carlo", "Turini - Peira Cava", "Turini - Peïra Cava"),
        ("Portugal", "Fafe Sprint", None),                   # not on the list yet: a new stage
    ]:
        hit = bot.match_stage(rally, read)
        check(f"'{read}' matches {expected or 'nothing (new stage)'}", (hit and hit["stage"]) == expected)


if __name__ == "__main__":
    main()
