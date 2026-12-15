"""
Reads an Assetto Corsa Rally stage results screenshot with local OCR (Tesseract).
No API calls and no cost.

How it works:
1. Scale the screenshot so it is 1440 px tall (the UI scales with height).
2. OCR the column header row to find where Car Model, Class, Penalty, Time and Diff sit.
3. Find the player's row: it is the only row whose driver names are drawn in red.
   Flags also contain red, so red blobs shaped like flags are ignored.
4. OCR the car, class, penalty and time cells of that row.
5. OCR the title line ("GREECE Elatia - Zeli") for the rally and stage.
"""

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


# Left edge of each column header at 1440p, measured from a real results screen.
# The UI scales with screen height, so the spacing between columns is constant;
# only the whole table may shift sideways (for example on ultrawide screens).
COLUMN_X = {"pos": 170, "player": 429, "car": 1271, "model": 1316, "class": 1798,
            "penalty": 1965, "time": 2128, "diff": 2282}


def _find_columns(img) -> Optional[dict]:
    y1, y2 = HEADER_BAND
    band = cv2.cvtColor(img[y1:y2], cv2.COLOR_BGR2GRAY)
    band = cv2.resize(band, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    d = pytesseract.image_to_data(band, config="--psm 11", output_type=pytesseract.Output.DICT)
    found = {}
    for text, left, top, height in zip(d["text"], d["left"], d["top"], d["height"]):
        key = text.strip().lower().rstrip(".")
        if key in COLUMN_X and key not in found:
            found[key] = (left // 2, y1 + (top + height // 2) // 2)
    # Need at least three headers that agree on where the table is.
    shifts = sorted(x - COLUMN_X[k] for k, (x, _) in found.items())
    if len(shifts) < 3:
        return None
    shift = shifts[len(shifts) // 2]
    agreeing = [k for k, (x, _) in found.items() if abs(x - COLUMN_X[k] - shift) < 25]
    if len(agreeing) < 3:
        return None
    cols = {k: v + shift for k, v in COLUMN_X.items()}
    ys = sorted(found[k][1] for k in agreeing)
    cols["header_y"] = ys[len(ys) // 2]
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


def _read_title(img):
    """Return (rally, stage) from the title line, e.g. ('Greece', 'Elatia - Zeli')."""
    y1, y2 = TITLE_BAND
    region = img[y1:y2].astype(int)
    lo, hi = region.min(axis=2), region.max(axis=2)
    white = ((lo > 200) & (hi - lo < 35)).astype(np.uint8) * 255
    page = 255 - white
    page = cv2.copyMakeBorder(page, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
    d = pytesseract.image_to_data(page, config="--psm 11", output_type=pytesseract.Output.DICT)
    words = [(left, text.strip(), int(conf)) for text, left, conf in zip(d["text"], d["left"], d["conf"])
             if text.strip() and int(conf) > 40]
    words.sort()
    # The line starts with the rally name in capitals. Take it plus the words that follow
    # closely after it, which drops stray hits from the background scenery.
    start = next((i for i, (_, t, _) in enumerate(words) if len(t) >= 3 and t.isupper() and t.isalpha()), None)
    if start is None:
        return None, None
    line = [words[start][1]]
    for _, text, _ in words[start + 1:]:
        line.append(text)
    tokens = " ".join(line).split()
    rally_tokens = []
    while tokens and tokens[0].isupper() and tokens[0].replace("-", "").isalpha():
        rally_tokens.append(tokens.pop(0))
    rally = " ".join(rally_tokens).title() or None
    stage = re.sub(r"\s+", " ", " ".join(tokens)).strip(" -") or None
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
        car = _ocr_cell(img, cols["car"] - pad, cols["class"] - pad, y1, y2)
        res.car = car or None
        res.car_class = _ocr_cell(img, cols["class"] - pad, cols["penalty"] - pad, y1, y2) or None
        res.penalty = _ocr_cell(img, cols["penalty"] - pad, cols["time"] - pad, y1, y2) or None
        raw_time = _ocr_cell(img, cols["time"] - pad, cols["diff"] - pad, y1, y2,
                             config="--psm 7 -c tessedit_char_whitelist=0123456789:.")
        m = re.search(r"\d{1,2}:\d{2}\.\d{1,3}", raw_time)
        res.time = m.group(0) if m else None
        if res.time is None:
            res.notes.append("Couldn't read the time.")
        if res.penalty:
            res.notes.append(f"Screen shows a penalty ({res.penalty}). Check the time includes it.")

    res.rally, res.stage = _read_title(img)
    return res


if __name__ == "__main__":
    import sys, time
    for path in sys.argv[1:]:
        t0 = time.time()
        with open(path, "rb") as f:
            print(path, read_results_screen(f.read()), f"{time.time() - t0:.2f}s")
