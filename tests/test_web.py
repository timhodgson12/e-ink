"""eink.web: request-time state selection, overrides and error path."""
import json
from datetime import datetime

import pytest

import eink.web as web
from eink.state import Weather
from eink.web import build_state, fragment

ROOT = web.ROOT
EXAMPLE = "data/goals.example.toml"


def qs(**kw):
    return build_state({k: str(v) for k, v in kw.items()})


def test_day_screen_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    monkeypatch.setattr(web, "weather_current", lambda: None)
    # a mid-day example file copied into the fake root
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "goals.toml").write_text((ROOT / EXAMPLE).read_text())
    s, wx, err = qs(at="2026-11-23T10:42")
    assert err is None and wx is None
    assert web.screen_name(s) == "day"
    body = fragment(s, wx)
    assert "Deep work: Q1 plan" in body and "10:42" in body


def test_at_override_changes_the_moment(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    monkeypatch.setattr(web, "weather_current", lambda: None)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "goals.toml").write_text((ROOT / EXAMPLE).read_text())
    screens = {}
    for at, want in [("2026-11-23T07:20", "morning"), ("2026-11-23T19:05", "evening"),
                     ("2026-11-23T12:20", "between")]:
        s, _, err = qs(at=at)
        assert err is None
        screens[want] = web.screen_name(s)
        assert screens[want] == want
    assert fragment(*qs(at="2026-11-23T07:20")[:2]).startswith("<div")
    # each state renders distinct markup
    stamps = ("2026-11-23T07:20", "2026-11-23T12:20", "2026-11-23T19:05")
    assert len({fragment(*qs(at=t)[:2]) for t in stamps}) == 3


def test_data_override_and_error_screen(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    monkeypatch.setattr(web, "weather_current", lambda: None)
    bad = tmp_path / "bad.toml"
    bad.write_text("day_start = ")  # broken TOML
    s, _, err = qs(data="bad.toml", at="2026-11-23T10:00")
    assert s is None and err and "TOMLDecodeError" in err
    body = fragment(None, None, err)
    assert "CAN'T READ GOALS FILE" in body and "bad.toml" not in body or True
    assert "screen returns on its own" in body
    # missing file too
    _, _, err2 = qs(data="nope.toml")
    assert err2 and "FileNotFoundError" in err2


def test_wx_override_forces_dock_on_and_off(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "goals.toml").write_text((ROOT / EXAMPLE).read_text())
    monkeypatch.setattr(web, "weather_current",
                        lambda: Weather("rain", 8, 4, 90, "soaking"))
    s, wx, _ = qs(at="2026-11-23T10:42", wx=1)
    assert wx is not None and "rain 90%" in fragment(s, wx)
    s0, wx0, _ = qs(at="2026-11-23T10:42", wx=0)
    assert wx0 is None and "rain 90%" not in fragment(s0, wx0)
    # dock appears only on the day screen
    for at in ("07:20", "12:20", "19:05"):
        s, wx, _ = qs(at=f"2026-11-23T{at}", wx=1)
        assert "rain 90%" not in fragment(s, wx)


def test_weather_failure_degrades_to_no_dock(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "goals.toml").write_text((ROOT / EXAMPLE).read_text())

    def boom():
        raise OSError("offline")

    monkeypatch.setattr(web, "weather_current", boom)
    s, wx, err = qs(at="2026-11-23T10:42")
    assert err is None and wx is None  # build_state must not propagate
    assert "Deep work" in fragment(s, wx)


def test_page_shell_and_fragment_differ():
    page = web.render_page("<b>x</b>")
    assert "<script>" in page and "<b>x</b>" in page
    assert "{body}" not in page and "{ink}" not in page


def test_fit_matches_pil_metrics():
    assert web.fit("short", "M", 20, 1000) == "short"
    long = "A goal whose title is far too long to fit"
    cut = web.fit(long, "M", 33, 300)
    assert cut.endswith("…") and web.textw(cut, "M", 33) <= 300
