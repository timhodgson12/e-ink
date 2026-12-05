#!/usr/bin/env python3
"""Goalboard desktop mirror: the Pi's board in a window on this machine.

There is no second server and no copy of the data. The script opens an SSH
local port-forward (over Tailscale) to the kiosk server on the Pi, which stays
bound to 127.0.0.1 there, and shows the same web UI in a chromeless Chrome
window. Anything ticked in the window is written to the Pi's state file, so
the panel shows it on its next minute refresh; the window re-reads the board
every 5 s (the `desk=1` flag in eink/webui/js/app.js).

    desktop/goalboard_mirror.py [--host kiosk@goalboard] [--query theme=dim]

Closing the window closes the tunnel. If the tunnel drops while the window is
open it is re-opened on the same local port; the page keeps the last board
meanwhile. Stdlib only.
"""
import argparse
import fcntl
import os
import signal
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP = "goalboard-mirror"
BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
PREFERRED_PORT = 18608      # stable when free, so Chrome remembers the window
RETRY = 5                   # seconds between reconnect attempts


def say(msg: str, *, error: bool = False) -> None:
    """Terminal and, when started from the app menu, a desktop notification."""
    print(f"{APP}: {msg}", file=sys.stderr, flush=True)
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Goalboard", "-i",
                        "dialog-error" if error else APP, "Goalboard", msg],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def free_port(preferred: int = PREFERRED_PORT) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("no free local port")


def ssh_command(args, port: int) -> list[str]:
    cmd = ["ssh", "-N",
           "-o", "BatchMode=yes",              # key auth only, never a password prompt
           "-o", "IdentitiesOnly=yes",
           "-o", "ExitOnForwardFailure=yes",
           "-o", "ConnectTimeout=10",
           "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3",
           "-L", f"127.0.0.1:{port}:127.0.0.1:{args.remote_port}"]
    identity = Path(args.identity).expanduser()
    if identity.is_file():
        cmd += ["-i", str(identity)]
    return cmd + [args.host]


def healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as r:
            return r.read().strip() == b"ok"
    except OSError:
        return False


def open_tunnel(args, port: int, timeout: float = 25) -> tuple[subprocess.Popen | None, str]:
    """Start ssh and wait for the Pi's /health through it. (proc, "") or (None, why)."""
    proc = subprocess.Popen(ssh_command(args, port), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            why = (proc.stderr.read() or "").strip().splitlines()
            return None, why[-1] if why else f"ssh exited with status {proc.returncode}"
        if healthy(port):
            return proc, ""
        time.sleep(0.3)
    close_tunnel(proc)
    return None, (f"ssh connected but nothing answered on the Pi's "
                  f"127.0.0.1:{args.remote_port} (is eink-kiosk running?)")


def close_tunnel(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()


def keep_tunnel(args, port: int, box: dict, stop: threading.Event) -> None:
    """Re-open the tunnel whenever ssh exits, until the window is closed."""
    down = False
    while not stop.wait(1):
        if box["ssh"].poll() is None:
            continue
        if not down:
            down = True
            say(f"connection to {args.host} lost, reconnecting…", error=True)
        proc, why = open_tunnel(args, port, timeout=15)
        if stop.is_set():
            close_tunnel(proc)
            return
        if proc:
            box["ssh"], down = proc, False
            say("reconnected")
        else:
            print(f"{APP}: still down: {why}", file=sys.stderr, flush=True)
            stop.wait(RETRY)


def browser_command(args, port: int, profile: Path) -> list[str]:
    exe = args.browser or next((b for b in BROWSERS if shutil.which(b)), None)
    if not exe:
        raise FileNotFoundError("no Chrome or Chromium found (tried: " + ", ".join(BROWSERS) + ")")
    query = "desk=1" + ("&" + args.query.lstrip("?&") if args.query else "")
    return [exe, f"--app=http://127.0.0.1:{port}/?{query}",
            f"--user-data-dir={profile}",   # own profile: own process, own window state
            f"--class={APP}",
            # first launch only (Chrome then remembers); the size includes the
            # title bar, and the page scales itself to whatever it gets
            "--window-size=1048,646",
            "--no-first-run", "--no-default-browser-check",
            "--password-store=basic",       # no keyring dialog for an empty profile
            "--disable-features=Translate,MediaRouter",
            "--disable-sync", "--disable-extensions"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--host", default=os.environ.get("GOALBOARD_HOST", "kiosk@goalboard"),
                    help="ssh destination of the Pi (default kiosk@goalboard, over Tailscale)")
    ap.add_argument("--identity", default=os.environ.get("GOALBOARD_IDENTITY", "~/.ssh/id_ed25519"),
                    help="ssh key (default ~/.ssh/id_ed25519)")
    ap.add_argument("--remote-port", type=int, default=8080, help="kiosk port on the Pi")
    ap.add_argument("--port", type=int, default=0, help="local port (default: a free one)")
    ap.add_argument("--query", default="", help="extra page switches, e.g. theme=dim")
    ap.add_argument("--browser", default="", help="Chrome/Chromium executable")
    args = ap.parse_args()

    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / APP
    data.mkdir(parents=True, exist_ok=True)
    lock = open(data / "lock", "w")
    try:  # a second Chrome on the same profile would hand off and exit at once
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        say("already running")
        return 0

    port = args.port or free_port()
    try:
        chrome = browser_command(args, port, data / "chrome")
    except FileNotFoundError as e:
        say(str(e), error=True)
        return 1

    ssh, why = open_tunnel(args, port)
    if not ssh:
        say(f"cannot reach the goalboard at {args.host}: {why}", error=True)
        return 1

    box, stop = {"ssh": ssh}, threading.Event()
    threading.Thread(target=keep_tunnel, args=(args, port, box, stop), daemon=True).start()
    def ended(signum, _frame):  # kill / logout: close the window and the tunnel too
        raise SystemExit(128 + signum)
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, ended)
    win = None
    try:
        # the lock must not leak into Chrome's helpers, which can outlive the window
        win = subprocess.Popen(chrome, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               close_fds=True)
        rc = win.wait()
    except KeyboardInterrupt:
        rc = 130
    except SystemExit as e:
        rc = e.code
    finally:
        stop.set()
        close_tunnel(win)  # same terminate-then-kill as the ssh tunnel
        close_tunnel(box["ssh"])
    return rc


if __name__ == "__main__":
    sys.exit(main())
