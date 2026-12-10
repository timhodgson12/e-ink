"""Touch kiosk server: the approved front-end plus a small JSON API.

Serves the static app from eink/webui/ and a JSON API on 127.0.0.1 only, for
Chromium --kiosk on the panel. goals.toml is merged with the state file
(eink.boardstate) on every read, so hand edits to the plan show up on the next
minute tick without a restart.

    python -m eink.kiosk [--port 8080]

GET /api/board?at=...&data=...  everything the front-end renders, or {error}
POST /api/goal   {date, text, done}
POST /api/habit  {name, date, done}        (today; yesterday until noon)
POST /api/carry  {action: move|unmove|drop|restore, text}
POST /api/picks  {date, picks, confirmed}  (tomorrow's top-3; picks [] clears)
POST /api/reset  {action: run|undo}        (run: roll open goals + past blocks onto
                                            today; optional roll/delete selections
                                            move or remove exactly the listed items)

The same ?at= / ?data= / ?wx= overrides as the old page work on /api/board, so
scenarios stay reproducible test hooks.
"""
import argparse
import json
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .boardstate import Board
from .weather import forecast as weather_forecast
from .weather import refresh as weather_refresh

ROOT = Path(__file__).resolve().parent.parent
WEBUI = Path(__file__).resolve().parent / "webui"

CONTENT = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".ttf": "font/ttf",
    ".png": "image/png",
}

FONTS = ("Ubuntu-B.ttf", "Ubuntu-M.ttf", "Ubuntu-R.ttf")
MAX_BODY = 64 * 1024
WEATHER_POLL = 600  # seconds between "is the cache stale?" checks


def _now(qs: dict) -> datetime:
    if "at" in qs:
        try:
            return datetime.fromisoformat(qs["at"])
        except ValueError:
            pass  # a bad ?at must not blank the board; wall clock wins
    return datetime.now()


def _goals_path(qs: dict) -> Path:
    """?data= picks another plan, but only a .toml inside data/: the server
    also writes a state file next to whatever it is pointed at."""
    data = (ROOT / "data").resolve()
    if "data" not in qs:
        return data / "goals.toml"
    p = (ROOT / qs["data"]).resolve()
    if p.suffix != ".toml" or not p.is_relative_to(data):
        raise ValueError("data= must name a .toml file inside data/")
    return p


def build_board(qs: dict) -> dict:
    """The full payload for /api/board. Weather trouble degrades to null;
    goals.toml trouble comes back as {error} for the error screen."""
    now = _now(qs)
    out = Board(_goals_path(qs)).board(now)
    if not out.get("error"):
        wx = None
        if qs.get("wx") != "none":
            try:
                wx = weather_forecast(now)  # cache read only, never the network
            except Exception:  # never let weather trouble blank the screen
                wx = None
        out["weather"] = wx
    return out


def ui_stamp() -> str:
    """Changes whenever a file of the web UI changes. The page reloads itself
    when the stamp in /api/board is not the one it loaded with, so a window open
    across a deploy (the desktop mirror above all) picks up the new UI."""
    files = [f for f in WEBUI.rglob("*") if f.is_file()]
    return f"{len(files)}-{max((f.stat().st_mtime_ns for f in files), default=0)}"


def _weather_loop() -> None:
    """Keeps data/weather.json fresh off the request path, so a slow or absent
    network can never hold up a page load."""
    while True:
        try:
            weather_refresh()
        except Exception:
            pass  # offline: the next pass retries
        time.sleep(WEATHER_POLL)


class Handler(BaseHTTPRequestHandler):
    server: "Server"

    # ---------- GET ----------

    def do_GET(self) -> None:  # noqa: N802 (stdlib signature)
        url = urlparse(self.path)
        if url.path == "/health":
            return self._send(b"ok", "text/plain")
        if url.path in ("/", "/index.html"):
            return self._file(WEBUI / "index.html")
        if url.path.startswith("/font/") and url.path.endswith(".ttf"):
            name = Path(url.path).name
            if name in FONTS:
                return self._file(WEBUI.parent / "fonts" / name)
            return self._send(b"not found", "text/plain", 404)
        static = (WEBUI / url.path.lstrip("/")).resolve()
        if url.path.startswith(("/css/", "/js/")) and static.is_file() \
                and static.is_relative_to(WEBUI):
            return self._file(static)
        if url.path == "/api/board":
            qs = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                payload = json.dumps({**build_board(qs), "ui": ui_stamp()}).encode()
            except Exception as e:  # pragma: no cover - defensive
                payload = json.dumps({"error": f"{type(e).__name__}: {e}", "ui": ui_stamp()}).encode()
            return self._send(payload, "application/json", no_cache=True)
        return self._send(b"not found", "text/plain", 404)

    def _file(self, path: Path) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            return self._send(b"not found", "text/plain", 404)
        ctype = CONTENT.get(path.suffix, "application/octet-stream")
        return self._send(data, ctype, cache="max-age=60")

    # ---------- POST ----------

    def do_POST(self) -> None:  # noqa: N802 (stdlib signature)
        url = urlparse(self.path)
        routes = {"/api/goal": self._goal, "/api/habit": self._habit,
                  "/api/carry": self._carry, "/api/picks": self._picks,
                  "/api/reset": self._reset}
        fn = routes.get(url.path)
        if fn is None:
            return self._send(b'{"error":"no such endpoint"}', "application/json", 404)
        # JSON only: a form post from some other page cannot carry this content
        # type without a preflight, which this server never answers
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(b'{"error":"JSON only"}', "application/json", 415)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= MAX_BODY:
                return self._send(b'{"error":"body too large"}', "application/json", 413)
            body = json.loads(self.rfile.read(length)) if length else {}
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except ValueError:
            return self._send(b'{"error":"bad JSON"}', "application/json", 400)
        qs = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            res = fn(body, qs)
        except Exception as e:
            msg = json.dumps({"error": f"{type(e).__name__}: {e}"}).encode()
            return self._send(msg, "application/json", 400)
        out = b'{"ok":true}' if res is None else json.dumps(res).encode()
        return self._send(out, "application/json")

    def _board_for(self, qs: dict) -> tuple[Board, datetime]:
        return Board(_goals_path(qs)), _now(qs)

    def _goal(self, body: dict, qs: dict) -> None:
        board, now = self._board_for(qs)
        board.set_goal(body.get("date", ""), str(body.get("text", "")),
                       bool(body.get("done")), now)

    def _habit(self, body: dict, qs: dict) -> None:
        board, now = self._board_for(qs)
        board.set_habit(str(body.get("name", "")), body.get("date", ""),
                        bool(body.get("done")), now)

    def _carry(self, body: dict, qs: dict) -> None:
        board, now = self._board_for(qs)
        board.carry(str(body.get("action", "")), str(body.get("text", "")), now)

    def _picks(self, body: dict, qs: dict) -> None:
        board, now = self._board_for(qs)
        picks = body.get("picks", [])
        if not isinstance(picks, list):
            raise ValueError("picks must be a list")
        board.set_picks(body.get("date", ""), picks, body.get("confirmed"), now)

    def _reset(self, body: dict, qs: dict) -> dict:
        board, now = self._board_for(qs)
        action = str(body.get("action", "run"))
        if action == "run":
            # absent selections keep the sweep-everything behaviour; present
            # ones must validate against the server's own candidate set
            return board.reset(now, body.get("roll"), body.get("delete"))
        elif action == "undo":
            board.reset_undo(now)
        else:
            raise ValueError(f"unknown reset action {action!r}")

    # ---------- plumbing ----------

    def _send(self, body: bytes, ctype: str, status: int = 200,
              no_cache: bool = False, cache: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if no_cache else (cache or "no-cache"))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-") -> None:  # journal: failures only
        if isinstance(code, HTTPStatus):
            code = code.value
        if str(code)[:1] in ("4", "5"):
            super().log_request(code, size)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    threading.Thread(target=_weather_loop, daemon=True).start()
    Server((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
