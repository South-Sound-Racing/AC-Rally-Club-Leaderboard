"""
Reads an Assetto Corsa Rally stage results screenshot with local OCR (Tesseract).
No API calls and no cost.

How it works:
1. Scale the screenshot so it is 1440 px tall (the UI scales with height).
2. OCR the column header row to find where each column sits. Some events show
   Class, Penalty and Diff and some don't, so columns come from the headers found.
3. Find the player's row: the only row whose driver names are bright red text.
   Only a strip past the first flag is checked, so flag red is never counted,
   and the menu cursor's dark red bar is ignored.
4. OCR the car, class, penalty and time cells of that row.
5. OCR the title line ("GREECE Elatia - Zeli") for the rally and stage.
"""

import difflib
import re
from dataclasses import dataclass, field
from typing import Optional

import os

import cv2
import numpy as np
import pytesseract

# On Windows, point TESSERACT_CMD at tesseract.exe if it isn't on PATH.
if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.getenv("TESSERACT_CMD")

BASE_HEIGHT = 1440
HEADER_BAND = (250, 380)   # y range of the column header row at 1440p
TITLE_BAND = (70, 180)     # y range of the "GREECE Elatia - Zeli" line at 1440p


@dataclass
class ScreenResult:
    is_result_screen: bool = False
    rally: Optional[str] = None
    stage: Optional[str] = None
    car: Optional[str] = None
    car_class: Optional[str] = None
    penalty: Optional[str] = None
    time: Optional[str] = None
    notes: list = field(default_factory=list)
    # Every reading of the title line, from several OCR passes. The bot picks the
    # real stage that best fits all of them (Leaderboard.match_title), so one
    # garbled pass can't create a junk stage. rally and stage above are just the
    # best single reading, for display.
    title_reads: list = field(default_factory=list)


def _load(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Not a readable image")
    h, w = img.shape[:2]
    scale = BASE_HEIGHT / h
    if abs(scale - 1) > 0.01:
        interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        img = cv2.resize(img, (round(w * scale), BASE_HEIGHT), interpolation=interp)
    return img


def _ocr_cell(img, x1, x2, y1, y2, config="--psm 7") -> str:
    """OCR light text on a dark background. Returns '' for empty cells."""
    crop = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    if crop.size == 0 or (crop > 170).mean() < 0.01:
        return ""
    crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    _, crop = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    crop = cv2.copyMakeBorder(crop, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(crop, config=config).strip()


# Column header words, in the order they appear left to right. Which ones show
# depends on the event: offline single-class stages show only Pos, Player,
# Car Model and Time, and the table spreads those out to fill the width. So the
# columns are taken from where each header is actually found, never from fixed
# offsets.
COLUMN_ORDER = ["pos", "player", "car", "class", "penalty", "time", "diff"]
# Header positions relative to Time in the full table, measured at 1440p.
FULL_SPACING = {"class": -330, "penalty": -163, "time": 0, "diff": 154}
TIME_WIDTH = 300  # room for the time cell when no Diff column follows it (1440p)


def _header_key(text) -> Optional[str]:
    """Map an OCR'd header word to its column, allowing one misread letter."""
    word = re.sub(r"[^a-z]", "", text.lower())
    if word in COLUMN_ORDER or word == "model":
        return word
    if word == "cor":
        return "car"  # common misread of the header at small sizes
    if len(word) >= 4:
        m = difflib.get_close_matches(word, COLUMN_ORDER + ["model"], n=1, cutoff=0.8)
        return m[0] if m else None
    return None


def _find_columns(img) -> Optional[dict]:
    y1, y2 = HEADER_BAND
    gray = cv2.cvtColor(img[y1:y2], cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    # Two passes, plain and as black-on-white text, catch more headers than either alone.
    clean = cv2.copyMakeBorder(255 - np.where(gray > 150, 255, 0).astype(np.uint8),
                               20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    hits = []
    for page, off in ((gray, 0), (clean, 20)):
        d = pytesseract.image_to_data(page, config="--psm 11", output_type=pytesseract.Output.DICT)
        for text, left, top, height in zip(d["text"], d["left"], d["top"], d["height"]):
            key = _header_key(text)
            if key:
                hits.append((key, (left - off) // 2, y1 + (top - off + height // 2) // 2))
    if not hits:
        return None
    # Scenery can produce a stray header word, so use the line where the most
    # header words sit together and ignore anything off that line.
    line_y = max((y for _, _, y in hits), key=lambda y: sum(abs(y - y2) <= 12 for _, _, y2 in hits))
    words = {}
    for key, x, y in hits:
        if abs(y - line_y) <= 12:
            words.setdefault(key, []).append((x, y))
    # A header word can turn up twice (scenery read as "pos"). Keep the copy that
    # sits in the right order relative to Player.
    px = words["player"][0][0] if "player" in words else None
    for key in list(words):
        options = words[key]
        if px is not None and key != "player":
            before = COLUMN_ORDER.index(key) < COLUMN_ORDER.index("player") if key in COLUMN_ORDER else False
            fitting = [o for o in options if (o[0] < px) == before]
            options = fitting or options
        words[key] = min(options, key=lambda o: o[0]) if key in ("pos", "player") else options[0]
    if "car" not in words and "model" in words:
        x, y = words["model"]
        words["car"] = (x - 45, y)
    # Player, Car and Time must all be there, on one line, in the right order.
    if not all(k in words for k in ("player", "car", "time")):
        return None
    ys = [words[k][1] for k in ("player", "car", "time")]
    if max(ys) - min(ys) > 20:
        return None
    # The full table (Class, Penalty, Diff) always uses the same spacing, so a
    # header OCR missed there can be filled in from the ones it did read.
    if "diff" in words or "class" in words or "penalty" in words:
        anchors = [words[k][0] - FULL_SPACING[k] for k in FULL_SPACING if k in words]
        base = sorted(anchors)[len(anchors) // 2]
        for k in FULL_SPACING:
            if k not in words:
                words[k] = (base + FULL_SPACING[k], words["time"][1])
    present = [k for k in COLUMN_ORDER if k in words]
    xs = [words[k][0] for k in present]
    if xs != sorted(xs):
        return None
    cols = {k: words[k][0] for k in present}
    # Each cell runs from its header to the next header on the right.
    cols["edges"] = {k: (xs[i], xs[i + 1] if i + 1 < len(xs) else xs[i] + TIME_WIDTH)
                     for i, k in enumerate(present)}
    cols["header_y"] = sorted(ys)[1]
    return cols


def _find_player_row(img, cols) -> Optional[int]:
    """Centre y of the row whose names are red text.

    Only a narrow strip just right of the first flag is checked. Every row has the
    first driver's initial and surname there, and no flag ever reaches it, so the
    red in flags can't be mistaken for the highlighted row.
    """
    x1 = cols["player"] + 43
    x2 = x1 + 70
    y0 = cols["header_y"] + 25
    region = img[y0:, x1:x2].astype(int)
    b, g, r = region[:, :, 0], region[:, :, 1], region[:, :, 2]
    red = (r > 110) & (r - np.maximum(g, b) > 50)
    # The menu cursor paints a whole row dark red behind white text. Its red also
    # fills the empty gap between the position number and the flags, where a row
    # of red names stays dark, so rows whose gap is red are the cursor, not you.
    gx1, gx2 = cols["pos"] + 90, cols["player"] - 15
    gap = img[y0:, gx1:gx2].astype(int)
    gap_red = ((gap[:, :, 2] > 90) & (gap[:, :, 2] - np.maximum(gap[:, :, 0], gap[:, :, 1]) > 40)).mean(axis=1)
    red[gap_red > 0.5] = False
    profile = red.sum(axis=1)
    best, best_score, start = None, 0, None
    for y, v in enumerate(np.append(profile, 0)):
        if v > 0 and start is None:
            start = y
        elif v == 0 and start is not None:
            score = int(profile[start:y].sum())
            if score > best_score:
                best, best_score = (start + y) // 2, score
            start = None
    if best is None or best_score < 60:
        return None
    return best + y0


def _title_words(img):
    """OCR the title strip several ways and merge the words by position.

    Small or compressed screenshots blur the thin title letters, and each way of
    cleaning the strip up loses a different word ("Elctia -" one way, "- Zeli"
    another). Merging keeps the most confident read at each spot on the line.
    Returns [(x, word, confidence)] left to right, x in 1440p pixels.
    """
    y1, y2 = TITLE_BAND
    region = img[y1:y2].astype(int)
    lo, hi = region.min(axis=2), region.max(axis=2)
    found = []
    for cutoff in (200, 170):
        page = 255 - ((lo > cutoff) & (hi - lo < 45)).astype(np.uint8) * 255
        for scale in (1, 2):
            p = cv2.resize(page, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale > 1 else page
            p = cv2.copyMakeBorder(p, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
            d = pytesseract.image_to_data(p, config="--psm 11", output_type=pytesseract.Output.DICT)
            for text, left, width, conf in zip(d["text"], d["left"], d["width"], d["conf"]):
                text, conf = text.strip(), float(conf)
                # Title words are letters (accents allowed), a dash, or names like "St." and "d'Alart".
                if conf > 40 and text and re.fullmatch(r"[^\W\d_][\w.'’-]*|[-–—]", text):
                    x = (left - 20) / scale
                    found.append((x, x + (width / scale), text, conf))
    merged = []
    for x, x2, text, conf in sorted(found, key=lambda w: -w[3]):
        if all(x2 <= mx or x >= mx2 for mx, mx2, _, _ in merged):   # no overlap with a better word
            merged.append((x, x2, text, conf))
    merged.sort()
    return merged


def _read_title(img):
    """Return (rally, stage) from the title line, e.g. ('Greece', 'Elatia - Zeli')."""
    words = _title_words(img)
    # The line starts with the rally name in capitals.
    start = next((i for i, w in enumerate(words) if len(w[2]) >= 3 and w[2].isupper() and w[2].isalpha()), None)
    if start is None:
        return None, None
    line, last_end = [], None
    for x, x2, text, _ in words[start:]:
        if last_end is not None and x - last_end > 90:
            break  # a big gap means the title has ended; anything after is scenery
        line.append(text)
        last_end = x2
    rally_tokens = []
    while line and line[0].isupper() and line[0].replace("-", "").isalpha():
        rally_tokens.append(line.pop(0))
    rally = " ".join(rally_tokens).title() or None
    stage = re.sub(r"[–—]", "-", re.sub(r"\s+", " ", " ".join(line))).strip(" -") or None
    return rally, stage


def read_results_screen(data: bytes) -> ScreenResult:
    img = _load(data)
    res = ScreenResult()
    cols = _find_columns(img)
    if cols is None:
        return res  # no results table found
    res.is_result_screen = True

    y = _find_player_row(img, cols)
    if y is None:
        res.notes.append("Couldn't find your highlighted row.")
    else:
        y1, y2 = y - 24, y + 24
        pad = 10

        def cell(key, **kw):
            if key not in cols["edges"]:
                return None  # this event doesn't show that column
            x1, x2 = cols["edges"][key]
            return _ocr_cell(img, x1 - pad, x2 - pad, y1, y2, **kw) or None

        car = cell("car")
        # Tidy common misreads at low resolution: "$3" for "S3", stray edge marks.
        res.car = re.sub(r"\$(?=\d)", "S", car).strip(" |_-—") if car else None
        res.car_class = cell("class")
        res.penalty = cell("penalty")
        raw_time = cell("time", config="--psm 7 -c tessedit_char_whitelist=0123456789:.") or ""
        m = re.search(r"\d{1,2}:\d{2}\.\d{1,3}", raw_time)
        res.time = m.group(0) if m else None
        if res.time is None:
            res.notes.append("Couldn't read the time.")
        if res.penalty:
            res.notes.append(f"Screen shows a penalty ({res.penalty}). Check the time includes it.")

    res.title_reads = _title_reads(img)
    res.rally, res.stage = _split_title(res.title_reads[0]) if res.title_reads else (None, None)
    return res


# ---------------------------------------------------------------- title line
# RapidOCR runs PaddleOCR's text recognition models through onnxruntime. It is far
# better than Tesseract at thin game text over busy scenery (snow, sky, trees).
# The title always sits on one known line, so only the recognizer runs (no text
# finding step), which takes about 0.05 s per crop. Tesseract stays as a backup.

_rapid = None


def _rapid_engine():
    global _rapid
    if _rapid is None:
        try:
            from rapidocr import RapidOCR
            _rapid = RapidOCR(params={"Global.log_level": "error"})
        except Exception:  # not installed, or its model failed to load
            _rapid = False
    return _rapid or None


# Crops of the title line at 1440p: (y1, y2, x1, x2). Slightly different framing
# makes the recognizer drop different letters, which the matching then evens out.
TITLE_CROPS = [(70, 180, 0, 1700), (85, 170, 0, 1700), (70, 180, 150, 1500)]


def _title_reads(img) -> list:
    reads = []
    engine = _rapid_engine()
    if engine is not None:
        for y1, y2, x1, x2 in TITLE_CROPS:
            try:
                out = engine(img[y1:y2, x1:x2], use_det=False, use_cls=False, use_rec=True)
            except Exception:
                continue
            for text, conf in zip(out.txts or (), out.scores or ()):
                text = re.sub(r"\s+", " ", text).strip(" 十|")
                if text and float(conf) >= 0.5:
                    reads.append(text)
    rally, stage = _read_title(img)  # Tesseract
    if rally or stage:
        reads.append(" ".join(x for x in (rally, stage) if x))
    return list(dict.fromkeys(reads))


def _split_title(text: str):
    """'ALSACE Sommet de Munster' -> ('Alsace', 'Sommet de Munster')."""
    words = text.split()
    head = []
    while words and words[0].isupper() and words[0].replace("-", "").isalpha():
        head.append(words.pop(0))
    return (" ".join(head).title() or None), (" ".join(words) or None)


if __name__ == "__main__":
    import sys, time
    for path in sys.argv[1:]:
        t0 = time.time()
        with open(path, "rb") as f:
            print(path, read_results_screen(f.read()), f"{time.time() - t0:.2f}s")
