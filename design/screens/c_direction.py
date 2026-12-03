"""Direction C — almost nothing but now + time left.

Bet: the panel's job is to interrupt refocusing, not to inform. One glance answer:
what am I doing, how much longer. Current task in huge type, remaining minutes as a
number nearly an inch tall with the progress arc/rule as the only graphic. The day's
shape (blocks, hours) is deliberately absent — that's what calendars are for; goals
and habits shrink to a status footer whose only job is the day's tally at a glance.
"""
import sys
from pathlib import Path

sys.path.insert(0, "/home/tim/projects/e-ink")

from PIL import Image, ImageDraw

from eink.render import fit, font, to_1bit
from eink.state import State

W, H = 800, 480
M = 48


def _mins(t):
    return t.hour * 60 + t.minute


def render_c(s: State) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now_m = _mins(s.now.time())
    cur = next((b for b in s.blocks if _mins(b.start) <= now_m < _mins(b.end)), None)
    nxt = next((b for b in s.blocks if _mins(b.start) > now_m), None)

    # ── Header: tiny date, nothing else ──────────────────────────────────
    d.text((M, 20), s.now.strftime("%a %d %b").upper(), font=font("B", 18), fill=0)
    clock = s.now.strftime("%H:%M")
    cf = font("M", 30)
    d.text((W - M - d.textlength(clock, font=cf), 12), clock, font=cf, fill=0)

    if cur:
        # ── Task name ────────────────────────────────────────────────────
        ty = 84
        for size in (72, 60, 52, 44):
            tf = font("B", size)
            if d.textlength(cur.title, font=tf) <= W - 2 * M:
                break
        d.text((M, ty), fit(d, cur.title, tf, W - 2 * M), font=tf, fill=0)

        # ── Giant minutes remaining ──────────────────────────────────────
        left = _mins(cur.end) - now_m
        ny = 190
        nf = font("B", 150)
        num = str(left)
        d.text((M - 6, ny), num, font=nf, fill=0)
        nw = d.textlength(num, font=nf)
        d.text((M + nw + 18, ny + 108), "min left", font=font("B", 34), fill=0)
        d.text((M + nw + 18, ny + 12), f"until {cur.end:%H:%M}", font=font("M", 26), fill=0)

        # ── Progress rule: thin bar under the number, quarter ticks ──────
        by = 372
        bx0, bx1 = M, W - M - 190
        d.rectangle([bx0, by, bx1, by + 12], outline=0, width=2)
        frac = (now_m - _mins(cur.start)) / max(1, _mins(cur.end) - _mins(cur.start))
        d.rectangle([bx0, by, bx0 + int((bx1 - bx0) * frac), by + 12], fill=0)
        for q in (0.25, 0.5, 0.75):
            qx = bx0 + int((bx1 - bx0) * q)
            d.line([qx, by - 6, qx, by], fill=0, width=2)
        sf = font("M", 20)
        started = f"since {cur.start:%H:%M}"
        d.text((bx0, by + 22), started, font=sf, fill=0)
    else:
        d.text((M, 120), "Free", font=font("B", 110), fill=0)
        if nxt:
            d.text((M, 260), f"until {nxt.start:%H:%M} — {nxt.title}"[:44], font=font("M", 30), fill=0)

    # ── Footer: goals tally + next up + habits, quiet single line each ───
    fy = H - 64
    d.line([M, fy - 14, W - M, fy - 14], fill=0, width=1)
    done = sum(1 for _, ok in s.goals if ok)
    gf = font("M", 20)
    tally = f"{done} of {len(s.goals)} goals done" if s.goals else "no goals today"
    d.text((M, fy + 2), tally, font=font("B", 20), fill=0)
    if nxt:
        nx = M + 250
        d.text((nx, fy + 2), fit(d, f"next {nxt.start:%H:%M} {nxt.title}", gf, 300), font=gf, fill=0)
    # habit dots: filled = done today, hollow = not yet, tiny = future days? just today
    hx = W - M - 16
    for name, week in reversed(s.habits):
        v = week[s.now.weekday()]
        if v is True:
            d.ellipse([hx - 16, fy - 4, hx, fy + 12], fill=0)
        elif v is False:
            d.ellipse([hx - 16, fy - 4, hx, fy + 12], outline=0, width=1)
            d.line([hx - 11, fy + 4, hx - 5, fy + 4], fill=0)
        else:
            d.ellipse([hx - 11, fy + 1, hx - 5, fy + 7], fill=0)
        hx -= 30
    return to_1bit(img)


if __name__ == "__main__":
    from scenarios import awkward, between, evening, typical

    out = Path(__file__).parent / "c"
    out.mkdir(exist_ok=True)
    for name, data in [("typical", typical()), ("awkward", awkward()), ("between", between()), ("evening", evening())]:
        img = render_c(State(**data))
        img.save(out / f"{name}.png")
        print(out / f"{name}.png")
