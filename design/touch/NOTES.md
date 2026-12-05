# Touch mockups — screens, gestures, data needs

Mockups for the 7" 1024×600 touchscreen. HTML/CSS/vanilla JS in this directory;
no server, no build step, no frameworks. Open `index.html` with a `?` scenario
(see below) or browse `contact_sheet.png`. Nothing here is implemented in `eink/`
yet — this page exists so Tim can approve the design first.

## How to view

Open `index.html` from a `file://` URL. Scenario switch (all optional, defaults
in brackets):

- `screen` = day | week | month [day]
- `state` = auto | morning | in | between | before | after | evening | empty | alldone | night [auto]
- `theme` = dim | night [dim]
- `at` = `YYYY-MM-DDTHH:MM` or `HH:MM` — freezes the clock [omitted: live wall-clock time on the sample day, so the board turns into the wrap-up at 18:00 by itself]
- `day` = `YYYY-MM-DD` — view another day (past renders read-only)
- `carried` = 0 | 1 | many — carry-over count on the morning screen [many]
- `toast` — freeze the undo toast; `tick=1` — tick the first open goal on load; `fresh=1` — nothing ticked yet
- `wx` = none — hide the weather dock (unavailable case)
- `modal` = daily | weekly — open the weather modal on load
- `scroll=1` — start with the goals list scrolled; `edge=overlap,titles` — edge cases
- `month` = `YYYY-MM`; `bad=1` — unreadable-data error screen; `pick=0,2` / `wrapDone=1` — wrap-up states

Example: `index.html?screen=week&theme=night&at=2026-12-03T18:30`

Navigation re-renders in place (`history.replaceState`, no reload, no history
entries), so ticks survive Day/Week/Month, day swipes and the weather modal.
A reload resets the sample data.

## Screens & gestures

| # | Screen / state | Touch interactions | Scenario |
|---|---|---|---|
| 1 | Day — in a block | tap goal/habit to tick; swipe ← tomorrow, → yesterday; nav tabs; tap weather dock | `at=…T10:42` |
| | — between / before / after | same; Now strip shows free time + next-up instead of progress | `at=…T12:10 / 08:05 / 17:45` |
| 2 | Check-off | tap toggles done (strike-through + green); every tick *and* un-tick raises a 5 s Undo toast with a draining timer bar. The toast sits over the date in the top bar, so it never covers a tap target | `tick=1&toast=1` |
| 3 | Carry-over (morning) | unticked-from-yesterday goals at top, each with **Today** / **Drop** chips; Drop dims, undo via toast-less restore chip | `state=morning&at=…T07:15&carried=0/1/many` |
| 4 | Habit streaks | 6 past dots + today's larger dot; on today the whole card is the tap target (≥ 56 px); streak counter turns “broken”/“new” | default day shows kept + broken + new |
| 5 | Day swipe | horizontal swipe > 90 px starting anywhere on the day screen switches day; header shows YESTERDAY/TOMORROW marker + **Today** button. Past days are read-only; tomorrow is a plan (not tickable) that lists today's still-open goals as “from today” and shows that day's forecast in the dock | `day=2026-12-02` / `2026-12-04` |
| 6 | Week | 7 columns, bars = blocks (accent = focus block), n/N goals, habit dots; upcoming days are dashed outlines showing “n planned”; legend strip; tap a column → that day | `screen=week` |
| 7 | Month heatmap | cell shade = day completion; today outlined, future dashed; tap a day → day screen; totals + best streak in header | `screen=month` |
| 8 | Evening wrap-up | two columns: left = stats, today's goals and habits, all still tickable after 18:00; right = tap up to 3 candidates (carried + planned-tomorrow) ranked 1-2-3, all visible without scrolling; **Confirm tomorrow** → “Tomorrow is set” with Revise. Ticking a goal removes it from the candidates | `at=…T18:30` (or `state=evening`) |
| 9 | Weather modal | dimmed veil over the day; Daily (hourly temp/rain/wind) & Weekly tabs; close ✕ or tap outside; no data → dock absent, nothing to tap | `modal=daily/weekly`, `wx=none` |
| 10 | Navigation | slim Day/Week/Month segmented control in the header on every screen — costs no vertical space (84 px bar shared with date/clock) | — |
| 11 | Edge cases | empty today (`state=empty`) and empty upcoming day, 9-goal scrolled list (edge fade only where there is more to scroll), overlapping blocks (side by side), long titles (2-line clamp), unreadable data error card | see scenario list |

Night variant: `theme=night` re-themes everything darker; `state=night` is the
reduced clock-first screen (time, date, next block, wake button).

## Data the mockups use that `data/goals.toml` does not hold today

- **Completion history** — per-goal `done` is only a boolean for *today*; the week
  goals n/N, month heatmap, streaks and wrap-up “done vs planned” all need a
  dated record of which goals were planned and completed on each past day
  (e.g. an archive of past `[days.X]` tables, or `done_on = "YYYY-MM-DD"` per goal).
- **Multi-day plans** — future days exist in the mockup data but `goals.toml`
  convention/content for them (planned blocks on days off, goals scheduled
  forward) is undefined.
- **Habit log semantics** — `habits[].done` dates exist, but there is no
  `start` date (the “new habit” state), no notion of target-days-per-week, and
  no defined behaviour when a day has no entry vs. an explicit miss (broken
  streak detection needs one).
- **Carry-over rules** — which unticked goals roll forward (all? only starred?
  explicit?) and whether “Drop” deletes or archives.
- **Weather schema** — mockup uses hourly temp/precip/wind + daily hi/lo/pop;
  `eink/weather.py` caches a different subset — the web UI needs its fields
  defined (`weather.json` shape) including the “unavailable” case.

## Open questions for Tim

1. Carry-over default: auto-carry everything unticked (mockup) vs. explicit
   evening pick-only? “Drop” — gone for good, or archived to review weekly?
2. Wrap-up: should confirming tomorrow’s top 3 *reorder* the next day’s goal
   list, or just pin the 3 above the rest?
3. Week/month tap-through is one-way in the mockup (day → no way back but the
   nav tabs). Good enough, or want a breadcrumb/back gesture?
4. Past days read-only: OK, or should late ticks be allowed for yesterday
   (habits especially — common to forget until the morning)?
5. Streak rules: does a habit streak survive a planned rest day (e.g.
   lights-out while travelling)?
6. Is the night reduced-screen threshold quiet-hours-by-clock (mockup: never
   auto-shown, `state=night` forces it) — should the real board auto-dim
   between e.g. 22:30 and 06:30?
7. Weather source stays Open-Meteo cached on the Pi? Any interest in radar/
   warnings later (affects modal layout)?

## Design review (2026-12-03)

Full impeccable critique (31/40 heuristics) + technical audit (15/20) ran on the
mockups; snapshot in `.impeccable/` at repo root. Findings and dispositions:

### Fixed

| Sev | Finding | Fix |
|-----|---------|-----|
| P1 | Text < 4.5:1 across past/muted treatments (month heat cells 1.4–3.1, past-block times 2.36, wrap tags 3.27, timeline hours 3.3, week past cols ~3.5) | Month cell text → `--ink`, heat slope capped 40%; past blocks/week cols recede via surface tint not opacity; `.tl-hour`/`.p-tag`/legend → `--ink-dim` |
| P1 | Night `--ink-dim` 4.47:1 | `#7b7975` → `#82807b` (4.9:1) |
| P1 | Timeline hour labels occluded by blocks (detector ×7) | Blocks offset past the 56px gutter; now-arrow realigned |
| P1 | After 18:00 the wrap screen counts habits but offers no ticks ("3 open — still possible tonight" dead-ended) | Habit strip rendered live under wrap stats |
| P2 | Touch targets < 56px: seg buttons 54, month-nav chips 40 | Both 56px |
| P2 | Carry row checkbox inert `<div>`; carried goal landed at bottom of Today | Box is a real 56px target = move-to-today; lands at top of list |
| P2 | Kiosk listener leak: swipe handlers re-added every render | Cleanup of previous render's listeners |
| P2 | Swipe live on wrap screen scrambles positional picks | `noNav` honoured |
| P2 | Carry-undo `goals.pop()` could revert the wrong goal; habit un-tick had no undo | Undo by goal text; un-tick toast w/ undo |
| P2 | Hourly weather bar width negative ≤0 °C | Clamped |
| P3 | Duplicated "next up at" clause; date twice in past-day header; "Keep?" vs imperative voice; goals-list mask clipped last row; swipe threshold clause redundant; swipe range unbounded (void days) | All cleaned |

Taste calls taken (closest to brief): recede-via-surface instead of opacity for
all history states (keeps the dim theme's calm while passing contrast); carry
box tick = Today (fewer steps at the groggiest hour, chips stay for Drop);
"Keep" not "Keep?" (house voice is imperative).

### Deferred to Tim (structural — approval needed, not applied)

1. Evening wrap as overlay over the living day (would dissolve the 18:00
   read-only cliff entirely; current fix keeps wrap a separate screen).
2. Auto-carry silently with "from yesterday" provenance; decide never — a
   position on open question 1.
3. Week/month as pure history (no tap-through); day swipe as the only temporal
   nav — open question 3.

Also deferred: week/month habit-dot + heatmap legend (needs a corner of space
and a word choice), month "best streak" semantics on empty weeks.

### Conflicts with constraints

None. The 4.5:1 rule forced one token change (`--ink-dim` night) and the
56 px rule two size bumps; both were already constraint-aligned, no tension.

### Verification

Contact sheet regenerated (`contact_sheet_before.png` keeps the old); all 30
tiles 1024×600, no clipping/overlap, both themes legible; detector clean on
source and rendered day/night (was 8+1 findings). Device check on the Pi
kiosk: see below.

### Later changes (same day, post-review pass)

- Weather renders imperial: °F + mph (dock, hourly, daily). `data.js` stays
  metric — conversion is render-layer (`fC()`/`mph()` in app.js), matching
  `eink/weather.py`' metric feed.
- Right panel scroll made discoverable: timeline opens centred on the current
  block; `overscroll-behavior: contain` keeps the pan out of the page.
- Completed blocks take a faint success wash (`--done` 9 % bg / 38 % border
  mix) instead of neutral grey; their time stamp is `--ink-mid` to hold
  4.5:1 on the tint.

## Review-fix pass (2026-12-03, evening)

An independent review found the day swipe broken on real touch input plus ten
partial requirements. All were fixed in this pass:

| Finding | Fix |
|---------|-----|
| Day swipe only worked from the two lists; elsewhere `pointercancel`, and a right-swipe triggered history-back | Page-wide `touch-action: pan-y` + `overscroll-behavior: none`; one global handler with `pointercancel` and a mostly-horizontal test; a swipe never ticks what it lands on. Sideways `touchmove` is `preventDefault`ed, otherwise Chromium leaves a fling behind and swallows the next tap |
| Every navigation reloaded the page (ticks lost, one history entry each) | In-place re-render via `history.replaceState` |
| Now strip frozen | Countdown, progress bar, now-line and clock follow the wall clock (5 s poll, re-render on minute change, scroll positions kept) |
| Tomorrow: wrong carried count, carried goals missing, today's weather | Count = today's open goals, listed as “from today”, dock shows that day's forecast (opens the Weekly tab). Days outside the forecast have no dock |
| Toast stuck after Undo, covered goal rows / picks, static timer, none on un-tick | Rewritten; moved over the date in the top bar; cleared when you leave the screen |
| Wrap-up pick list 93 px tall; goals not tickable after 18:00 | Two-column wrap-up (see table above); picks keyed by goal text, so the day swipe works here too |
| Overlapping block hidden | Overlapping blocks share the width side by side |
| Carry-over checkbox 34 px | 56 × 56 target around the 34 px box |
| `state=empty` missing; “nothing ticked yet” tile showed 2 of 4 | `state=empty`, `fresh=1`; scenario presets now edit the sample data once, so DOM indexes always match |
| Default day showed 3.3 of 4 goals | Goal rows 56 px, habit cards one row shorter: 4 goals fit exactly |
| Contrast: “/” in week counts, disabled Confirm | `--ink-dim` / `--ink-mid` + dashed outline |
| Habit name ellipsised | Name gets the full card width; streak moved beside the dots |
| Week past/future alike; no legends; modal list without fade; “1 days” | Dashed upcoming columns; legend strips on Week and Month; shared `.fade-y`; pluralised |

Accepted exceptions to the 8 px gap rule: adjacent goal rows and adjacent
wrap-up pick rows are full-width 56–60 px rows separated by a hairline (adding
8 px would push the fourth goal off the default day; a mis-tap is one Undo
away). The Day/Week/Month control is now three pills 8 px apart.

Still Tim's call (unchanged by this pass): the 7 open questions and 3 deferred
structural items above; whether the night screen keeps its date and
“Full screen” button; weather stays °F / mph as set in the earlier pass.

### Verification

- **Static audit** (headless Chrome 1024×600, touch context, 38 scenarios × 2
  themes): no page errors, no text under 4.5:1, no enabled target under
  56 × 56, no document overflow, no clipped labels; the only < 8 px gaps are
  the two accepted row exceptions.
- **Touch emulation** (CDP touch events, 50 scripted checks, all pass): swipe in
  both directions from the top bar, Now strip, goals, habits, timeline, dock and
  clock with zero history entries; short and diagonal drags ignored; lists still
  scroll; tick / un-tick / undo / toast expiry; habits; modal tabs, scroll and
  close; ticks survive Day → Week → Day and the modal; tomorrow view; wrap-up
  after 18:00; carry-over; live clock rolling 10:42 → 10:44 → wrap-up at 18:00.
- **On the Pi 4 panel** (`goalboard`, Chromium 156 kiosk, Wayland, 1024×600):
  the 14 main scenarios were loaded in the kiosk and measured there: viewport
  exactly 1024×600, nothing clipped or overflowing, all 4 goals and all 5
  wrap-up candidates visible, no undersized target. `grim` screenshots of day,
  tomorrow, week, overlap and the live wrap-up match the desktop captures; those `grim`
  captures are also how the physical panel is checked now — the camera that used to point
  at it is gone. The same swipe
  and tap sequence was replayed through the Pi's Chromium with emulated touch
  events and passed.
- **Not verified:** a real finger on the glass. Emulated touch exercises the
  same browser paths but not the touch controller; a 30-second hands-on check
  (swipe from the Now strip, tick a goal right after a swipe) is still worth
  doing.

The kiosk on the Pi was restarted by hand for this check (`--ozone-platform=wayland
--kiosk --overscroll-history-navigation=0`, throwaway profile in `/tmp`, DevTools
port on localhost only) and left on the live page `~/touch/index.html`. It is
not a systemd unit and will not survive a reboot.

Regenerate the sheet: `node capture.js <dir> && python3 contact_sheet.py <dir>`.
