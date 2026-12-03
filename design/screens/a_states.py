"""Direction A — state screens (everything the main day view doesn't cover).

States:
  between  – gap between blocks (main renderer already handles: "Free until HH:MM")
  evening  – after day_end: wrap-up, what got done
  morning  – before day_start: the day ahead
  empty    – no goals, no blocks
  alldone  – every goal ticked before the day ends
  error    – data file unreadable
"""
import sys
from pathlib import Path

sys.path.insert(0, "/home/tim/projects/e-ink")

from PIL import Image, ImageDraw

from eink.render import fit, font, hatch, to_1bit
from eink.state import Block, State

W, H = 800, 480
M = 36
SPLIT = 520
GUTTER = 28

sys.path.insert(0, str(Path(__file__).parent))
from a_direction import draw_habits, draw_header, draw_timeline  # noqa: E402


def _mins(t):
    return t.hour * 60 + t.minute


def frame(d, title, sub):
    """Shared chrome: date header, big title, rule."""
    d.text((M, 22), sub, font=font("B", 26), fill=0)
    d.text((M, 64), title, font=font("B", 64), fill=0)
    d.line([M, 152, SPLIT - GUTTER, 152], fill=0, width=3)


def between(s: State) -> Image.Image:
    """Gap: the main view renders it, shown here for the contact sheet.

    Difference vs the mock: 'Free until' gets the big slot and the next block
    is promoted with a countdown, because in a gap the next thing IS the now.
    """
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now_m = _mins(s.now.time())
    nxt = next((b for b in s.blocks if _mins(b.start) > now_m), None)

    draw_header(d, s)
    d.text((M, 108), "NOW", font=font("B", 16), fill=0)
    d.text((M, 134), "Free — no block scheduled", font=font("B", 40), fill=0)
    y = 196
    if nxt:
        gap = _mins(nxt.start) - now_m
        d.text((M, y), f"Next: {nxt.title}"[:36], font=font("B", 30), fill=0)
        bf = font("B", 72)
        mins_txt = f"{gap} min"
        d.text((M, y + 44), mins_txt, font=bf, fill=0)
        nw = d.textlength(mins_txt, font=bf)
        d.text((M + nw + 16, y + 44 + 36), f"until {nxt.start:%H:%M}", font=font("B", 26), fill=0)
        d.text((M + nw + 16, y + 44 + 8), "gap of", font=font("M", 20), fill=0)
        y += 44 + 88
    y = max(y + 6, 176)
    goals_block(d, s, y)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    return to_1bit(img)


def goals_block(d, s: State, y: int) -> int:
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
    for text, ok in s.goals[:3]:
        d.rectangle([M, gy + 4, M + 26, gy + 29], outline=0, width=2)
        label = fit(d, text, gf, inner - 42)
        d.text((M + 40, gy), label, font=gf, fill=0)
        if ok:
            d.line([M + 6, gy + 16, M + 11, gy + 22, M + 22, gy + 8], fill=0, width=3)
            tw = d.textlength(label, font=gf)
            d.line([M + 38, gy + 16, M + 40 + tw, gy + 16], fill=0, width=2)
        gy += 42
    return gy


def evening(s: State) -> Image.Image:
    """After day_end: the day, closed. Done/not-done, no 'you should be...'."""
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    now_m = _mins(s.now.time())
    frame(d, "Day closed", s.now.strftime("%A").upper())

    # goals with done/missed verdicts
    y = 176
    d.text((M, y), "GOALS", font=font("B", 16), fill=0)
    done = sum(1 for _, ok in s.goals if ok)
    d.text((SPLIT - GUTTER - 60, y), f"{done} of {len(s.goals)}", font=font("B", 16), fill=0)
    y += 30
    gf = font("M", 27)
    for text, ok in s.goals[:5]:
        d.rectangle([M, y + 4, M + 26, y + 29], outline=0, width=2)
        label = fit(d, text, gf, SPLIT - GUTTER - M - 42 - 100)
        d.text((M + 40, y), label, font=gf, fill=0)
        if ok:
            d.line([M + 6, y + 16, M + 11, y + 22, M + 22, y + 8], fill=0, width=3)
            tw = d.textlength(label, font=gf)
            d.line([M + 38, y + 16, M + 40 + tw, y + 16], fill=0, width=2)
        else:
            verdict = "carry fwd"
            vw = d.textlength(verdict, font=font("M", 18))
            d.text((SPLIT - GUTTER - 8 - vw, y + 8), verdict, font=font("M", 18), fill=0)
        y += 44

    # blocks tally: hatched day strip in lieu of numbers
    by = y + 16
    d.text((M, by), "TIME", font=font("B", 16), fill=0)
    t0, t1 = _mins(s.day_start), _mins(s.day_end)
    worked = sum(min(_mins(b.end), t1, now_m) - max(_mins(b.start), t0)
                 for b in s.blocks
                 if _mins(b.end) > t0 and _mins(b.start) < min(t1, now_m) and _mins(b.end) > _mins(b.start))
    txt = f"{worked // 60}h{worked % 60:02d} in blocks"
    d.text((M + 64, by + 1), txt, font=font("M", 18), fill=0)

    draw_habits(d, s, H - 56)
    # right column: the day as it actually went, all past
    draw_timeline(d, s)
    return to_1bit(img)


def morning(s: State) -> Image.Image:
    """Before day_start: today's shape, nothing ticking yet."""
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    frame(d, "Day starts " + s.day_start.strftime("%H:%M"), s.now.strftime("%A").upper())
    goals_block(d, s, 176)
    d.line([M, 176 + 3 * 42 + 46, SPLIT - GUTTER, 176 + 3 * 42 + 46], fill=0, width=1)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    return to_1bit(img)


def empty(s: State) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    draw_header(d, s)
    d.text((M, 120), "Nothing planned", font=font("B", 54), fill=0)
    d.text((M, 190), "No goals, no blocks. Enjoy it or add some", font=font("M", 22), fill=0)
    d.text((M, 220), "to data/goals.toml.", font=font("M", 22), fill=0)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    return to_1bit(img)


def alldone(s: State) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    draw_header(d, s)
    d.text((M, 120), "All done", font=font("B", 72), fill=0)
    nxt = next((b for b in s.blocks if _mins(b.start) > s.now.hour * 60), None)
    if nxt:
        d.text((M, 216), fit(d, f"Next: {nxt.start:%H:%M} {nxt.title}", font("M", 24), SPLIT - GUTTER - M),
               font=font("M", 24), fill=0)
    draw_habits(d, s, H - 56)
    draw_timeline(d, s)
    return to_1bit(img)


def error(message: str) -> Image.Image:
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    d.text((M, 60), "CAN'T READ GOALS FILE", font=font("B", 40), fill=0)
    d.line([M, 124, W - M, 124], fill=0, width=2)
    y = 148
    for paragraph in message.split("\n"):
        line = ""
        for word in paragraph.split():
            if d.textlength(f"{line} {word}", font=font("M", 22)) > W - 2 * M:
                d.text((M, y), line, font=font("M", 22), fill=0)
                y += 30
                line = word
            else:
                line = f"{line} {word}".strip()
        d.text((M, y), line, font=font("M", 22), fill=0)
        y += 30
    d.text((M, H - 60), "Fix data/goals.toml — screen returns on its own.", font=font("M", 20), fill=0)
    return to_1bit(img)


if __name__ == "__main__":
    from scenarios import between as between_scenario
    from scenarios import empty_day, evening as evening_scenario, typical, alldone_day

    out = Path(__file__).parent / "a"
    out.mkdir(exist_ok=True)
    renders = [
        ("state_between", between(State(**between_scenario()))),
        ("state_evening", evening(State(**evening_scenario()))),
        ("state_morning", morning(State(**typical("07:20")))),
        ("state_empty", empty(State(**empty_day()))),
        ("state_alldone", alldone(State(**alldone_day()))),
        ("state_error", error('TOMLDecodeError: Expected "=" after a key, found "done = true" '
                              '(line 14, column 12) — check data/goals.toml on the Pi')),
    ]
    for name, img in renders:
        img.save(out / f"{name}.png")
        print(out / f"{name}.png")
