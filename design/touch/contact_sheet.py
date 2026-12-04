#!/usr/bin/env python3
"""Contact sheet: every mockup scenario at 1024x600, labelled.
Reads the PNGs produced by capture.js (same names) and writes contact_sheet.png.
Usage: python3 contact_sheet.py [shotsDir]"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
OUT = Path(__file__).resolve().parent / "contact_sheet.png"

ORDER = [
    ("day-in", "Day · in a block (10:42)"),
    ("day-between", "Day · between blocks"),
    ("day-before", "Day · before first block"),
    ("day-after", "Day · after last block"),
    ("day-unchecked", "Day · nothing ticked yet"),
    ("day-toast", "Check-off + undo toast"),
    ("day-alldone", "All done"),
    ("morning-carry-many", "Morning · 2 carried"),
    ("morning-carry-1", "Morning · 1 carried"),
    ("morning-carry-0", "Morning · none carried"),
    ("day-tomorrow", "Swipe left · tomorrow"),
    ("day-yesterday", "Swipe right · yesterday (read-only)"),
    ("week", "Week view"),
    ("month-dec", "Month · December (sparse)"),
    ("month-nov", "Month · November (full)"),
    ("wrap", "Evening wrap-up"),
    ("wrap-picked", "Wrap-up · 2 picked"),
    ("wrap-confirmed", "Wrap-up · confirmed"),
    ("wx-daily", "Weather modal · daily"),
    ("wx-weekly", "Weather modal · weekly"),
    ("wx-none", "Weather unavailable (no dock)"),
    ("night-day", "Night theme · day"),
    ("night-week", "Night theme · week"),
    ("night-modal", "Night theme · weather modal"),
    ("night-min", "Night reduced screen"),
    ("empty-day", "Empty day (upcoming)"),
    ("empty-today", "Empty today"),
    ("scroll-goals", "Scrolled list (9 goals)"),
    ("edge-overlap", "Edge · overlapping blocks"),
    ("edge-titles", "Edge · long titles"),
    ("error", "Unreadable data file"),
]

COLS, TW, TH, LABH, PAD = 5, 408, 239, 34, 10
rows = (len(ORDER) + COLS - 1) // COLS
W = COLS * (TW + PAD) + PAD
H = rows * (TH + LABH + PAD) + PAD + 46

sheet = Image.new("RGB", (W, H), (16, 18, 22))
d = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 19)
    fh = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
except FileNotFoundError:
    font = fh = ImageFont.load_default()

d.text((PAD + 2, 12), "Goalboard touch mockups — 1024 × 600 — every screen & state", font=fh, fill=(236, 234, 228))

for i, (name, label) in enumerate(ORDER):
    x = PAD + (i % COLS) * (TW + PAD)
    y = 46 + PAD + (i // COLS) * (TH + LABH + PAD)
    im = Image.open(SRC / f"{name}.png").resize((TW, TH), Image.LANCZOS)
    sheet.paste(im, (x, y + LABH))
    d.text((x + 2, y + 6), label, font=font, fill=(180, 177, 170))

OUT.parent.mkdir(parents=True, exist_ok=True)
sheet.save(OUT)
print(f"{OUT}  {sheet.size[0]}x{sheet.size[1]}, {len(ORDER)} tiles")
