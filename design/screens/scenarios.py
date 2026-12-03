"""Realistic + awkward scenarios for design mockups. Design-only; not imported by eink/."""
from datetime import date, datetime, time, timedelta

from eink.state import Block

MONDAY = datetime(2026, 11, 23, 10, 42)  # mid-morning, mid-block
DAY = date(2026, 11, 23)


def dt(hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(DAY, time(h, m))


def t(hhmm: str) -> time:
    return time.fromisoformat(hhmm)


# ── Typical day (derived from data/goals.example.toml) ────────────────────────
def typical(minute_of_day="10:42") -> dict:
    return dict(
        now=dt(minute_of_day),
        goals=[
            ("Ship enclosure v1 to the printer", True),
            ("Write Q1 plan first draft", False),
            ("30 min walk before dinner", False),
        ],
        blocks=[
            Block(time(8, 30), time(9, 30), "Plan + inbox"),
            Block(time(10, 0), time(11, 30), "Deep work: Q1 plan", focus=True),
            Block(time(11, 30), time(12, 0), "Standup"),
            Block(time(13, 0), time(15, 0), "Deep work: firmware", focus=True),
            Block(time(15, 30), time(16, 30), "Reviews + email"),
            Block(time(17, 0), time(17, 30), "Shutdown ritual"),
        ],
        habits=[
            ("Deep work 3h", [True, False, None, None, None, None, None]),
            ("Move", [False, None, None, None, None, None, None]),
            ("Lights out 23:00", [True, None, None, None, None, None, None]),
        ],
    )


# ── Awkward: long titles, a 15-minute block, five goals, overlapping blocks ──
def awkward() -> dict:
    return dict(
        now=dt("10:05"),
        goals=[
            ("A goal whose title is far too long to fit on one line of the panel", False),
            ("Refactor the firmware scheduler state machine", True),
            ("Book the dentist", False),
            ("Reply to Anne re: stand props", False),
            ("Order M2 screws and foam tape", False),
        ],
        blocks=[
            Block(time(6, 30), time(9, 0), "Starts before the window: admin sweep"),
            Block(time(9, 15), time(9, 30), "Quick triage"),
            Block(time(10, 0), time(10, 15), "Tiny", focus=True),
            Block(time(10, 0), time(12, 30), "Deep work: a block title that is much too long for any column", True),
            Block(time(11, 0), time(11, 45), "Overlapping: 1:1 with Anne", False),
            Block(time(17, 0), time(21, 0), "Runs past the window: printer time", focus=True),
        ],
        habits=[
            ("A habit with a rather long name", [True, False, None, None, None, None, None]),
            ("Move", [None] * 7),
            ("Lights out 23:00", [False] + [None] * 6),
        ],
    )


# ── Between blocks: gap in the middle of the day ─────────────────────────────
def between() -> dict:
    d = typical("12:20")
    return d


# ── Evening: after day_end ───────────────────────────────────────────────────
def evening() -> dict:
    d = typical("19:05")
    d["goals"] = [
        ("Ship enclosure v1 to the printer", True),
        ("Write Q1 plan first draft", True),
        ("30 min walk before dinner", False),
    ]
    return d


# ── Empty day: no goals, no blocks ───────────────────────────────────────────
def empty_day() -> dict:
    return dict(
        now=datetime(2026, 11, 26, 9, 0),
        goals=[],
        blocks=[],
        habits=[
            ("Deep work 3h", [True, True, False, None, None, None, None]),
            ("Move", [False, True, None, None, None, None, None]),
            ("Lights out 23:00", [True, True, None, None, None, None, None]),
        ],
    )


# ── All goals done, day still going ──────────────────────────────────────────
def alldone_day() -> dict:
    d = typical("16:10")
    d["goals"] = [(text, True) for text, _ in d["goals"]]
    return d
