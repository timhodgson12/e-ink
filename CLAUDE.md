# Goalboard (desk goals display)

Hosyond 7" HDMI touchscreen (1024×600) on a Raspberry Pi 4 (`goalboard`), Chromium kiosk.
The e-ink panel, Pi Zero and printed stand it started with are retired.
`PLAN.md` is the live checklist: read it first, tick items as they land.

- `eink/kiosk.py` — the server the Pi runs: static `eink/webui/` plus a JSON API,
  127.0.0.1 only. `eink/boardstate.py` merges `data/goals.toml` (hand-edited plan, never
  written by the app) with `data/goals.state.json` (everything ticked on the glass).
- `eink/webui/` — the touch UI, plain HTML/CSS/JS, promoted from `design/touch/`.
  Keep the two in step for anything visual; gesture handling was tuned on the panel.
- `tests/e2e/` — browser audit of the real server (`audit.js`) and panel tooling.
- `deploy/` — systemd user units and the deploy steps.
- `desktop/` — mirror window for the Linux desktop: SSH port-forward to the Pi's server plus a
  Chrome app window (`?desk=1`). No second server, no copy of the data.
- Legacy, kept green: `eink/render.py` (e-ink panel image, goldens), `eink/web.py`
  (first server-rendered kiosk page), `eink/state.py`, `eink/display.py`.
- `cad/stand.py` — superseded enclosure; parametric CadQuery model; prints an interference check and writes `design/stl/`.
  Constants marked VERIFY/assumed are unmeasured.
- `cad/render_blender.py` — headless renders into `design/`.

Commands are at the bottom of `PLAN.md`. Run pytest after any change; a deliberate change to
the legacy render needs `UPDATE_GOLDEN=1`. Tests that involve "today" pin the clock with `at=`.
