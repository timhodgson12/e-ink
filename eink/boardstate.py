"""Persistent kiosk state, merged with goals.toml at serve time.

goals.toml stays Tim's hand-edited plan and is never written by the app. Everything
the kiosk user records — per-day goal completion, habit ticks, carry decisions,
wrap-up picks — goes to a JSON state file next to it (`goals.state.json`), written
atomically (temp file + rename). The merged view of plan + state is what the API
returns.

Past days must stay readable even after their `[days.X]` table is edited or
removed from goals.toml, so each day's plan is snapshotted into the state file
when first served (refreshed while the day is current; frozen once past).

The state file grows by about a kilobyte a day and is never pruned. It is only
rewritten when something in it changed: the page polls every minute, and an
unconditional save would be 1,400 SD-card writes a day for nothing.
"""
import json
import os
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

VERSION = 1


def state_path_for(goals_path: str | Path) -> Path:
    """goals.toml -> goals.state.json, right next to it."""
    p = Path(goals_path)
    return p.with_name(p.stem + ".state.json")


def atomic_write_json(path: Path, data: dict) -> None:
    """Write via temp file + rename in the same directory: a crash mid-write
    leaves the old file intact, never a truncated one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Store:
    """Loads, caches and saves one state file. All instances share one lock: the
    kiosk may serve reads and writes from several threads at once, and the
    read-modify-write cycles must not interleave."""

    _lock = threading.Lock()

    def __init__(self, path: Path):
        self.path = Path(path)
        self._cache: dict | None = None
        self.dirty = False  # set by whoever changes the loaded state outside a mutation

    @property
    def lock(self):
        return Store._lock

    def load(self) -> dict:
        if self._cache is None:
            try:
                st = json.loads(self.path.read_text())
                if not isinstance(st, dict) or st.get("version") != VERSION:
                    raise ValueError("bad state file")
            except FileNotFoundError:
                st = {"version": VERSION, "days": {}, "habits": {}, "carry": {}, "wrap": {}}
            except (OSError, ValueError):
                # corrupt: start fresh (a bad state file must never take the
                # board down) but keep the old bytes aside, since the next save
                # would otherwise overwrite the only copy of the history
                try:
                    os.replace(self.path, self.path.with_name(self.path.name + ".corrupt"))
                except OSError:
                    pass
                st = {"version": VERSION, "days": {}, "habits": {}, "carry": {}, "wrap": {}}
            st.setdefault("days", {})
            st.setdefault("habits", {})
            st.setdefault("carry", {})
            st.setdefault("wrap", {})
            self._cache = st
        return self._cache

    def save(self) -> None:
        if self._cache is not None:
            atomic_write_json(self.path, self._cache)
            self.dirty = False

    # -- mutation helpers (call within `lock`) --

    def day(self, iso: str) -> dict:
        return self._cache["days"].setdefault(iso, {})

    def habit(self, name: str) -> dict:
        return self._cache["habits"].setdefault(name, {"extra": [], "removed": []})


def _plan_of(raw: dict, iso: str) -> dict | None:
    day = raw.get("days", {}).get(iso)
    if not day:
        return None
    goals = [{"text": g["text"], "done": bool(g.get("done", False))} for g in day.get("goals", [])]
    blocks = [
        {"s": b["start"], "e": b["end"], "t": b["title"], "f": bool(b.get("focus", False))}
        for b in day.get("blocks", [])
    ]
    return {"goals": goals, "blocks": blocks}


def _sel(sel: dict | None, name: str) -> dict | None:
    """Validate an explicit reset selection: {goals: [...], blocks: [...]}.
    None stays None (no selection = the sweep-all default)."""
    if sel is None:
        return None
    if not isinstance(sel, dict):
        raise ValueError(f"{name} must be an object")
    out = {}
    for k in ("goals", "blocks"):
        v = sel.get(k, [])
        if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
            raise ValueError(f"{name}.{k} must be a list of objects")
        out[k] = v
    return out


def _day_of(item: dict, key: str) -> str | None:
    """The day an explicit reset entry points at; None if missing."""
    return str(item.get(key, "") or "") or None


class Board:
    """One goals file + its state file, merged. `now` is injectable for tests
    and for the ?at= override; every view and mutation is keyed off it."""

    def __init__(self, goals_path: str | Path, store: Store | None = None):
        self.goals_path = Path(goals_path)
        self.store = store or Store(state_path_for(self.goals_path))

    # ---------- raw plan ----------

    def _load_plan(self) -> tuple[dict, str | None]:
        """(parsed toml, None) or ({}, error string)."""
        import tomllib

        try:
            return tomllib.loads(self.goals_path.read_text()), None
        except Exception as e:  # bad TOML, missing file: shown on the panel
            return {}, f"{type(e).__name__}: {e}"

    # ---------- merged views ----------

    def day(self, raw: dict, st: dict, iso: str, today: str) -> dict:
        """Merged view of one day; snapshots past days on first sight."""
        sday = st["days"].get(iso) or {}
        plan = _plan_of(raw, iso)
        snap = sday.get("plan")
        if iso < today:
            source = snap or plan  # past: frozen snapshot if we have one
            if plan is not None and snap is None:
                st["days"].setdefault(iso, {})["plan"] = plan  # first serve: snapshot
                self.store.dirty = True
        else:
            source = plan
            if plan is not None and snap != plan:
                st["days"].setdefault(iso, {})["plan"] = plan  # rolling while current
                self.store.dirty = True
        if source is None:
            source = {"goals": [], "blocks": []}

        done = dict(sday.get("done", {}))
        goals: list[dict] = []
        seen: set[str] = set()
        for a in sday.get("added", []):  # goals carried in from a previous day
            if a["text"] not in seen:
                seen.add(a["text"])
                goals.append({"text": a["text"], "done": bool(done.get(a["text"], False)),
                              "added": True, "from": a.get("from", "")})
        for g in source["goals"]:
            if g["text"] not in seen:
                seen.add(g["text"])
                goals.append({"text": g["text"],
                              "done": bool(done.get(g["text"], g["done"]))})

        wrap = st["wrap"].get(iso)
        if wrap and wrap.get("picks"):  # top-3 pinned above the rest, order kept
            picks = [t for t in wrap["picks"] if t in seen]
            goals = sorted(goals, key=lambda g: (-1 if g["text"] in picks else 0,
                                                 picks.index(g["text"]) if g["text"] in picks else 0))

        blocks = [dict(b) for b in source["blocks"]]
        for b in sday.get("added_blocks", []):  # rolled forward by Reset
            blocks.append(dict(b, added=True))
        return {"goals": goals,
                "blocks": blocks,
                "picks": (wrap or {}).get("picks", []),
                "confirmed": bool(wrap and wrap.get("confirmed"))}

    def habit_days(self, raw: dict, st: dict, name: str) -> list[str]:
        """Merged done dates: plan ∪ ticks, − un-ticks. The UI record wins over
        a hand edit only where they conflict on the same date."""
        plan: set[str] = set()
        for h in raw.get("habits", []):
            if h.get("name") == name:
                plan = {str(d) for d in h.get("done", [])}
        hh = st["habits"].get(name, {})
        return sorted((plan | set(hh.get("extra", []))) - set(hh.get("removed", [])))

    def board(self, now: datetime) -> dict:
        """Everything the front-end's DATA object held, plus carry/wrap state."""
        raw, err = self._load_plan()
        today = now.date().isoformat()
        out: dict = {"TODAY": today, "error": err}
        if err:
            return out

        with self.store.lock:
            st = self.store.load()
            first = (now.date().replace(day=1) - timedelta(days=1)).replace(day=1)
            last = now.date() + timedelta(days=7)
            days: dict[str, dict] = {}
            iso = first
            while iso <= last:
                days[iso.isoformat()] = self.day(raw, st, iso.isoformat(), today)
                iso += timedelta(days=1)

            carry = self._carry(raw, st, now)
            out.update({
                "FIRST": first.isoformat(),
                "LAST": last.isoformat(),
                "DAY_START": raw.get("day_start", "08:00"),
                "DAY_END": raw.get("day_end", "18:00"),
                "days": days,
                "habits": self._habits(raw, st),
                "carry": carry,
                "wrap": {k: {"picks": w.get("picks", []), "confirmed": bool(w.get("confirmed")),
                             "set_on": w.get("set_on")}
                         for k, w in st["wrap"].items()},
            })
            if self.store.dirty:  # a snapshot was taken or refreshed above
                self.store.save()
        return out

    def _habits(self, raw: dict, st: dict) -> list[dict]:
        out = []
        for h in raw.get("habits", []):
            out.append({"name": h["name"],
                        "start": h.get("start"),
                        "done": self.habit_days(raw, st, h["name"])})
        return out

    def _carry(self, raw: dict, st: dict, now: datetime) -> dict:
        """Yesterday's still-open goals = the morning carry list (minus what
        already moved to today); dropped ones ride along for the Keep chip."""
        yday = (now.date() - timedelta(days=1)).isoformat()
        today = now.date().isoformat()
        prev = self.day(raw, st, yday, today)
        moved = {a["text"] for a in st["days"].get(today, {}).get("added", [])}
        dropped = list(st["carry"].get(today, {}).get("dropped", []))
        return {"from": yday,
                "open": [g["text"] for g in prev["goals"] if not g["done"] and g["text"] not in moved],
                "dropped": dropped}

    # ---------- mutations (each: validate, apply, save) ----------

    def _editable(self, iso: str, now: datetime) -> str | None:
        """None if OK, else a reason. Today is always editable (the evening
        wrap-up keeps ticking); the past and future are read-off — except the
        habit exception handled by the caller."""
        today = now.date().isoformat()
        if iso == today:
            return None
        return f"day {iso} is read-only"

    def set_goal(self, date_iso: str, text: str, done: bool, now: datetime) -> None:
        if not text:
            raise ValueError("missing goal text")
        if err := self._editable(date_iso, now):
            raise ValueError(err)
        raw, err = self._load_plan()
        if err:
            raise ValueError("goals file unreadable")
        with self.store.lock:
            st = self.store.load()
            today = now.date().isoformat()
            if not any(g["text"] == text for g in self.day(raw, st, date_iso, today)["goals"]):
                raise ValueError(f"no such goal on {date_iso}")
            self.store.day(date_iso).setdefault("done", {})[text] = bool(done)
            self.store.save()

    def set_habit(self, name: str, date_iso: str, done: bool, now: datetime) -> None:
        today = now.date().isoformat()
        yesterday = (now.date() - timedelta(days=1)).isoformat()
        if date_iso == yesterday and now.hour >= 12:
            raise ValueError("yesterday's habits lock at noon")
        if date_iso not in (today, yesterday):
            raise ValueError(f"habits tickable today or yesterday, not {date_iso}")
        habits = self._load_plan()[0].get("habits", [])
        if not any(h.get("name") == name for h in habits):
            raise ValueError(f"no such habit {name!r}")
        with self.store.lock:
            st = self.store.load()
            hh = self.store.habit(name)
            plan = {str(d) for h in habits
                    if h.get("name") == name for d in h.get("done", [])}
            if done:
                # re-ticking after an un-tick: drop the removal, else record it
                if date_iso in plan and date_iso in hh["removed"]:
                    hh["removed"].remove(date_iso)
                if date_iso not in plan:
                    if date_iso not in hh["extra"]:
                        hh["extra"].append(date_iso)
                        hh["extra"].sort()
            else:
                if date_iso in plan and date_iso not in hh["removed"]:
                    hh["removed"].append(date_iso)
                    hh["removed"].sort()
                if date_iso in hh["extra"]:
                    hh["extra"].remove(date_iso)
            self.store.save()

    def carry(self, action: str, text: str, now: datetime) -> None:
        if not text:
            raise ValueError("missing goal text")
        today = now.date().isoformat()
        yesterday = (now.date() - timedelta(days=1)).isoformat()
        raw, _ = self._load_plan()
        with self.store.lock:
            st = self.store.load()
            if action == "move":
                prev = self.day(raw, st, yesterday, today)["goals"]
                if not any(g["text"] == text and not g["done"] for g in prev):
                    raise ValueError("not an open goal from yesterday")
            sday = self.store.day(today)
            if action == "move":
                added = sday.setdefault("added", [])
                if not any(a["text"] == text for a in added):
                    added.append({"text": text, "from": yesterday})
                drops = st["carry"].get(today, {}).get("dropped", [])
                if text in drops:
                    drops.remove(text)
            elif action == "unmove":
                added = sday.get("added", [])
                sday["added"] = [a for a in added if a["text"] != text]
            elif action in ("drop", "restore"):
                drops = st["carry"].setdefault(today, {}).setdefault("dropped", [])
                if action == "drop":
                    if text not in drops:
                        drops.append(text)  # archived here for good — never deleted
                elif text in drops:
                    drops.remove(text)
            else:
                raise ValueError(f"unknown carry action {action!r}")
            self.store.save()

    def reset(self, now: datetime, roll: dict | None = None,
              delete: dict | None = None) -> dict:
        """Roll goals and blocks from days before today onto today (the Reset
        button). Without an explicit selection this sweeps everything: every
        still-open goal (never one already on today, dropped from the carry
        list, or done) and every past block. With `roll` / `delete` —
        {goals: [...], blocks: [...]} — only the listed entries are moved or
        removed; each is validated against the candidate set the sweep uses
        (dropped goals included, since listing one revives it), and anything
        unknown raises ValueError so the client's toast never lies. Done goals
        stay in their day's history; deletions edit the day's snapshot in the
        state file — `day()` force-snapshots first, exactly as on first serve —
        never goals.toml. Returns what moved and what was deleted, and
        remembers it all so one undo takes it back."""
        today = now.date().isoformat()
        raw, err = self._load_plan()
        if err:
            raise ValueError("goals file unreadable")
        roll = _sel(roll, "roll")
        delete = _sel(delete, "delete")
        with self.store.lock:
            st = self.store.load()
            seen = {g["text"] for g in self.day(raw, st, today, today)["goals"]}
            drops = set(st["carry"].get(today, {}).get("dropped", []))
            goals: list[dict] = []
            blocks: list[dict] = []
            cand_g: dict[tuple[str, str], dict] = {}
            cand_b: dict[tuple[str, str, str, str], dict] = {}
            swept = 0
            for iso in sorted(set(raw.get("days", {})) | set(st["days"])):
                if iso >= today:
                    continue
                swept += 1
                d = self.day(raw, st, iso, today)  # snapshots unseen past days
                for g in d["goals"]:
                    if not g["done"] and g["text"] not in seen:
                        if roll is None and g["text"] not in drops:
                            seen.add(g["text"])
                            goals.append({"text": g["text"], "from": iso})
                        cand_g[(iso, g["text"])] = g
                for b in d["blocks"]:
                    if roll is None:
                        blocks.append({"s": b["s"], "e": b["e"], "t": b["t"],
                                       "f": bool(b["f"]), "from": iso})
                    cand_b[(iso, b["s"], b["e"], b["t"])] = b
            undrop: list[str] = []
            if roll is not None:
                for g in roll["goals"]:
                    iso, text = _day_of(g, "from"), str(g.get("text", ""))
                    if not iso or (iso, text) not in cand_g:
                        raise ValueError(f"not a rollable goal: {g!r}")
                    goals.append({"text": text, "from": iso})
                    if text in drops:  # restore + move: the drop is superseded
                        drops.discard(text)
                        undrop.append(text)
                for b in roll["blocks"]:
                    iso = _day_of(b, "from")
                    key = (iso, str(b.get("s", "")), str(b.get("e", "")), str(b.get("t", "")))
                    if not iso or key not in cand_b:
                        raise ValueError(f"not a rollable block: {b!r}")
                    blocks.append({"s": key[1], "e": key[2], "t": key[3],
                                   "f": bool(cand_b[key]["f"]), "from": iso})
            deleted: list[dict] = []
            if delete is not None:
                for g in delete["goals"]:
                    iso, text = _day_of(g, "date"), str(g.get("text", ""))
                    if not iso or (iso, text) not in cand_g:
                        raise ValueError(f"not a deletable goal: {g!r}")
                    items = st["days"][iso]["plan"]["goals"]
                    item = next(x for x in items if x["text"] == text)
                    deleted.append({"date": iso, "kind": "goal", "i": items.index(item),
                                    "item": item})
                for b in delete["blocks"]:
                    iso = _day_of(b, "date")
                    key = (iso, str(b.get("s", "")), str(b.get("e", "")), str(b.get("t", "")))
                    if not iso or key not in cand_b:
                        raise ValueError(f"not a deletable block: {b!r}")
                    items = st["days"][iso]["plan"]["blocks"]
                    item = next(x for x in items
                                if (x["s"], x["e"], x["t"]) == key[1:])
                    deleted.append({"date": iso, "kind": "block", "i": items.index(item),
                                    "item": item})
                for d in deleted:  # out of the snapshot, at the recorded place
                    plan = st["days"][d["date"]]["plan"]
                    lst = plan["goals"] if d["kind"] == "goal" else plan["blocks"]
                    lst.remove(d["item"])
            sday = self.store.day(today)
            sday.setdefault("added", []).extend(goals)
            sday.setdefault("added_blocks", []).extend(blocks)
            if undrop:  # rolled goals leave today's drop record
                rec = st["carry"].setdefault(today, {}).setdefault("dropped", [])
                for t in undrop:
                    if t in rec:
                        rec.remove(t)
            st["reset"] = {"on": today, "goals": goals, "n_blocks": len(blocks),
                           "deleted": deleted, "undropped": undrop}
            self.store.save()
            return {"goals": len(goals), "blocks": len(blocks), "days": swept,
                    "deleted": {"goals": sum(d["kind"] == "goal" for d in deleted),
                                "blocks": sum(d["kind"] == "block" for d in deleted)}}

    def reset_undo(self, now: datetime) -> None:
        """Take the last reset back: only what it did, nothing else — added
        rows trimmed, deleted history re-inserted, revived drops re-dropped."""
        today = now.date().isoformat()
        with self.store.lock:
            st = self.store.load()
            rec = st.pop("reset", None)
            if not rec or rec.get("on") != today:
                raise ValueError("no reset to undo today")
            moved = {(g["text"], g.get("from", "")) for g in rec["goals"]}
            sday = self.store.day(today)
            sday["added"] = [a for a in sday.get("added", [])
                             if (a["text"], a.get("from", "")) not in moved]
            n = int(rec.get("n_blocks", 0))
            if n:
                ab = sday.get("added_blocks", [])
                sday["added_blocks"] = ab[:-n]  # resets append at the end
            for d in rec.get("deleted", []):  # deleted history goes back in
                plan = st["days"].get(d["date"], {}).get("plan")
                if plan is None:
                    continue
                lst = plan["goals"] if d["kind"] == "goal" else plan["blocks"]
                if not any(x == d["item"] for x in lst):
                    lst.insert(min(d["i"], len(lst)), d["item"])
            for t in rec.get("undropped", []):  # a revived drop is a drop again
                drops = st["carry"].setdefault(today, {}).setdefault("dropped", [])
                if t not in drops:
                    drops.append(t)
            self.store.save()

    def set_picks(self, date_iso: str, picks: list, confirmed: bool | None, now: datetime) -> None:
        tomorrow = (now.date() + timedelta(days=1)).isoformat()
        if date_iso != tomorrow:
            raise ValueError("picks are set for tomorrow only")
        if len(picks) > 3:
            raise ValueError("at most 3 picks")
        with self.store.lock:
            st = self.store.load()
            if picks:
                st["wrap"][date_iso] = {"picks": [str(p) for p in picks],
                                        "confirmed": bool(confirmed),
                                        "set_on": now.date().isoformat()}
            elif confirmed is None or not confirmed:
                st["wrap"].pop(date_iso, None)  # cleared
            elif date_iso in st["wrap"]:
                st["wrap"][date_iso]["confirmed"] = bool(confirmed)
            self.store.save()
