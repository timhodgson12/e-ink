"""Kiosk web UI: the approved dashboard as one local HTML page at 1024x600.

Serves on 127.0.0.1 for Chromium in --kiosk on the panel. Same state machine as
eink.render (shared screen_name), same layout grammar scaled from 800x480:
coordinates x1.28 horizontally / x1.25 vertically, font sizes x1.28. Colour is
used only where it carries meaning: green done-ticks, red error heading.

    python -m eink.web [--port 8080]

Testing overrides on any URL:
    ?at=2026-11-23T10:42   pretend it is this time
    ?data=path/to.toml     goals file, relative to the project root
    ?wx=0                  force the weather dock off (1 = on)

The page polls /fragment just after each minute and swaps the inner HTML, so
the clock and current block advance without a reload.
"""
import argparse
import html
import json
from datetime import datetime, time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import ImageFont

from .render import FONT_DIR, screen_name
from .state import State, Weather, load
from .weather import current as weather_current

ROOT = Path(__file__).resolve().parent.parent

# 800x480 canvas, scaled: x *1.28, y *1.25.
W, H = 1024, 600
M = 46          # outer margin (36 x1.28)
SPLIT = 666     # left content | right timeline (520 x1.28)
GUTTER = 36     # clear of the split rule (28 x1.28)
RIGHT = SPLIT - GUTTER
INNER = RIGHT - M
DOCK_TOP = 520  # 416 x1.25; dock band 520..600

GREEN = "#0e7a3f"   # done ticks only
RED = "#8a1f11"     # error heading only
INK = "#000"

# ── small helpers ─────────────────────────────────────────────────────────────


def esc(s: str) -> str:
    return html.escape(str(s), quote=True)


@lru_cache(maxsize=64)
def pilfont(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / f"Ubuntu-{weight}.ttf"), size)


def textw(text: str, weight: str, size: int) -> float:
    return pilfont(weight, size).getlength(text)


def fit(text: str, weight: str, size: int, max_w: float) -> str:
    """Same truncation rule as render.fit, using the same font metrics."""
    if textw(text, weight, size) <= max_w:
        return text
    while text and textw(text + "…", weight, size) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def div(x: float, y: float, txt: str, fs: int, weight: str = "M", cut: float | None = None,
        right: float | None = None, extra: str = "") -> str:
    """Absolutely positioned text. `right` = right edge (from the left) for right-align;
    `cut` = max width with ellipsis."""
    pos = f"right:{W - right}px" if right is not None else f"left:{round(x, 1)}px"
    cut_css = f"max-width:{round(cut, 1)}px;" if cut else ""
    cls = f"t {weight}"
    return (f'<div class="{cls}" style="{pos};top:{round(y, 1)}px;font-size:{fs}px;'
            f'{cut_css}{extra}">{txt}</div>')


def box(x: float, y: float, w: float, h: float, style: str, cls: str = "", inner: str = "") -> str:
    return (f'<div class="box {cls}" style="left:{round(x, 1)}px;top:{round(y, 1)}px;'
            f'width:{round(w, 1)}px;height:{round(h, 1)}px;{style}">{inner}</div>')


TICK = ('<svg viewBox="0 0 24 24" fill="none"><path d="M4 13.5 10 19.5 21 6.5" '
        'stroke="{c}" stroke-width="4"/></svg>')


def check(y: int, x: float = M + 1) -> str:
    return f'<div class="ck" style="left:{round(x, 1)}px;top:{y}px">{TICK.format(c=GREEN)}</div>'


# ── weather icons, as inline SVG (cf. render._ico_*) ─────────────────────────

def _cloud(cx: float, cy: float, s: float = 1.0) -> str:
    return (f'<circle cx="{cx - 15 * s}" cy="{cy + 1 * s}" r="{8.5 * s}" fill="{INK}" stroke="{INK}" stroke-width="2"/>'
            f'<circle cx="{cx - 1 * s}" cy="{cy - 6 * s}" r="{10 * s}" fill="{INK}" stroke="{INK}" stroke-width="2"/>'
            f'<rect x="{cx - 18 * s}" y="{cy + 1 * s}" width="{29 * s}" height="{8 * s}" fill="{INK}" stroke="{INK}" stroke-width="2"/>'
            f'<rect x="{cx - 18 * s}" y="{cy - 6 * s}" width="{8 * s}" height="{6 * s}" fill="{INK}"/>')


def _sun(cx: float, cy: float, r: float, rays: bool = True) -> str:
    out = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{INK}" stroke-width="2.5"/>'
    if rays:
        pts = [(r + 4, 0), (0, r + 4), (-(r + 4), 0), (0, -(r + 4)),
               (10.3, 10.3), (-10.3, 10.3), (10.3, -10.3), (-10.3, -10.3)]
        for dx, dy in pts:
            x1, y1 = cx + dx * 0.78, cy + dy * 0.78
            x2, y2 = cx + dx * 1.25, cy + dy * 1.25
            out += (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                    f'stroke="{INK}" stroke-width="2.5"/>')
    return out


def icon_svg(kind: str) -> str:
    c = 23  # svg centre
    if kind == "sun":
        body = _sun(c, c, 11.5)
    elif kind == "part":
        body = _sun(c - 10, c - 10, 9, rays=True)
        body += f'<circle cx="{c + 14}" cy="{c + 12}" r="16" fill="#fff"/>'  # plate under the cloud
        body += _cloud(c + 2, c + 2, 1.15)
    elif kind == "cloud":
        body = _cloud(c, c - 2, 1.5)
    elif kind == "rain":
        body = _cloud(c, c - 8, 1.3)
        for dx in (-11, 0, 11):
            body += (f'<line x1="{c + dx}" y1="{c + 7}" x2="{c + dx - 4}" y2="{c + 17}" '
                     f'stroke="{INK}" stroke-width="2.5"/>')
    else:  # drizzle
        body = _cloud(c, c - 8, 1.3)
        for dx in (-12, -3, 6):
            body += (f'<line x1="{c + dx}" y1="{c + 8}" x2="{c + dx - 2}" y2="{c + 13}" '
                     f'stroke="{INK}" stroke-width="2"/>'
                     f'<line x1="{c + dx + 4}" y1="{c + 13}" x2="{c + dx + 3}" y2="{c + 18}" '
                     f'stroke="{INK}" stroke-width="2"/>')
    return f'<svg class="wicon" viewBox="0 0 46 46">{body}</svg>'


# ── shared pieces (cf. render.draw_*) ────────────────────────────────────────

def _header(s: State) -> str:
    clock = s.now.strftime("%H:%M")
    cw = textw(clock, "B", 56)
    return (
        div(M, 27, esc(s.now.strftime("%A").upper()), 33, "B")
        + div(M, 70, esc(s.now.strftime("%-d %B")), 26)
        + div(RIGHT - cw, 32, esc(clock), 56, "B")
        + box(M, 115, RIGHT - M, 4, f"background:{INK}")
    )


def _now(s: State) -> tuple[str, float]:
    """Returns (html, y after the section). cf. render.draw_now."""
    now_m = s.now.hour * 60 + s.now.minute
    cur = next((b for b in s.blocks
                if b.start.hour * 60 + b.start.minute <= now_m < b.end.hour * 60 + b.end.minute), None)
    nxt = next((b for b in s.blocks if b.start.hour * 60 + b.start.minute > now_m), None)
    out = div(M, 135, "NOW", 20, "B")
    if cur is None:
        out += div(M, 167, "Free until " + (nxt.start.strftime("%H:%M") if nxt
                                            else s.day_end.strftime("%H:%M")), 50, "B")
        if nxt:
            out += div(M, 232, esc(fit(f"Next  {nxt.start:%H:%M}  {nxt.title}", "M", 25, INNER)), 25)
        return out, 275
    out += div(M + 72, 133, esc(f"{cur.start:%H:%M}–{cur.end:%H:%M}"), 24)
    size = next((fs for fs in (67, 59, 51, 44)
                 if textw(cur.title, "B", fs) <= INNER), 44)
    out += div(M, 165, esc(fit(cur.title, "B", size, INNER)), size, "B")
    by = 255
    bx1 = RIGHT - 151
    frac = (now_m - (cur.start.hour * 60 + cur.start.minute)) / max(
        1, (cur.end.hour * 60 + cur.end.minute) - (cur.start.hour * 60 + cur.start.minute))
    left = (cur.end.hour * 60 + cur.end.minute) - now_m
    out += box(M, by, bx1 - M, 23, f"border:2.5px solid {INK}")
    out += box(M, by, round((bx1 - M) * frac), 23, f"background:{INK}")
    out += div(bx1 + 18, 251, f"{left} min left", 31, "B")
    if nxt:
        out += div(M, 297, esc(fit(f"Then  {nxt.start:%H:%M}  {nxt.title}", "M", 24, INNER)), 24)
        return out, 332
    return out, 297


def _goals(s: State, y: float, rows: int = 3, pitch: float = 52.5, fs: int = 33,
           label_max: float | None = None, verdicts: bool = False) -> float:
    done = sum(1 for _, ok in s.goals if ok)
    total = len(s.goals)
    cnt = f"{done} of {total} done" if total else "no goals"
    out = div(M, y, "TODAY", 20, "B")
    out += div(0, y + 1, esc(cnt), 20, right=RIGHT)
    out += box(M, y + 30, RIGHT - M, 1.5, f"background:{INK}")
    gy = y + 42.5
    label_max = label_max or INNER - 54
    for text, ok in s.goals[:rows]:
        out += box(M, gy + 5, 33, 32, f"border:2.5px solid {INK}")
        label = esc(fit(text, "M", fs, label_max))
        out += div(M + 51, gy, label, fs, cut=label_max)
        if ok:
            out += check(gy + 8)
            tw = textw(fit(text, "M", fs, label_max), "M", fs)
            out += box(M + 48, gy + 22, tw + 4, 2.5, f"background:{INK}")
        elif verdicts:
            out += div(0, gy + 11, "carry fwd", 23, right=RIGHT - 4)
        gy += pitch
    extra = total - rows
    if extra > 0:
        out += div(0, y + 27, f"+{extra} more", 20, right=RIGHT)
    return out, gy


def _habits(s: State, y: float = 530) -> str:
    out = box(M, y - 18, RIGHT - M, 1.5, f"background:{INK}")
    col = INNER // max(1, len(s.habits))
    for i, (name, week) in enumerate(s.habits):
        x0 = M + i * col
        out += div(x0, y, esc(fit(name.upper(), "B", 18, col - 18)), 18, "B", cut=col - 18)
        for j, v in enumerate(week):
            cx, cy = x0 + 11 + j * 26, y + 45
            if v is True:
                out += box(cx - 8, cy - 8, 16, 16, f"background:{INK};border-radius:50%", "dot")
            elif v is False:
                out += (box(cx - 8, cy - 8, 16, 16, f"border:1.5px solid {INK};border-radius:50%", "dot")
                        + box(cx - 4, cy - 1, 8, 2, f"background:{INK}"))
            else:
                out += box(cx - 3, cy - 3, 6, 6, f"background:{INK};border-radius:50%", "dot")
            if j == s.now.weekday():
                out += box(cx - 9, cy + 14, 18, 2.5, f"background:{INK}")
    return out


def _timeline(s: State, bottom: float = 568) -> str:
    out = box(SPLIT, 0, 4, H, f"background:{INK}")
    tx0, tx1 = SPLIT + 74, W - M
    ty0 = 32
    t0 = s.day_start.hour * 60 + s.day_start.minute
    t1 = s.day_end.hour * 60 + s.day_end.minute
    now_m = s.now.hour * 60 + s.now.minute

    def ypos(m: int) -> float:
        m = min(max(m, t0), t1)
        return ty0 + round((m - t0) / max(1, t1 - t0) * (bottom - ty0))

    for h in range(s.day_start.hour, s.day_end.hour + 1):
        yy = ypos(h * 60)
        out += div(SPLIT + 15, yy - 14, f"{h:02d}", 19)
        out += box(tx0, yy, tx1 - tx0, 1.5, "background:repeating-linear-gradient(90deg,"
                   f"{INK} 0 2px,transparent 2px 9px)")

    for b in s.blocks:
        b0, b1 = b.start.hour * 60 + b.start.minute, b.end.hour * 60 + b.end.minute
        if b1 <= t0 or b0 >= t1 or b1 <= b0:
            continue
        y0, y1 = ypos(b0) + 2.5, ypos(b1) - 2.5
        past, cur = b1 <= now_m, b0 <= now_m < b1
        short = y1 - y0 < 33
        fs = 18 if short else 20
        ly = y0 + ((y1 - y0 - 20) / 2 if short else 6)
        label = esc(fit(b.title, "M", fs, tx1 - tx0 - 20))
        if cur:
            out += box(tx0, y0, tx1 - tx0, y1 - y0, f"border:5px solid {INK}")
            if b.focus and y1 - y0 >= 30:
                out += box(tx0 + 6, y0 + 5, tx1 - tx0 - 12, y1 - y0 - 10,
                           f"background:{INK}", inner="")
                out += box(tx0 + 18, ly, tx1 - tx0 - 36, 22,
                           f"color:#fff;font-size:19px", inner=label)
            else:
                out += box(tx0 + 15, ly, tx1 - tx0 - 30, 24, inner=label,
                           style=f"font-size:{fs}px;color:{INK}")
        elif past:
            out += box(tx0, y0, tx1 - tx0, y1 - y0, f"border:1.5px solid {INK};"
                       "background:repeating-linear-gradient(45deg,"
                       f"{INK} 0 1.5px,transparent 1.5px 8px)")
            tw = textw(fit(b.title, "M", fs, tx1 - tx0 - 20), "M", fs)
            out += box(tx0 + 5, y0 + 4, tw + 14, min(30, y1 - y0 - 8), "background:#fff",
                       inner=f'<span style="font-size:{fs}px">{label}</span>')
        else:
            out += box(tx0, y0, tx1 - tx0, y1 - y0, f"border:2.5px solid {INK}")
            out += box(tx0 + 10, ly, tx1 - tx0 - 20, 24, inner=label,
                       style=f"font-size:{fs}px;color:{INK}")

    if t0 <= now_m <= t1:  # now marker
        yn = ypos(now_m)
        tx, tip = SPLIT + 48, SPLIT + 85
        out += (f'<div class="arrow" style="top:{yn - 10}px;left:{tx}px;border-width:10px 0 10px 18px;'
                f'border-color:transparent transparent transparent {INK}"></div>')
        out += box(tip, yn - 2, tx1 + 8 - tip, 9,
                   "background:linear-gradient(to bottom,#fff 0 2px,"
                   f"{INK} 2px 6px,#fff 6px 9px)")
    return out


def _dock(wx: Weather) -> str:
    x0 = SPLIT + 5
    out = box(SPLIT, DOCK_TOP + 5, W - M - SPLIT, 3, f"background:{INK}")
    out += f'<div class="wicon" style="left:{x0}px;top:{DOCK_TOP + 11}px">{icon_svg(wx.icon)}</div>'
    tx = x0 + 66
    temp = f"{wx.hi}° / {wx.lo}°"
    out += div(tx, DOCK_TOP + 16, esc(temp), 38, "B")
    tx += textw("888° / 888°", "B", 38) + 8
    rain = f"rain {wx.rain}%" if wx.rain else "dry"
    out += div(tx, DOCK_TOP + 33, esc(rain), 24)
    if wx.note:
        out += div(x0 + 2, DOCK_TOP + 57,
               esc(fit(wx.note, "M", 20, W - M - x0 - 6)), 20, cut=W - M - x0 - 6)
    return out


# ── screens (cf. render._render_*) ───────────────────────────────────────────

def _scr_day(s: State, wx: Weather | None) -> str:
    out, y = _now(s)
    y = max(y + 8, 328)
    g, _ = _goals(s, y)
    out += g + _habits(s)
    out += _timeline(s, 510 if wx else 568)
    if wx:
        out += _dock(wx)
    return _header(s) + out


def _scr_between(s: State, wx: Weather | None = None) -> str:
    now_m = s.now.hour * 60 + s.now.minute
    nxt = next((b for b in s.blocks if b.start.hour * 60 + b.start.minute > now_m), None)
    out = (div(M, 135, "NOW", 20, "B")
           + div(M, 167, "Free — no block scheduled", 50, "B"))
    y = 245
    if nxt:
        gap = (nxt.start.hour * 60 + nxt.start.minute) - now_m
        title = esc(fit(f"Next: {nxt.title}", "B", 38, INNER))[:36 * 4]
        out += div(M, y, title, 38, "B", cut=INNER)
        mins_txt = f"{gap} min"
        out += div(M, y + 55, esc(mins_txt), 90, "B")
        nw = textw(mins_txt, "B", 90)
        out += div(M + nw + 20, y + 65, "gap of", 25)
        out += div(M + nw + 20, y + 100, f"until {nxt.start:%H:%M}", 33, "B")
        y += 165
    y += 8
    g, _ = _goals(s, y)
    out += g + _habits(s) + _timeline(s)
    return _header(s) + out


def _frame(title: str, sub: str) -> str:
    return (div(M, 27, esc(sub), 33, "B")
            + div(M, 80, esc(title), 82, "B")
            + box(M, 190, RIGHT - M, 4, f"background:{INK}"))


def _scr_evening(s: State, wx: Weather | None = None) -> str:
    now_m = s.now.hour * 60 + s.now.minute
    out = _frame("Day closed", s.now.strftime("%A").upper())
    y = 220
    done = sum(1 for _, ok in s.goals if ok)
    out += div(M, y, "GOALS", 20, "B")
    out += div(RIGHT - 77, y, f"{done} of {len(s.goals)}", 20, "B")
    y += 38
    for text, ok in s.goals[:5]:
        out += box(M, y + 5, 33, 32, f"border:2.5px solid {INK}")
        shown = esc(fit(text, "M", 34, RIGHT - M - 54 - 128))
        out += div(M + 51, y, shown, 34, cut=RIGHT - M - 54 - 128)
        if ok:
            out += check(y + 8)
            tw = textw(fit(text, "M", 34, RIGHT - M - 54 - 128), "M", 34)
            out += box(M + 48, y + 22, tw + 4, 2.5, f"background:{INK}")
        else:
            out += div(0, y + 11, "carry fwd", 23, right=RIGHT - 6)
        y += 55
    by = y + 20
    out += div(M, by, "TIME", 20, "B")
    t0 = s.day_start.hour * 60 + s.day_start.minute
    t1 = s.day_end.hour * 60 + s.day_end.minute
    def mins(t: time) -> int:
        return t.hour * 60 + t.minute

    worked = sum(min(mins(b.end), t1, now_m) - max(mins(b.start), t0)
                 for b in s.blocks
                 if mins(b.end) > t0 and mins(b.start) < min(t1, now_m)
                 and mins(b.end) > mins(b.start))
    out += div(M + 82, by + 1, f"{worked // 60}h{worked % 60:02d} in blocks", 23)
    out += _habits(s) + _timeline(s)
    return out


def _scr_morning(s: State, wx: Weather | None = None) -> str:
    out = _frame("Day starts " + s.day_start.strftime("%H:%M"), s.now.strftime("%A").upper())
    g, _ = _goals(s, 220)
    out += g
    out += box(M, 435, RIGHT - M, 1.5, f"background:{INK}")
    out += _habits(s) + _timeline(s)
    return out


def _scr_empty(s: State, wx: Weather | None = None) -> str:
    return (_header(s)
            + div(M, 150, "Nothing planned", 69, "B")
            + div(M, 237, "No goals, no blocks. Enjoy it or add some", 28)
            + div(M, 275, "to data/goals.toml.", 28)
            + _habits(s) + _timeline(s))


def _scr_alldone(s: State, wx: Weather | None = None) -> str:
    out = _header(s)
    out += div(M, 150, "All done", 92, "B")
    nxt = next((b for b in s.blocks
                if b.start.hour * 60 + b.start.minute > s.now.hour * 60 + s.now.minute), None)
    if nxt:
        out += div(M, 270, esc(fit(f"Next: {nxt.start:%H:%M} {nxt.title}", "M", 30, INNER)), 30)
    return out + _habits(s) + _timeline(s)


def _scr_error(message: str) -> str:
    out = div(M, 75, "CAN'T READ GOALS FILE", 51, "B", extra=f"color:{RED}")
    out += box(M, 155, W - 2 * M, 3, f"background:{INK}")
    y = 185
    fs, pitch = 28, 37
    for paragraph in message.split("\n"):
        line = ""
        for word in paragraph.split():
            if textw(f"{line} {word}", "M", fs) > W - 2 * M:
                out += div(M, y, esc(line), fs)
                y += pitch
                line = word
            else:
                line = f"{line} {word}".strip()
        out += div(M, y, esc(line), fs)
        y += pitch
    out += div(M, H - 75, "Fix data/goals.toml — screen returns on its own.", 25)
    return out


SCREENS = {
    "day": _scr_day,
    "between": _scr_between,
    "morning": _scr_morning,
    "evening": _scr_evening,
    "empty": _scr_empty,
    "alldone": _scr_alldone,
}


def fragment(s: State, wx: Weather | None, err: str | None = None) -> str:
    """Inner HTML of #app for the given moment."""
    if err is not None:
        return _scr_error(err)
    return SCREENS[screen_name(s)](s, wx)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Today</title>
<style>
@font-face{{font-family:U;src:url(/font/B.ttf);font-weight:700}}
@font-face{{font-family:U;src:url(/font/M.ttf);font-weight:500}}
@font-face{{font-family:U;src:url(/font/R.ttf);font-weight:400}}
html,body{{margin:0;width:1024px;height:600px;overflow:hidden;background:#fff}}
#app{{position:relative;width:1024px;height:600px;overflow:hidden;background:#fff;
  font-family:U,sans-serif;color:{ink};-webkit-font-smoothing:antialiased}}
#app div{{position:absolute;white-space:nowrap;line-height:1.15}}
.t{{overflow:hidden;text-overflow:ellipsis}}
.t.B{{font-weight:700}}.t.M{{font-weight:500}}
.box{{box-sizing:border-box}}
.ck svg{{width:30px;height:30px;display:block}}
.wicon{{position:absolute;width:46px;height:46px}}
.arrow{{width:0;height:0;border-style:solid;position:absolute}}
</style></head><body><div id="app">{body}</div>
<script>
const q=location.search;
let busy=false;
function refresh(){{
  if(busy)return;busy=true;
  fetch("/fragment"+q).then(r=>r.text()).then(t=>{{
    document.getElementById("app").innerHTML=t;busy=false;
  }}).catch(()=>{{busy=false;}});
}}
(function tick(){{
  const delay=61200-(Date.now()%60000);
  setTimeout(()=>{{refresh();tick();}},delay);
}})();
</script></body></html>"""


def render_page(body: str) -> str:
    return PAGE.format(body=body, ink=INK)


# ── HTTP ──────────────────────────────────────────────────────────────────────

def build_state(qs: dict) -> tuple[State | None, Weather | None, str | None]:
    """State+weather for this request; (None, None, error_html) on data trouble."""
    now = None
    if "at" in qs:
        try:
            now = datetime.fromisoformat(qs["at"])
        except ValueError as e:
            return None, None, f"ValueError: bad ?at time ({e})"
    data = ROOT / qs["data"] if "data" in qs else ROOT / "data" / "goals.toml"
    try:
        s = load(data, now)
    except Exception as e:  # bad TOML, missing file: show it on the panel
        return None, None, f"{type(e).__name__}: {e}"
    wx: Weather | None
    if qs.get("wx") == "0":
        wx = None
    elif qs.get("wx") == "1":
        wx = weather_current() or Weather("sun", 0, 0, 0)
    else:
        try:
            wx = weather_current()
        except Exception:  # never let weather trouble blank the screen
            wx = None
    return s, wx, None


class Handler(BaseHTTPRequestHandler):
    server: "Server"

    def do_GET(self) -> None:  # noqa: N802 (stdlib signature)
        url = urlparse(self.path)
        if url.path == "/health":
            return self._send("ok", "text/plain")
        if url.path.startswith("/font/") and url.path.endswith(".ttf"):
            name = Path(url.path).name
            if name in ("Ubuntu-B.ttf", "Ubuntu-M.ttf", "Ubuntu-R.ttf"):
                return self._send((FONT_DIR / name).read_bytes(),
                                  "font/ttf", cache="max-age=86400")
            return self._send("not found", "text/plain", 404)
        qs = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path not in ("", "/", "/fragment", "/index.html"):
            return self._send("not found", "text/plain", 404)
        s, wx, err = build_state(qs)
        body = fragment(s, wx, err) if err or s else ""
        if url.path == "/fragment":
            return self._send(body, "text/html; charset=utf-8", no_cache=True)
        return self._send(render_page(body), "text/html; charset=utf-8", no_cache=True)

    def _send(self, body: str | bytes, ctype: str, status: int = 200,
              no_cache: bool = False, cache: str = "") -> None:
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache" if no_cache else (cache or "no-cache"))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:  # keep the journal calm
        if args and isinstance(args[1], int) and args[1] >= 400:
            super().log_message(fmt, *args)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    Server((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
