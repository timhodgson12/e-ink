# Deploying the goalboard (Pi 4, 1024x600 touch kiosk)

A Raspberry Pi 4 (`goalboard`, user `kiosk`, reachable over Tailscale only) drives a
Hosyond 7" HDMI touchscreen. Chromium in kiosk mode shows the touch UI served by
`eink.kiosk` on `127.0.0.1:8080`. Nothing here needs root.

    SSH="ssh -o BatchMode=yes -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519"

## Repo files -> Pi locations

| repo | on the Pi |
|---|---|
| `eink/` (package, incl. `webui/` and `fonts/`) | `~/goalboard/eink/` |
| `data/goals.toml` | `~/goalboard/data/goals.toml` (the plan; the app never writes it) |
| `deploy/eink-kiosk.service`, `deploy/eink-kiosk-chromium.service` | `~/.config/systemd/user/` |

Created on the Pi, never in the repo:

- `~/goalboard/.venv` — `python3 -m venv .venv` (the kiosk server is stdlib only).
- `~/goalboard/data/goals.state.json` — everything ticked on the glass: completion,
  habit ticks, carry decisions, tomorrow's picks, and a snapshot of each day's plan.
  **Never overwrite or delete it on deploy.** A state file that will not parse is
  moved to `goals.state.json.corrupt` and a fresh one started.
- `~/goalboard/data/weather.json` — forecast cache, refreshed hourly by the server.
- `~/goalboard/data/kiosk.env` — optional, `EINK_LAT=` / `EINK_LON=` for the weather
  location. Without it the forecast is for a placeholder location.
- `~/.config/labwc/autostart` — starts both units once the Wayland session is up
  (`graphical-session.target` cannot be started by hand on trixie) and a plain
  keyring so Chromium shows no password dialog.

## Deploy code

    rsync -a --delete --exclude __pycache__ -e "$SSH" eink/ kiosk@goalboard:goalboard/eink/
    rsync -a -e "$SSH" deploy/eink-kiosk*.service kiosk@goalboard:.config/systemd/user/
    $SSH kiosk@goalboard 'systemctl --user daemon-reload && systemctl --user restart eink-kiosk eink-kiosk-chromium'

Both units are enabled (`systemctl --user enable eink-kiosk eink-kiosk-chromium`).
The Chromium unit waits for `/health`, so start order takes care of itself, and both
restart on failure.

## Update the plan

    rsync -a -e "$SSH" data/goals.toml kiosk@goalboard:goalboard/data/

The page re-reads the board every minute: no restart. A file that does not parse
puts the error screen up until it is fixed.

## Check it

    $SSH kiosk@goalboard 'systemctl --user is-active eink-kiosk eink-kiosk-chromium; curl -s 127.0.0.1:8080/health'
    $SSH kiosk@goalboard 'WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 grim -' > panel.png   # what the compositor shows

## Forcing a screen (test hooks)

Query switches on `http://127.0.0.1:8080/`, listed at the top of
`eink/webui/js/app.js`: `at=2026-12-03T10:42` pins the clock, `data=data/story.toml`
picks another plan (only `.toml` files inside `data/`), `state=`, `screen=week|month`,
`theme=night`, `wx=none`, `bad=1`. `tests/e2e/panel_sweep.sh` walks them on the panel
through a temporary unit drop-in and removes it afterwards.

## Desktop mirror

`desktop/` puts the same board in a window on the Linux desktop through an SSH
port-forward; the Pi stays the only server and data store. See `desktop/README.md`.
Its `?desk=1` page switch lives in `eink/webui/`, so it reaches the Pi with the
normal code deploy above (static files: no restart needed).
