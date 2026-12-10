# E-ink goals display — plan & checklist

Desk display: **Hosyond 7" IPS HDMI capacitive touchscreen, 1024×600, colour** + Raspberry
Pi Zero 2 W, showing today's goals, time blocks and habits as a Chromium kiosk
(the 800×480 1-bit Waveshare e-ink panel died 2026-12, see §1a; enclosure work is
superseded).

Status legend: [ ] todo · [x] done · [?] needs Tim

## 1a. Hardware change (2026-12-03): e-ink → HDMI LCD
The Waveshare panel never reported ready (§A below) and is retired; the enclosure
(§C) and the e-ink driver path are superseded, kept for the record only. Replacement,
already on the desk and driving the Pi at 1024×600 over HDMI (labwc, autologin):
- Hosyond 7" IPS 1024×600 HDMI + USB-C touch, `HDMI-A-1`, colour
- Same Pi Zero 2 W + PiSugar; Raspberry Pi OS trixie, lightdm → labwc (Wayland)
- UI: the approved design re-targeted to 1024×600 as a local web page
  (`eink/web.py`) in Chromium `--kiosk`; same layout grammar, colour only for
  done-ticks and the error heading

## 0b. LCD kiosk build
- [x] `eink/web.py` — stdlib HTTP server on 127.0.0.1:8080; reuses `state.py`/`weather.py`
      and `render.screen_name()`; one page, 1024×600, no scrollbars, no network assets
      (Ubuntu fonts served from the package), minute tick via `/fragment` swap, no reload
- [x] Test hooks: `?at=<ISO time>`, `?data=<file>`, `?wx=0|1` on any URL
- [x] `render.screen_name()` extracted so panel renderer and web UI share one state
      machine; goldens unchanged, pytest green (25)
- [x] User units `deploy/eink-kiosk{,-chromium}.service` (enabled, `graphical-session.target`),
      chromium gated on the server's `/health`, kiosk flags: no first-run/restore/translate
      prompts, `--no-memcheck` (Pi's low-RAM dialog), invisible cursor theme, no panel/desktop.
      `Restart=always` on both (2026-12-03): chromium exited cleanly when the Wayland session
      bounced and `on-failure` left the panel dark for hours
- [x] `deploy/README.md` — what lives where, how to redeploy, how to force a screen
- [x] Server-side screen verified on the panel output via `grim` over SSH (2026-12-03):
      pre-day state renders correctly; error screen shown + auto-recovered while
      `goals.toml` was mid-edit, as designed
- [ ] Screen-verified via `grim` capture: every screen on the physical panel (blocked: needs
      power-cycle, §0b note; compositor output already verified via `grim`, 2026-12-03). The
      camera is no longer available — `grim` over SSH (see `deploy/README.md`) is the way to
      check what the panel shows
- [x] 30 min soak (2026-12-03 05:39→06:52): both units up, 100 MiB free at end vs 94 at start;
      chromium bounced twice in the first minutes (recovered by `Restart=always`, no journal kept)
      then stable 73 min
- [?] Tim: one power-cycle so the boot path (autologin → units → kiosk) can be verified by
      `grim` screenshot

## 0c. Touch kiosk (2026-12-03): the approved mockups become the app

The `design/touch/` mockups are promoted to the real kiosk front-end (`eink/webui/`,
served by `eink/kiosk.py` from inside the package — no build step, no frameworks, no
network assets). The old server-rendered page (`eink/web.py`) is superseded but kept
green in tests. Deploy target is the Pi 4 `goalboard`, user `kiosk`.

- [x] `eink/boardstate.py` — state store: JSON next to `goals.toml`, atomic writes
      (temp + rename); per-day completion, habit ticks, carry decisions, wrap-up
      picks; past-day plan snapshots so history survives edits to `goals.toml`;
      merge of plan + state is what the API serves
- [x] `eink/kiosk.py` — HTTP server (stdlib, 127.0.0.1 only): static `webui/`,
      `GET /api/board` (everything the mockup DATA held + carry/wrap + error state),
      write endpoints: goal tick, habit tick, carry move/drop/restore, picks save/clear
- [x] `eink/webui/` — mockup front-end verbatim (gestures untouched), `js/data.js`
      replaced by `/api/board`, mutations optimistic via API with rollback, scenario
      query switches kept as test hooks
- [x] `eink/weather.py` — hourly + 7-day forecast added, same disk cache, unavailable
      ⇒ null (dock disappears); display °F / mph (render-layer, as mockup)
- [x] Night: `theme=night` + reduced screen auto by clock (see defaults below); tap wakes
- [x] `deploy/` — Pi 4 units (server + Chromium gated on `/health`, wayland kiosk
      flags, no memcheck, no debug port), rsync target `kiosk@goalboard:~/goalboard`,
      documented in `deploy/README.md`
- [x] Tests: plan+state merge, every write endpoint, atomic write, unreadable-goals
      error, weather unavailable
- [x] Headless Chrome 1024×600 vs real server: every `capture.js` scenario, both
      themes, measured (errors / overflow / clipped text / target size / contrast)
      vs the mockup captures
- [x] Scripted touch vs real server: swipes both directions from every region, tap
      after swipe, tick/untick/undo, toast expiry, habits, weather modal, wrap-up
      picks + confirm, carry-over; persistence across server restart; live
      `goals.toml` edit reflected ≤ 1 min
- [x] On the Pi: deployed, units enabled, one reboot → kiosk up unattended; `grim`
      capture per screen; camera cross-check; 30 min soak with memory start/end
- [x] Retire the hand-run kiosk and `~/touch` on the Pi

- [x] Review pass (2026-12-04): state file saved only when it changes (was rewritten
      on every minute poll); corrupt state kept aside as `.corrupt`; weather fetched by
      a background thread, never inside a page load, and a cache from another day is
      not served; `data=` confined to `data/*.toml`; writes need JSON and an existing
      goal/habit; night colours from 20:00 as decided (code had 22:30); a `goals.toml`
      that stops parsing now raises the error screen on the running page; the board
      follows midnight; request failures are logged; tests no longer depend on the date
- [x] Reset button (2026-12-09): top-bar Reset → confirm screen → rolls every open
      goal and every block from past days onto today (`POST /api/reset`, undo in the
      toast); done goals and the past days themselves untouched; dropped carry goals
      stay dropped
- [x] Reset dialog redesign (2026-12-10, `design/reset-dialog-proposal-2026-12-09.md`):
      per-row tick = move / ✕ = delete, newest day first, dropped goals listed
      unticked; All/None chips, live counts, Apply disabled at zero;
      `POST /api/reset` run takes an explicit roll/delete selection (absent =
      old sweep; unknown entries → 400; deletions edit the day snapshot, undo
      restores them); toast `Moved X · deleted Y`, one combined undo.
      Mirrored in `design/touch/`
- [x] Weather location set on the Pi: Columbus, Ohio (`EINK_LAT` / `EINK_LON` in
      `~/goalboard/data/kiosk.env`)
- [ ] Tim: one-minute finger test on the glass (swipe days, tick, undo, habits,
      weather, wrap-up picks)

## 0d. Desktop mirror (2026-12-04)

The panel's board in a window on the Linux desktop; one state, on the Pi.

- [x] `desktop/goalboard_mirror.py` — SSH local forward over Tailscale to the Pi's
      `127.0.0.1:8080` (server still loopback-only), waits for `/health`, Chrome
      `--app` window with its own profile; tunnel closed with the window, re-opened
      if it drops, clear message if the Pi is unreachable
- [x] `?desk=1` page switch (`eink/webui/`, visual part mirrored in `design/touch/`):
      pointer shown, page scaled to the window, ←/→ change day, board re-read every
      5 s while visible. Panel unchanged. Night mirrored faithfully (click wakes);
      `--query theme=dim` / `state=day` override from the desktop only
- [x] `desktop/install.sh` — launcher copy in `~/.local/bin`, app-menu entry, icon
- [x] Verified live (2026-12-04): habit ticked in the window → Pi `/api/board`,
      unticked again; tick via the Pi's API → window within 7 s; tunnel killed →
      reconnected; window closed → tunnel gone. `app.js`/`app.css` copied to the Pi
- [ ] Tim: try it from the app menu ("Goalboard"); say if the night screen should
      be skipped on the desktop by default

### Defaults pending Tim (each a small change to reverse)

Unconfirmed; built as stated so Tim can flip any one of them cheaply:

1. **Carry-over** — every goal left open yesterday is offered on the morning screen;
   *Today* moves it (top of today's list), *Drop* archives it in the state file
   (never deletes).
2. **Tomorrow's top 3** — pinned above the rest of that day's goals; order otherwise
   untouched.
3. **Past days read-only** — except habits, tickable for yesterday until noon.
4. **Habit streaks** — any missed day breaks the streak; no rest days.
5. **Night** — reduced screen 22:30–06:30; night theme from 20:00 (until 06:30).
6. **Evening** — goals stay tickable after 18:00 inside the wrap-up; tomorrow is a
   read-only plan.
7. **Week/Month** — tap-through to the day; no extra back gesture.

## 0. Proposals
- [x] UI mockup, native 800×480 1-bit — `design/ui_mockup.png` (`eink/render.py`)
- [x] Stand proposal — `design/stand_proposal.png`, STLs in `design/stl/`, `design/stand.step` (`cad/stand.py`)
- [x] Tim approved UI and stand direction (2026-11-23)

## 1. Hardware

### BOM
| Item | Qty | Status |
|---|---|---|
| Waveshare 7.5" raw e-ink panel, 800×480 | 1 | have |
| Waveshare Universal e-Paper Raw Panel Driver HAT (with FFC extension + adapter), wired to the Pi by its 9-wire jumper cable | 1 | have, wired |
| Raspberry Pi Zero 2 W with 2×20 header | 1 | have |
| PiSugar S, 1200 mAh UPS board (pogo pins under the Pi, charges over USB-C) | 1 | have |
| microSD ≥ 8 GB | 1 | have |
| USB-C cable + 5 V 2 A supply (charges the PiSugar, which powers the Pi) | 1 | ? |
| M2×6 self-tapping pan-head screws (plate ears → frame chin) | 2 | ? |
| M3×40 countersunk hex-socket screws, from the kit (foot → plate bosses, driven from the rear) | 4 | have |
| M3 heat-set inserts, ≤ 6 mm long, for a 4.0 mm hole (pressed into the plate's boss tips) | 4 | have |
| Double-sided foam tape, 1 mm (battery → plate, HAT → plate, behind panel) | 1 | ? |
| Printed: frame, back plate, foot | 1 each | designed, not printed |

The PiSugar's own four screws take the Pi's mounting holes, so the enclosure holds the stack
in a cradle instead of on standoffs (no M2.5 screws needed). The HAT is not stacked on the header:
it sits in its own cradle beside the Pi.

### Measured (Tim, calipers, 2026-11-26)
- Panel thickness 1.12 mm
- PiSugar + Pi + upright jumper housings: 36.1 mm (battery face → jumper tops)
- Pi length 65.48 mm, driver HAT length 65.69 mm, FFC adapter board 30.44 mm long
- PiSugar USB-C sits on the same long edge as the Pi's ports (seen in the stack photo)

### Still to verify
- [?] Panel variant on the label: plain B/W **V2** vs **(B)** tri-colour vs **(G)**/HD — decides the driver
- [?] Panel bottom border (assumed 8.9 mm), FPC tail position/width/length, and which face of the glass it
      leaves from — measure on the dead panel before reprinting
- [?] Estimates inside the 36.1 mm stack: Pi PCB 16.5 mm above the battery face (sets the microSD
      window and port notch, both oversized to cover it); HAT thickness 13 mm
- [?] PiSugar power switch location

## 2. Prerequisites — access for Claude
- [?] **Interim: Pi 5 as the bridge** until the Zero 2 W's SD reader arrives (Wed 2026-11-25 evening).
      Same 40-pin header, so the driver HAT fits. Pi 5 needs the gpiozero/lgpio-based Waveshare driver
      (RPi.GPIO does not work on a Pi 5). Does not fit the printed foot — bench use only.
- [x] Raspberry Pi 4 Model B 4 GB up (2026-12-03), replacing the Pi Zero 2 W (`eink`, retired):
      Raspberry Pi OS 64-bit desktop (trixie), hostname `goalboard`, user `kiosk`, Wi-Fi power saving off.
      On the `nacho-iot` SSID
- [x] Tailscale-only access: `ssh -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 kiosk@goalboard`
      (100.115.244.87; passwordless sudo; ufw denies all inbound except on `tailscale0`, so no LAN SSH)
- [x] No camera on the display any more (the Gizmo camera is gone): the screen is checked by
      capturing the compositor output with `grim` over SSH — `deploy/README.md` § Check it
- [?] Printer + filament choice (prusa-print skill → CORE One). Matte dark PETG/PLA suggested.

## 3. Decisions (Tim)
- [x] Goals / habits live in `data/goals.toml` (Tim, 2026-11-23). Open: how the file reaches the Pi (rsync/git pull from the PC, or edit on the Pi)
- [?] How are goals ticked off? (phone web page served by the Pi, physical button, or source app only)
- [?] Working-day window for the timeline (assumed 08:00–18:00)

## 4. Build phases
Phases A–C are independent and can go to parallel sub-agents once §0–3 are settled;
D and E need hardware on the desk.

### A. Display driver (`eink/display.py`, `eink/main.py`) — **SUPERSEDED by §1a** (code kept)
- [x] `EpdDisplay` wrapper (full + partial refresh, sleeps between updates) — **untested, no hardware yet**
- [x] Refresh policy: redraw each minute if changed, full refresh on start and hourly
- [x] Test pattern for the camera loop — `python -m eink.testpattern`, `design/testpattern.png`
- [x] `PngDisplay` backend so everything runs on a PC
- [x] Driver on the Pi (2026-11-27): Waveshare `e-Paper` repo, Python lib only, in `~/waveshare-e-Paper`, linked
      into `~/e-ink/.venv` by a `.pth` file. `epd7in5_V2` imports; `init_part` / `display_Partial` exist
- [ ] First picture — blocked (2026-11-30): the panel never reports ready. With HAT power on, BUSY is held
      low (reads 0 under pull-up and pull-down) through reset, power-on (0x04) and power-off; with HAT power
      off it floats. Same result with the panel tail straight into the HAT and through the adapter +
      extension after reseating, no undervoltage. Earlier Pi reboots during panel power-on (a short in the
      adapter/extension chain) are gone since reseating. Suspect: the panel's bonded tail was creased hard
      while fitting the enclosure; it cannot be replaced, so that means a new panel. Then check
      polarity/rotation

### B. Data + rendering (`eink/render.py`, `eink/state.py`)
- [x] State loaded from a TOML file (`data/goals.example.toml` → copy to `data/goals.toml`); default until §3 is decided
- [x] Edge cases: no current block, >3 goals, long titles, blocks outside the window, empty day, unreadable file
- [x] Snapshot tests (`tests/`, goldens in `tests/golden/`)
- [x] Overlapping blocks are drawn on top of each other (not laid out side by side)
- [x] Approved design ported (2026-11-26, direction A + weather dock): day screen, morning / between /
      evening / empty / all-done states, weather dock under the timeline — `eink/render.py`
- [x] Weather: Pi-side cached Open-Meteo fetch (no key, hourly), degrades to no dock — `eink/weather.py`;
      goldens + state-selection tests regenerated

### C. Enclosure (`cad/`) — **SUPERSEDED by §1a** (no enclosure for the LCD yet)
- [ ] Update constants from caliper measurements
- [x] Retention: plate hooks into the top wall on two tabs + 2× M2 into the chin (the chin is 3.3 mm deep
      there, too shallow for the kit's M3)
- [x] Foot fastened from the rear (2026-11-26): 4× M3×40 countersunk, heads flush in the rear wall, down guide
      columns in the foot into 14.5 mm bosses on the plate, an M3 heat-set insert in each boss tip
      (4.0 mm hole, 6.5 deep; `M3_INSERT = False` gives a 2.6 mm self-tapping pilot instead). Foot is 158 wide
      (was 155) to fit the bosses; boards have not moved. Frame unchanged; **plate and foot must be reprinted**
- [x] Tail relief reworked (2026-11-30) after the first panel's tail was creased: the tail now turns in an open
      3 mm-radius loop below the glass edge (was a ~1 mm fold in the 2.2 mm gap). Frame relief floor down to
      4.0 (1.6 mm of frame left under it), plate slot replaced by a notch open at the bottom edge so nothing
      is threaded, foot floor opened where the loop comes up. Loop envelope is in the interference check.
      **Frame, plate and foot must all be reprinted**
- [x] Tim's inserts suit the 4.0 mm × 6.5 mm hole (`INSERT_R`, `INSERT_L`), confirmed 2026-11-27
- [x] Fit-test coupon — `design/stl/print_coupon_frame.stl`, `print_coupon_plate.stl`
- [ ] Print coupon, adjust clearances, then slice + print frame, plate, foot
- [x] Foot reworked from caliper measurements (2026-11-26): 155 wide × 53 deep, Pi stack and HAT side by side in cradles,
      port notch on top, microSD window, floor notches for the plate's ear screws
- [ ] microSD sits ~8.5 mm inside the foot's side window: tweezers
- [ ] FFC extension + adapter stow in the ~30 mm of free depth behind the HAT — check on assembly

Assembly order (everything after step 2 is done from the back; the foot comes off alone):
1. Panel face down into the frame pocket; foam pad behind it. Leave the tail hanging straight out past the
   bottom edge — never fold or pinch it, it cannot be replaced.
2. Back plate: press the four inserts into the boss tips with a soldering iron first, flush or just below.
   Hook the two top tabs, swing down so the bottom notch drops over the tail, 2× M2×6 through the ears.
   Then let the tail roll back in a loose loop through the relief and up behind the plate.
   These stay reachable with the foot on (driver along the underside, through the foot's floor notches).
3. Electronics onto the plate: PiSugar + Pi stack into the left cradle (foam tape under the battery), HAT into
   the right cradle, jumper cable between them, FFC → adapter → HAT, adapter stowed behind the HAT.
   Test the display now, while everything is exposed.
4. Foot straight on over the bosses, then 4× M3×40 from the rear until the heads are flush. Snug only:
   the inserts are pulled toward the boss tips. To service, undo the four screws and pull the foot off.

### D. Integration — **e-ink items superseded by §1a; kiosk items in §0b**
- [x] ~~systemd service + timer on the Pi~~ → user units `eink-kiosk{,-chromium}`, boot-to-dashboard < 60 s (pending `grim` check, §0b)
- [ ] Assemble the LCD into a stand/enclosure (future; §C knowledge carries over)

### E. Polish
- [ ] Goal check-off input path
- [ ] Night mode / quiet hours, low-contrast-safe layout tweaks from screen-capture review

## Commands
- Tests: `.venv/bin/python -m pytest -q` (regenerate goldens with `UPDATE_GOLDEN=1`)
- Kiosk server (PC or Pi): `.venv/bin/python -m eink.kiosk --port 8080`; test hooks
  `?at=2026-12-03T10:42`, `?data=data/story.toml`, `?wx=none` (see `deploy/README.md`)
- Browser audit against the real server: `node tests/e2e/audit.js` (needs Chrome;
  about 4 min); regenerate its dataset with `.venv/bin/python tests/e2e/gen_story.py`
- Deploy to the Pi: see `deploy/README.md`
- Desktop mirror window: `desktop/goalboard_mirror.py` (app menu: `desktop/install.sh`; see `desktop/README.md`)
- Legacy panel render: `.venv/bin/python -m eink.main --once --data data/goals.example.toml --at 2026-11-23T10:42 --out design/ui_mockup.png`
- CAD + interference check (superseded): `.venv/bin/python cad/stand.py`
- Renders: `blender -b --python cad/render_blender.py`
