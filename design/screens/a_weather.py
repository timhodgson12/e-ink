"""Direction A + weather dock (bottom-right, under the timeline).

The dock is drawn with primitives only — no icon font — so every glyph survives the
1-bit threshold. Weather changes at most hourly, so its region is static between
full refreshes; the minute partials (clock, now-marker, progress) never touch it.

Mock weather is a literal dict; on the Pi this would come from a cached API fetch.
"""
import sys
from pathlib import Path

sys.path.insert(0, "/home/tim/projects/e-ink")
sys.path.insert(0, str(Path(__file__).parent))

from PIL import Image, ImageDraw

from eink.render import fit, font, hatch, to_1bit
from eink.state import State

from a_direction import M, SPLIT, GUTTER, _mins, draw_header, draw_goals, draw_habits

W, H = 800, 480
DOCK_TOP = 416  # timeline ends here; dock band is 416..480


# ── Weather icons, 1-bit safe ────────────────────────────────────────────────
def ico_sun(d, cx, cy, r=9):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=0, width=2)
    import math
    for k in range(8):
        a = math.pi / 4 * k
        x0, y0 = cx + (r + 3) * math.cos(a), cy + (r + 3) * math.sin(a)
        x1, y1 = cx + (r + 7) * math.cos(a), cy + (r + 7) * math.sin(a)
        d.line([x0, y0, x1, y1], fill=0, width=2)


def _cloud_shape(d, cx, cy, scale=1.0):
    """Filled cloud silhouette, flat-ish base. (~34x20 px at scale 1)"""
    s = scale
    d.ellipse([cx - 17 * s, cy - 4 * s, cx + 3 * s, cy + 12 * s], fill=0)
    d.ellipse([cx - 8 * s, cy - 13 * s, cx + 12 * s, cy + 7 * s], fill=0)
    d.rectangle([cx - 12 * s, cy + 2 * s, cx + 10 * s, cy + 10 * s], fill=0)


def ico_cloud(d, cx, cy):
    _cloud_shape(d, cx, cy)


def ico_part(d, cx, cy):
    """Sun peeking top-left behind a cloud."""
    ico_sun(d, cx - 8, cy - 8, r=7)
    # white plate under the cloud so the sun's rays read as 'behind'
    d.rectangle([cx - 10, cy - 2, cx + 16, cy + 12], fill=255)
    _cloud_shape(d, cx + 2, cy + 1)


def ico_rain(d, cx, cy):
    _cloud_shape(d, cx, cy - 5)
    for i, dx in enumerate((-9, 0, 9)):
        x = cx + dx
        d.line([x, cy + 6, x - 3, cy + 14], fill=0, width=2)


def ico_drizzle(d, cx, cy):
    _cloud_shape(d, cx, cy - 5)
    for i, dx in enumerate((-10, -2, 6)):
        x = cx + dx
        d.line([x, cy + 7, x - 1, cy + 11], fill=0, width=2)
        d.line([x + 3, cy + 11, x + 2, cy + 15], fill=0, width=2)


ICONS = {"sun": ico_sun, "part": ico_part, "cloud": ico_cloud, "rain": ico_rain, "drizzle": ico_drizzle}


def draw_dock(d, wx: dict) -> None:
    """wx: icon, hi, lo, rain (percent), note (optional short phrase)."""
    x0 = SPLIT + 4
    d.line([SPLIT, DOCK_TOP + 4, W - M, DOCK_TOP + 4], fill=0, width=2)
    y = DOCK_TOP + 14
    ICONS[wx["icon"]](d, x0 + 20, y + 10)
    tx = x0 + 52
    d.text((tx, y - 2), f"{wx['hi']}° / {wx['lo']}°", font=font("B", 30), fill=0)
    tx += d.textlength("888° / 888°", font=font("B", 30)) + 6
    rain = f"rain {wx['rain']}%" if wx["rain"] else "dry"
    d.text((tx, y + 8), rain, font=font("M", 19), fill=0)
    if wx.get("note"):
        d.text((x0 + 2, y + 36), fit(d, wx["note"], font("M", 16), W - M - x0 - 4), font=font("M", 16), fill=0)


def draw_timeline(d, s: State) -> None:
    """Same as a_direction.draw_timeline but ending at the dock line."""
    d.line([SPLIT, 0, SPLIT, H], fill=0, width=3)
    tx0, tx1 = SPLIT + 58, W - M
    ty0, ty1 = 26, DOCK_TOP - 8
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
            plate_y1 = max(y0 + 3, min(y0 + 24, y1 - 3))
            d.rectangle([tx0 + 4, y0 + 3, tx0 + 12 + tw, plate_y1], fill=255)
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


def render_a_wx(s: State, wx: dict) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    draw_header(d, s)
    from a_direction import draw_now
    y = draw_now(d, s, 108)
    y = max(y + 6, 262)
    draw_goals(d, s, y)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    draw_dock(d, wx)
    return to_1bit(img)


if __name__ == "__main__":
    from scenarios import awkward, typical

    out = Path(__file__).parent / "a"
    out.mkdir(exist_ok=True)
    # November in NL: overcast with drizzle is the honest default
    CASES = [
        ("wx_drizzle", dict(icon="drizzle", hi=9, lo=6, rain=60, note="light rain likely 11:00–14:00")),
        ("wx_rain", dict(icon="rain", hi=8, lo=7, rain=85, note="heavy rain from 13:00, 4 mm")),
        ("dry", dict(icon="part", hi=11, lo=8, rain=10, note="")),
    ]
    for suffix, wx in CASES:
        for scene, data in [("typical", typical()), ("awkward", awkward())]:
            img = render_a_wx(State(**data), wx)
            p = out / f"{scene}_{suffix}.png" if suffix != "dry" else out / f"{scene}_wx.png"
            img.save(p)
            print(p)
