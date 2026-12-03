# Deploying to the Pi (HDMI kiosk, 1024x600)

The e-ink panel died; the display is now a Hosyond 7" IPS HDMI touchscreen and the
dashboard is a Chromium kiosk page served locally. Nothing here needs root: all files
live in the `eink` user's home.

## Repo files -> Pi locations

| repo file | on the Pi |
|---|---|
| `eink/` (whole package) | `~/e-ink/eink/` (venv at `~/e-ink/.venv`) |
| `data/goals.toml` | `~/e-ink/data/goals.toml` |
| `deploy/eink-kiosk.service` | `~/.config/systemd/user/` |
| `deploy/eink-kiosk-chromium.service` | `~/.config/systemd/user/` |

Deploy:

    rsync -a --exclude __pycache__ eink/ eink@eink:e-ink/eink/
    scp deploy/eink-kiosk*.service eink@eink:.config/systemd/user/
    ssh eink@eink systemctl --user daemon-reload

## Pi-side files (not in the repo, created once)

- `~/.config/labwc/autostart` — kiosk session: runs kanshi + xdg autostart, then
  `systemctl --user start graphical-session.target` (which pulls in both units).
  Replaces the stock autostart, so no desktop icons / panel / cursor apps.
- `~/.config/labwc/environment` — stock keymap plus `XCURSOR_THEME=Invisible`.
- `~/.icons/Invisible/` — 1x1 transparent cursor theme, so the kiosk has no visible
  pointer. Screen blanking is handled by labwc not starting the DPMS/blank helpers and
  by Chromium; `wlopm` can be used to re-enable if ever needed.

Both units are `enabled` (user units, tied to `graphical-session.target`):

    systemctl --user enable eink-kiosk.service eink-kiosk-chromium.service

`eink-kiosk-chromium` waits for `http://127.0.0.1:8080/health` before launching, so boot
order is automatic. The server binds 127.0.0.1 only.

## Forcing a screen (testing)

Any state, any data, on the panel or a laptop:

    http://127.0.0.1:8080/?at=2026-11-23T07:20          # morning
    ...?at=2026-11-23T12:20                             # between blocks
    ...?at=2026-11-23T19:05                             # evening
    ...?at=2026-11-26T09:00                             # empty day
    ...?data=/tmp/alldone.toml&at=2026-11-23T16:10      # all done
    ...?wx=0 / wx=1                                     # force weather dock off/on
    ...?data=/tmp/bad.toml                              # broken-file error screen

## Sudo-needing one-offs (Tim)

None outstanding. A power-cycle is enough to prove the boot path; sudo has never been
needed for the kiosk itself.
