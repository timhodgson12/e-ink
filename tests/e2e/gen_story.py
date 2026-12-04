#!/usr/bin/env python3
"""Regenerate data/story.toml + data/story.wx.json: the touch mockup's sample
dataset (design/touch/js/data.js) as a real goals file, byte-faithful to the
same seeded PRNG, so server renders are comparable with the mockup captures.

    .venv/bin/python tests/e2e/gen_story.py

data/story.wx.json holds the weather the mockup showed; the e2e checks seed it
into data/weather.json (with a fresh `fetched`) so /api/board returns it as-is.
Run the cross-check against node: tests/e2e/gen_story.py --check
"""
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

TODAY = "2026-12-03"
FIRST = "2026-10-26"
LAST = "2026-12-10"

GOAL_POOL = [
    "Write Q1 plan first draft",
    "Review firmware PRs",
    "30 min walk before dinner",
    "Order M3 heat-set inserts",
    "Clear inbox to zero",
    "Read design doc comments",
    "Back up photo library",
    "Sketch enclosure vent idea",
    "Call the bank about cards",
    "Water the plants",
    "Prep standup notes",
    "Tidy the bench and tools",
    "Write weekly summary",
    "Renew domain name",
    "Book dentist appointment",
    "Refactor render cache",
    "Label the parts boxes",
    "Draft talk outline",
]

BLOCK_SETS = {
    "mon": [("08:30", "09:30", "Week planning", False),
            ("10:00", "12:00", "Deep work: backlog", True),
            ("13:00", "14:00", "1:1 with Sam", False),
            ("14:30", "16:30", "Deep work: renderer", True),
            ("17:00", "17:30", "Shutdown ritual", False)],
    "tue": [("09:00", "09:30", "Standup", False),
            ("10:00", "12:00", "Deep work: firmware", True),
            ("13:30", "15:00", "Design review", False),
            ("15:30", "17:00", "Admin + expenses", False)],
    "wed": [("08:30", "09:30", "Plan + inbox", False),
            ("10:00", "11:30", "Deep work: Q1 plan", True),
            ("11:30", "12:00", "Standup", False),
            ("13:00", "15:00", "Deep work: firmware", True),
            ("15:30", "16:30", "Reviews + email", False)],
    "thu": [("08:30", "09:30", "Plan + inbox", False),
            ("10:00", "11:30", "Deep work: Q1 plan", True),
            ("11:30", "12:00", "Standup", False),
            ("13:00", "15:00", "Deep work: firmware", True),
            ("15:30", "16:30", "Reviews + email", False),
            ("17:00", "17:30", "Shutdown ritual", False)],
    "fri": [("09:00", "09:30", "Standup", False),
            ("10:00", "12:00", "Deep work: wrap-up items", True),
            ("14:00", "15:30", "Sprint review", False)],
    "sat": [("10:00", "12:00", "Errands + market", False)],
    "sun": [],
}

FIXED = {
    "2026-12-03": {"goals": [("Write Q1 plan first draft", True),
                             ("Review firmware PRs", False),
                             ("30 min walk before dinner", False),
                             ("Order M3 heat-set inserts", True)],
                   "blocks": "thu"},
    "2026-12-02": {"goals": [("Draft talk outline", True),
                             ("Refactor render cache", False),
                             ("Call the bank about cards", False),
                             ("Tidy the bench and tools", True)],
                   "blocks": "wed"},
    "2026-12-04": {"goals": [("Print stand foot plates", False),
                             ("Write weekly summary", False),
                             ("Book dentist appointment", False)],
                   "blocks": "fri"},
    "2026-12-05": {"goals": [("Market and meal plan", False)], "blocks": "sat"},
    "2026-12-06": {"goals": [], "blocks": "sun"},
    "2026-12-07": {"goals": [("Draft talk outline", False), ("Water the plants", False)],
                   "blocks": "mon"},
    "2026-12-08": {"goals": [("Review firmware PRs", False)], "blocks": "tue"},
    "2026-12-09": {"goals": [("Renew domain name", False), ("Clear inbox to zero", False)],
                   "blocks": "wed"},
    "2026-12-10": {"goals": [("Write Q1 plan first draft", False)], "blocks": "thu"},
}

CONDS = [("Overcast", "cloud"), ("Light rain", "rain"), ("Rain", "rain"),
         ("Cloudy", "part"), ("Showers", "rain"), ("Drizzle", "drizzle")]


def mulberry32(a):
    """Faithful port of the mockup's PRNG (see design/touch/js/data.js).
    All arithmetic uint32; the JS signedness never shows in the final /2**32."""
    a &= 0xFFFFFFFF
    M = 0xFFFFFFFF

    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & M
        t = ((a ^ (a >> 15)) * (a | 1)) & M            # imul(a ^ a>>>15, 1|a)
        t = (((t + (((t ^ (t >> 7)) * (t | 61)) & M)) & M) ^ t) & M
        return ((t ^ (t >> 14)) & M) / 4294967296

    return rnd


def each_date(first, last):
    d = date.fromisoformat(first)
    end = date.fromisoformat(last)
    while d <= end:
        yield d.isoformat()
        d += timedelta(days=1)


def main():
    rnd = mulberry32(20261203)

    def pick(arr):
        return arr[math.floor(rnd() * len(arr))]

    days = {}
    for iso in each_date(FIRST, LAST):
        if iso in FIXED:
            spec = FIXED[iso]
            days[iso] = {"goals": list(spec["goals"]), "blocks": BLOCK_SETS[spec["blocks"]]}
            continue
        dow = date.fromisoformat(iso).weekday()  # Mon=0..Sun=6
        key = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][dow]
        is_past = iso < TODAY
        tmpl = BLOCK_SETS[key]
        if key == "sun":
            if rnd() < 0.5:
                goals = []
            else:
                done = is_past and rnd() < 0.8
                goals = [(pick(GOAL_POOL), done)]
        else:
            n = 2 + math.floor(rnd() * 3)
            used = set()
            goals = []
            for _ in range(n):
                t = pick(GOAL_POOL)
                guard = 0
                while t in used and guard < 8:
                    t = pick(GOAL_POOL)
                    guard += 1
                used.add(t)
                goals.append((t, is_past and rnd() < 0.82 or (not is_past and False)))
        days[iso] = {"goals": goals, "blocks": [tuple(b) for b in tmpl]}

    def habit_done(prob, except_=()):
        out = []
        for iso in each_date(FIRST, LAST):
            if iso in except_:
                continue
            if iso > TODAY:
                continue
            if rnd() < prob:
                out.append(iso)
        return out

    h1 = habit_done(0.9)
    d = date.fromisoformat(TODAY)
    for i in range(1, 11):
        iso = (d - timedelta(days=i)).isoformat()
        if iso not in h1:
            h1.append(iso)
    h1.sort()
    h2 = [x for x in habit_done(0.85, ("2026-12-01", "2026-12-02")) if x <= "2026-11-30"]
    h2.sort()
    h3 = ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"]
    habits = [("Deep work 3h", None, h1), ("Move", None, h2),
              ("Lights out 23:00", "2026-11-29", h3)]
    habits = [(n, s, [x for x in dn if x != TODAY]) for n, s, dn in habits]

    # weather, same formulas as data.js
    hour_tmp = [4, 3.5, 3, 4, 6, 8, 9.5, 10.5, 11.5, 12, 12.5, 12, 11.5, 11, 10.5, 9.5, 8.5, 8]
    hours = []
    for h in range(6, 22):
        i = h - 6
        hours.append({
            "h": f"{h:02d}:00",
            "temp": round(hour_tmp[i] * 10) / 10,
            "precip": max(0, round(55 + 30 * math.sin(i / 2.5) + (rnd() * 14 - 7))),
            "wind": round(8 + 10 * abs(math.sin(i / 3)) + rnd() * 6),
        })
    daily = []
    d = date.fromisoformat(TODAY)
    for i in range(7):
        hi = round(6 + rnd() * 5)
        lo = hi - 4 - round(rnd() * 2)
        c = CONDS[math.floor(rnd() * len(CONDS))]
        dd = d + timedelta(days=i)
        daily.append({"date": dd.isoformat(), "hi": hi, "lo": lo,
                      "cond": c[0], "icon": c[1], "pop": round(20 + rnd() * 70)})
    daily[0] = {"date": TODAY, "hi": 12, "lo": 3, "cond": "Light rain",
                "icon": "rain", "pop": 62}

    # ---- emit goals file ----
    def g(v):
        return "true" if v else "false"

    lines = [
        '# Generated by tests/e2e/gen_story.py — the touch mockup dataset as a real plan.',
        '# Regenerate with: .venv/bin/python tests/e2e/gen_story.py',
        'day_start = "08:00"',
        'day_end = "18:00"',
        "",
    ]
    for name, start, done in habits:
        lines += ["[[habits]]", f'name = "{name}"']
        if start:
            lines.append(f'start = "{start}"')
        lines.append("done = [" + ", ".join(f'"{x}"' for x in done) + "]")
        lines.append("")
    for iso in sorted(days):
        day = days[iso]
        lines.append(f"[days.{iso}]")
        lines.append("goals = [")
        for text, done in day["goals"]:
            done_s = f", done = {g(done)}" if done else ""
            lines.append(f'  {{ text = "{text}"{done_s} }},')
        lines.append("]")
        lines.append("blocks = [")
        for s, e, t, f in day["blocks"]:
            f_s = ", focus = true" if f else ""
            lines.append(f'  {{ start = "{s}", end = "{e}", title = "{t}"{f_s} }},')
        lines.append("]")
        lines.append("")
    (ROOT / "data" / "story.toml").write_text("\n".join(lines))

    # ---- emit the weather the mockup showed (seed for data/weather.json) ----
    wx = {"current": {"temp": 9, "low": 3, "cond": "Light rain", "icon": "rain",
                      "pop": 62, "note": "rain likely from 14:00"},
          "hours": hours, "daily": daily}
    (ROOT / "data" / "story.wx.json").write_text(json.dumps(wx, indent=1) + "\n")
    print(f"wrote data/story.toml ({len(days)} days) and data/story.wx.json")


def _check():
    """Compare python and node PRNG streams + one derived value, from the
    actual data.js — proves the port before we trust the generated story."""
    import subprocess
    js = """
global.window = {};
require(process.argv[1]);
const d = global.window.DATA;
console.log(JSON.stringify({
  mon5: d.days["2026-11-05"].goals,
  tue10: d.days["2026-12-08"].goals,
  hab: d.habits.map(h => [h.name, (h.start||""), h.done.length, h.done.slice(0,3)]),
  daily2: d.weather.daily[2],
  hour10: d.weather.hours[4],
}));
"""
    r = subprocess.run(["node", "-e", js, str(ROOT / "design/touch/js/data.js")],
                       capture_output=True, text=True, check=True)
    want = json.loads(r.stdout)

    rnd = mulberry32(20261203)
    vals = [round(rnd(), 6) for _ in range(8)]
    import subprocess as sp
    r2 = sp.run(["node", "-e", """
function mulberry32(a){return function(){a|=0;a=(a+0x6D2B79F5)|0;let t=Math.imul(a^(a>>>15),1|a);t=(t+Math.imul(t^(t>>>7),61|t))^t;return((t^(t>>>14))>>>0)/4294967296}}
const r=mulberry32(20261203);console.log(JSON.stringify(Array.from({length:8},()=>Number(r().toFixed(6)))))
"""], capture_output=True, text=True, check=True)
    assert vals == json.loads(r2.stdout), (vals, r2.stdout)

    # regenerate and compare with data.js output
    main()
    import tomllib
    raw = tomllib.loads((ROOT / "data" / "story.toml").read_text())

    def day_goals(iso):
        return [{"text": g["text"], "done": g.get("done", False)}
                for g in raw["days"][iso]["goals"]]

    assert day_goals("2026-11-05") == want["mon5"], (day_goals("2026-11-05"), want["mon5"])
    assert day_goals("2026-12-08") == want["tue10"]
    got_hab = [[h["name"], h.get("start", ""), len(h["done"]), h["done"][:3]]
               for h in raw["habits"]]
    assert got_hab == want["hab"], (got_hab, want["hab"])
    wx = json.loads((ROOT / "data" / "story.wx.json").read_text())
    got_day2 = {k: wx["daily"][2][k] for k in ("date", "hi", "lo", "cond", "icon", "pop")}
    assert got_day2 == want["daily2"], (got_day2, want["daily2"])
    assert wx["hours"][4] == want["hour10"], (wx["hours"][4], want["hour10"])
    print("cross-check vs data.js: OK")


if __name__ == "__main__":
    if "--check" in sys.argv:
        _check()
    else:
        main()
