"""Weather for the kiosk: dock summary + hourly/7-day forecast, via Open-Meteo (no API key).

The fetch runs Pi-side at most hourly, from a background thread in the kiosk
server (`refresh`); the last good result is cached to data/weather.json and the
touch UI only ever reads that cache (`forecast`). A missing cache, or one left
over from another day, degrades to `None`: the day screen renders without the
dock, the API returns null.

Temperatures are °C and winds km/h as fetched; conversion to the displayed °F / mph
happens in the render layer (front-end), matching the mockup convention.

Location comes from EINK_LAT / EINK_LON. The default is a placeholder, not Tim's
desk: until those are set the board shows somewhere else's weather.
"""
import json
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from .state import Weather

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "weather.json"
CACHE_TTL = timedelta(hours=1)
FETCH_TIMEOUT = 10

LAT = float(os.environ.get("EINK_LAT", "52.09"))
LON = float(os.environ.get("EINK_LON", "5.12"))  # TODO Tim: the display's location

URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={LAT}&longitude={LON}"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weathercode"
    "&hourly=temperature_2m,precipitation_probability,weathercode,wind_speed_10m"
    "&timezone=auto&forecast_days=7"
)

# WMO weather code -> (dock icon, few-words condition). One icon family, as the
# dock has room for five; the text carries the nuance.
CONDS = {
    0: ("sun", "Clear sky"),
    1: ("sun", "Mostly clear"),
    2: ("part", "Part cloudy"),
    3: ("cloud", "Overcast"),
    45: ("cloud", "Fog"),
    48: ("cloud", "Freezing fog"),
    51: ("drizzle", "Drizzle"),
    53: ("drizzle", "Drizzle"),
    55: ("drizzle", "Heavy drizzle"),
    56: ("drizzle", "Freezing drizzle"),
    57: ("drizzle", "Freezing drizzle"),
    61: ("rain", "Light rain"),
    63: ("rain", "Rain"),
    65: ("rain", "Heavy rain"),
    66: ("rain", "Freezing rain"),
    67: ("rain", "Freezing rain"),
    71: ("rain", "Snow"),
    73: ("rain", "Snow"),
    75: ("rain", "Heavy snow"),
    77: ("drizzle", "Snow grains"),
    80: ("rain", "Light showers"),
    81: ("rain", "Showers"),
    82: ("rain", "Heavy showers"),
    85: ("rain", "Snow showers"),
    86: ("rain", "Heavy snow showers"),
    95: ("rain", "Storm"),
    96: ("rain", "Storm, hail"),
    99: ("rain", "Storm, heavy hail"),
}


def _icon(code: int) -> str:
    # legacy dock icon (render.py goldens depend on this exact mapping)
    if code == 0:
        return "sun"
    if code in (1, 2):
        return "part"
    if code == 3:
        return "cloud"
    if code in (51, 53, 55, 56, 57, 61, 63, 80):  # drizzle family, light showers
        return "drizzle"
    return "rain"  # heavy rain, snow, showers, storms — one umbrella icon


def _ficon(code: int) -> str:
    """Forecast icon for the touch UI (mockup convention: light rain is rain)."""
    return CONDS.get(code, ("cloud", "?"))[0]


def _desc(code: int) -> str:
    return CONDS.get(code, ("cloud", "Changeable"))[1]


def _hour_of(iso: str) -> int:
    return int(iso[11:13])


def _day_of(iso: str) -> str:
    return iso[:10]


def _from_api(payload: dict) -> tuple[Weather, dict]:
    """(legacy dock Weather, forecast dict) from one API response."""
    daily = payload["daily"]
    hourly = payload["hourly"]
    now = datetime.now()
    today = now.date().isoformat()
    now_h = now.hour

    # -- legacy dock fields (render.py / web.py keep working unchanged) --
    probs = [p for h, p in zip(hourly["time"], hourly["precipitation_probability"])
             if _day_of(h) == today and _hour_of(h) >= now_h]
    rain = max(probs) if probs else (daily["precipitation_probability_max"] or [0])[0]
    note = ""
    for h, p in zip(hourly["time"], hourly["precipitation_probability"]):
        hour = _hour_of(h)
        if _day_of(h) == today and hour >= now_h and p is not None and p >= 60:
            note = f"rain likely from {hour:02d}:00"
            break
    dock = Weather(
        icon=_icon(int(daily["weathercode"][0])),
        hi=round(daily["temperature_2m_max"][0]),
        lo=round(daily["temperature_2m_min"][0]),
        rain=int(rain or 0),
        note=note,
    )

    # -- full forecast for the touch UI --
    hours = []
    for h, t, p, w in zip(hourly["time"],
                          hourly["temperature_2m"],
                          hourly["precipitation_probability"],
                          hourly["wind_speed_10m"]):
        hr = _hour_of(h)
        if _day_of(h) == today and 6 <= hr <= 22:
            hours.append({"h": f"{hr:02d}:00",
                          "temp": round(float(t or 0), 1),
                          "precip": int(p or 0),
                          "wind": round(float(w or 0), 1)})
    days = []
    for i, (d, hi, lo, code, pop) in enumerate(zip(daily["time"],
                                                   daily["temperature_2m_max"],
                                                   daily["temperature_2m_min"],
                                                   daily["weathercode"],
                                                   daily["precipitation_probability_max"])):
        code = int(code or 0)
        days.append({"date": d, "hi": round(float(hi)), "lo": round(float(lo)),
                     "cond": _desc(code), "icon": _ficon(code),
                     "pop": int(pop or 0)})

    idx = min(range(len(hours)), key=lambda i: abs(int(hours[i]["h"][:2]) - now_h)) if hours else None
    if idx is not None:
        cur_code = next((int(c) for h, c in zip(hourly["time"], hourly["weathercode"])
                         if _day_of(h) == today and _hour_of(h) == int(hours[idx]["h"][:2])), 3)
        current = {"temp": hours[idx]["temp"], "low": days[0]["lo"],
                   "cond": _desc(cur_code), "icon": _ficon(cur_code),
                   "pop": dock.rain, "note": note}
    else:
        current = None
    return dock, {"current": current, "hours": hours, "daily": days}


def _fetch_payload() -> dict:
    with urllib.request.urlopen(URL, timeout=FETCH_TIMEOUT) as r:
        return json.load(r)


def fetch() -> Weather:
    """Live fetch. Raises on network/API trouble; callers decide the fallback."""
    dock, forecast = _from_api(_fetch_payload())
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name(CACHE.name + ".tmp")  # rename: readers never see half a file
    tmp.write_text(json.dumps({"fetched": datetime.now().isoformat(timespec="seconds"),
                               "icon": dock.icon, "hi": dock.hi, "lo": dock.lo,
                               "rain": dock.rain, "note": dock.note,
                               "forecast": forecast}))
    os.replace(tmp, CACHE)
    return dock


def _read_cache() -> dict | None:
    if not CACHE.exists():
        return None
    try:
        return json.loads(CACHE.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _from_cache(cached: dict) -> Weather:
    return Weather(cached["icon"], cached["hi"], cached["lo"], cached["rain"],
                   cached.get("note", ""))


def _fresh(iso: str, max_age) -> bool:
    """Cache timestamp vs now; tolerates tz-aware stamps (Z suffix) and naive ones."""
    try:
        t = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return False
    if t.tzinfo is not None:
        t = t.astimezone().replace(tzinfo=None)
    return datetime.now() - t < max_age


def current(max_age: timedelta = CACHE_TTL) -> Weather | None:
    """Cache-first dock accessor (legacy render path): refresh hourly, degrade to None."""
    cached = _read_cache()
    fresh = cached is not None and _fresh(cached["fetched"], max_age)
    if not fresh:
        try:
            return fetch()
        except Exception:  # no network, API down: stale cache beats nothing
            pass
    if cached is not None:
        return _from_cache(cached)
    return None


def refresh(max_age: timedelta = CACHE_TTL) -> bool:
    """Fetch if the cache is missing, old, or lacks the forecast. Raises on
    network trouble. True if a fetch happened."""
    cached = _read_cache()
    if cached is not None and "forecast" in cached and _fresh(cached.get("fetched"), max_age):
        return False
    fetch()
    return True


def forecast(now: datetime | None = None) -> dict | None:
    """Forecast for the touch UI from the cache alone (no network): hourly
    today + 7 daily, or None. An offline board keeps the morning's forecast for
    the rest of that day, but never shows yesterday's hours as today's."""
    cached = _read_cache()
    fc = (cached or {}).get("forecast")
    if not fc or not fc.get("daily"):
        return None
    if fc["daily"][0].get("date") != (now or datetime.now()).date().isoformat():
        return None
    return fc
