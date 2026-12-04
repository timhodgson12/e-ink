---
name: plan-day
description: Plan a day's goals and time blocks on the goalboard (the desk touchscreen) and put them on the device. Use when Tim wants to plan tomorrow or another date, or add, change or carry over goals or blocks on the board.
argument-hint: "[YYYY-MM-DD | tomorrow | today | weekday]"
---

# Plan a day on the goalboard

The board has no text entry, so a day's **plan** is authored here: top-3 goals, further
goals, and time blocks. The Pi's `~/goalboard/data/goals.toml` is the source of truth.
The repo's `data/goals.toml` is a sample; leave it alone.

`plan_day.py` (next to this file, stdlib, run with `python3` from the repo) does all file
and device work on a working copy in `~/.cache/plan-day/`:

    P=.claude/skills/plan-day/plan_day.py
    python3 $P pull              # fetch goals.toml + the board's merged view from the Pi
    python3 $P show [DATE]       # planned / still open; DATE defaults to tomorrow
    python3 $P set DATE <<'JSON' # replace [days.DATE], validate, print the diff
    {"goals": [{"text": "Write Q1 plan draft"}],
     "blocks": [{"start": "09:00", "end": "10:30", "title": "Deep work: Q1", "focus": true}]}
    JSON
    python3 $P push DATE         # copy to the Pi, verify on the running board

## Steps

1. **Target day.** The argument, else tomorrow. Resolve a weekday name to its next
   occurrence and state the date with its weekday.
2. **Pull and show.** Run `pull`, then `show DATE`, and relay to Tim: what is already
   planned for the day, any top-3 he picked on the board, and every still-open goal from
   today and yesterday. If `pull` fails the Pi is unreachable: say so and stop, since
   there is no other copy to plan against.
3. **Settle the plan** in a short conversation. Propose a draft from what `show` printed
   plus what Tim says, then iterate. Done when Tim has confirmed all of:
   - the goals in order, the first three being the ones the board leads with;
   - for each still-open goal: carry over, or leave behind;
   - the blocks, each inside the `day` window `show` printed, with `focus` on deep-work blocks;
   - every overlap between blocks, named to him explicitly and either fixed or accepted.

   Keep goal text to 40 characters and block titles to 28, the widths the script warns at
   (longer text is cut on the 1024x600 screen); offer a shorter wording yourself.
4. **Write.** Send the whole day to `set DATE` (it replaces the table, so include what
   stays). Show Tim the diff it prints. On an error nothing was written: fix the input and
   rerun. On a `WARNING` (length, overlap) go back to Tim unless he already accepted it.
5. **Push.** Ask Tim before copying to the device, every run, then `push DATE` and relay
   the board's read-back. If it reports that the Pi's file changed since `pull`, start
   again from step 2.

## What the board does with the file

- Completion lives in `goals.state.json` beside the plan, written by the kiosk and
  **keyed by goal text**. That file belongs to the kiosk: read it only through `show`.
- So a carried-over goal keeps its text exactly: the board also offers yesterday's open
  goals on its morning screen, and identical text is what makes the two merge into one row.
- Rewording a goal on a day that has ticks, or that Tim picked a top-3 for, detaches the
  tick or the pick. When `show` lists picks, keep those texts verbatim and put them first.
- Omit `done` on new goals. When rewriting a day that already has `done = true` entries,
  keep them.
- The kiosk re-reads the plan every minute, so a pushed change appears without a restart.
  `push` keeps the previous version as `goals.toml.bak` on the Pi.
- Habits, `day_start` and `day_end` are outside this skill's edit; `set` refuses any
  change beyond the target day's table. Edit those by hand with Tim.
