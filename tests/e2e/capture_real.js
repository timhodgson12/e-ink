#!/usr/bin/env node
/* Capture every e2e scenario from the REAL kiosk server at 1024x600.
   Mirror of design/touch/capture.js (same shot names) plus ?data=story.toml,
   so shots can be diffed against the mockup captures.
   Usage: node capture_real.js <baseURL> [outDir]  (base default :8123) */
const { execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const OUT = process.argv[3] || "/tmp/goalboard-e2e/shots-real";
const BASE = (process.argv[2] || "http://127.0.0.1:8123").replace(/\/$/, "") + "/";
const EXTRA = "data=data/story.toml"; // the mockup dataset, as a real plan

// name → query — identical to design/touch/capture.js
const SHOTS = {
  "day-in":        "at=2026-12-03T10:42",
  "day-between":   "at=2026-12-03T12:10",
  "day-before":    "at=2026-12-03T08:05",
  "day-after":     "at=2026-12-03T17:45",
  "day-unchecked":  "at=2026-12-03T09:40&fresh=1",
  "day-toast":      "at=2026-12-03T10:42&toast=1&tick=1",
  "day-alldone":    "state=alldone&at=2026-12-03T16:20",
  "morning-carry-many": "state=morning&at=2026-12-03T07:15&carried=many",
  "morning-carry-1":    "state=morning&at=2026-12-03T07:15&carried=1",
  "morning-carry-0":    "state=morning&at=2026-12-03T07:15&carried=0",
  "habits-day":     "at=2026-12-03T10:42",
  "day-tomorrow":   "day=2026-12-04&at=2026-12-03T10:42",
  "day-yesterday":  "day=2026-12-02&at=2026-12-03T10:42",
  "week":           "screen=week",
  "month-dec":      "screen=month&month=2026-12",
  "month-nov":      "screen=month&month=2026-11",
  "wrap":           "state=evening&at=2026-12-03T18:30",
  "wrap-picked":    "state=evening&at=2026-12-03T18:30&pick=0,2",
  "wrap-confirmed": "state=evening&at=2026-12-03T18:30&pick=0,2&wrapDone=1",
  "wx-daily":       "at=2026-12-03T10:42&modal=daily",
  "wx-weekly":      "at=2026-12-03T10:42&modal=weekly",
  "wx-none":        "at=2026-12-03T10:42&wx=none",
  "night-day":      "theme=night&at=2026-12-03T10:42",
  "night-week":     "theme=night&screen=week",
  "night-modal":    "theme=night&at=2026-12-03T10:42&modal=weekly",
  "night-min":      "theme=night&state=night&at=2026-12-03T21:30",
  "empty-day":      "day=2026-12-06&at=2026-12-03T10:42",
  "empty-today":    "state=empty&at=2026-12-03T10:42",
  "scroll-goals":   "at=2026-12-03T14:10&scroll=1",
  "edge-overlap":   "at=2026-12-03T14:10&edge=overlap",
  "edge-titles":    "at=2026-12-03T10:42&edge=titles",
  "error":          "bad=1",
};

fs.mkdirSync(OUT, { recursive: true });
for (const [name, qs0] of Object.entries(SHOTS)) {
  const qs = `${qs0}&${EXTRA}`;
  const url = `${BASE}?${qs}${/(^|&)at=/.test(qs) ? "" : "&at=2026-12-03T10:42"}`;
    execFileSync("google-chrome", [
      "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
      "--window-size=1024,600", `--screenshot=${path.join(OUT, name + ".png")}`,
      "--virtual-time-budget=4000", "--timeout=8000", url,
    ], { stdio: ["ignore", "ignore", "pipe"] });
  console.log("✓", name);
}
console.log("done:", Object.keys(SHOTS).length, "shots →", OUT);
