"""
Core logic of the SSR AC Rally leaderboard bot.

One call to Leaderboard.run() does a full pass:
  1. Sync stages from stages.csv (new rows get forum posts; aliases rename or merge).
  2. Read every new message in the submissions channel since the last run:
     screenshots get a confirm card, replies to a card fix misreads, ! commands run.
  3. Check open cards for the poster's reactions: weather and time of day, then ✅ to log or ❌ to cancel.
  4. Expire cards nobody confirmed.
  5. Once a day, check Steam for new AC Rally updates and announce them.
  6. Redraw every stage leaderboard that changed.
  7. Update the overall points standings in the leaderboard channel.
"""

import csv
import difflib
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

from discord_api import THREAD_ARCHIVED, DiscordError, snowflake_from_time
from screen_reader import read_results_screen

log = logging.getLogger("leaderboard")

STEAM_APP_ID = 3917090  # Assetto Corsa Rally
STEAM_NEWS_URL = "https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"

SURFACES = ("Gravel", "Tarmac", "Snow", "Ice", "Mixed")
WEATHERS = ("Dry", "Wet", "Snow")
DAYTIMES = ("Day", "Night")
WEATHER_EMOJI = {"🌵": "Dry", "💧": "Wet", "⛄": "Snow"}
DAYTIME_EMOJI = {"🌞": "Day", "🌙": "Night"}
EMOJI_FOR = {name: emoji for emoji, name in {**WEATHER_EMOJI, **DAYTIME_EMOJI}.items()}
DEFAULT_WEATHER = ("Dry", "Wet")            # stage has nothing in the weather column
NEW_STAGE_WEATHER = ("Dry", "Wet", "Snow")  # a stage nobody has listed yet: offer everything
CONFIRM, CANCEL, OK = "✅", "❌", "👍"
POINTS = {1: 3, 2: 2, 3: 1}
MAX_SCREENSHOT_BYTES = 10 * 1024 * 1024

TEAL, GOLD, GREY = 0x11806A, 0xF1C40F, 0x95A5A6
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}

def card_help(weathers) -> str:
    weather_line = " · ".join(f"{EMOJI_FOR[w]} {w}" for w in weathers)
    return (f"**React with the weather:** {weather_line}\n"
            "**and the time of day:** 🌞 Day · 🌙 Night\n"
            "**Then react ✅ to confirm**, or ❌ to cancel.\n"
            "Misread something? Reply to this message with the fix, like `time 7:05.495`, "
            "`car Alpine A110`, `class H2` or `stage Greece · Elatia - Zeli`.\n"
            "*The bot checks every few minutes, so give it a moment.*")

HELP_TEXT = ("**Submitting a time:** post a screenshot of the stage Results screen here. "
             "The bot replies with what it read. React with the weather and time of day, then ✅.\n"
             "**Commands:** `!mytimes` your PBs · `!mytimes @someone` theirs · `!help` this message\n"
             "**Mods:** `!remove <entry number>` · `!refresh`")


# ---------------------------------------------------------------- config

@dataclass
class Config:
    guild_id: int
    forum_id: int
    submit_id: int
    mod_role_ids: frozenset
    stages_csv: str = "stages.csv"
    cars_csv: str = "cars.csv"
    auto_add: bool = True
    catchup_days: int = 7
    board_size: int = 20
    card_expiry_days: int = 14
    check_updates: bool = True
    standings_channel_id: int = 0      # 0 = no overall standings
    standings_size: int = 25

    @classmethod
    def from_env(cls) -> "Config":
        def need(name):
            value = os.getenv(name, "").strip()
            if not value:
                raise SystemExit(f"Missing setting: {name}")
            return int(value)
        mods = frozenset(int(x) for x in re.split(r"[,\s]+", os.getenv("MOD_ROLE_IDS", "")) if x.strip())
        flag = lambda name, default: os.getenv(name, default).strip().lower() in ("1", "true", "yes")
        return cls(
            guild_id=need("GUILD_ID"), forum_id=need("FORUM_CHANNEL_ID"), submit_id=need("SUBMIT_CHANNEL_ID"),
            mod_role_ids=mods,
            stages_csv=os.getenv("STAGES_CSV", "stages.csv"),
            cars_csv=os.getenv("CARS_CSV", "cars.csv"),
            auto_add=flag("AUTO_ADD_STAGES", "true"),
            catchup_days=int(os.getenv("CATCHUP_DAYS") or 7),
            board_size=int(os.getenv("BOARD_SIZE") or 20),
            card_expiry_days=int(os.getenv("CARD_EXPIRY_DAYS") or 14),
            check_updates=flag("CHECK_GAME_UPDATES", "true"),
            standings_channel_id=int(os.getenv("LEADERBOARD_CHANNEL_ID") or 0),
            standings_size=int(os.getenv("STANDINGS_SIZE") or 25),
        )

# ---------------------------------------------------------------- small helpers

TIME_RE = re.compile(r"\s*(?:(\d+):)?(\d+)(?:[.,](\d{1,3}))?\s*")


def parse_time(text: str) -> Optional[int]:
    """'07:05.495', '7:05.5', '425.495' -> milliseconds. None if invalid."""
    m = TIME_RE.fullmatch(text or "")
    if not m:
        return None
    minutes = int(m.group(1)) if m.group(1) else 0
    seconds = int(m.group(2))
    if m.group(1) and seconds >= 60:
        return None
    ms = (minutes * 60 + seconds) * 1000 + int((m.group(3) or "0").ljust(3, "0"))
    return ms if 0 < ms < 2 * 3600 * 1000 else None


def fmt_time(ms: int) -> str:
    minutes, rem = divmod(ms, 60_000)
    seconds, millis = divmod(rem, 1000)
    return f"{minutes}:{seconds:02d}.{millis:03d}"


def fmt_delta(ms: int) -> str:
    return f"{ms // 1000}.{ms % 1000:03d}" if ms < 60_000 else fmt_time(ms)


def normalize_choice(value: str, choices: tuple) -> Optional[str]:
    value = (value or "").strip().lower()
    return next((c for c in choices if c.lower() == value), None)


def clean(text: Optional[str]) -> Optional[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text or None


def norm(text: Optional[str]) -> str:
    """Lowercase, strip accents, unify dashes and spacing for matching."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"\s+-\s*|\s*-\s+", " - ", text)
    text = re.sub(r"[·|]", " ", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def stage_label(stage) -> str:
    return f"{stage['rally']} · {stage['stage']}"


def squash(text) -> str:
    """Letters and digits only, no accents or case: 'Vallée de Munster' -> 'valleedemunster'.
    OCR often drops or adds spaces and dashes, so titles are compared without them."""
    text = unicodedata.normalize("NFKD", text or "")
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in text if not unicodedata.combining(c)).lower())


def title_score(read: str, target: str) -> float:
    """0 to 100: how well one squashed title read supports one squashed 'rally stage' name.
    Text after the name (scenery read as letters) is free. Letters of the name that
    are missing from the read cost."""
    if not read or not target:
        return 0.0
    if len(read) <= len(target):
        return fuzz.ratio(read, target)
    return fuzz.partial_ratio(target, read)


def text_after(name: str, read: str) -> Optional[str]:
    """What a squashed read says after the part that matches name, or None if it doesn't contain name."""
    al = fuzz.partial_ratio_alignment(name, read)
    if al is None or al.score < 85:
        return None
    return read[al.dest_end:]


def stage_names(stage) -> list:
    return [stage["stage"]] + [a for a in (stage["aliases"] or "").split("|") if a.strip()]


def first_image(message: dict) -> Optional[dict]:
    for a in message.get("attachments") or []:
        kind = (a.get("content_type") or "").lower()
        name = (a.get("filename") or "").lower()
        if kind.startswith("image/") or name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
            return a
    return None


def submission_missing(sub) -> list:
    fields = (("stage", sub["rally"] and sub["stage"]), ("time", sub["time_ms"]), ("car", sub["car"]),
              ("weather", sub["weather"]), ("time of day", sub["daytime"]))
    return [name for name, value in fields if not value]


def parse_weather_list(text: Optional[str]) -> Optional[str]:
    """'dry | wet|SNOW' -> 'Dry|Wet|Snow'. Blank or nothing valid -> None (use the default)."""
    picked = [w for w in WEATHERS if w.lower() in {p.strip().lower() for p in (text or "").split("|")}]
    return "|".join(picked) or None


def stage_weathers(stage) -> tuple:
    if stage is None:
        return NEW_STAGE_WEATHER
    return tuple((stage["weather"] or "|".join(DEFAULT_WEATHER)).split("|"))


def conditions_text(weather: Optional[str], daytime: Optional[str]) -> Optional[str]:
    return " · ".join(x for x in (weather, daytime) if x) or None


def close_match(query: str, candidates, cutoff: float = 0.85) -> Optional[str]:
    """Fuzzy match that tolerates OCR misreads (a few wrong letters) but not extra words.
    'Elctia - Zeli' finds 'Elatia - Zeli'. 'Vargasen Sprint Long' does not find 'Vargasen Sprint'."""
    slack = max(3, len(query) // 7)
    pool = [c for c in candidates if abs(len(c) - len(query)) <= slack]
    close = difflib.get_close_matches(query, pool, n=1, cutoff=cutoff)
    return close[0] if close else None


def embed_hash(embed: dict) -> str:
    stable = {k: v for k, v in embed.items() if k != "timestamp"}
    return hashlib.sha1(json.dumps(stable, sort_keys=True).encode()).hexdigest()[:16]


class ScreenshotGone(Exception):
    pass


@dataclass
class Logged:
    entry_id: int
    rank: int
    total: int
    previous_ms: Optional[int]
    proof_url: str

# ---------------------------------------------------------------- the bot


class Leaderboard:
    def __init__(self, api, store, cfg: Config, reader=read_results_screen, http=None, checkpoint=None):
        self.api, self.store, self.cfg = api, store, cfg
        self.checkpoint = checkpoint or (lambda: None)  # saves progress so a killed run never repeats posts
        self.reader = reader
        self.http = http or requests
        self.dirty_boards: set = set()
        self._forum_tags = None
        self._mod_cache: dict = {}

    def run(self):
        steps = [self.sync_stages, self.retry_stuck, self.process_new_messages, self.check_open_cards,
                 self.expire_old_cards, self.check_game_updates, self.refresh_dirty_boards,
                 self.refresh_standings]
        for step in steps:
            try:
                step()
            except Exception:
                # One failing step shouldn't stop the rest. The next run retries.
                log.exception("Step %s failed", step.__name__)

    # ============================================================ stages

    def match_stage(self, rally: Optional[str], stage: Optional[str], cutoff: float = 0.88):
        """Snap a rally and stage (from OCR or typed) to the closest real stage, aliases included.

        Stage names in the game are fixed, so a read that is close to one is that
        stage with a few misread letters ("Elctia - Zeli"). Scenery read after the
        name shows up as lowercase scraps ("Elatia - Zeli cat"), which are dropped
        if the full read isn't close enough. Only a read far from every known stage
        (a stage from a new game update) comes back as None.
        """
        s_norm = norm(stage)
        if not s_norm:
            return None
        stages = self.store.all_stages()
        rallies = {norm(s["rally"]) for s in stages}
        r_hit = difflib.get_close_matches(norm(rally), rallies, n=1, cutoff=0.8) if rally else []
        pool = [s for s in stages if not r_hit or norm(s["rally"]) == r_hit[0]]
        names = [(norm(name), s) for s in pool for name in stage_names(s)]
        for name, s in names:
            if name == s_norm:
                return s
        words = (stage or "").split()
        while True:
            query = norm(" ".join(words))
            scored = [(difflib.SequenceMatcher(None, query, name).ratio(), len(name), s) for name, s in names]
            if scored:
                score, _, best = max(scored, key=lambda t: (round(t[0], 3), t[1]))
                if score >= cutoff:
                    return best
            # Drop one trailing scrap and try again. Capitalized words are kept, since
            # "Vargasen Sprint Long" is a real, different stage from "Vargasen Sprint".
            if len(words) > 1 and (words[-1].islower() or not any(c.isalpha() for c in words[-1])):
                words = words[:-1]
                continue
            return None

    # Lowest score (0 to 100) for a screenshot's title to count as a known stage.
    # Correct matches on real screenshots score 96 to 100. Below this, the card
    # asks the poster to type the stage instead of guessing.
    TITLE_MATCH_MIN = 80

    def match_title(self, reads: list):
        """Pick the known stage that best fits a screenshot's title reads.

        Returns (stage or None, notes). Screenshot reads only ever pick from the
        stages already known, so a garbled read can't create a junk stage. New
        stages come from a member typing the name (`stage Rally · Name`).
        """
        stages = self.store.all_stages()
        if not reads or not stages:
            return None, []
        targets = [(st, squash(f"{st['rally']} {name}")) for st in stages for name in stage_names(st)]
        squashed = [squash(r) for r in reads if squash(r)]
        best = {}
        for st, t in targets:
            sc = max(title_score(r, t) for r in squashed)
            if sc > best.get(st["id"], (-1, None))[0]:
                best[st["id"]] = (sc, st)
        ranked = sorted(best.values(), key=lambda x: -x[0])
        top = ranked[0][0]
        if top < self.TITLE_MATCH_MIN:
            return None, [f"Couldn't tell which stage this is (the title read as \"{reads[0]}\"). "
                          "Reply with it, like `stage Greece · Elatia - Zeli`."]
        # Near ties go to the longer name: a read of "Elatia - Zeli" also matches "Elatia" perfectly.
        pick = max((x for x in ranked if x[0] >= top - 1), key=lambda x: len(squash(x[1]["stage"])))[1]
        # Then step up to a longer name when the text after the short name looks like its
        # extra words ("Rlverse" ~ "Reverse") rather than scenery ("ee").
        while True:
            base = squash(f"{pick['rally']} {pick['stage']}")
            step = None
            for sc, st in ranked:
                full = squash(f"{st['rally']} {st['stage']}")
                if st["id"] == pick["id"] or st["rally"] != pick["rally"] or not full.startswith(base):
                    continue
                ext = full[len(base):]
                for r in squashed:
                    rest = text_after(base, r)
                    if rest:
                        sim = max(fuzz.ratio(ext, rest[:n]) for n in range(max(1, len(ext) - 2), len(ext) + 2))
                        if sim >= 60 and (step is None or sim > step[0]):
                            step = (sim, st)
            if step is None:
                break
            pick = step[1]
        notes = []
        # A stage from a new game update that starts like a known one ("Vargåsvägen North")
        # shows up as clear extra text after the match in most reads.
        base = squash(f"{pick['rally']} {pick['stage']}")
        extra = [r for r in squashed if len(text_after(base, r) or "") >= 4]
        if len(extra) * 2 > len(squashed):
            notes.append(f"The title seemed to say more than {pick['stage']} (\"{reads[0]}\"). If this is a new "
                         f"stage, reply with its name, like `stage {pick['rally']} · Full Stage Name`.")
        return pick, notes

    def match_stage_text(self, text: str):
        """Typed text like 'Greece · Elatia - Zeli' or just 'Elatia - Zeli'."""
        if "·" in (text or ""):
            rally, stage = text.split("·", 1)
            return self.match_stage(rally, stage)
        return self.match_stage(None, text)

    def match_car(self, text: Optional[str]) -> Optional[str]:
        """Snap an OCR'd car name to one already used, so small misreads don't split the stats."""
        text = clean(text)
        if not text:
            return None
        pool = list(dict.fromkeys(self.store.known_cars() + [car for car, _ in self.read_car_classes().values()]))
        return close_match(text, pool) or text

    # ------------------------------------------------------------ car classes
    # Each car is always in the same class, so cars.csv remembers it. Some results
    # screens have no Class column; the class then comes from this list. The list
    # fills itself from confirmed submissions, and mods can edit it like stages.csv.

    def read_car_classes(self) -> dict:
        """{normalized car name: (car, class)} from cars.csv."""
        path = self.cfg.cars_csv
        if not os.path.exists(path):
            return {}
        out = {}
        with open(path, encoding="utf-8-sig", newline="") as f:
            for raw in csv.DictReader(f):
                row = {(k or "").strip().lower(): clean(v) for k, v in raw.items()}
                if row.get("car") and row.get("class"):
                    out.setdefault(norm(row["car"]), (row["car"], row["class"]))
        return out

    def class_for_car(self, car: Optional[str]) -> Optional[str]:
        known = self.read_car_classes()
        if not car or not known:
            return None
        hit = known.get(norm(car)) or known.get(close_match(norm(car), known) or "")
        return hit[1] if hit else None

    def learn_car_class(self, car: Optional[str], car_class: Optional[str]):
        """Add a car to cars.csv the first time it's confirmed with a class. Existing rows are never changed."""
        if not car or not car_class or self.class_for_car(car):
            return
        path = self.cfg.cars_csv
        new_file = not os.path.exists(path) or os.path.getsize(path) == 0
        needs_newline = False
        if not new_file:
            with open(path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                needs_newline = f.read(1) != b"\n"
        with open(path, "a", encoding="utf-8", newline="") as f:
            if new_file:
                f.write("car,class\n")
            elif needs_newline:
                f.write("\n")
            csv.writer(f, lineterminator="\n").writerow([car, car_class])
        log.info("Learned car class: %s is %s", car, car_class)

    def longer_stages(self, stage) -> list:
        """Other stages in the same rally whose name starts with this one ('Elatia' -> 'Elatia - Zeli').
        A title read that drops the end of the name lands on the shorter stage, so cards warn about it."""
        base = norm(stage["stage"])
        return [s["stage"] for s in self.store.all_stages()
                if s["id"] != stage["id"] and s["rally"] == stage["rally"] and norm(s["stage"]).startswith(base + " ")]

    def read_stage_csv(self) -> list:
        path = self.cfg.stages_csv
        if not os.path.exists(path):
            return []
        rows = []
        with open(path, encoding="utf-8-sig", newline="") as f:
            for line_no, raw in enumerate(csv.DictReader(f), start=2):
                row = {(k or "").strip().lower(): clean(v) for k, v in raw.items()}
                if not (row.get("rally") and row.get("stage")):
                    log.warning("stages.csv line %d: missing rally or stage, skipped", line_no)
                    continue
                surface = normalize_choice(row.get("surface") or "", SURFACES)
                if row.get("surface") and surface is None:
                    log.warning("stages.csv line %d: unknown surface %r", line_no, row["surface"])
                aliases = [a for a in (clean(x) for x in (row.get("aliases") or "").split("|")) if a]
                weather = parse_weather_list(row.get("weather"))
                if row.get("weather") and weather is None:
                    log.warning("stages.csv line %d: weather %r isn't Dry, Wet or Snow", line_no, row["weather"])
                rows.append({"rally": row["rally"], "stage": row["stage"], "surface": surface,
                             "aliases": "|".join(aliases) or None, "weather": weather})
        return rows

    def append_stage_to_csv(self, rally: str, stage: str):
        """Auto-added stages are written back so stages.csv stays the full list.
        New stages offer every weather until a mod trims the list."""
        path = self.cfg.stages_csv
        default_header = ["rally", "stage", "surface", "weather", "aliases"]
        header, needs_newline = default_header, False
        new_file = not os.path.exists(path) or os.path.getsize(path) == 0
        if not new_file:
            with open(path, encoding="utf-8-sig", newline="") as f:
                header = next(csv.reader(f), default_header)
            with open(path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                needs_newline = f.read(1) != b"\n"
        values = {"rally": rally, "stage": stage, "weather": "|".join(NEW_STAGE_WEATHER)}
        with open(path, "a", encoding="utf-8", newline="") as f:
            if new_file:
                f.write(",".join(default_header) + "\n")
            elif needs_newline:
                f.write("\n")
            csv.writer(f, lineterminator="\n").writerow([values.get(col.strip().lower(), "") for col in header])

    def sync_stages(self):
        """Make the forum match stages.csv.

        * A new row gets a forum post.
        * A row whose aliases name an existing stage renames that stage (a fixed typo).
        * If several existing stages match one row, the extras are merged into it.
        """
        rows = self.read_stage_csv()
        for row in rows:
            other_aliases = {norm(a) for r in rows if r is not row for a in (r["aliases"] or "").split("|") if a}
            if norm(row["stage"]) in other_aliases:
                log.warning("stages.csv: %r is listed as an alias of another row, so its own row is ignored. "
                            "Delete that row.", row["stage"])
                continue
            wanted = {norm(row["stage"])} | {norm(a) for a in (row["aliases"] or "").split("|") if a}
            matches = [s for s in self.store.all_stages() if norm(s["stage"]) in wanted]
            canonical = next((s for s in matches if norm(s["stage"]) == norm(row["stage"])), None)
            if canonical is None and matches:
                canonical = matches[0]
                log.info("Renaming %s to %s", stage_label(canonical), f"{row['rally']} · {row['stage']}")
                self.store.update_stage(canonical["id"], rally=row["rally"], stage=row["stage"])
                self.rename_thread(self.store.get_stage(canonical["id"]))
            if canonical is None:
                self.create_stage_post(row["rally"], row["stage"], row["surface"], row["aliases"], row["weather"])
                continue
            for other in matches:
                if other["id"] != canonical["id"]:
                    self.merge_stage(other, self.store.get_stage(canonical["id"]))
            current = self.store.get_stage(canonical["id"])
            changes = {k: row[k] for k in ("rally", "stage", "surface", "aliases", "weather") if current[k] != row[k]}
            if changes:
                self.store.update_stage(current["id"], **changes)
                if "rally" in changes or "stage" in changes:
                    self.rename_thread(self.store.get_stage(current["id"]))
                self.dirty_boards.add(current["id"])

    def forum_tag_ids(self, names) -> list:
        if self._forum_tags is None:
            try:
                self._forum_tags = self.api.get_channel(self.cfg.forum_id).get("available_tags") or []
            except DiscordError:
                log.exception("Couldn't read forum tags")
                self._forum_tags = []
        wanted = {n.lower() for n in names if n}
        return [t["id"] for t in self._forum_tags if t["name"].lower() in wanted]

    def create_stage_post(self, rally, stage, surface=None, aliases=None, weather=None):
        stub = {"id": None, "rally": rally, "stage": stage, "surface": surface}
        post = self.api.create_forum_post(self.cfg.forum_id, stage_label(stub), [self.board_embed(stub, [])],
                                          self.forum_tag_ids([rally, surface]))
        stage_id = self.store.add_stage(rally, stage, surface, aliases, int(post["id"]), weather)
        log.info("Created leaderboard post for %s", stage_label(stub))
        return self.store.get_stage(stage_id)

    def rename_thread(self, stage):
        try:
            self.api.edit_channel(stage["thread_id"], name=stage_label(stage)[:100], archived=False)
        except DiscordError:
            log.exception("Couldn't rename thread for %s", stage_label(stage))
        self.dirty_boards.add(stage["id"])

    def merge_stage(self, dup, target):
        moved = self.store.merge_stages(dup["id"], target["id"])
        log.info("Merged %s into %s (%d times moved)", stage_label(dup), stage_label(target), moved)
        notice = {"title": stage_label(dup), "color": GREY,
                  "description": f"Merged into <#{target['thread_id']}>. Proof screenshots below are kept."}
        try:
            self.api.edit_channel(dup["thread_id"], archived=False)
            self.api.edit_message(dup["thread_id"], dup["thread_id"], embeds=[notice])
            self.api.edit_channel(dup["thread_id"], archived=True, locked=True)
        except DiscordError:
            log.exception("Couldn't close merged thread %s", dup["thread_id"])
        self.dirty_boards.add(target["id"])

    # ============================================================ leaderboards

    def board_embed(self, stage, rows) -> dict:
        lines, length = [], 0
        if rows:
            leader = rows[0]["time_ms"]
            for i, r in enumerate(rows, 1):
                head = MEDALS.get(i, f"`{i:>2}.`")
                gap = "" if i == 1 else f" (+{fmt_delta(r['time_ms'] - leader)})"
                details = " · ".join(x for x in (r["car"], r["car_class"], r["conditions"]) if x)
                proof = f" · [proof]({r['proof_url']})" if r["proof_url"] else ""
                line = f"{head} **{fmt_time(r['time_ms'])}**{gap} <@{r['user_id']}>\n{details}{proof}"
                if length + len(line) + 1 > 4000:  # embed description limit is 4096
                    break
                lines.append(line)
                length += len(line) + 1
        description = "\n".join(lines) or \
            "No times yet. Post a results screenshot in the submissions channel to set the first one."
        footer = stage["rally"] + (f" · {stage['surface']}" if stage["surface"] else "")
        return {"title": stage_label(stage), "description": description, "color": TEAL,
                "footer": {"text": f"{footer} · Updated"},
                "timestamp": datetime.now(timezone.utc).isoformat()}

    def refresh_board(self, stage):
        embed = self.board_embed(stage, self.store.board(stage["id"], self.cfg.board_size))
        thread = stage["thread_id"]
        try:
            self.api.edit_message(thread, thread, embeds=[embed])  # a forum post's first message shares its ID
        except DiscordError as e:
            if e.code != THREAD_ARCHIVED:
                raise
            self.api.edit_channel(thread, archived=False)
            self.api.edit_message(thread, thread, embeds=[embed])

    def refresh_dirty_boards(self):
        for stage_id in sorted(self.dirty_boards):
            stage = self.store.get_stage(stage_id)
            if stage is None:
                continue
            try:
                self.refresh_board(stage)
            except DiscordError:
                log.exception("Couldn't refresh board for %s", stage_label(stage))
        self.dirty_boards.clear()

    # ============================================================ new messages

    def retry_stuck(self):
        """Screenshots a previous run started but didn't finish (it crashed or was cut off)."""
        for sub in self.store.stuck_submissions():
            try:
                message = self.api.get_message(self.cfg.submit_id, sub["message_id"])
            except DiscordError as e:
                if e.status == 404:
                    self.store.update_submission(sub["id"], status="cancelled")
                    continue
                raise
            try:
                self.handle_screenshot(message)
            except Exception:
                log.exception("Retry failed for message %s", sub["message_id"])
            self.checkpoint()

    def process_new_messages(self):
        cursor = self.store.get_meta("cursor")
        if cursor is None:
            cursor = snowflake_from_time(datetime.now(timezone.utc) - timedelta(days=self.cfg.catchup_days))
        for message in self.api.get_messages_after(self.cfg.submit_id, int(cursor)):
            try:
                self.handle_message(message)
            except Exception:
                log.exception("Failed on message %s", message.get("id"))
            self.store.set_meta("cursor", message["id"])
            self.checkpoint()

    def handle_message(self, message: dict):
        if message["author"].get("bot"):
            return
        ref = (message.get("message_reference") or {}).get("message_id")
        if ref:
            sub = self.store.submission_by_card(int(ref))
            if sub is not None:
                self.handle_correction(message, sub)
                return
        if (message.get("content") or "").lstrip().startswith("!"):
            self.handle_command(message)
            return
        if first_image(message):
            self.handle_screenshot(message)

    def reply(self, message: dict, text: str, ping: bool = True, embeds=None) -> dict:
        uid = int(message["author"]["id"])
        content = f"<@{uid}> {text}" if ping and text else text
        return self.api.send_message(self.cfg.submit_id, content=content, embeds=embeds, reply_to=message["id"],
                                     mention_users=[uid] if ping else ())

    def handle_screenshot(self, message: dict):
        uid = int(message["author"]["id"])
        sid = self.store.claim_submission(int(message["id"]), uid)
        if sid is None:
            return  # already handled
        image = first_image(message)

        def reject(text):
            self.store.update_submission(sid, status="rejected")
            self.reply(message, text)

        if (image.get("size") or 0) > MAX_SCREENSHOT_BYTES:
            reject("that image is over 10 MB. Try saving it as a JPG.")
            return
        try:
            result = self.reader(self.api.download(image["url"]))
        except Exception:
            log.exception("Couldn't read screenshot %s", message["id"])
            reject("I couldn't read that image. Try posting it again.")
            return
        if not result.is_result_screen:
            reject("that doesn't look like a stage results screen. Post a screenshot of the "
       "finish screen's times table with your name showing. Make sure that you highlight "
                   "another driver's name besides your own.")
            return

        notes = list(result.notes)
        car = self.match_car(result.car)
        car_class = clean(result.car_class)
        listed = self.class_for_car(car)
        if not car_class:
            car_class = listed                       # this screen has no Class column
        elif listed and norm(listed) != norm(car_class):
            notes.append(f"The car list has {car} as {listed}, but the screen shows {car_class}. "
                         f"Using {car_class}; a mod can fix cars.csv if the list is wrong.")
        fields = dict(time_ms=parse_time(result.time or ""), car=car, car_class=car_class)
        reads = list(getattr(result, "title_reads", None) or [])
        if not reads and (result.rally or result.stage):
            reads = [" ".join(x for x in (result.rally, result.stage) if x)]
        row, title_notes = self.match_title(reads)
        notes.extend(title_notes)
        if row:
            fields.update(stage_id=row["id"], rally=row["rally"], stage=row["stage"])
            for longer in self.longer_stages(row):
                notes.append(f"{longer} is a different stage. If that's the one you drove, reply "
                             f"`stage {row['rally']} · {longer}`.")
        fields["ocr_notes"] = "\n".join(notes) or None
        self.store.update_submission(sid, **fields)

        embed = self.card_embed(self.store.get_submission(sid))
        card = self.reply(message, "here's what I read from your screenshot.", embeds=[embed])
        self.store.update_submission(sid, status="pending", card_id=int(card["id"]), card_hash=embed_hash(embed))
        self.add_card_reactions(self.store.get_submission(sid))

    def card_weathers(self, sub) -> tuple:
        """Weather choices for this card: the stage's list, or everything for a stage not on the board yet."""
        return stage_weathers(self.store.get_stage(sub["stage_id"]) if sub["stage_id"] else None)

    def add_card_reactions(self, sub, present=()):
        """Put the reaction buttons on a card. Adding one that's already there is harmless,
        so this is also used to top up the buttons when a fix moves the card to another stage."""
        wanted = [EMOJI_FOR[w] for w in self.card_weathers(sub)] + list(DAYTIME_EMOJI) + [CONFIRM, CANCEL]
        for emoji in wanted:
            if emoji in present:
                continue
            try:
                self.api.add_reaction(self.cfg.submit_id, sub["card_id"], emoji)
            except DiscordError:
                log.exception("Couldn't add %s to card %s", emoji, sub["card_id"])

    # ============================================================ confirm cards

    def card_embed(self, sub) -> dict:
        if sub["stage_id"]:
            stage_text = f"{sub['rally']} · {sub['stage']}"
        elif sub["rally"] and sub["stage"]:
            stage_text = (f"{sub['rally']} · {sub['stage']}\n"
                          "*New stage. Check the spelling, a new leaderboard will be made for it.*")
        else:
            stage_text = "Not found"
        fields = [
            {"name": "Stage", "value": stage_text, "inline": False},
            {"name": "Time", "value": fmt_time(sub["time_ms"]) if sub["time_ms"] else "Not found", "inline": True},
            {"name": "Car", "value": sub["car"] or "Not found", "inline": True},
            {"name": "Class", "value": sub["car_class"] or "Not found", "inline": True},
            {"name": "Weather", "value": sub["weather"] or "React below", "inline": True},
            {"name": "Time of day", "value": sub["daytime"] or "React below", "inline": True},
        ]
        if sub["ocr_notes"]:
            fields.append({"name": "Notes", "value": sub["ocr_notes"][:1024], "inline": False})
        if sub["note"]:
            fields.append({"name": "⚠️ Before you confirm", "value": sub["note"][:1024], "inline": False})
        return {"title": "Check your result", "description": card_help(self.card_weathers(sub)), "color": GOLD,
                "fields": fields}

    def render_card(self, sid):
        sub = self.store.get_submission(sid)
        embed = self.card_embed(sub)
        digest = embed_hash(embed)
        if digest != sub["card_hash"]:
            self.api.edit_message(self.cfg.submit_id, sub["card_id"], embeds=[embed])
            self.store.update_submission(sid, card_hash=digest)

    def author_reactions(self, card: dict, uid: int) -> set:
        """Emoji on the card that the poster has reacted with. The bot's own reactions don't count."""
        found = set()
        for r in card.get("reactions") or []:
            emoji = r.get("emoji") or {}
            if emoji.get("id"):  # custom server emoji, not ours
                continue
            name = (emoji.get("name") or "").replace("️", "")
            if r.get("count", 0) - (1 if r.get("me") else 0) <= 0:
                continue  # only the bot has reacted
            users = self.api.get_reaction_users(self.cfg.submit_id, card["id"], emoji["name"])
            if any(int(u["id"]) == uid for u in users):
                found.add(name)
        return found

    def check_open_cards(self):
        for sub in self.store.open_submissions():
            try:
                self.check_card(sub)
            except Exception:
                log.exception("Failed checking card for submission %s", sub["id"])
            self.checkpoint()

    def check_card(self, sub):
        sid, uid = sub["id"], sub["author_id"]
        try:
            card = self.api.get_message(self.cfg.submit_id, sub["card_id"])
        except DiscordError as e:
            if e.status == 404:  # someone deleted the card
                self.store.update_submission(sid, status="cancelled")
                return
            raise
        reacted = self.author_reactions(card, uid)

        if CANCEL in reacted:
            self.store.update_submission(sid, status="cancelled")
            self.api.edit_message(self.cfg.submit_id, sub["card_id"],
                                  content=f"<@{uid}> cancelled. Nothing was logged.", embeds=[])
            return

        notes = []
        allowed = self.card_weathers(sub)
        weathers = [WEATHER_EMOJI[e] for e in reacted if e in WEATHER_EMOJI]
        daytimes = [DAYTIME_EMOJI[e] for e in reacted if e in DAYTIME_EMOJI]
        if len(weathers) == 1 and weathers[0] != sub["weather"]:
            self.store.update_submission(sid, weather=weathers[0])
        elif len(weathers) > 1:
            notes.append("You picked more than one weather. Remove the extras.")
        if len(daytimes) == 1 and daytimes[0] != sub["daytime"]:
            self.store.update_submission(sid, daytime=daytimes[0])
        elif len(daytimes) > 1:
            notes.append("You picked both day and night. Remove one.")
        sub = self.store.get_submission(sid)
        if sub["weather"] and sub["weather"] not in allowed:
            notes.append(f"{sub['weather']} isn't possible on this stage. Pick {' or '.join(allowed)}.")
        note = " ".join(notes) or None

        if CONFIRM in reacted and note is None:
            missing = submission_missing(sub)
            if "weather" in missing or "time of day" in missing:
                note = "Pick the weather and the time of day with reactions first."
            elif missing:
                note = f"Still missing: {', '.join(missing)}. Reply to this card with the fix."
            elif sub["stage_id"] is None and not self.cfg.auto_add:
                note = "That stage isn't on the board yet. A mod needs to add it to stages.csv."
            else:
                self.confirm(sub)
                return
        if note != sub["note"]:
            self.store.update_submission(sid, note=note)
        self.render_card(sid)

    def confirm(self, sub):
        sid, uid = sub["id"], sub["author_id"]
        try:
            message = self.api.get_message(self.cfg.submit_id, sub["message_id"])
            image = first_image(message)
            if image is None:
                raise ScreenshotGone
            data = self.api.download(image["url"])
        except DiscordError as e:
            if e.status != 404:
                raise
            data, image = None, None
        except ScreenshotGone:
            data, image = None, None
        if data is None:
            self.store.update_submission(sid, status="cancelled")
            self.api.edit_message(self.cfg.submit_id, sub["card_id"], embeds=[],
                                  content=f"<@{uid}> your screenshot message was deleted, so there's no proof to "
                                          "post. Post it again to submit.")
            return

        if sub["stage_id"] is None:
            stage = self.match_stage(sub["rally"], sub["stage"], cutoff=1.0) \
                or self.create_stage_post(sub["rally"], sub["stage"], weather="|".join(NEW_STAGE_WEATHER))
            if not any(norm(r["stage"]) == norm(stage["stage"]) for r in self.read_stage_csv()):
                self.append_stage_to_csv(stage["rally"], stage["stage"])
            self.store.update_submission(sid, stage_id=stage["id"])
        else:
            stage = self.store.get_stage(sub["stage_id"])

        car_class = sub["car_class"] or self.class_for_car(sub["car"])
        res = self.log_entry(uid, stage, sub["time_ms"], sub["car"], car_class,
                             conditions_text(sub["weather"], sub["daytime"]), data, image["filename"])
        self.learn_car_class(sub["car"], car_class)
        self.store.update_submission(sid, status="logged", entry_id=res.entry_id, note=None)
        summary = f"Logged **{fmt_time(sub['time_ms'])}** on {stage_label(stage)}. You're P{res.rank} of {res.total}."
        if res.previous_ms is not None and sub["time_ms"] >= res.previous_ms:
            summary += f" Your best is still {fmt_time(res.previous_ms)}."
        self.api.edit_message(self.cfg.submit_id, sub["card_id"], content=f"<@{uid}> {summary}\n{res.proof_url}",
                              embeds=[])

    def log_entry(self, uid, stage, time_ms, car, car_class, conditions, image: bytes, filename: str) -> Logged:
        prev = self.store.user_best(stage["id"], uid)
        old_place, _ = self.store.rank_of(stage["id"], uid)
        entry_id = self.store.add_entry(stage["id"], uid, time_ms, car, car_class, conditions)
        if prev is None:
            status = "First time on this stage."
        elif time_ms < prev["time_ms"]:
            status = f"New PB, {fmt_delta(prev['time_ms'] - time_ms)} quicker."
        else:
            status = f"Not a PB. Best is still {fmt_time(prev['time_ms'])}."
        details = " · ".join(x for x in (car, car_class, conditions) if x)
        try:
            msg = self.api.send_message(stage["thread_id"], files=[(filename, image)],
                                        content=f"**{fmt_time(time_ms)}** by <@{uid}> · {details} · "
                                                f"entry #{entry_id}\n{status}")
        except Exception:
            self.store.delete_entry(entry_id)
            raise
        url = f"https://discord.com/channels/{self.cfg.guild_id}/{stage['thread_id']}/{msg['id']}"
        self.store.set_proof(entry_id, stage["thread_id"], int(msg["id"]), url)
        self.dirty_boards.add(stage["id"])
        rank, total = self.store.rank_of(stage["id"], uid)
        if rank in POINTS and (old_place is None or rank < old_place):
            gained = POINTS[rank] - POINTS.get(old_place, 0)
            self.store.set_meta("latest_change", json.dumps(
                {"user": self.store.encrypt_user(uid), "place": rank, "stage_id": stage["id"],
                 "gained": gained, "entry_id": entry_id}))
        return Logged(entry_id, rank, total, prev["time_ms"] if prev else None, url)

    def expire_old_cards(self):
        cutoff = time.time() - self.cfg.card_expiry_days * 86400
        for sub in self.store.open_submissions():
            if sub["created_at"] < cutoff:
                self.store.update_submission(sub["id"], status="expired")
                try:
                    self.api.edit_message(
                        self.cfg.submit_id, sub["card_id"], embeds=[],
                        content=f"<@{sub['author_id']}> this card expired after {self.cfg.card_expiry_days} days "
                                "without a ✅. Post the screenshot again to submit it.")
                except DiscordError:
                    log.exception("Couldn't expire card %s", sub["card_id"])

    # ============================================================ corrections by reply

    def handle_correction(self, message: dict, sub):
        if int(message["author"]["id"]) != sub["author_id"]:
            return  # only the poster can change their card
        if sub["status"] != "pending":
            self.reply(message, f"that card is already {sub['status']}.")
            return
        changes, problems, understood = {}, [], False
        for line in (message.get("content") or "").splitlines():
            m = re.match(r"\s*(time|car|class|stage|conditions?|weather)\s*[:=]?\s+(.+?)\s*$", line, re.I)
            if not m:
                continue
            understood = True
            key, value = m.group(1).lower(), m.group(2)
            words = {w.lower() for w in re.split(r"[\s,/·]+", value) if w}
            daytime = next((d for d in DAYTIMES if d.lower() in words), None)
            weather = next((w for w in WEATHERS if w.lower() in words), None)
            if key == "time" and daytime and not weather and len(words) == 1:
                changes["daytime"] = daytime                     # "time night"
            elif key == "time":
                ms = parse_time(value)
                if ms:
                    changes["time_ms"] = ms
                else:
                    problems.append(f"`{value}` isn't a time I can read. Use the form 7:05.495.")
            elif key == "car":
                changes["car"] = clean(value)
                listed = self.class_for_car(changes["car"])
                if listed and "car_class" not in changes:
                    changes["car_class"] = listed            # a later `class` line still wins
            elif key == "class":
                changes["car_class"] = None if value.strip().lower() in ("none", "-") else clean(value)
            elif key == "stage":
                row = self.match_stage_text(value)
                if row:
                    changes.update(stage_id=row["id"], rally=row["rally"], stage=row["stage"])
                elif "·" in value and all(clean(p) for p in value.split("·", 1)):
                    rally, stage = (clean(p) for p in value.split("·", 1))
                    changes.update(stage_id=None, rally=rally, stage=stage)
                else:
                    problems.append("Write the stage as `stage Rally · Stage`, like `stage Greece · Elatia - Zeli`.")
            else:                                                # "weather wet", "conditions wet night"
                if weather:
                    changes["weather"] = weather
                if daytime:
                    changes["daytime"] = daytime
                if not weather and not daytime:
                    problems.append("Weather is Dry, Wet or Snow, and time of day is Day or Night.")
        if not understood:
            problems.append("I didn't catch a fix in that. Reply with lines like `time 7:05.495`, `car Alpine A110`, "
                            "`class H2`, `stage Greece · Elatia - Zeli` or `conditions wet night`.")
        if changes:
            changes["note"] = None
            self.store.update_submission(sub["id"], **changes)
            updated = self.store.get_submission(sub["id"])
            allowed = self.card_weathers(updated)
            if updated["weather"] and updated["weather"] not in allowed:
                problems.append(f"{updated['weather']} isn't possible on {updated['stage'] or 'this stage'}. "
                                f"Pick {' or '.join(allowed)}.")
            if "stage_id" in changes or "rally" in changes:
                self.add_card_reactions(updated)                 # a different stage may allow other weather
            self.render_card(sub["id"])
        if problems:
            self.reply(message, "\n".join(problems))
        else:
            self.api.add_reaction(self.cfg.submit_id, message["id"], OK)

    # ============================================================ commands

    def is_mod(self, uid: int) -> bool:
        if uid not in self._mod_cache:
            try:
                roles = {int(r) for r in self.api.get_member(self.cfg.guild_id, uid).get("roles", [])}
            except DiscordError:
                roles = set()
            self._mod_cache[uid] = bool(roles & self.cfg.mod_role_ids)
        return self._mod_cache[uid]

    def handle_command(self, message: dict):
        parts = (message.get("content") or "").split()
        cmd = parts[0].lower()
        uid = int(message["author"]["id"])
        if cmd == "!help":
            self.reply(message, HELP_TEXT, ping=False)
        elif cmd == "!mytimes":
            mentions = message.get("mentions") or []
            target = int(mentions[0]["id"]) if mentions else uid
            self.reply(message, "", ping=False, embeds=[self.times_embed(target)])
        elif cmd in ("!remove", "!refresh"):
            if not self.is_mod(uid):
                self.reply(message, "only mods can use that.")
                return
            if cmd == "!refresh":
                self.dirty_boards.update(s["id"] for s in self.store.all_stages())
                self.store.set_meta("standings_hash", "")   # redraw the overall standings too
                self.api.add_reaction(self.cfg.submit_id, message["id"], OK)
                return
            number = parts[1].lstrip("#") if len(parts) > 1 else ""
            entry = self.store.get_entry(int(number)) if number.isdigit() else None
            if entry is None:
                self.reply(message, f"there's no entry #{number or '?'}. Use the number from the proof post.")
                return
            self.store.delete_entry(entry["id"])
            if entry["proof_message_id"]:
                try:
                    self.api.delete_message(entry["proof_channel_id"], entry["proof_message_id"])
                except DiscordError:
                    log.exception("Couldn't delete proof post for entry %s", entry["id"])
            self.dirty_boards.add(entry["stage_id"])
            self.reply(message, f"removed entry #{entry['id']} ({fmt_time(entry['time_ms'])} "
                                f"by <@{entry['user_id']}>).", ping=False)
        else:
            self.reply(message, "I don't know that command. Try `!help`.", ping=False)

    def times_embed(self, uid: int) -> dict:
        lines = []
        for stage_id in self.store.user_stage_ids(uid):
            stage = self.store.get_stage(stage_id)
            best = self.store.user_best(stage_id, uid)
            rank, total = self.store.rank_of(stage_id, uid)
            lines.append(f"**{stage_label(stage)}**: {fmt_time(best['time_ms'])} ({best['car']}) · P{rank} of {total}")
        return {"title": "Personal bests", "color": TEAL,
                "description": (f"<@{uid}>\n" + "\n".join(sorted(lines)))[:4000] if lines else f"No times yet for <@{uid}>."}

    # ============================================================ overall standings

    def compute_standings(self) -> list:
        """Points per member from every stage's top three (any car, any conditions).
        Returns rows of {user_id, points, golds, silvers, bronzes, position}, best first."""
        tally = {}
        for stage in self.store.all_stages():
            for place, row in enumerate(self.store.board(stage["id"], 3), 1):
                t = tally.setdefault(row["user_id"], {"user_id": row["user_id"], "points": 0, 1: 0, 2: 0, 3: 0})
                t["points"] += POINTS[place]
                t[place] += 1
        key = lambda t: (-t["points"], -t[1], -t[2], -t[3])
        rows = sorted(tally.values(), key=key)
        for i, t in enumerate(rows):
            # Equal points and equal medal counts share a position (1, 2, 2, 4...).
            t["position"] = rows[i - 1]["position"] if i and key(rows[i - 1]) == key(t) else i + 1
        return rows

    def latest_change_text(self) -> Optional[str]:
        raw = self.store.get_meta("latest_change")
        if not raw:
            return None
        change = json.loads(raw)
        stage = self.store.get_stage(change["stage_id"])
        if stage is None or self.store.get_entry(change["entry_id"]) is None:
            return None  # that time was removed since
        gained = change["gained"]
        return (f"<@{self.store.decrypt_user(change['user'])}> took P{change['place']} on {stage_label(stage)} "
                f"(+{gained} point{'s' if gained != 1 else ''})")

    def standings_embed(self) -> dict:
        rows = self.compute_standings()
        medal_icons = {1: "🥇", 2: "🥈", 3: "🥉"}
        lines = ["Fastest time on each stage, any car, any conditions.\n"
                 "1st place 3 points · 2nd 2 points · 3rd 1 point\n"]
        for t in rows[:self.cfg.standings_size]:
            head = f"`{t['position']:>2}.`"   # numbers here, medal icons only count stage finishes
            medals = " ".join(f"{medal_icons[p]}{t[p]}" for p in (1, 2, 3) if t[p])
            lines.append(f"{head} **{t['points']} pts** <@{t['user_id']}> · {medals}")
        if not rows:
            lines.append("No points yet. Set a top three time on any stage to get on the board.")
        elif len(rows) > self.cfg.standings_size:
            lines.append(f"*…and {len(rows) - self.cfg.standings_size} more with points*")
        embed = {"title": "🏆 Overall standings", "description": "\n".join(lines)[:4000], "color": TEAL,
                 "footer": {"text": f"{self.store.stages_with_times()} of {len(self.store.all_stages())} "
                                    "stages have times posted · Updated"},
                 "timestamp": datetime.now(timezone.utc).isoformat()}
        latest = self.latest_change_text()
        if latest:
            embed["fields"] = [{"name": "Latest", "value": latest, "inline": False}]
        return embed

    def refresh_standings(self):
        """Keep one standings message in the leaderboard channel, edited only when something changed."""
        channel = self.cfg.standings_channel_id
        if not channel:
            return
        embed = self.standings_embed()
        digest = embed_hash(embed)
        message_id = self.store.get_meta("standings_message_id")
        if message_id and digest == self.store.get_meta("standings_hash"):
            return
        if message_id:
            try:
                self.api.edit_message(channel, int(message_id), embeds=[embed])
                self.store.set_meta("standings_hash", digest)
                return
            except DiscordError as e:
                if e.status != 404:
                    raise
                log.info("Standings message was deleted, posting a new one")
        msg = self.api.send_message(channel, embeds=[embed])
        self.store.set_meta("standings_message_id", msg["id"])
        self.store.set_meta("standings_hash", digest)

    # ============================================================ game updates

    def check_game_updates(self):
        """Once a day, look at AC Rally's official Steam announcements and post about new ones."""
        if not self.cfg.check_updates:
            return
        last_check = float(self.store.get_meta("updates_checked_at", 0))
        if time.time() - last_check < 86400:
            return
        r = self.http.get(STEAM_NEWS_URL, timeout=30, params={
            "appid": STEAM_APP_ID, "count": 10, "maxlength": 2000, "feeds": "steam_community_announcements"})
        r.raise_for_status()
        items = sorted(r.json().get("appnews", {}).get("newsitems", []), key=lambda n: n.get("date", 0))
        seen = int(self.store.get_meta("updates_seen_date", 0))
        if seen == 0:
            # First ever check: remember where we are without announcing old news.
            newest = max((n.get("date", 0) for n in items), default=int(time.time()))
            self.store.set_meta("updates_seen_date", newest)
        else:
            for item in items:
                if item.get("date", 0) <= seen:
                    continue
                text = f"{item.get('title', '')} {item.get('contents', '')}".lower()
                if not re.search(r"\b(update|patch|stage|rally|content|release)\b", text):
                    continue  # skip announcements that aren't game updates (sales, events)
                line = f"📣 **AC Rally news: [{item.get('title', 'New update')}]({item.get('url', '')})**\n"
                if re.search(r"\bstages?\b", text):
                    line += ("This one mentions stages. The first time you post a result on a new stage, the bot "
                             "will ask you to reply with its name, and it gets its own leaderboard from then on. "
                             "Go set the first time!")
                else:
                    line += ("If it adds stages, the first person to post a result on one replies with its name "
                             "and it gets its own leaderboard.")
                self.api.send_message(self.cfg.submit_id, content=line)
                self.store.set_meta("updates_seen_date", item.get("date", 0))
        self.store.set_meta("updates_checked_at", time.time())
