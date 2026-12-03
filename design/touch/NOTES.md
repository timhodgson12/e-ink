# Touch mockups — screens, gestures, data needs

Mockups for the 7" 1024×600 touchscreen. HTML/CSS/vanilla JS in this directory;
no server, no build step, no frameworks. Open `index.html` with a `?` scenario
(see below) or browse `contact_sheet.png`. Nothing here is implemented in `eink/`
yet — this page exists so Tim can approve the design first.

## How to view

Open `index.html` from a `file://` URL. Scenario switch (all optional, defaults
in brackets):

- `screen` = day | week | month [day]
- `state` = auto | morning | in | between | before | after | evening | alldone | night [auto]
- `theme` = dim | night [dim]
- `at` = `YYYY-MM-DDTHH:MM` or `HH:MM` — freezes the clock [live 10:42 on 2026-12-03]
- `day` = `YYYY-MM-DD` — view another day (past renders read-only)
- `carried` = 0 | 1 | many — carry-over count on the morning screen [many]
- `toast` — freeze the undo toast; `tick=1` — tick the first open goal on load
- `wx` = none — hide the weather dock (unavailable case)
- `modal` = daily | weekly — open the weather modal on load
- `scroll=1` — start with the goals list scrolled; `edge=overlap,titles` — edge cases
- `month` = `YYYY-MM`; `bad=1` — unreadable-data error screen; `pick=0,2` / `wrapDone=1` — wrap-up states

Example: `index.html?screen=week&state=evening&theme=night&at=2026-12-03T18:30`

## Screens & gestures

| # | Screen / state | Touch interactions | Scenario |
|---|---|---|---|
| 1 | Day — in a block | tap goal/habit to tick; swipe ← tomorrow, → yesterday; nav tabs; tap weather dock | `at=…T10:42` |
| | — between / before / after | same; Now strip shows free time + next-up instead of progress | `at=…T12:10 / 08:05 / 17:45` |
| 2 | Check-off | tap toggles done (strike-through + green); every tick raises a 5 s Undo toast | `tick=1&toast=1` |
| 3 | Carry-over (morning) | unticked-from-yesterday goals at top, each with **Today** / **Drop** chips; Drop dims, undo via toast-less restore chip | `state=morning&at=…T07:15&carried=0/1/many` |
| 4 | Habit streaks | 7 past dots (display only), today = 56 px tap target, tap to tick; streak counter turns “broken”/“new” | default day shows kept + broken + new |
| 5 | Day swipe | horizontal swipe > 90 px switches day; header shows YESTERDAY/TOMORROW marker + read-only note + **Today** button | `day=2026-12-02` / `2026-12-04` |
| 6 | Week | 7 columns, bars = blocks (accent = focus block), n/N goals, habit dots; tap a column → that day | `screen=week` |
| 7 | Month heatmap | cell shade = day completion; today outlined, future dashed; tap a day → day screen; totals + best streak in header | `screen=month` |
| 8 | Evening wrap-up | stats row; tap up to 3 candidates (carried + planned-tomorrow) ranked 1-2-3; **Confirm tomorrow** → locked screen with Revise | `state=evening&at=…T18:30` |
| 9 | Weather modal | dimmed veil over the day; Daily (hourly temp/rain/wind) & Weekly tabs; close ✕ or tap outside; no data → dock absent, nothing to tap | `modal=daily/weekly`, `wx=none` |
| 10 | Navigation | slim Day/Week/Month segmented control in the header on every screen — costs no vertical space (84 px bar shared with date/clock) | — |
| 11 | Edge cases | empty day, 9-goal scrolled list w/ edge fade, overlapping blocks (dashed offset), long titles (2-line clamp), unreadable data error card | see scenario list |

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
