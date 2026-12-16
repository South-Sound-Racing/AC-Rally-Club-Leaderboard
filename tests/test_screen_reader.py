"""
Checks the screenshot reader on real results screens, at several resolutions.

    python tests/test_screen_reader.py

Needs Tesseract installed. Exits non-zero if any check fails.
"""

import os
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import tempfile  # noqa: E402

sys.path.insert(0, HERE)
from fake_discord import FakeDiscord  # noqa: E402
from leaderboard import Config, Leaderboard  # noqa: E402
from screen_reader import read_results_screen  # noqa: E402
from store import Store, new_key  # noqa: E402

# The bot snaps each read to the closest real stage, so the stage check goes
# through that same matching, against the real stages.csv.
_work = tempfile.mkdtemp()
BOT = Leaderboard(FakeDiscord(2, 3, 1, tags=[]), Store(os.path.join(_work, "t.sql"), key=new_key()),
                  Config(guild_id=1, forum_id=2, submit_id=3, mod_role_ids=frozenset(), check_updates=False,
                         stages_csv=os.path.join(ROOT, "stages.csv"), cars_csv=os.path.join(_work, "cars.csv")))
BOT.sync_stages()

# (file, car, class, time). The offline screen has only Pos, Player, Car Model and
# Time columns, and the menu cursor's red bar sits on another driver (row 15). The
# posted copy is the small 819p file a member actually sent, where letters blur.
SHOTS = [
    ("greece_elatia_zeli_1440p.png", "Alpine - A110 1.8 - 1973", "H2", "07:05.495"),
    ("greece_elatia_zeli_offline_1080p.png", "Subaru - Impreza S3 - 1993", None, "08:03.297"),
    ("greece_elatia_zeli_posted_819p.png", "Alpine - A110 1.8 - 1973", "H2", "07:05.495"),
]
HEIGHTS = (720, 819, 1080, 1440, 2160)
JPEG_QUALITY = (95, 85)

failures = 0


def check(name, ok):
    global failures
    print(("PASS " if ok else "FAIL ") + name)
    failures += not ok


def versions(original, file):
    """The file as posted, resized to common screen heights, and saved as JPGs."""
    yield f"{file} as is", cv2.imencode(".png", original)[1].tobytes()
    for h in HEIGHTS:
        if h != original.shape[0] and (h > original.shape[0] or original.shape[0] >= 1000):   # shrinking an already small file isn't a real case
            w = round(original.shape[1] * h / original.shape[0])
            interp = cv2.INTER_AREA if h < original.shape[0] else cv2.INTER_CUBIC
            yield f"{file} at {h}p", cv2.imencode(".png", cv2.resize(original, (w, h), interpolation=interp))[1].tobytes()
    for q in JPEG_QUALITY:
        yield f"{file} as JPG q{q}", cv2.imencode(".jpg", original, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


for file, car, car_class, time in SHOTS:
    original = cv2.imread(os.path.join(ROOT, "test_screens", file))
    for label, data in versions(original, file):
        r = read_results_screen(data)
        check(f"{label}: is a results screen", r.is_result_screen)
        hit = BOT.match_stage(r.rally, r.stage)
        check(f"{label}: stage (read {r.stage!r})", hit is not None and (hit["rally"], hit["stage"]) == ("Greece", "Elatia - Zeli"))
        check(f"{label}: car", r.car == car)
        check(f"{label}: class", r.car_class == car_class)
        check(f"{label}: time (not the cursor row's)", r.time == time)

print(f"\n{failures} failed" if failures else "\nAll screen reader checks passed.")
sys.exit(1 if failures else 0)
