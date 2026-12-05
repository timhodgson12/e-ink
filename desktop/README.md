# Goalboard on the desktop (mirror window)

The same board the panel shows, in a window on this machine. There is one server
and one data store, both on the Pi: the launcher opens an SSH local port-forward
over Tailscale to the kiosk server on the Pi (`127.0.0.1:8080` there, still
loopback-only) and shows its web UI in a chromeless Chrome window. A tick in the
window is written to the Pi's `goals.state.json`; the panel shows it at its next
minute refresh. A tick on the glass shows in the window within about 5 s.

## Run

    desktop/goalboard_mirror.py

Needs: Tailscale up, key login to `kiosk@goalboard` (`~/.ssh/id_ed25519`, no
password is ever asked for), Google Chrome or Chromium. Python stdlib only.

- Closing the window closes the tunnel.
- Pi unreachable at start: a message on stderr and a desktop notification, exit 1.
- Tunnel drops while open: a notification, then it reconnects on the same local
  port every few seconds; the page keeps the last board meanwhile, and a tick
  made while down is reverted with "Could not save".
- One instance at a time (a second launch says "already running").
- Local port: 18608 when free, otherwise any free port.
- Options: `--host` / `$GOALBOARD_HOST`, `--identity` / `$GOALBOARD_IDENTITY`,
  `--remote-port`, `--port`, `--browser`, `--query` (extra page switches, see below).
- Chrome profile and window position: `~/.local/share/goalboard-mirror/`.

## Install into the app menu

    desktop/install.sh

Copies the launcher to `~/.local/bin/goalboard-mirror` and writes
`~/.local/share/applications/goalboard-mirror.desktop` ("Goalboard") and
`~/.local/share/icons/hicolor/scalable/apps/goalboard-mirror.svg`, plus a trusted
copy of the entry on the desktop (`~/Desktop/goalboard-mirror.desktop`). The entry
names the icon by its full path, so it does not depend on the icon-theme cache.
The copy means the menu entry does not depend on this checkout; re-run after
changing the launcher. Uninstall: delete those four files.

## How the page differs from the panel

The launcher opens `/?desk=1`. That switch (in `eink/webui/js/app.js` and
`css/app.css`, mirrored in `design/touch/`) only:

- shows the mouse pointer (the kiosk hides it),
- scales the 1024×600 page to the window, so the window can be resized,
- makes ←/→ change day (a mouse drag works like the swipe too),
- re-reads `/api/board` every 5 s while the window is visible (the panel: once a
  minute), re-rendering only when the board changed.

The panel never sets `desk`, so its behaviour and its one request a minute are
unchanged. The mirror adds one small local request per 5 s on the Pi while its
window is open and visible, none when minimised or closed.

Night is mirrored faithfully: 22:30–06:30 the window shows the reduced night
screen, and a click on "Full screen" wakes it until morning, as a tap does on the
glass (each screen wakes on its own). To override from the desktop only, pass the
existing page switches: `--query theme=dim` (day colours at night) or
`--query state=day` (never the reduced screen; also skips the morning/evening
screens).

A window that is open during a deploy reloads itself: `/api/board` carries a
`ui` stamp of the `eink/webui/` files, and the page reloads when it changes.

The web UI is served by the Pi, so `desk=1` needs the Pi's `eink/webui/` to be at
least this version (see `deploy/README.md`).
