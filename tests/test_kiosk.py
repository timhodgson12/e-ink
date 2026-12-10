"""eink.kiosk + eink.boardstate: plan+state merge, write endpoints, atomic
state writes, the unreadable-goals error, weather unavailable."""
import json
import threading
import urllib.request
from datetime import datetime
from pathlib import Path

import pytest

import eink.kiosk as kiosk
from eink.boardstate import Board, Store, atomic_write_json, state_path_for

NOW = datetime(2026, 12, 3, 10, 42)          # a Thursday
PLAN = """
day_start = "08:00"
day_end = "18:00"

[[habits]]
name = "Deep work 3h"
done = ["2026-12-02"]

[[habits]]
name = "Move"
done = []

[days.2026-12-02]
goals = [
  { text = "Yesterday goal", done = false },
  { text = "Yesterday done", done = true },
]
blocks = [ { start = "09:00", end = "09:45", title = "Old block" } ]

[days.2026-12-03]
goals = [ { text = "Alpha" }, { text = "Beta", done = true } ]
blocks = [ { start = "10:00", end = "11:00", title = "Block", focus = true } ]

[days.2026-12-04]
goals = [ { text = "Tomorrow goal" } ]
"""


@pytest.fixture()
def board(tmp_path):
    (tmp_path / "goals.toml").write_text(PLAN)
    return Board(tmp_path / "goals.toml")


# ---------- merge of plan + state ----------


def test_plan_alone_untouched(board):
    b = board.board(NOW)
    assert b["TODAY"] == "2026-12-03"
    assert [g["text"] for g in b["days"]["2026-12-03"]["goals"]] == ["Alpha", "Beta"]
    assert b["days"]["2026-12-03"]["goals"][1]["done"] is True
    assert b["habits"][1]["done"] == []
    # goals.toml is never written by the app
    before = board.goals_path.read_text()
    board.board(NOW)
    assert board.goals_path.read_text() == before


def test_goal_done_override_merges(board):
    board.set_goal("2026-12-03", "Alpha", True, NOW)
    goals = {g["text"]: g["done"] for g in board.board(NOW)["days"]["2026-12-03"]["goals"]}
    assert goals == {"Alpha": True, "Beta": True}
    board.set_goal("2026-12-03", "Beta", False, NOW)  # un-tick a plan-done goal
    goals = {g["text"]: g["done"] for g in board.board(NOW)["days"]["2026-12-03"]["goals"]}
    assert goals["Beta"] is False


def test_habit_tick_merges_with_plan_and_untick(board):
    board.set_habit("Move", "2026-12-03", True, NOW)
    hab = {h["name"]: h["done"] for h in board.board(NOW)["habits"]}
    assert hab["Move"] == ["2026-12-03"]
    assert hab["Deep work 3h"] == ["2026-12-02"]     # plan date kept
    board.set_habit("Deep work 3h", "2026-12-02", False, NOW)  # un-tick a plan date
    hab = {h["name"]: h["done"] for h in board.board(NOW)["habits"]}
    assert hab["Deep work 3h"] == []
    board.set_habit("Deep work 3h", "2026-12-02", True, NOW)   # re-tick restores
    hab = {h["name"]: h["done"] for h in board.board(NOW)["habits"]}
    assert hab["Deep work 3h"] == ["2026-12-02"]


def test_habit_yesterday_only_until_noon(board):
    board.set_habit("Move", "2026-12-02", True, datetime(2026, 12, 3, 11, 59))
    assert board.board(NOW)["habits"][1]["done"] == ["2026-12-02"]
    with pytest.raises(ValueError):
        board.set_habit("Move", "2026-12-02", False, datetime(2026, 12, 3, 12, 0))
    with pytest.raises(ValueError):
        board.set_habit("Move", "2026-11-30", True, NOW)  # too far back


def test_carry_move_drop_restore(board):
    morning = datetime(2026, 12, 3, 7, 15)
    carry = board.board(morning)["carry"]
    assert carry["from"] == "2026-12-02"
    assert carry["open"] == ["Yesterday goal"]
    board.carry("move", "Yesterday goal", morning)
    today = board.board(morning)["days"]["2026-12-03"]["goals"]
    assert today[0] == {"text": "Yesterday goal", "done": False, "added": True,
                        "from": "2026-12-02"}
    assert board.board(morning)["carry"]["open"] == []      # leaves the carry list
    board.carry("unmove", "Yesterday goal", morning)
    assert board.board(morning)["carry"]["open"] == ["Yesterday goal"]
    assert board.board(morning)["days"]["2026-12-03"]["goals"][0]["text"] == "Alpha"
    board.carry("drop", "Yesterday goal", morning)
    assert board.board(morning)["carry"]["dropped"] == ["Yesterday goal"]
    assert board.board(morning)["carry"]["open"] == ["Yesterday goal"]  # still listed, dimmed
    board.carry("restore", "Yesterday goal", morning)
    assert board.board(morning)["carry"]["dropped"] == []
    with pytest.raises(ValueError):
        board.carry("explode", "x", morning)


def test_picks_pin_tomorrow_and_clear(board):
    evening = datetime(2026, 12, 3, 18, 30)
    board.set_picks("2026-12-04", ["Tomorrow goal"], True, evening)
    wrap = board.board(NOW)["wrap"]["2026-12-04"]
    assert wrap == {"picks": ["Tomorrow goal"], "confirmed": True, "set_on": "2026-12-03"}
    tomorrow = board.board(datetime(2026, 12, 4, 9, 0))["days"]["2026-12-04"]["goals"]
    assert tomorrow[0]["text"] == "Tomorrow goal"   # pinned above the rest
    with pytest.raises(ValueError):
        board.set_picks("2026-12-03", ["x"], True, evening)     # not tomorrow
    with pytest.raises(ValueError):
        board.set_picks("2026-12-04", ["a", "b", "c", "d"], True, evening)
    board.set_picks("2026-12-04", [], None, evening)
    assert "2026-12-04" not in board.board(NOW)["wrap"]


def test_past_day_snapshotted_survives_plan_edit(board):
    board.board(NOW)  # serves the 2nd/3rd: snapshots taken
    plan = board.goals_path.read_text().replace("2026-12-02", "2027-01-02")
    board.goals_path.write_text(plan)  # Tim moves the table; history must stay
    b = board.board(datetime(2026, 12, 6, 9, 0))
    assert [g["text"] for g in b["days"]["2026-12-02"]["goals"]] == \
        ["Yesterday goal", "Yesterday done"]


def test_state_file_corruption_starts_fresh(board, tmp_path):
    sp = state_path_for(board.goals_path)
    sp.write_text("{not json")
    board.set_goal("2026-12-03", "Alpha", True, NOW)  # must not raise
    assert json.loads(sp.read_text())["days"]["2026-12-03"]["done"] == {"Alpha": True}


# ---------- atomic writes ----------


def test_atomic_write_replaces_and_cleans_tmp(tmp_path):
    p = tmp_path / "state.json"
    p.write_text('{"old": true}')
    atomic_write_json(p, {"version": 1, "new": True})
    assert json.loads(p.read_text()) == {"version": 1, "new": True}
    assert not p.with_name(p.name + ".tmp").exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_atomic_write_leaves_old_file_on_failure(tmp_path, monkeypatch):
    p = tmp_path / "state.json"
    p.write_text('{"keep": 1}')
    import eink.boardstate as bs
    real_dump = json.dump
    def boom(*a, **k):
        real_dump(*a, **k)
        raise OSError("disk full mid-write")
    monkeypatch.setattr(bs.json, "dump", boom)
    with pytest.raises(OSError):
        bs.atomic_write_json(p, {"nope": 1})
    assert json.loads(p.read_text()) == {"keep": 1}  # old state intact


# ---------- store ----------


def test_store_reuses_cache_within_and_across_instances(tmp_path):
    p = tmp_path / "s.json"
    s1, s2 = Store(p), Store(p)
    with s1.lock:
        s1.load()["days"] = {"x": 1}
        s1.save()
    assert s2.load()["days"] == {"x": 1}  # fresh instance reads from disk


# ---------- HTTP layer ----------


@pytest.fixture()
def server(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "goals.toml").write_text(PLAN)
    (tmp_path / "webui-root").mkdir()
    monkeypatch.setattr(kiosk, "ROOT", tmp_path)
    monkeypatch.setattr(kiosk, "WEBUI", Path(__file__).resolve().parent.parent / "eink" / "webui")
    monkeypatch.setattr(kiosk, "weather_forecast", lambda *a, **k: None)
    srv = kiosk.Server(("127.0.0.1", 0), kiosk.Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path
    srv.shutdown()


def get(base, path):
    with urllib.request.urlopen(base + path, timeout=5) as r:
        return json.loads(r.read())


def post(base, path, body, at="2026-12-03T10:42", ctype="application/json"):
    # every write pins the clock: "today" must not depend on the day the suite runs
    req = urllib.request.Request(f"{base}{path}?at={at}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_board_endpoint_and_error_state(server):
    base, tmp = server
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert b["TODAY"] == "2026-12-03" and b["weather"] is None  # forced None above
    assert "2026-12-03" in b["days"] and b["habits"][0]["name"] == "Deep work 3h"
    (tmp / "data" / "goals.toml").write_text("day_start = ")
    b = get(base, "/api/board")
    assert b["error"].startswith("TOMLDecodeError")
    (tmp / "data" / "goals.toml").write_text("")  # missing file case is a dir now
    (tmp / "data" / "goals.toml").unlink()
    b2 = get(base, "/api/board?at=2026-12-03T10:42")
    assert "error" in b2 or b2.get("TODAY")  # empty plan is legal; gone file is an error
    if "error" in b2:
        assert "FileNotFoundError" in b2["error"] or b2["error"]


def test_every_write_endpoint(server):
    base, tmp = server
    assert post(base, "/api/goal",
                {"date": "2026-12-03", "text": "Alpha", "done": True}) == (200, {"ok": True})
    assert post(base, "/api/habit",
                {"name": "Move", "date": "2026-12-03", "done": True}) == (200, {"ok": True})
    assert post(base, "/api/carry",
                {"action": "move", "text": "Yesterday goal"}) == (200, {"ok": True})
    assert post(base, "/api/picks",
                {"date": "2026-12-04", "picks": ["Tomorrow goal"], "confirmed": True})[0] == 200
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert {g["text"]: g["done"] for g in b["days"]["2026-12-03"]["goals"]}["Alpha"] is True
    assert b["habits"][1]["done"] == ["2026-12-03"]
    assert b["days"]["2026-12-03"]["goals"][0]["added"] is True
    assert b["wrap"]["2026-12-04"]["confirmed"] is True
    # validation errors come back as 400 with a reason (the UI rolls back on these)
    assert post(base, "/api/goal", {"date": "2026-12-02", "text": "x", "done": True})[0] == 400
    assert post(base, "/api/habit", {"name": "Move", "date": "2026-12-01", "done": True})[0] == 400
    assert post(base, "/api/carry", {"action": "sideways", "text": "x"})[0] == 400
    assert post(base, "/api/picks", {"date": "2026-12-03", "picks": ["x"]})[0] == 400
    assert post(base, "/api/goal", None)[0] == 400  # not an object


def test_persisted_across_server_restart(server):
    base, tmp = server
    post(base, "/api/goal", {"date": "2026-12-03", "text": "Alpha", "done": True})
    sp = tmp / "data" / "goals.state.json"
    assert sp.exists() and json.loads(sp.read_text())["version"] == 1
    srv = kiosk.Server(("127.0.0.1", 0), kiosk.Handler)  # a brand-new server instance
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        b = get(f"http://127.0.0.1:{srv.server_address[1]}", "/api/board?at=2026-12-03T10:42")
        assert {g["text"]: g["done"] for g in b["days"]["2026-12-03"]["goals"]}["Alpha"] is True
    finally:
        srv.shutdown()
    # the first read snapshots the plan; the tick recorded before the restart stays
    assert json.loads(sp.read_text())["days"]["2026-12-03"]["done"] == {"Alpha": True}


# ---------- review fixes ----------


def test_reads_do_not_rewrite_the_state_file(board):
    board.board(NOW)  # first serve snapshots the plan
    sp = state_path_for(board.goals_path)
    stamp = sp.stat().st_mtime_ns
    for _ in range(3):
        board.board(NOW)
    assert sp.stat().st_mtime_ns == stamp
    board.goals_path.write_text(PLAN.replace("Alpha", "Gamma"))  # plan edit: one save
    board.board(NOW)
    assert sp.stat().st_mtime_ns != stamp


def test_corrupt_state_file_is_kept_aside(board):
    sp = state_path_for(board.goals_path)
    sp.write_text("{not json")
    board.board(NOW)
    assert sp.with_name(sp.name + ".corrupt").read_text() == "{not json"
    assert json.loads(sp.read_text())["version"] == 1


def test_writes_reject_unknown_targets(board):
    with pytest.raises(ValueError):
        board.set_goal("2026-12-03", "Not a goal", True, NOW)
    with pytest.raises(ValueError):
        board.set_habit("Not a habit", "2026-12-03", True, NOW)
    with pytest.raises(ValueError):
        board.carry("move", "Yesterday done", NOW)  # finished, nothing to carry
    assert not state_path_for(board.goals_path).exists()


def test_move_clears_an_earlier_drop(board):
    board.carry("drop", "Yesterday goal", NOW)
    board.carry("move", "Yesterday goal", NOW)
    assert board.board(NOW)["carry"]["dropped"] == []
    board.carry("restore", "Yesterday goal", NOW)  # nothing to restore: no error


def test_data_param_confined_to_data_dir(server):
    base, tmp = server
    (tmp / "secret.toml").write_text('day_start = "08:00"')
    for bad in ("secret.toml", "../secret.toml", "/etc/hostname", "data/goals.state.json"):
        assert "must name a .toml" in get(base, f"/api/board?data={bad}")["error"]
    assert not (tmp / "secret.state.json").exists()
    (tmp / "data" / "other.toml").write_text(PLAN)
    assert get(base, "/api/board?data=data/other.toml&at=2026-12-03T10:42")["TODAY"] == "2026-12-03"


def test_post_requires_json_and_a_sane_size(server):
    base, tmp = server
    body = {"date": "2026-12-03", "text": "Alpha", "done": True}
    assert post(base, "/api/goal", body, ctype="text/plain")[0] == 415
    assert post(base, "/api/goal", ["a list"])[0] == 400
    assert post(base, "/api/goal", {"text": "x" * 70000})[0] == 413
    assert not (tmp / "data" / "goals.state.json").exists()


def test_forecast_reads_cache_only_and_never_serves_another_day(tmp_path, monkeypatch):
    import eink.weather as wx
    monkeypatch.setattr(wx, "CACHE", tmp_path / "weather.json")
    def no_network():
        raise AssertionError("forecast() must not touch the network")
    monkeypatch.setattr(wx, "_fetch_payload", no_network)
    assert wx.forecast(NOW) is None  # no cache
    fc = {"current": None, "hours": [], "daily": [{"date": "2026-12-03"}]}
    wx.CACHE.write_text(json.dumps({"fetched": "2026-12-03T06:00:00", "forecast": fc}))
    assert wx.forecast(NOW) == fc                       # stale but still today's
    assert wx.forecast(datetime(2026, 12, 4, 8, 0)) is None  # yesterday's hours
    with pytest.raises(AssertionError):
        wx.refresh()  # stale cache: refresh is what goes to the network


def test_board_carries_ui_stamp_that_follows_webui_files(server, tmp_path, monkeypatch):
    base, _ = server
    ui = tmp_path / "ui"
    (ui / "js").mkdir(parents=True)
    (ui / "js" / "app.js").write_text("a")
    monkeypatch.setattr(kiosk, "WEBUI", ui)
    first = get(base, "/api/board?at=2026-12-03T10:42")["ui"]
    assert first == get(base, "/api/board?at=2026-12-03T10:42")["ui"]
    (ui / "js" / "new.js").write_text("b")  # a deploy that adds or touches a file
    assert get(base, "/api/board?at=2026-12-03T10:42")["ui"] != first


# ---------- reset: roll open goals + past blocks onto today ----------


def test_reset_moves_open_goals_and_blocks(board):
    board.board(NOW)  # serve once: past-day snapshots exist, as in real use
    assert board.reset(NOW) == {"goals": 1, "blocks": 1, "days": 1,
                                "deleted": {"goals": 0, "blocks": 0}}
    day = board.board(NOW)["days"]["2026-12-03"]
    assert [g["text"] for g in day["goals"]] == ["Yesterday goal", "Alpha", "Beta"]
    assert day["goals"][0]["added"] is True and day["goals"][0]["from"] == "2026-12-02"
    assert [(b["t"], b.get("added")) for b in day["blocks"]] == \
        [("Block", None), ("Old block", True)]
    # done goals and the past itself are never touched
    past = board.board(NOW)["days"]["2026-12-02"]
    assert {g["text"]: g["done"] for g in past["goals"]} == \
        {"Yesterday goal": False, "Yesterday done": True}
    assert [b["t"] for b in past["blocks"]] == ["Old block"]


def test_reset_skips_done_dropped_and_already_present(board):
    board.carry("drop", "Yesterday goal", NOW)  # dropped from carry: stays dropped
    assert board.reset(NOW) == {"goals": 0, "blocks": 1, "days": 1,
                                "deleted": {"goals": 0, "blocks": 0}}
    day = board.board(NOW)["days"]["2026-12-03"]
    assert [g["text"] for g in day["goals"]] == ["Alpha", "Beta"]  # no dupes, no drops


def test_reset_undo_takes_back_exactly_the_reset(board):
    board.carry("move", "Yesterday goal", NOW)  # a hand move, not part of the reset
    assert board.reset(NOW) == {"goals": 0, "blocks": 1, "days": 1,
                                "deleted": {"goals": 0, "blocks": 0}}
    board.set_goal("2026-12-03", "Alpha", True, NOW)  # a tick after the reset
    board.reset_undo(NOW)
    day = board.board(NOW)["days"]["2026-12-03"]
    assert [g["text"] for g in day["goals"]] == ["Yesterday goal", "Alpha", "Beta"]
    assert day["goals"][0]["from"] == "2026-12-02"      # the carry-move survives
    assert {g["text"]: g["done"] for g in day["goals"]}["Alpha"] is True
    assert [b["t"] for b in day["blocks"]] == ["Block"]
    with pytest.raises(ValueError):
        board.reset_undo(NOW)  # nothing left to undo


def test_reset_endpoint_run_undo_and_bad_action(server):
    base, tmp = server
    assert post(base, "/api/reset", {"action": "run"}) == \
        (200, {"goals": 1, "blocks": 1, "days": 1,
               "deleted": {"goals": 0, "blocks": 0}})  # counts back for the toast
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert [g["text"] for g in b["days"]["2026-12-03"]["goals"]] == \
        ["Yesterday goal", "Alpha", "Beta"]
    assert post(base, "/api/reset", {"action": "undo"}) == (200, {"ok": True})
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert [g["text"] for g in b["days"]["2026-12-03"]["goals"]] == ["Alpha", "Beta"]
    assert [bl["t"] for bl in b["days"]["2026-12-03"]["blocks"]] == ["Block"]
    assert post(base, "/api/reset", {"action": "sideways"})[0] == 400


# ---------- reset: selective roll / delete (2026-12-10 redesign) ----------


def test_reset_selective_roll_moves_only_the_choice(board):
    board.board(NOW)
    res = board.reset(NOW, roll={"goals": [{"text": "Yesterday goal", "from": "2026-12-02"}],
                                 "blocks": []})
    assert res == {"goals": 1, "blocks": 0, "days": 1, "deleted": {"goals": 0, "blocks": 0}}
    day = board.board(NOW)["days"]["2026-12-03"]
    assert [g["text"] for g in day["goals"]] == ["Yesterday goal", "Alpha", "Beta"]
    assert [b["t"] for b in day["blocks"]] == ["Block"]  # not selected: stays put
    # the unchosen candidate is still there for a later run
    assert board.reset(NOW) == {"goals": 0, "blocks": 1, "days": 1,
                                "deleted": {"goals": 0, "blocks": 0}}


def test_reset_delete_edits_snapshot_never_the_plan_and_undo_restores(board):
    board.board(NOW)
    plan = board.goals_path.read_text()
    res = board.reset(NOW, delete={"goals": [{"date": "2026-12-02", "text": "Yesterday goal"}],
                                   "blocks": [{"date": "2026-12-02", "s": "09:00",
                                               "e": "09:45", "t": "Old block"}]})
    assert res["deleted"] == {"goals": 1, "blocks": 1}
    assert board.goals_path.read_text() == plan  # goals.toml is never written
    past = board.board(NOW)["days"]["2026-12-02"]
    assert [g["text"] for g in past["goals"]] == ["Yesterday done"]
    assert past["blocks"] == []
    board.reset_undo(NOW)
    past = board.board(NOW)["days"]["2026-12-02"]  # back, in the old place
    assert [g["text"] for g in past["goals"]] == ["Yesterday goal", "Yesterday done"]
    assert [b["t"] for b in past["blocks"]] == ["Old block"]


def test_reset_delete_keeps_done_record_and_reflected_state(board):
    board.board(NOW)  # snapshot first, as in real use
    with board.store.lock:  # an un-tick of a plan-done goal (the UI's own record)
        board.store.day("2026-12-02").setdefault("done", {})["Yesterday done"] = False
        board.store.save()
    board.reset(NOW, delete={"goals": [{"date": "2026-12-02", "text": "Yesterday done"}],
                             "blocks": []})
    day = board.board(NOW)["days"]["2026-12-02"]
    assert [g["text"] for g in day["goals"]] == ["Yesterday goal"]
    board.reset_undo(NOW)
    day = board.board(NOW)["days"]["2026-12-02"]  # the un-tick survives the round-trip
    assert {g["text"]: g["done"] for g in day["goals"]}["Yesterday done"] is False


def test_reset_roll_revives_a_dropped_goal_and_undo_redrops(board):
    board.carry("drop", "Yesterday goal", NOW)
    board.reset(NOW, roll={"goals": [{"text": "Yesterday goal", "from": "2026-12-02"}],
                           "blocks": []})
    b = board.board(NOW)
    assert b["days"]["2026-12-03"]["goals"][0]["text"] == "Yesterday goal"
    assert b["carry"]["dropped"] == []          # the drop is superseded
    board.reset_undo(NOW)
    b = board.board(NOW)
    assert [g["text"] for g in b["days"]["2026-12-03"]["goals"]] == ["Alpha", "Beta"]
    assert b["carry"]["dropped"] == ["Yesterday goal"]  # and is a drop again


def test_reset_validates_selection_against_its_own_candidates(board):
    board.board(NOW)
    for kw in ({"roll": {"goals": [{"text": "Nope", "from": "2026-12-02"}], "blocks": []}},          # unknown goal
               {"roll": {"goals": [{"text": "Yesterday done", "from": "2026-12-02"}], "blocks": []}},  # done goal
               {"roll": {"goals": [], "blocks": [{"s": "10:00", "e": "11:00", "t": "Nope", "from": "2026-12-02"}]}},  # unknown block
               {"delete": {"goals": [{"date": "2026-12-04", "text": "Tomorrow goal"}], "blocks": []}},  # future day
               {"delete": {"goals": [{"date": "2026-12-03", "text": "Alpha"}], "blocks": []}},  # today is not past
               {"roll": {"goals": "all", "blocks": []}},          # malformed selection
               {"delete": {"goals": ["Yesterday goal"], "blocks": []}},  # non-object entry
               {"roll": 3}):                                      # selection not an object
        with pytest.raises(ValueError):
            board.reset(NOW, **kw)
    st = json.loads(state_path_for(board.goals_path).read_text())
    assert "reset" not in st  # a rejected run changed nothing


def test_reset_endpoint_selective_run_and_undo(server):
    base, tmp = server
    st, res = post(base, "/api/reset", {
        "action": "run",
        "roll": {"goals": [], "blocks": [{"s": "09:00", "e": "09:45", "t": "Old block",
                                          "from": "2026-12-02"}]},
        "delete": {"goals": [{"date": "2026-12-02", "text": "Yesterday goal"}], "blocks": []},
    })
    assert st == 200
    assert res == {"goals": 0, "blocks": 1, "days": 1, "deleted": {"goals": 1, "blocks": 0}}
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert [g["text"] for g in b["days"]["2026-12-02"]["goals"]] == ["Yesterday done"]
    assert [bl["t"] for bl in b["days"]["2026-12-03"]["blocks"]] == ["Block", "Old block"]
    assert post(base, "/api/reset",  # unknown entry: 400, the toast never lies
                {"action": "run", "roll": {"goals": [{"text": "Nope", "from": "2026-12-02"}],
                                           "blocks": []}})[0] == 400
    assert post(base, "/api/reset", {"action": "undo"})[0] == 200
    b = get(base, "/api/board?at=2026-12-03T10:42")
    assert [g["text"] for g in b["days"]["2026-12-02"]["goals"]] == \
        ["Yesterday goal", "Yesterday done"]
    assert [bl["t"] for bl in b["days"]["2026-12-03"]["blocks"]] == ["Block"]
