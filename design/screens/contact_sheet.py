"""Contact sheet: all mockups, native 1:1 cells, labelled. Throwaway design tooling."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, "/home/tim/projects/e-ink")
from eink.render import font, to_1bit  # noqa: E402

ROOT = Path(__file__).parent

# (path, label) in reading order; row breaks marked None
CELLS = [
    ("a/typical.png", "A — refined today · working morning"),
    ("b/typical.png", "B — timeline hero · working morning"),
    ("c/typical.png", "C — now only · working morning"),
    ("a/awkward.png", "A — awkward day (5 goals, overlaps, 15-min block)"),
    ("b/awkward.png", "B — awkward day"),
    ("c/awkward.png", "C — awkward day"),
    ("a/state_between.png", "A — between blocks"),
    ("a/state_morning.png", "A — before day start"),
    ("a/state_evening.png", "A — evening wrap-up"),
    ("a/state_empty.png", "A — empty day"),
    ("a/state_alldone.png", "A — all goals done"),
    ("a/state_error.png", "A — data file error"),
    ("a/typical_wx_drizzle.png", "A + weather dock — drizzle, note line"),
    ("a/typical_wx_rain.png", "A + weather dock — rain"),
    ("a/typical_wx.png", "A + weather dock — part cloudy, dry"),
]

PAD = 24
LABEL_H = 44
COLS = 3
CW, CH = 800, 480

rows = (len(CELLS) + COLS - 1) // COLS
W = PAD + COLS * (CW + PAD)
H = PAD + rows * (LABEL_H + CH + PAD)
sheet = Image.new("L", (W, H), 232)  # mid grey frame; cells stay 1-bit
d = ImageDraw.Draw(sheet)
sheet_px = sheet.load()
# checker-free plain frame is fine for a review sheet

for i, (rel, label) in enumerate(CELLS):
    col, row = i % COLS, i // COLS
    x = PAD + col * (CW + PAD)
    y = PAD + row * (LABEL_H + CH + PAD)
    d.text((x + 2, y + 10), label, font=font("B", 22), fill=0)
    img = Image.open(ROOT / rel).convert("1")
    sheet.paste(img, (x, y + LABEL_H))
    d.rectangle([x - 1, y + LABEL_H - 1, x + CW, y + LABEL_H + CH], outline=0, width=1)

out = ROOT / "contact_sheet.png"
sheet.save(out)
print(out, sheet.size)
