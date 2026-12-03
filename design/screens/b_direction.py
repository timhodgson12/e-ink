"""Direction B — the timeline is the hero.

Bet: at 60–80 cm the eye needs one anchored spatial object, not a stack of labelled
boxes. The day runs as a wide horizontal band across the middle; the now-line is the
fulcrum. Past hatched, current inverted, future blank, so a minute-partial touches
only the now-line, the clock and the NOW readout. Goals and habits compress to a
status strip: this screen answers "what now / how long", the week screen answers the rest.
"""
import sys
from pathlib import Path

sys.path.insert(0, "/home/tim/projects/e-ink")

from PIL import Image, ImageDraw

from eink.render import fit, font, hatch, to_1bit
from eink.state import State

W, H = 800, 480
M = 40


def _mins(t):
    return t.hour * 60 + t.minute


def render_b(s: State) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now_m = _mins(s.now.time())

    # ── Top strip: date left, clock right ────────────────────────────────
    d.text((M, 20), s.now.strftime("%A %d %B").upper(), font=font("B", 20), fill=0)
    clock = s.now.strftime("%H:%M")
    cf = font("B", 58)
    d.text((W - M - d.textlength(clock, font=cf), 8), clock, font=cf, fill=0)

    # ── Hero: horizontal day band ─────────────────────────────────────────
    band_y, band_h = 128, 116
    t0, t1 = _mins(s.day_start), _mins(s.day_end)
    mid = band_y + band_h // 2

    def xpos(m):
        m = min(max(m, t0), t1)
        return M + round((m - t0) / max(1, t1 - t0) * (W - 2 * M))

    d.line([M, mid, W - M, mid], fill=0, width=3)
    for hh in range(s.day_start.hour, s.day_end.hour + 1):
        x = xpos(hh * 60)
        big = hh % 2 == 0
        r = 14 if big else 8
        d.line([x, mid - r, x, mid + r], fill=0, width=2 if big else 1)
        if big:
            lbl = f"{hh:02d}"
            lf = font("M", 16)
            d.text((x - d.textlength(lbl, font=lf) / 2, band_y + 16), lbl, font=lf, fill=0)

    slab_y0, slab_y1 = band_y + 44, band_y + band_h - 30
    for b in s.blocks:
        x0, x1 = xpos(_mins(b.start)), xpos(_mins(b.end))
        if x1 - x0 < 6:
            x1 = x0 + 6
        past = _mins(b.end) <= now_m
        cur = _mins(b.start) <= now_m < _mins(b.end)
        if x1 - x0 < 44:  # too narrow for a label: tick only
            d.rectangle([x0, slab_y0, x1, slab_y1], outline=0, width=2 if not past else 1)
            continue
        tf = font("M", 15)
        label = fit(d, b.title, tf, x1 - x0 - 12)
        ly = slab_y0 + 10
        if cur:
            d.rectangle([x0, slab_y0, x1, slab_y1], fill=0)
            d.text((x0 + 6, ly), label, font=tf, fill=255)
        elif past:
            d.rectangle([x0, slab_y0, x1, slab_y1], outline=0, width=1)
            hatch(d, (x0 + 1, slab_y0 + 1, x1 - 1, slab_y1 - 1), step=6)
            tw = d.textlength(label, font=tf)
            d.rectangle([x0 + 3, slab_y0 + 6, x0 + 10 + tw, min(slab_y0 + 31, slab_y1 - 3)], fill=255)
            d.text((x0 + 6, ly), label, font=tf, fill=0)
        else:
            d.rectangle([x0, slab_y0, x1, slab_y1], outline=0, width=2)
            d.text((x0 + 6, ly), label, font=tf, fill=0)

    # now-line through the band, triangle below
    xn = xpos(now_m)
    d.line([xn, band_y + 8, xn, band_y + band_h - 8], fill=0, width=3)
    d.polygon([(xn - 9, band_y + band_h), (xn + 9, band_y + band_h), (xn, band_y + band_h - 11)], fill=0)

    # ── Under the band: NOW | NEXT readouts ──────────────────────────────
    cur = next((b for b in s.blocks if _mins(b.start) <= now_m < _mins(b.end)), None)
    nxt = next((b for b in s.blocks if _mins(b.start) > now_m), None)
    ry = band_y + band_h + 24
    d.text((M, ry), "NOW", font=font("B", 15), fill=0)
    d.text((W // 2 + 30, ry), "NEXT", font=font("B", 15), fill=0)
    if cur:
        bf = font("B", 44)
        txt = f"{_mins(cur.end) - now_m} min left"
        d.text((M, ry + 20), txt, font=bf, fill=0)
        d.text((M, ry + 74), fit(d, cur.title, font("B", 24), 370), font=font("B", 24), fill=0)
    else:
        d.text((M, ry + 20), "Free", font=font("B", 44), fill=0)
        if nxt:
            d.text((M, ry + 74), f"until {nxt.start:%H:%M}", font=font("B", 24), fill=0)
    if nxt:
        nx = W // 2 + 30
        d.text((nx, ry + 20), f"{nxt.start:%H:%M}", font=font("B", 44), fill=0)
        d.text((nx, ry + 74), fit(d, nxt.title, font("B", 24), 300), font=font("B", 24), fill=0)

    # ── Bottom strip: 2×2 goal grid left, habit today-dots right ─────────
    gy = H - 82
    d.line([M, gy - 12, W - M, gy - 12], fill=0, width=2)
    done = sum(1 for _, ok in s.goals if ok)
    gf = font("M", 20)
    col_w = 205
    for idx, (text, ok) in enumerate(s.goals[:4]):
        col, row = idx % 2, idx // 2
        x = M + col * (col_w + 24)
        y = gy + row * 30
        r = 8
        cy = y + 10
        if ok:
            d.ellipse([x, cy - r, x + 2 * r, cy + r], fill=0)
            d.line([x + 3, cy, x + 6, cy + 4, x + 12, cy - 4], fill=255, width=2)
        else:
            d.ellipse([x, cy - r, x + 2 * r, cy + r], outline=0, width=2)
        label = fit(d, text, gf, col_w)
        d.text((x + 24, y), label, font=gf, fill=0)
        if ok:
            lw = d.textlength(label, font=gf)
            d.line([x + 24, y + 14, x + 24 + lw, y + 14], fill=0, width=1)
    more = len(s.goals) - 4
    if more > 0:
        d.text((M + 2 * (col_w + 24), gy + 34 + 1), f"+{more}", font=font("B", 16), fill=0)
    # habits: dot + name, today's status only, right-aligned column
    d.text((W - M - 168, gy - 2), "HABITS TODAY", font=font("B", 13), fill=0)
    for i, (name, week) in enumerate(s.habits):
        v = week[s.now.weekday()]
        x, y = W - M - 168, gy + 14 + i * 24
        cy = y + 8
        if v is True:
            d.ellipse([x, cy - 7, x + 14, cy + 7], fill=0)
        elif v is False:
            d.ellipse([x, cy - 7, x + 14, cy + 7], outline=0, width=1)
            d.line([x + 4, cy, x + 10, cy], fill=0)
        else:
            d.ellipse([x + 5, cy - 2, x + 9, cy + 2], fill=0)
        d.text((x + 22, y), fit(d, name, font("M", 16), 140), font=font("M", 16), fill=0)
    return to_1bit(img)


if __name__ == "__main__":
    from scenarios import awkward, between, typical

    out = Path(__file__).parent / "b"
    out.mkdir(exist_ok=True)
    for name, data in [("typical", typical()), ("awkward", awkward()), ("between", between())]:
        img = render_b(State(**data))
        img.save(out / f"{name}.png")
        print(out / f"{name}.png")
