# Reset / roll-forward dialog — redesign proposal (design only)

2026-12-09 · wireframe: `design/wireframe-reset-dialog-2026-12-09.html` (+ `.png`)
No app code touched. Targets `eink/webui/js/app.js` (`resetPreview` ~157, `resetVeil` ~828,
reset actions ~980) with `design/touch/` kept in step; server side `eink/kiosk.py` +
`eink/boardstate.py`.

## 1. The three changes

1. **Newest-first ordering.** `resetPreview()` walks `Object.keys(D.days).sort()`
   ascending. Change to descending days, and reverse within-day goal/block arrays.
   Creation time is not recorded anywhere; day-date desc + later-position-in-list-first
   is the honest proxy (later `goals.toml` / `added` positions ≈ later additions).
   Rationale: yesterday's misses are what you act on at 07:00; week-old leftovers sink
   to the bottom of the list, next to Delete, where stale items belong.
2. **Per-row selection.** Checkbox on every candidate row; Apply commits exactly the
   ticked set. Defaults below.
3. **Delete from the same list.** A second per-row affordance (✕) removes a past
   goal/block outright — from the candidates *and* from history — via the API in §5.

## 2. Layout (see wireframe)

Same `.modal-veil` / `.modal` grammar as the weather dialog; `.modal.reset` widens
640 → 880 px — the row now carries box + text + meta + delete and must keep ≥44 px
targets. Structure top to bottom:

- head: `RESET · ROLL FORWARD` + close (unchanged)
- one-line brief: **“Pick what today inherits.”** + smaller legend line
  (`tick = move · ✕ = delete · untick = leave · newest day first`)
- toolbar: live `N GOALS · M BLOCKS FROM K DAYS` count + `All` / `None` chips
- scrollable list, grouped under sticky day headers (`TUE 8 DEC — YESTERDAY`), fade
  masks exactly like every other list; right meta slot shows time range for blocks,
  `DROPPED` for dropped-carry goals
- footer: live summary (`Move 2 goals · 1 block — delete 1`) + `Keep as is` + `Apply`

## 3. Defaults and semantics

- **Pre-ticked = exactly what today's sweep would move** (open, not dropped, not
  already on today; every block). Reset → Apply then reproduces the current
  one-tap behaviour with zero extra decisions; the habit of "Reset means everything
  open" survives, and deselect is the deliberate act.
- **Dropped-carry goals appear, unticked, tagged `DROPPED`.** Today they are invisible
  in the dialog yet still occupy the past; Reset is the one deliberate, itemized
  review where revisiting a drop is cheap. Ticking one moves it and clears today's
  drop record (restore+move, both existing state ops). Default unticked respects the
  morning decision.
- **Done goals are not listed.** They are history, and deleting history wants its own
  deliberate flow, not a checkbox grid. Out of scope here.
- **Delete affordance per row:** ✕ toggles to ↺ (undelete) and dims/strikes the row;
  the checkbox hides — a row is either rolled or deleted, never both, so the two
  controls can't fight. Deleted rows keep their height: no finger-target shifts.
  Nothing is committed until Apply; ↺ is the in-dialog undo, the toast undo (§6) the
  after-the-fact one.

## 4. Edge cases

- **Empty selection:** Apply disabled while move-count + delete-count = 0 (rows may
  exist); `Keep as is` is the exit. Board with nothing to show keeps today's
  “Nothing left to roll over — the past is clean.” copy, close only.
- **Deleting a block that overlaps another:** no special case — the day view already
  draws overlapping blocks stacked (recorded decision, PLAN §B). Rolled blocks keep
  their original wall times; a block rolled into today's past renders via the
  existing now/next states. Unchanged from current behaviour.
- **Delete a past goal that was carried to today earlier:** today's copy is a
  separate `added` entry and survives; only the past-day copy disappears. The
  candidate list already dedupes against today, so no ghost rows.
- **Day emptied by deletions:** its header disappears from the list (groups recompute
  from visible rows); the day shows as empty in history, same as any empty day.
- **Failure mid-apply:** same optimistic-with-rollback pattern as every write — local
  edit + revert closure, `Could not save — change reverted` toast, minute refresh heals.

## 5. API sketch (not implemented)

One endpoint extended, not new routes — the gesture is one atomic act and its undo
must be one record. `POST /api/reset` gains optional explicit lists; absent `roll`
keeps today's sweep-all behaviour (back-compat):

```
POST /api/reset
{ "action": "run",
  "roll":   { "goals":  [ {"text": "...", "from": "2026-12-08"} ],
              "blocks": [ {"s":"09:00","e":"10:30","t":"Deep work","f":0,"from":"2026-12-08"} ] },
  "delete": { "goals":  [ {"date":"2026-12-07","text":"Water the plants"} ],
              "blocks": [ {"date":"2026-12-08","s":"14:00","e":"15:30","t":"Offsite sync"} ] } }
→ 200 {"goals":2,"blocks":1,"deleted":{"goals":1,"blocks":0}}
{"action":"undo"}                       # unchanged for the client
```

- Server validates every entry against the candidate set it computes itself (same
  rules as the current sweep, plus dropped-when-explicitly-listed); unknown entry →
  400 so the toast never lies. Past days only (`date < today`).
- Blocks have no id; `(date, s, e, t)` is the key the UI already holds. Good enough;
  duplicate tuples within a day are pathological.
- **Deletion mechanics:** never write `goals.toml` (existing invariant). Delete
  edits the day's snapshot in the state file, force-snapshotting first via the same
  code path `day()` already uses on first serve — so undo is symmetric and a later
  hand-edit to `goals.toml` doesn't resurrect "deleted" rows into a snapshotted day.
- **Undo:** `st["reset"]` record gains `deleted: [{date, kind, item}]`; undo
  re-inserts deletions and trims `added`/`added_blocks` as today. The `-n` slice
  assumption on `added_blocks` still holds (rolls still append).

## 6. Client shape

`resetPreview()` returns the richer rows (day-desc, ticked/deleted flags);
`resetLocal()` applies ticked rolls + deletions to `D.days` and its revert undoes
both; the run action POSTs the explicit selection and the toast reports
`Moved X · deleted Y` with the single combined undo. `design/touch/` receives the
same dialog verbatim, per the promotion rule.
