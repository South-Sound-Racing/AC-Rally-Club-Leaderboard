"""
Checks the screenshot reader on real results screens posted by members.

    python tests/test_screen_reader.py

Every screenshot in test_screens/expected.csv is read as posted, then smaller
and larger, and as a JPG, and must come out as the right stage, car, class and
time. The stage and car go through the bot's own matching (Leaderboard.match_title
and match_car) against the real stages.csv and cars.csv, the same way a
submission does.

To add a screenshot: save it in test_screens/ and add a row to expected.csv.
Leave class empty when the screen has no Class column.

Needs Tesseract and the packages in requirements.txt. Exits non-zero on failure.
"""

import csv
import os
import sys
import tempfile

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from fake_discord import FakeDiscord  # noqa: E402
from leaderboard import Config, Leaderboard  # noqa: E402
from screen_reader import read_results_screen  # noqa: E402
from store import Store, new_key  # noqa: E402

_work = tempfile.mkdtemp()
BOT = Leaderboard(FakeDiscord(2, 3, 1, tags=[]), Store(os.path.join(_work, "t.sql"), key=new_key()),
                  Config(guild_id=1, forum_id=2, submit_id=3, mod_role_ids=frozenset(), check_updates=False,
                         stages_csv=os.path.join(ROOT, "stages.csv"), cars_csv=os.path.join(ROOT, "cars.csv")))
BOT.sync_stages()

with open(os.path.join(ROOT, "test_screens", "expected.csv"), encoding="utf-8") as f:
    SHOTS = list(csv.DictReader(f))

HEIGHTS = (720, 1080)   # common screen sizes besides the one posted
JPEG_QUALITY = 85       # Steam and some capture tools save JPGs

failures = 0


def check(name, ok):
    global failures
    print(("PASS " if ok else "FAIL ") + name)
    failures += not ok


def versions(original, file):
    """The file as posted, resized to other screen heights, and saved as a JPG."""
    yield f"{file} as posted", cv2.imencode(".png", original)[1].tobytes()
    for h in HEIGHTS:
        # Shrinking an already small file isn't a real case: nobody plays below 720p.
        if h != original.shape[0] and (h > original.shape[0] or original.shape[0] >= 1000):
            w = round(original.shape[1] * h / original.shape[0])
            interp = cv2.INTER_AREA if h < original.shape[0] else cv2.INTER_CUBIC
            yield f"{file} at {h}p", cv2.imencode(".png", cv2.resize(original, (w, h), interpolation=interp))[1].tobytes()
    yield f"{file} as JPG", cv2.imencode(".jpg", original, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])[1].tobytes()


for shot in SHOTS:
    original = cv2.imread(os.path.join(ROOT, "test_screens", shot["file"]))
    want_stage = (shot["rally"], shot["stage"])
    for label, data in versions(original, shot["file"]):
        r = read_results_screen(data)
        stage, _ = BOT.match_title(r.title_reads)
        got_stage = (stage["rally"], stage["stage"]) if stage else None
        check(f"{label}: results screen found", r.is_result_screen)
        check(f"{label}: stage {got_stage} (reads {r.title_reads})", got_stage == want_stage)
        car = BOT.match_car(r.car)
        check(f"{label}: car {car!r} (read {r.car!r})", car == shot["car"])
        check(f"{label}: class {r.car_class!r}", (r.car_class or "") == shot["class"])
        check(f"{label}: time {r.time!r} (the player's row, not the cursor's)", r.time == shot["time"])

print(f"\n{failures} failed" if failures else f"\nAll screen reader checks passed ({len(SHOTS)} screenshots).")
sys.exit(1 if failures else 0)
