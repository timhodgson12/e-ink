#!/usr/bin/env node
/* Capture every mockup scenario at 1024x600 with headless Chromium.
   Usage: node capture.js [outDir] */
const { execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const OUT = process.argv[2] || "/tmp/shots";
fs.mkdirSync(OUT, { recursive: true });
const BASE = "file://" + path.join(__dirname, "index.html");

// name → query  (every screen, state, variant from the brief)
const SHOTS = {
  // 1. day screen + now/next variants
  "day-in":        "at=2026-12-03T10:42",
  "day-between":   "at=2026-12-03T12:10",
  "day-before":    "at=2026-12-03T08:05",
  "day-after":     "at=2026-12-03T17:45",
  // 2. check-off states
  "day-unchecked":  "at=2026-12-03T09:40&fresh=1",
  "day-toast":      "at=2026-12-03T10:42&toast=1&tick=1",
  "day-alldone":    "state=alldone&at=2026-12-03T16:20",
  // 3. carry-over
  "morning-carry-many": "state=morning&at=2026-12-03T07:15&carried=many",
  "morning-carry-1":    "state=morning&at=2026-12-03T07:15&carried=1",
  "morning-carry-0":    "state=morning&at=2026-12-03T07:15&carried=0",
  // 4. habits: kept / broken / new are all on the default day
  "habits-day":     "at=2026-12-03T10:42", // same as day-in (kept=deep work, broken=move, new=lights out)
  // 5. day swipe targets
  "day-tomorrow":   "day=2026-12-04&at=2026-12-03T10:42",
  "day-yesterday":  "day=2026-12-02&at=2026-12-03T10:42",
  // 6. week
  "week":           "screen=week",
  // 7. month: full + sparse
  "month-dec":      "screen=month&month=2026-12",
  "month-nov":      "screen=month&month=2026-11",
  // 8. evening wrap-up
  "wrap":           "state=evening&at=2026-12-03T18:30",
  "wrap-picked":    "state=evening&at=2026-12-03T18:30&pick=0,2",
  "wrap-confirmed": "state=evening&at=2026-12-03T18:30&pick=0,2&wrapDone=1",
  // 9. weather modal
  "wx-daily":       "at=2026-12-03T10:42&modal=daily",
  "wx-weekly":      "at=2026-12-03T10:42&modal=weekly",
  "wx-none":        "at=2026-12-03T10:42&wx=none",
  // 10. night theme + reduced screen
  "night-day":      "theme=night&at=2026-12-03T10:42",
  "night-week":     "theme=night&screen=week",
  "night-modal":    "theme=night&at=2026-12-03T10:42&modal=weekly",
  "night-min":      "theme=night&state=night&at=2026-12-03T21:30",
  // 11. edge cases
  "empty-day":      "day=2026-12-06&at=2026-12-03T10:42",
  "empty-today":    "state=empty&at=2026-12-03T10:42",
  "scroll-goals":   "at=2026-12-03T14:10&scroll=1",
  "edge-overlap":   "at=2026-12-03T14:10&edge=overlap",
  "edge-titles":    "at=2026-12-03T10:42&edge=titles",
  "error":          "bad=1",
};

// scripted interactions (tick + toast) need the page to run its own boot;
// handled via extra query params consumed in app.js
for (const [name, qs] of Object.entries(SHOTS)) {
  const url = `${BASE}?${qs}${/(^|&)at=/.test(qs) ? "" : "&at=2026-12-03T10:42"}`; // pin the clock: captures must be reproducible
    execFileSync("google-chrome", [
      "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
      "--window-size=1024,600", `--screenshot=${path.join(OUT, name + ".png")}`,
      "--virtual-time-budget=2500", url,
    ], { stdio: ["ignore", "ignore", "pipe"] });
  console.log("✓", name);
}
console.log("done:", Object.keys(SHOTS).length, "shots →", OUT);
