"""Direction A — refinement of the approved layout.

Same information architecture as eink/render.py (header / NOW / goals / habits | timeline)
with the hierarchy pushed harder: the current task is the largest element on the panel,
the clock is secondary, goals get full-width rows, the habit strip compresses to one line.
"""
import sys
from pathlib import Path

sys.path.insert(0, "/home/tim/projects/e-ink")

from PIL import Image, ImageDraw

from eink.render import fit, font, hatch, to_1bit
from eink.state import State

W, H = 800, 480
M = 36            # outer margin, tuned for the stand's chin
SPLIT = 520       # left content | right timeline
GUTTER = 28       # clear of the split rule

B = "B"


def _mins(t):
    return t.hour * 60 + t.minute


def draw_header(d: ImageDraw.ImageDraw, s: State) -> None:
    d.text((M, 22), s.now.strftime("%A").upper(), font=font("B", 26), fill=0)
    sub = s.now.strftime("%-d %B")
    d.text((M, 56), sub, font=font("M", 20), fill=0)
    clock = s.now.strftime("%H:%M")
    cf = font("B", 44)
    cw = d.textlength(clock, font=cf)
    d.text((SPLIT - GUTTER - cw, 26), clock, font=cf, fill=0)
    d.line([M, 92, SPLIT - GUTTER, 92], fill=0, width=3)


def draw_now(d, s: State, y: int) -> int:
    now_m = _mins(s.now.time())
    cur = next((b for b in s.blocks if _mins(b.start) <= now_m < _mins(b.end)), None)
    nxt = next((b for b in s.blocks if _mins(b.start) > now_m), None)
    inner = SPLIT - GUTTER - M

    d.text((M, y), "NOW", font=font("B", 16), fill=0)
    if cur is None:
        d.text((M, y + 26), "Free until " + (nxt.start.strftime("%H:%M") if nxt else s.day_end.strftime("%H:%M")),
               font=font("B", 40), fill=0)
        if nxt:
            d.text((M, y + 78), fit(d, f"Next  {nxt.start:%H:%M}  {nxt.title}", font("M", 20), inner), font=font("M", 20), fill=0)
        return y + 112

    left = _mins(cur.end) - now_m
    span = f"{cur.start:%H:%M}–{cur.end:%H:%M}"
    sf = font("M", 19)
    d.text((M + 56, y - 2), span, font=sf, fill=0)

    # largest size that keeps the title on one line; floor at 34
    for size in (52, 46, 40, 34):
        tf = font("B", size)
        if d.textlength(cur.title, font=tf) <= inner:
            break
    d.text((M, y + 24), fit(d, cur.title, tf, inner), font=tf, fill=0)

    # progress bar with minute ticks at each quarter
    by = y + 96
    bx0, bx1 = M, SPLIT - GUTTER - 118
    d.rectangle([bx0, by, bx1, by + 18], outline=0, width=2)
    frac = (now_m - _mins(cur.start)) / max(1, _mins(cur.end) - _mins(cur.start))
    d.rectangle([bx0, by, bx0 + int((bx1 - bx0) * frac), by + 18], fill=0)
    lbl = f"{left} min left"
    lf = font("B", 24)
    d.text((bx1 + 14, by - 3), lbl, font=lf, fill=0)

    if nxt:
        d.text((M, by + 34), fit(d, f"Then  {nxt.start:%H:%M}  {nxt.title}", font("M", 19), inner), font=font("M", 19), fill=0)
        return by + 62
    return by + 34


def draw_goals(d, s: State, y: int) -> int:
    inner = SPLIT - GUTTER - M
    done = sum(1 for _, ok in s.goals if ok)
    total = len(s.goals)
    d.text((M, y), "TODAY", font=font("B", 16), fill=0)
    cnt = f"{done} of {total} done" if total else "no goals"
    cf = font("M", 16)
    d.text((SPLIT - GUTTER - d.textlength(cnt, font=cf), y + 1), cnt, font=cf, fill=0)
    d.line([M, y + 24, SPLIT - GUTTER, y + 24], fill=0, width=1)
    gy = y + 34
    gf = font("M", 26)
    show = s.goals[:3]
    extra = max(0, total - len(show))
    for text, ok in show:
        d.rectangle([M, gy + 4, M + 26, gy + 29], outline=0, width=2)
        label = fit(d, text, gf, inner - 42)
        d.text((M + 40, gy), label, font=gf, fill=0)
        if ok:
            d.line([M + 6, gy + 16, M + 11, gy + 22, M + 22, gy + 8], fill=0, width=3)
            tw = d.textlength(label, font=gf)
            d.line([M + 38, gy + 16, M + 40 + tw, gy + 16], fill=0, width=2)
        gy += 42
    if extra > 0:
        more = f"+{total - 3} more" if total > 3 else ""
        if more:
            d.text((SPLIT - GUTTER - d.textlength(more, font=font("M", 16)), y + 22), more, font=font("M", 16), fill=0)
    return gy


def draw_habits(d, s: State, y: int) -> None:
    col = (SPLIT - GUTTER - M) // max(1, len(s.habits))
    d.line([M, y - 14, SPLIT - GUTTER, y - 14], fill=0, width=1)
    for i, (name, week) in enumerate(s.habits):
        x0 = M + i * col
        d.text((x0, y), fit(d, name.upper(), font("B", 14), col - 14), font=font("B", 14), fill=0)
        for j, v in enumerate(week):
            cx, cy = x0 + 9 + j * 20, y + 30
            if v is True:
                d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=0)
            elif v is False:
                d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], outline=0, width=1)
                d.line([cx - 3, cy, cx + 3, cy], fill=0)
            else:
                d.ellipse([cx - 2, cy - 2, cx + 2, cy + 2], fill=0)
            if j == s.now.weekday():
                d.line([cx - 7, cy + 11, cx + 7, cy + 11], fill=0, width=2)


def draw_timeline(d, s: State) -> None:
    d.line([SPLIT, 0, SPLIT, H], fill=0, width=3)
    tx0, tx1 = SPLIT + 58, W - M
    ty0, ty1 = 26, H - 26
    t0, t1 = _mins(s.day_start), _mins(s.day_end)
    now_m = _mins(s.now.time())

    def ypos(m):
        m = min(max(m, t0), t1)
        return ty0 + round((m - t0) / max(1, t1 - t0) * (ty1 - ty0))

    for h in range(s.day_start.hour, s.day_end.hour + 1):
        yy = ypos(h * 60)
        d.text((SPLIT + 12, yy - 9), f"{h:02d}", font=font("M", 15), fill=0)
        for x in range(SPLIT + 40, tx1, 7):
            d.point((x, yy), fill=0)

    for b in s.blocks:
        if _mins(b.end) <= t0 or _mins(b.start) >= t1 or _mins(b.end) <= _mins(b.start):
            continue
        y0, y1 = ypos(_mins(b.start)) + 2, ypos(_mins(b.end)) - 2
        past = _mins(b.end) <= now_m
        cur = _mins(b.start) <= now_m < _mins(b.end)
        short = y1 - y0 < 26
        tf = font("M", 14 if short else 16)
        ly = y0 + ((y1 - y0 - 16) // 2 if short else 5)
        label = fit(d, b.title, tf, tx1 - tx0 - 16)
        if cur:
            d.rectangle([tx0, y0, tx1, y1], outline=0, width=4)
            if b.focus and y1 - y0 >= 24:
                d.rectangle([tx0 + 5, y0 + 4, tx1 - 5, y1 - 5], fill=0)
                tf2 = font("M", 15)
                d.text((tx0 + 14, ly), fit(d, b.title, tf2, tx1 - tx0 - 28), font=tf2, fill=255)
            else:
                d.text((tx0 + 12, ly), label, font=tf, fill=0)
        elif past:
            d.rectangle([tx0, y0, tx1, y1], outline=0, width=1)
            hatch(d, (tx0 + 1, y0 + 1, tx1 - 1, y1 - 1), step=7)
            tw = d.textlength(label, font=tf)
            d.rectangle([tx0 + 4, y0 + 3, tx0 + 12 + tw, min(y0 + 24, y1 - 3)], fill=255)
            d.text((tx0 + 8, ly), label, font=tf, fill=0)
        else:
            d.rectangle([tx0, y0, tx1, y1], outline=0, width=2)
            d.text((tx0 + 8, ly), label, font=tf, fill=0)

    if t0 <= now_m <= t1:
        yn = ypos(now_m)
        d.polygon([(SPLIT + 38, yn - 8), (SPLIT + 52, yn), (SPLIT + 38, yn + 8)], fill=0)
        d.rectangle([SPLIT + 52, yn - 1, tx1 + 6, yn + 1], fill=0)
        d.rectangle([SPLIT + 52, yn - 4, tx1 + 6, yn - 2], fill=255)
        d.rectangle([SPLIT + 52, yn + 2, tx1 + 6, yn + 4], fill=255)


def render_a(s: State) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    draw_header(d, s)
    y = draw_now(d, s, 108)
    y = max(y + 6, 262)
    y = draw_goals(d, s, y)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    return to_1bit(img)


if __name__ == "__main__":
    from scenarios import awkward, typical

    out = Path(__file__).parent / "a"
    out.mkdir(exist_ok=True)
    for name, data in [("typical", typical()), ("awkward", awkward())]:
        img = render_a(State(**data))
        img.save(out / f"{name}.png")
        print(out / f"{name}.png")
