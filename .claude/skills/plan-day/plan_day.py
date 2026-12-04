#!/usr/bin/env python3
"""Helper for the plan-day skill: pull, show, set, push one day of goals.toml.

The Pi's copy is the source of truth. Everything happens on a working copy in
WORK (default ~/.cache/plan-day), so the repo's data/goals.toml is never touched.

    plan_day.py pull                 fetch goals.toml + the board's merged view
    plan_day.py show [DATE]          what is planned / still open (DATE default: tomorrow)
    plan_day.py set DATE < day.json  replace [days.DATE], validate, print the diff
    plan_day.py push DATE            copy the working copy to the Pi, verify on the board

day.json: {"goals": [{"text": "...", "done": false}], "blocks":
           [{"start": "09:00", "end": "10:30", "title": "...", "focus": true}]}

Stdlib only; needs Python >= 3.11 (tomllib). Run from anywhere inside the repo.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import tomllib
from datetime import date, datetime, time, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
from eink import state as eink_state  # noqa: E402  (the app's own loader)

HOST = os.environ.get("PLAN_DAY_HOST", "kiosk@goalboard")
REMOTE = "goalboard/data/goals.toml"  # relative to the kiosk user's home
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=10",
       "-i", str(Path.home() / ".ssh/id_ed25519"), HOST]
WORK = Path(os.environ.get("PLAN_DAY_WORK", Path.home() / ".cache/plan-day"))
TOML, ORIG, BOARD = WORK / "goals.toml", WORK / "goals.toml.orig", WORK / "board.json"

GOAL_MAX = 40   # one line in the wrap-up pick list; day view clamps at two lines
TITLE_MAX = 28  # timeline block titles are one line, ellipsised


def die(msg: str) -> None:
    sys.exit(f"plan-day: {msg}")


def ssh(cmd: str, stdin: bytes | None = None) -> bytes:
    r = subprocess.run(SSH + [cmd], input=stdin, capture_output=True, timeout=40)
    if r.returncode:
        die(f"ssh {HOST} failed ({r.returncode}): {r.stderr.decode().strip()}")
    return r.stdout


def need_pull() -> None:
    if not TOML.exists() or not ORIG.exists():
        die("no working copy; run `pull` first")


# ---------- pull / show ----------

def pull(_args) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    data = ssh(f"cat {REMOTE}")
    TOML.write_bytes(data)
    ORIG.write_bytes(data)
    BOARD.write_bytes(ssh("curl -sf --max-time 10 http://127.0.0.1:8080/api/board || echo '{}'"))
    print(f"pulled {HOST}:{REMOTE} -> {TOML} ({len(data)} bytes)")


def _fmt_day(day: dict) -> list[str]:
    out = []
    for i, g in enumerate(day.get("goals", []), 1):
        mark = "x" if g.get("done") else " "
        tag = "  (carried in on the board)" if g.get("added") else ""
        out.append(f"  {i}. [{mark}] {g['text']}{tag}")
    for b in day.get("blocks", []):
        s, e = b.get("start", b.get("s")), b.get("end", b.get("e"))
        t, f = b.get("title", b.get("t")), b.get("focus", b.get("f"))
        out.append(f"  {s}-{e}  {t}{'  [focus]' if f else ''}")
    return out or ["  (nothing)"]


def show(args) -> None:
    need_pull()
    raw = tomllib.loads(TOML.read_text())
    try:
        board = json.loads(BOARD.read_text())
    except (OSError, ValueError):
        board = {}
    today = date.fromisoformat(board["TODAY"]) if board.get("TODAY") else date.today()
    target = date.fromisoformat(args.date) if args.date else today + timedelta(days=1)
    iso = target.isoformat()
    print(f"today {today}   target {iso} ({target:%A})   "
          f"day {raw.get('day_start', '08:00')}-{raw.get('day_end', '18:00')}")
    if not board.get("days"):
        print("! board API gave nothing (server down or goals.toml unreadable): "
              "completion below is from goals.toml only")
    if board.get("error"):
        print(f"! the board currently shows an error: {board['error']}")

    print(f"\nPlanned for {iso} in goals.toml:")
    print("\n".join(_fmt_day(raw.get("days", {}).get(iso, {}))))
    bday = board.get("days", {}).get(iso, {})
    if bday.get("picks"):
        state = "confirmed" if bday.get("confirmed") else "not confirmed"
        print(f"Top-3 picked on the board ({state}): " + " | ".join(bday["picks"]))
    extra = [g for g in bday.get("goals", []) if g.get("added")]
    if extra:
        print("Carried in on the board (state file, not in goals.toml): "
              + " | ".join(g["text"] for g in extra))

    print("\nStill open (carry-over candidates):")
    planned = {g["text"] for g in raw.get("days", {}).get(iso, {}).get("goals", [])}
    any_open = False
    for d in (today, today - timedelta(days=1)):
        if d >= target:
            continue
        day = board.get("days", {}).get(d.isoformat()) or raw.get("days", {}).get(d.isoformat(), {})
        for g in day.get("goals", []):
            if not g.get("done") and g["text"] not in planned:
                any_open = True
                print(f"  {d} ({d:%a})  {g['text']}")
    if not any_open:
        print("  (none)")

    print("\nHabits: " + (", ".join(h["name"] for h in raw.get("habits", [])) or "(none)"))


# ---------- set ----------

def _q(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)  # a JSON string is a valid TOML basic string


def render_day(iso: str, day: dict) -> str:
    goals = [f"  {{ text = {_q(g['text'])}{', done = true' if g.get('done') else ''} }},"
             for g in day["goals"]]
    blocks = [f"  {{ start = {_q(b['start'])}, end = {_q(b['end'])}, title = {_q(b['title'])}"
              f"{', focus = true' if b.get('focus') else ''} }},"
              for b in day["blocks"]]

    def arr(key: str, rows: list[str]) -> list[str]:
        return [f"{key} = [", *rows, "]"] if rows else [f"{key} = []"]

    return "\n".join([f"[days.{iso}]", *arr("goals", goals), *arr("blocks", blocks)]) + "\n"


def splice(text: str, iso: str, table: str) -> str:
    """Replace the [days.ISO] table (header to the next table header or EOF),
    or append it. Everything outside that span is kept byte for byte."""
    lines = text.splitlines(keepends=True)
    head = re.compile(r"^\s*\[\s*days\s*\.\s*[\"']?" + re.escape(iso) + r"[\"']?\s*\]")
    start = next((i for i, ln in enumerate(lines) if head.match(ln)), None)
    if start is None:
        body = text if text.endswith("\n") or not text else text + "\n"
        return body + ("\n" if body.strip() else "") + table
    end = next((i for i in range(start + 1, len(lines)) if _is_header(lines, i)), len(lines))
    # keep comment/blank lines that lead into the next table with that table
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith("#")):
        end -= 1
    tail = lines[end:]
    return "".join(lines[:start]) + table + ("\n" if tail and tail[0].strip() else "") + "".join(tail)


def _is_header(lines: list[str], i: int) -> bool:
    """True for a table header line, false for a line of a multi-line array
    that happens to start with '[' (e.g. nested arrays)."""
    return bool(re.match(r"^\s*\[\[?\s*[A-Za-z0-9_\"'.\- ]+\s*\]\]?\s*(#.*)?$", lines[i]))


def check_day(day: dict, raw: dict) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    if not isinstance(day, dict) or not isinstance(day.get("goals", []), list) \
            or not isinstance(day.get("blocks", []), list):
        return ["day.json must be {goals: [...], blocks: [...]}"], []
    day.setdefault("goals", [])
    day.setdefault("blocks", [])
    seen = set()
    for g in day["goals"]:
        t = g.get("text") if isinstance(g, dict) else None
        if not isinstance(t, str) or not t.strip():
            errs.append(f"goal without text: {g!r}")
            continue
        if t in seen:
            errs.append(f"duplicate goal text (the board keys ticks by text): {t!r}")
        seen.add(t)
        if len(t) > GOAL_MAX:
            warns.append(f"goal is {len(t)} chars (> {GOAL_MAX}), will be cut on the board: {t!r}")
    lo = time.fromisoformat(raw.get("day_start", "08:00"))
    hi = time.fromisoformat(raw.get("day_end", "18:00"))
    spans = []
    for b in day["blocks"]:
        try:
            s, e = time.fromisoformat(b["start"]), time.fromisoformat(b["end"])
            title = b["title"]
        except (KeyError, TypeError, ValueError) as ex:
            errs.append(f"bad block {b!r}: {ex}")
            continue
        if not re.fullmatch(r"\d\d:\d\d", b["start"]) or not re.fullmatch(r"\d\d:\d\d", b["end"]):
            errs.append(f"block times must be HH:MM: {b['start']}-{b['end']}")
        if s >= e:
            errs.append(f"block ends before it starts: {b['start']}-{b['end']} {title}")
        if s < lo or e > hi:
            errs.append(f"block outside day {lo:%H:%M}-{hi:%H:%M}: {b['start']}-{b['end']} {title}")
        if len(title) > TITLE_MAX:
            warns.append(f"block title is {len(title)} chars (> {TITLE_MAX}), will be cut: {title!r}")
        spans.append((s, e, title))
    spans.sort()
    for (s1, e1, t1), (s2, e2, t2) in zip(spans, spans[1:]):
        if s2 < e1:
            warns.append(f"OVERLAP: {t1!r} {s1:%H:%M}-{e1:%H:%M} and {t2!r} {s2:%H:%M}-{e2:%H:%M}")
    day["blocks"].sort(key=lambda b: b.get("start", ""))
    return errs, warns


def validate_file(path: Path, iso: str, want: dict | None = None) -> None:
    """The app's loader must accept the file and return exactly the day we wrote."""
    st = eink_state.load(path, now=datetime.fromisoformat(iso + "T09:00"))
    if want is not None:
        got_goals = [(t, d) for t, d in st.goals]
        exp_goals = [(g["text"], bool(g.get("done"))) for g in want["goals"]]
        got_blocks = [(f"{b.start:%H:%M}", f"{b.end:%H:%M}", b.title, b.focus) for b in st.blocks]
        exp_blocks = [(b["start"], b["end"], b["title"], bool(b.get("focus"))) for b in want["blocks"]]
        if got_goals != exp_goals or got_blocks != exp_blocks:
            raise ValueError("loader read back something different from what was written")


def set_day(args) -> None:
    need_pull()
    iso = date.fromisoformat(args.date).isoformat()
    try:
        day = json.load(sys.stdin)
    except ValueError as e:
        die(f"stdin is not JSON: {e}")
    before = TOML.read_text()
    raw = tomllib.loads(before)
    errs, warns = check_day(day, raw)
    if errs:
        die("not written:\n  " + "\n  ".join(errs))
    after = splice(before, iso, render_day(iso, day))
    tmp = TOML.with_suffix(".toml.new")
    tmp.write_text(after)
    try:
        new_raw = tomllib.loads(after)
        old_days = {k: v for k, v in raw.get("days", {}).items() if k != iso}
        new_days = {k: v for k, v in new_raw.get("days", {}).items() if k != iso}
        if old_days != new_days or {k: v for k, v in raw.items() if k != "days"} != \
                {k: v for k, v in new_raw.items() if k != "days"}:
            raise ValueError("edit would change something outside the target day")
        validate_file(tmp, iso, day)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        die(f"not written, working copy unchanged: {type(e).__name__}: {e}")
    os.replace(tmp, TOML)
    diff = difflib.unified_diff(ORIG.read_text().splitlines(), after.splitlines(),
                                "goals.toml (on the Pi)", "goals.toml (new)", lineterm="")
    print("\n".join(diff) or "(no change)")
    for w in warns:
        print(f"WARNING {w}")
    print(f"\nvalid: eink.state.load accepts it; {len(day['goals'])} goals, "
          f"{len(day['blocks'])} blocks for {iso}. Not on the Pi yet.")


# ---------- push ----------

def push(args) -> None:
    need_pull()
    iso = date.fromisoformat(args.date).isoformat()
    validate_file(TOML, iso)
    new = TOML.read_bytes()
    if new == ORIG.read_bytes():
        print("nothing to push: working copy equals the Pi's copy")
        return
    if ssh(f"cat {REMOTE}") != ORIG.read_bytes():
        die("the Pi's goals.toml changed since `pull`; pull again and redo the edit")
    # temp file + rename: the board re-reads every minute and must never see half a file
    ssh(f"cat > {REMOTE}.new && cp -p {REMOTE} {REMOTE}.bak && mv {REMOTE}.new {REMOTE}", stdin=new)
    if ssh(f"cat {REMOTE}") != new:
        die("read-back differs from what was sent; previous version is goals.toml.bak on the Pi")
    ORIG.write_bytes(new)
    board = json.loads(ssh("curl -sf --max-time 10 http://127.0.0.1:8080/api/board || echo '{}'"))
    if board.get("error"):
        die(f"pushed, but the board reports: {board['error']} "
            f"(restore with: mv {REMOTE}.bak {REMOTE} on the Pi)")
    day = board.get("days", {}).get(iso)
    print(f"pushed to {HOST}:{REMOTE} (previous version kept as goals.toml.bak)")
    if day is None:
        print(f"board is healthy; {iso} is outside the window it serves (today + 7 days)")
    else:
        print(f"board now serves {iso}:")
        print("\n".join(_fmt_day(day)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pull").set_defaults(fn=pull)
    p = sub.add_parser("show")
    p.add_argument("date", nargs="?")
    p.set_defaults(fn=show)
    p = sub.add_parser("set")
    p.add_argument("date")
    p.set_defaults(fn=set_day)
    p = sub.add_parser("push")
    p.add_argument("date")
    p.set_defaults(fn=push)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
