/* Sample data for the goalboard touch mockups.
   Deterministic (seeded) so every screenshot is reproducible.
   Window: 2026-10-26 (5+ weeks back) … 2026-12-10 (7 days ahead).
   Today for the mockups: 2026-12-03. */

(function () {
  "use strict";

  const TODAY = "2026-12-03";
  const FIRST = "2026-10-26";
  const LAST = "2026-12-10";
  const DAY_START = "08:00";
  const DAY_END = "18:00";

  // ---- seeded PRNG so the sample history never shifts under us ----
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const rnd = mulberry32(20261203);
  const pick = (arr) => arr[Math.floor(rnd() * arr.length)];

  function iso(d) {
    const y = d.getFullYear(), m = d.getMonth() + 1, dd = d.getDate();
    return `${y}-${String(m).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
  }
  function eachDate(first, last, fn) {
    const a = new Date(first + "T12:00:00");
    const b = new Date(last + "T12:00:00");
    for (; a <= b; a.setDate(a.getDate() + 1)) fn(a.toISOString().slice(0, 10));
  }

  const GOAL_POOL = [
    "Write Q1 plan first draft",
    "Review firmware PRs",
    "30 min walk before dinner",
    "Order M3 heat-set inserts",
    "Clear inbox to zero",
    "Read design doc comments",
    "Back up photo library",
    "Sketch enclosure vent idea",
    "Call the bank about cards",
    "Water the plants",
    "Prep standup notes",
    "Tidy the bench and tools",
    "Write weekly summary",
    "Renew domain name",
    "Book dentist appointment",
    "Refactor render cache",
    "Label the parts boxes",
    "Draft talk outline",
  ];

  const BLOCK_SETS = {
    mon: [
      { s: "08:30", e: "09:30", t: "Week planning", f: 0 },
      { s: "10:00", e: "12:00", t: "Deep work: backlog", f: 1 },
      { s: "13:00", e: "14:00", t: "1:1 with Sam", f: 0 },
      { s: "14:30", e: "16:30", t: "Deep work: renderer", f: 1 },
      { s: "17:00", e: "17:30", t: "Shutdown ritual", f: 0 },
    ],
    tue: [
      { s: "09:00", e: "09:30", t: "Standup", f: 0 },
      { s: "10:00", e: "12:00", t: "Deep work: firmware", f: 1 },
      { s: "13:30", e: "15:00", t: "Design review", f: 0 },
      { s: "15:30", e: "17:00", t: "Admin + expenses", f: 0 },
    ],
    wed: [
      { s: "08:30", e: "09:30", t: "Plan + inbox", f: 0 },
      { s: "10:00", e: "11:30", t: "Deep work: Q1 plan", f: 1 },
      { s: "11:30", e: "12:00", t: "Standup", f: 0 },
      { s: "13:00", e: "15:00", t: "Deep work: firmware", f: 1 },
      { s: "15:30", e: "16:30", t: "Reviews + email", f: 0 },
    ],
    thu: [
      { s: "08:30", e: "09:30", t: "Plan + inbox", f: 0 },
      { s: "10:00", e: "11:30", t: "Deep work: Q1 plan", f: 1 },
      { s: "11:30", e: "12:00", t: "Standup", f: 0 },
      { s: "13:00", e: "15:00", t: "Deep work: firmware", f: 1 },
      { s: "15:30", e: "16:30", t: "Reviews + email", f: 0 },
      { s: "17:00", e: "17:30", t: "Shutdown ritual", f: 0 },
    ],
    fri: [
      { s: "09:00", e: "09:30", t: "Standup", f: 0 },
      { s: "10:00", e: "12:00", t: "Deep work: wrap-up items", f: 1 },
      { s: "14:00", e: "15:30", t: "Sprint review", f: 0 },
    ],
    sat: [
      { s: "10:00", e: "12:00", t: "Errands + market", f: 0 },
    ],
    sun: [],
  };

  // ---- fixed hand-authored days near today so the story reads right ----
  const FIXED = {
    "2026-12-03": { // today, Thursday
      goals: [
        { text: "Write Q1 plan first draft", done: true },
        { text: "Review firmware PRs", done: false },
        { text: "30 min walk before dinner", done: false },
        { text: "Order M3 heat-set inserts", done: true },
      ],
      blocks: BLOCK_SETS.thu,
    },
    "2026-12-02": { // yesterday — two slips become tomorrow's carry-over
      goals: [
        { text: "Draft talk outline", done: true },
        { text: "Refactor render cache", done: false },
        { text: "Call the bank about cards", done: false },
        { text: "Tidy the bench and tools", done: true },
      ],
      blocks: BLOCK_SETS.wed,
    },
    "2026-12-04": {
      goals: [
        { text: "Print stand foot plates", done: false },
        { text: "Write weekly summary", done: false },
        { text: "Book dentist appointment", done: false },
      ],
      blocks: BLOCK_SETS.fri,
    },
    "2026-12-05": { goals: [{ text: "Market and meal plan", done: false }], blocks: BLOCK_SETS.sat },
    "2026-12-06": { goals: [], blocks: [] }, // empty Sunday
    "2026-12-07": { goals: [{ text: "Draft talk outline", done: false }, { text: "Water the plants", done: false }], blocks: BLOCK_SETS.mon },
    "2026-12-08": { goals: [{ text: "Review firmware PRs", done: false }], blocks: BLOCK_SETS.tue },
    "2026-12-09": { goals: [{ text: "Renew domain name", done: false }, { text: "Clear inbox to zero", done: false }], blocks: BLOCK_SETS.wed },
    "2026-12-10": { goals: [{ text: "Write Q1 plan first draft", done: false }], blocks: BLOCK_SETS.thu },
  };

  // ---- generated history / filler ----
  const days = {};
  const todayDone = { "Deep work 3h": true, "Move": false, "Lights out 23:00": true };

  eachDate(FIRST, LAST, (iso) => {
    if (FIXED[iso]) {
      days[iso] = { goals: FIXED[iso].goals.slice(), blocks: FIXED[iso].blocks.slice() };
      return;
    }
    const dow = new Date(iso + "T12:00:00").getDay(); // 0 Sun … 6 Sat
    const key = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"][dow];
    const isPast = iso < TODAY;
    const tmpl = BLOCK_SETS[key] || [];
    let goals;
    if (key === "sun") {
      goals = rnd() < 0.5 ? [] : [{ text: pick(GOAL_POOL), done: isPast && rnd() < 0.8 }];
    } else {
      const n = 2 + Math.floor(rnd() * 3); // 2–4
      const used = {};
      goals = [];
      for (let i = 0; i < n; i++) {
        let t = pick(GOAL_POOL);
        let guard = 0;
        while (used[t] && guard++ < 8) t = pick(GOAL_POOL);
        used[t] = 1;
        goals.push({ text: t, done: isPast ? rnd() < 0.82 : false });
      }
    }
    days[iso] = { goals, blocks: tmpl.map((b) => ({ ...b })) };
  });
  // today's goals: keep hand-authored, but mark the done ones
  // (FIXED today already carries done flags)

  // ---- habits: kept, broken, new ----
  const habitDone = (names, prob, except) => {
    const set = [];
    eachDate(FIRST, LAST, (iso) => {
      if (except && except.includes(iso)) return;
      if (iso > TODAY) return;
      if (rnd() < prob) set.push(iso);
    });
    return set;
  };

  const habits = [
    { // kept: solid run up to yesterday, today still open
      name: "Deep work 3h",
      done: (() => {
        const s = habitDone(null, 0.9);
        // guarantee the last 10 days through yesterday
        for (let i = 1; i <= 10; i++) {
          const d = new Date(TODAY + "T12:00:00"); d.setDate(d.getDate() - i);
          const iso = d.toISOString().slice(0, 10);
          if (!s.includes(iso)) s.push(iso);
        }
        return s.sort();
      })(),
    },
    { // broken: solid run, then nothing since 30 Nov — the streak visibly broke
      name: "Move",
      done: (() => {
        const s = habitDone(null, 0.85, ["2026-12-01", "2026-12-02"]);
        return s.filter((x) => x <= "2026-11-30").sort();
      })(),
    },
    { // new: began five days ago
      name: "Lights out 23:00",
      start: "2026-11-29",
      done: ["2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02"],
    },
  ];

  // ---- weather (synthetic, the shape eink/weather.py produces) ----
  // hourly for today 06:00–22:00; daily for today + 6
  const hourTmp = [4, 3.5, 3, 4, 6, 8, 9.5, 10.5, 11.5, 12, 12.5, 12, 11.5, 11, 10.5, 9.5, 8.5, 8]; // 06..23
  const hours = [];
  for (let h = 6; h <= 21; h++) {
    const i = h - 6;
    hours.push({
      h: String(h).padStart(2, "0") + ":00",
      temp: Math.round(hourTmp[i] * 10) / 10,
      precip: Math.max(0, Math.round(55 + 30 * Math.sin(i / 2.5) + (rnd() * 14 - 7))),
      wind: Math.round(8 + 10 * Math.abs(Math.sin(i / 3)) + rnd() * 6),
    });
  }
  const CONDS = [
    { c: "Overcast", icon: "cloud" },
    { c: "Light rain", icon: "rain" },
    { c: "Rain", icon: "rain" },
    { c: "Cloudy", icon: "part" },
    { c: "Showers", icon: "rain" },
    { c: "Drizzle", icon: "drizzle" },
  ];
  const daily = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(TODAY + "T12:00:00"); d.setDate(d.getDate() + i);
    const hi = Math.round(6 + rnd() * 5), lo = hi - 4 - Math.round(rnd() * 2);
    const cond = CONDS[Math.floor(rnd() * CONDS.length)];
    daily.push({
      date: d.toISOString().slice(0, 10),
      hi, lo,
      cond: cond.c, icon: cond.icon,
      pop: Math.round(20 + rnd() * 70),
    });
  }
  daily[0] = { date: TODAY, hi: 12, lo: 3, cond: "Light rain", icon: "rain", pop: 62 };

  // today's habit dots start unticked so the interaction (tap to tick) is demoable
  habits.forEach((hb) => { hb.done = hb.done.filter((x) => x !== TODAY); });

  window.DATA = { TODAY, FIRST, LAST, DAY_START, DAY_END, days, habits, weather: { hours, daily, current: { temp: 9, low: 3, cond: "Light rain", pop: 62, note: "rain likely from 14:00" } } };
})();
