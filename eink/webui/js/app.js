/* Goalboard kiosk — behaviour (promoted from the approved mockup).
   Every screen/state is reachable via query params (the scenario switch):
     ?screen=day|week|month
     &state=auto|morning|in|between|before|after|evening|empty|alldone|night
     &theme=dim|night          &at=YYYY-MM-DDTHH:MM   (or HH:MM; omit = live clock)
     &day=YYYY-MM-DD           (view another day via swipe equivalent)
     &carried=0|1|many         &fresh=1 (nothing ticked yet)
     &toast=1 &tick=1          (freeze the undo toast for capture)
     &wx=none                  (weather unavailable → no dock)
     &modal=daily|weekly      &scroll=1 &edge=titles,overlap &bad=1
     &month=YYYY-MM            &pick=0,2 &wrapDone=1 (wrap-up states)
     &desk=1                   (desktop mirror window: pointer shown, page scaled
                                to the window, arrow keys change day, board
                                re-read every 5 s; the panel never sets it)
   Navigation re-renders in place (history.replaceState, no reload), so ticks
   survive it. Data comes from GET /api/board (the query string is forwarded);
   every user action is applied optimistically and POSTed to the server, rolled
   back on failure — and the board is re-fetched each minute, which heals any
   divergence. Scenario presets (carried/edge/scroll/pick/tick/fresh/state/
   wrapDone) edit the fetched data in memory only: capture hooks, not persisted. */

(async function () {
  "use strict";

  const app = document.getElementById("app");
  let D = null, TODAY = null;
  try {
    const r = await fetch("/api/board" + location.search);
    D = await r.json();
  } catch (e) {
    D = { error: "Cannot reach the kiosk server" };
  }
  const localIso = () => { const n = new Date(); return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`; };
  TODAY = D.TODAY || localIso();
  let pending = 0;           // server writes in flight; the minute refresh waits for them
  let writes = 0;            // writes ever started: a board fetched across one is stale
  let lastBoard = "";        // desk=1: re-render only when the board text changed
  const uiLoaded = D.ui;      // web UI files the page started with (see ui_stamp in kiosk.py)

  // ---------- query (mutable: go() patches it in place) ----------
  const Q = new URLSearchParams(location.search);
  const q = (k, dflt) => (Q.has(k) ? Q.get(k) : dflt);

  // ---------- desktop mirror (desk=1): same board in a mouse-driven window ----------
  const desk = Q.has("desk");
  if (desk) {
    document.documentElement.classList.add("desk");
    const fit = () => { document.documentElement.style.zoom = Math.min(innerWidth / 1024, innerHeight / 600); };
    fit(); window.addEventListener("resize", fit);
  }

  // ---------- time helpers ----------
  const mins = (hm) => { const [h, m] = hm.split(":").map(Number); return h * 60 + m; };
  const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
  const DOW = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const dow = (iso) => new Date(iso + "T12:00:00").getDay();
  const fmtShort = (iso) => { const d = new Date(iso + "T12:00:00"); return `${DOW[d.getDay()].slice(0, 3)} ${d.getDate()} ${MON[d.getMonth()].slice(0, 3)}`; };
  const fmtDur = (m) => (m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);
  const wallMin = () => { const n = new Date(); return n.getHours() * 60 + n.getMinutes(); };
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const trunc = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

  // ---------- scenario params (re-read after every go()) ----------
  let VIEW, nowMin, pinned, screen, theme, state, bad, edges, carriedMode, wxMode, modalMode, monthKey;
  const nightWindow = () => nowMin >= 1350 || nowMin < 390;   // 22:30–06:30, reduced screen
  const nightTheme = () => nowMin >= 1200 || nowMin < 390;    // 20:00–06:30, night colours
  function readParams() {
    VIEW = q("day", TODAY);
    pinned = Q.has("at");                    // a pinned clock never ticks
    const at = q("at", "");
    nowMin = at ? mins(at.includes("T") ? at.split("T")[1] : at) : wallMin();
    screen = q("screen", "day");
    // night theme follows the clock unless pinned: from 20:00 (default pending Tim)
    theme = Q.has("theme") ? q("theme", "dim") : (nightTheme() ? "night" : "dim");
    state = q("state", "auto");
    bad = Q.has("bad");
    edges = (q("edge", "") || "").split(",").filter(Boolean);
    carriedMode = q("carried", "many");
    wxMode = q("wx", "ok");
    modalMode = q("modal", "");              // daily | weekly | ""
    monthKey = q("month", TODAY.slice(0, 7));
    document.body.classList.toggle("theme-night", theme === "night");
  }
  readParams();

  // ---------- transient UI state ----------
  let toast = null;            // { msg, undo?, sticky, born }
  let toastTimer = 0;
  let woke = false;            // Full screen tapped: stay up until the night window passes
  let goalFilter = "all";    // goals list tab: all | todo | done (not saved: every load starts on All)
  let resetArm = false;      // reset confirm screen up? (transient, like the goal tabs)
  let resetRows = null;      // candidate rows while the dialog is up (see resetPreview)
  let resetTick = new Set(); // keys of rows to move to today
  let resetDel = new Set();  // keys of rows to delete from the past
  let resetUndone = new Map(); // tick state before a row was marked for deletion
  let wrapPicks = [];          // goal texts picked for tomorrow, in rank order
  const droppedCarry = () => (D.carry && D.carry.dropped) || [];

  // ---------- data views ----------
  const dayData = (iso) => D.days[iso] || { goals: [], blocks: [] };
  const habitDoneOn = (h, iso) => h.done.includes(iso);
  function habitStreak(h, iso) { // run ending at iso (or iso-1 if iso not done)
    let n = 0, cur = habitDoneOn(h, iso) ? iso : addDays(iso, -1);
    while (habitDoneOn(h, cur)) { n++; cur = addDays(cur, -1); }
    return n;
  }
  function carryOpen() { // yesterday's open goals — computed server-side; the
    let list = ((D.carry && D.carry.open) || []).slice(); // carried= filter is a capture hook
    if (carriedMode === "0") list = [];
    else if (carriedMode === "1" && list.length > 1) list = list.slice(0, 1);
    return list;
  }
  const wrapState = () => (D.wrap && D.wrap[addDays(TODAY, 1)]) || null;
  wrapPicks = wrapState() ? wrapState().picks.slice() : [];
  const wrapConfirmed = () => Q.has("wrapDone") || !!(wrapState() && wrapState().confirmed);

  // ---------- server writes: optimistic, rolled back on failure ----------
  // A failed POST reverts the local change and says so; the minute refresh
  // re-reads the server's board anyway, so no state can diverge for long.
  function api(path, body, revert, onok) {
    pending++; writes++;
    // the query rides along: ?data=/&at= select the same board the POST targets
    fetch(path + location.search, { method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(body) })
      .then((r) => { if (!r.ok) throw new Error("save failed"); return r.json(); })
      .then((j) => { if (onok) onok(j); })
      .catch(() => { if (revert) { revert(); showToast("Could not save — change reverted", null); renderAll(); } })
      .finally(() => { pending--; });
  }
  function setGoal(date, text, done) {
    const g = dayData(date).goals.find((x) => x.text === text);
    if (!g) return;
    const was = g.done;
    g.done = done;
    api("/api/goal", { date, text, done }, () => { g.done = was; });
  }
  function setHabit(name, date, done) {
    const h = D.habits.find((x) => x.name === name);
    if (!h) return;
    if (h.done.includes(date) === done) return;
    const was = h.done.slice();
    h.done = done ? h.done.concat(date).sort() : h.done.filter((x) => x !== date);
    api("/api/habit", { name, date, done }, () => { h.done = was; });
  }
  function picksSave(confirmed) { // tomorrow's top-3; empty + unconfirmed clears
    api("/api/picks", { date: addDays(TODAY, 1), picks: wrapPicks.slice(), confirmed });
  }
  function wrapCandidates() { // today's open goals first, then what tomorrow already holds
    const out = [], seen = new Set();
    dayData(TODAY).goals.filter((g) => !g.done).forEach((g) => { if (!seen.has(g.text)) { seen.add(g.text); out.push({ text: g.text, tag: "carried" }); } });
    dayData(addDays(TODAY, 1)).goals.forEach((g) => { if (!seen.has(g.text)) { seen.add(g.text); out.push({ text: g.text, tag: "planned" }); } });
    return out;
  }

  // ---------- reset: pick what today inherits (roll forward / delete) ----------
  // Every candidate from the shown past days, newest day first and later
  // positions within a day first (creation time is recorded nowhere; day desc
  // + position is the honest proxy). Per row: tick = move to today, ✕ = delete
  // from the past. Pre-ticked = exactly what the server's sweep would move, so
  // Reset > Apply stays the one-tap act it was; dropped carry goals appear
  // unticked, tagged DROPPED — ticking one revives it (restore + move).
  function resetPreview() {
    const rows = [], seen = new Set(dayData(TODAY).goals.map((g) => g.text));
    const drops = new Set(droppedCarry());
    let days = 0;
    Object.keys(D.days).sort().reverse().forEach((iso) => {
      if (iso >= TODAY) return;
      const day = [];
      dayData(iso).goals.slice().reverse().forEach((g) => {
        if (!g.done && !seen.has(g.text)) {
          seen.add(g.text);
          const dropped = drops.has(g.text);
          day.push({ kind: "g", text: g.text, from: iso, dropped, tick: !dropped });
        }
      });
      dayData(iso).blocks.slice().reverse().forEach((b) =>
        day.push({ kind: "b", s: b.s, e: b.e, t: b.t, f: !!b.f, from: iso, tick: true }));
      if (day.length) { days++; rows.push(...day); }
    });
    return { days, rows };
  }
  const resetKey = (r) => (r.kind === "g" ? `g${r.text}\n${r.from}` : `b${r.s}\n${r.e}\n${r.t}\n${r.from}`);
  function resetLocal(sel) { // optimistic DOM only; the server repeats the same moves
    const snap = {};
    const keep = (iso) => { if (!snap[iso]) { const d = dayData(iso); snap[iso] = { g: d.goals.slice(), b: d.blocks.slice() }; } };
    keep(TODAY);
    sel.delG.forEach((r) => keep(r.from));
    sel.delB.forEach((r) => keep(r.from));
    const drops = D.carry ? D.carry.dropped : [];
    const dropSnap = drops.slice();
    const td = dayData(TODAY);
    sel.rollG.forEach((g) => {
      td.goals.unshift({ text: g.text, done: false, added: true, from: g.from });
      const k = drops.indexOf(g.text);
      if (k >= 0) drops.splice(k, 1); // a revived dropped goal leaves the drop record
    });
    sel.rollB.forEach((b) => td.blocks.push({ s: b.s, e: b.e, t: b.t, f: b.f, from: b.from }));
    sel.delG.forEach((r) => { const d = dayData(r.from); d.goals = d.goals.filter((g) => g.text !== r.text); });
    sel.delB.forEach((r) => { const d = dayData(r.from); d.blocks = d.blocks.filter((b) => !(b.s === r.s && b.e === r.e && b.t === r.t)); });
    return () => { // exact undo: the arrays as they were, nothing else
      Object.entries(snap).forEach(([iso, s]) => { const d = dayData(iso); d.goals = s.g; d.blocks = s.b; });
      if (D.carry) D.carry.dropped = dropSnap;
    };
  }

  // ---------- scenario data presets (applied once, to the real sample data,
  //            so goal indexes in the DOM always match the data) ----------
  (function applyScenario() {
    const d = D.days[TODAY];
    if (state === "empty") { d.goals = []; d.blocks = []; }
    if (Q.has("fresh")) d.goals.forEach((g) => (g.done = false));
    if (edges.includes("overlap")) d.blocks.splice(3, 0, { s: "14:00", e: "15:30", t: "Offsite sync", f: 0 });
    if (edges.includes("titles")) {
      d.goals.unshift({ text: "Write the long-form retrospective of the enclosure print failure and document every clearance change for the reprint", done: false });
      if (d.blocks[1]) d.blocks[1] = { ...d.blocks[1], t: "Deep work: finish the quarterly planning document and send it round for comments before the freeze" };
    }
    if (Q.has("scroll")) {
      ["Clear inbox to zero", "Label the parts boxes", "Back up photo library", "Renew domain name", "Water the plants"]
        .forEach((t, i) => d.goals.push({ text: t, done: i < 2 }));
      d.blocks.push({ s: "18:10", e: "19:00", t: "Late call: supplier", f: 0 }, { s: "19:30", e: "20:30", t: "Side project: renderer spike", f: 1 });
    }
    if (state === "alldone") d.goals.forEach((g) => (g.done = true));
    if (Q.has("tick")) { // tick the first open goal and raise the undo toast
      const g = d.goals.find((x) => !x.done);
      if (g) { g.done = true; showToast(`Ticked “${trunc(g.text, 30)}”`, () => { g.done = false; }); }
    }
    if (Q.has("pick")) {
      const c = wrapCandidates();
      wrapPicks = Q.get("pick").split(",").map((i) => c[Number(i)]).filter(Boolean).map((x) => x.text);
    }
  })();

  // ---------- derived day state ----------
  function dayState(iso) {
    if (state === "night") return "night";
    if (iso !== TODAY) return "day";                       // other days never wrap or carry
    if (state === "morning" || state === "evening") return state;
    if (state !== "auto") return "day";                    // in/between/before/after/alldone/empty
    if (!woke && nightWindow()) return "night";            // 22:30–06:30: reduced screen (default pending Tim)
    if (nowMin < mins(D.DAY_START)) return "morning";
    if (nowMin >= mins(D.DAY_END)) return "evening";
    return "day";
  }

  function nowVariant(d) { // which Now/Next strip applies
    const blocks = d.blocks;
    if (!blocks.length) return { kind: "none" };
    const next = blocks.find((b) => mins(b.s) > nowMin);
    if (state === "in") return { kind: "in", cur: blocks.find((b) => b.f) || blocks[0] };
    if (state === "between") return { kind: "between", next };
    if (state === "before") return { kind: "before", next: blocks[0] };
    if (state === "after") return { kind: "after" };
    const cur = blocks.find((b) => mins(b.s) <= nowMin && nowMin < mins(b.e));
    if (cur) return { kind: "in", cur };
    if (nowMin < mins(blocks[0].s)) return { kind: "before", next };
    if (!next) return { kind: "after" };
    return { kind: "between", next };
  }

  // ---------- tiny dom helper ----------
  function h(html) {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
  }
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // imperial display: data.js stays metric (mirrors eink/weather.py); conversion happens at render
  const fC = (c) => Math.round(c * 9 / 5 + 32);
  const mph = (kmh) => Math.round(kmh * 0.621);

  // ---------- weather icons (inline SVG, no fonts) ----------
  function icon(name, size = 30) {
    const s = size, c = "currentColor";
    const paths = {
      sun: `<circle cx="12" cy="12" r="5" fill="none" stroke="${c}" stroke-width="2"/>` +
        [0, 45, 90, 135, 180, 225, 270, 315].map((a) =>
          `<line x1="12" y1="2.8" x2="12" y2="5.4" stroke="${c}" stroke-width="2" transform="rotate(${a} 12 12)"/>`).join(""),
      cloud: `<path d="M7 17h9a3.5 3.5 0 0 0 .6-6.95A5 5 0 0 0 7.2 9.6 3.6 3.6 0 0 0 7 17z" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>`,
      part: `<circle cx="9" cy="10" r="4" fill="none" stroke="${c}" stroke-width="2"/>` +
        `<path d="M8 18h8.5a3 3 0 0 0 .5-5.95A4.2 4.2 0 0 0 8.6 11" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>`,
      rain: `<path d="M7 13h9a3.5 3.5 0 0 0 .6-6.95A5 5 0 0 0 7.2 5.6 3.6 3.6 0 0 0 7 13z" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>` +
        `<line x1="9" y1="16" x2="8" y2="19.5" stroke="${c}" stroke-width="2" stroke-linecap="round"/>` +
        `<line x1="13" y1="16" x2="12" y2="19.5" stroke="${c}" stroke-width="2" stroke-linecap="round"/>`,
      drizzle: `<path d="M7 13h9a3.5 3.5 0 0 0 .6-6.95A5 5 0 0 0 7.2 5.6 3.6 3.6 0 0 0 7 13z" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>` +
        `<line x1="9.5" y1="16.5" x2="9" y2="18.5" stroke="${c}" stroke-width="1.6" stroke-linecap="round"/>` +
        `<line x1="13.5" y1="16.5" x2="13" y2="18.5" stroke="${c}" stroke-width="1.6" stroke-linecap="round"/>`,
    };
    return `<svg class="w-icon" width="${s}" height="${s}" viewBox="0 0 24 24" aria-hidden="true">${paths[name] || paths.cloud}</svg>`;
  }

  // ---------- navigation: patch the query in place, no reload, no history entry ----------
  function go(patch) {
    const wasView = VIEW, wasScreen = screen;
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === undefined || v === "") Q.delete(k);
      else Q.set(k, v);
    }
    try { history.replaceState(null, "", "?" + Q.toString()); } catch (e) { /* file:// quirks: the view still updates */ }
    resetArm = false;                  // navigation always dismisses the confirm
    readParams();
    const moved = wasView !== VIEW || wasScreen !== screen;
    if (moved && toast && !toast.sticky) { clearTimeout(toastTimer); toast = null; } // the toast belongs to the screen it was raised on
    renderAll(moved);
  }

  // ---------- top bar ----------
  function topbar(viewIso, active) {
    const marker = [];
    if (viewIso !== TODAY && screen === "day") {
        const label = viewIso === addDays(TODAY, -1) ? "YESTERDAY" : viewIso === addDays(TODAY, 1) ? "TOMORROW" : viewIso > TODAY ? "UPCOMING" : "PAST";
        const note = viewIso < TODAY ? "read-only" : "plan";
        marker.push(`<div class="tb-marker">${esc(label)} <span class="ro">· ${note}</span></div>`,
          `<button class="btn-today" data-action="today">Today</button>`);
    }
    const resetBtn = viewIso === TODAY && screen === "day" && !D.error // roll-forward; guarded by its confirm screen
      ? `<button class="btn-reset" data-action="reset-arm">Reset</button>` : "";
    return h(`
      <header class="topbar">
        <div class="tb-date">
          <div class="dow">${esc(DOW[dow(viewIso)])}</div>
          <div class="dmy">${Number(viewIso.slice(8))} ${MON[Number(viewIso.slice(5, 7)) - 1]} ${viewIso.slice(0, 4)}</div>
        </div>
        ${marker.join("")}
        <div class="tb-spacer"></div>
        ${resetBtn}
        <nav class="seg" aria-label="Screens">
          <button data-action="nav" data-v="day" class="${active === "day" ? "on" : ""}">Day</button>
          <button data-action="nav" data-v="week" class="${active === "week" ? "on" : ""}">Week</button>
          <button data-action="nav" data-v="month" class="${active === "month" ? "on" : ""}">Month</button>
        </nav>
        <div class="tb-clock">${hhmm(nowMin)}</div>
      </header>`);
  }

  // ---------- toast (lives over the date in the top bar: never on a tap target) ----------
  function showToast(msg, undoFn) {
    clearTimeout(toastTimer);
    toast = { msg, undo: undoFn, sticky: Q.has("toast"), born: Date.now() };
    if (!toast.sticky) toastTimer = setTimeout(() => { toast = null; renderToast(); }, 5000);
  }
  function renderToast() {
    document.querySelectorAll(".toast").forEach((t) => t.remove());
    if (!toast) return;
    const drain = toast.sticky ? "animation:none;width:60%" : `animation-delay:-${Date.now() - toast.born}ms`;
    app.append(h(`
      <div class="toast" role="status">
        <span class="t-msg">${esc(toast.msg)}</span>
        ${toast.undo ? `<button class="t-undo" data-action="undo">Undo</button>` : ""}
        <span class="t-timer"><i style="${drain}"></i></span>
      </div>`));
  }

  // =================================================================
  // DAY SCREEN
  // =================================================================

  function nowStrip(v, d) {
    const box = h(`<section class="nowstrip"></section>`);
    if (v.kind === "none") {
      box.innerHTML = `<div class="now-label">TODAY</div>
        <div class="now-free">Nothing planned today</div>
        <div class="now-next">${d.goals.length ? "No blocks — just the goals below." : "No blocks and no goals. An open day."}</div>`;
    } else if (v.kind === "in") {
      const cur = v.cur;
      const total = mins(cur.e) - mins(cur.s);
      const left = Math.max(0, Math.min(total, mins(cur.e) - nowMin));
      const pct = Math.round(((total - left) / total) * 100);
      const nxt = d.blocks.find((b) => mins(b.s) >= mins(cur.e));
      box.innerHTML = `
        <div><span class="now-label">NOW</span><span class="now-span">${cur.s}–${cur.e}</span></div>
        <div class="now-title">${esc(cur.t)}</div>
        <div class="now-progress">
          <div class="now-bar"><i style="width:${pct}%"></i></div>
          <span class="now-left">${fmtDur(left)} left</span>
        </div>
        ${nxt ? `<div class="now-next">Then ${nxt.s} <b>${esc(nxt.t)}</b></div>` : `<div class="now-next">Last block of the day</div>`}`;
    } else if (v.kind === "between" || v.kind === "before") {
      const nxt = v.next;
      const free = Math.max(0, (nxt ? mins(nxt.s) : mins(D.DAY_END)) - nowMin);
      box.innerHTML = `
        <div class="now-label">FREE SLOT</div>
        <div class="now-free">Free until ${nxt ? nxt.s : D.DAY_END}</div>
        ${nxt ? `<div class="now-next">Next up — <b>${esc(nxt.t)}</b> · in ${fmtDur(free)}</div>` : ""}`;
    } else {
      box.innerHTML = `
        <div class="now-label">DONE FOR THE DAY</div>
        <div class="now-free">All blocks done</div>
        <div class="now-next">Evening wrap-up from ${D.DAY_END}</div>`;
    }
    return box;
  }

  // goal rows: tickable on today only; yesterday is history, tomorrow is a plan
  function goalsList(d, viewIso, carried) {
    const wrap = h(`<div class="goals" role="list"></div>`);
    if (!d.goals.length && !carried.length) {
      wrap.append(h(`<div class="empty-note">${viewIso < TODAY ? "Nothing was planned." : "No goals — enjoy the open day."}</div>`));
      return wrap;
    }
    const show = (done) => goalFilter === "all" || (goalFilter === "done") === done;
    if (!(carried.length && show(false)) && !d.goals.some((g) => show(g.done))) {
      wrap.append(h(`<div class="empty-note">${goalFilter === "done" ? "Nothing ticked yet." : "Nothing left to do."}</div>`));
      return wrap;
    }
    if (show(false)) carried.forEach((text) => wrap.append(h(`
      <div class="goal locked" role="listitem"><span class="box"></span><span class="g-text">${esc(text)}</span><span class="g-tag">from today</span></div>`)));
    d.goals.forEach((g, i) => { // i stays the index into the data, filtered or not
      if (!show(g.done)) return;
      wrap.append(viewIso === TODAY
        ? h(`<button class="goal ${g.done ? "done" : ""}" data-action="goal" data-i="${i}" role="listitem" aria-pressed="${g.done}">
              <span class="box"></span><span class="g-text">${esc(g.text)}</span></button>`)
        : h(`<div class="goal locked ${g.done ? "done" : ""}" role="listitem"><span class="box"></span><span class="g-text">${esc(g.text)}</span></div>`));
    });
    return wrap;
  }

  function goalsSection(left, d, viewIso, carried) {
    const n = d.goals.length, done = d.goals.filter((g) => g.done).length;
    const all = n > 0 && done === n;
    const meta = viewIso > TODAY ? (n + carried.length ? `${n} planned${carried.length ? ` · ${carried.length} carried` : ""}` : "no goals")
      : !n ? "no goals" : all && viewIso === TODAY ? `${done} of ${n} done — well earned` : `${done} of ${n} done`;
    // a day that can hold ticks gets the All / To do / Done tabs (their counts
    // replace the "2 of 4 done" line); a future or empty day keeps the plain line
    const tab = (v, label, k) => `<button class="gtab ${goalFilter === v ? "on" : ""}" data-action="gfilter" data-v="${v}" role="tab" aria-selected="${goalFilter === v}"><span>${label} <b>${k}</b></span></button>`;
    const tabs = n && viewIso <= TODAY;
    if (!tabs) goalFilter = "all";
    left.append(h(`
      <div class="section-head ${tabs ? "tabbed" : ""}">
        <span class="sh-title">${viewIso === TODAY ? "TODAY" : "GOALS"}</span>
        ${tabs ? `<span class="gtabs ${all ? "alldone" : ""}" role="tablist" aria-label="Show goals">${tab("all", "All", n)}${tab("todo", "To do", n - done)}${tab("done", "Done", done)}</span>`
               : `<span class="sh-meta ${all ? "alldone" : ""}">${meta}</span>`}
      </div>`));
    const sc = h(`<div class="scroll-y fade-y" data-keep="goals"></div>`);
    sc.append(goalsList(d, viewIso, carried));
    left.append(sc);
  }

  function carrySection(list) {
    const wrap = h(`<div class="carry-wrap"></div>`);
    if (!list.length) {
      wrap.append(h(`<div class="carry-note">Nothing carried over from yesterday — clean slate.</div>`));
      return wrap;
    }
    wrap.append(h(`<div class="carry-note">${plural(list.length, "goal")} left from yesterday:</div>`));
    list.forEach((text, i) => {
      if (droppedCarry().includes(text)) {
        wrap.append(h(`<div class="goal carry dropped"><span class="box"></span><span class="g-text">${esc(text)}</span>
          <span class="carry-actions"><button class="chip" data-action="carry-restore" data-i="${i}">Keep</button></span></div>`));
      } else {
        wrap.append(h(`
          <div class="goal carry">
            <button class="box" data-action="carry-today" data-i="${i}" aria-label="Move to today"></button>
            <span class="g-text">${esc(text)}</span>
            <span class="carry-actions">
              <button class="chip primary" data-action="carry-today" data-i="${i}">Today</button>
              <button class="chip" data-action="carry-drop" data-i="${i}">Drop</button>
            </span>
          </div>`));
      }
    });
    return wrap;
  }

  // habit card: the whole card is the tap target on today — and on yesterday
  // until noon (late ticks; default pending Tim). A plain div otherwise.
  function habitsRow(viewIso) {
    const row = h(`<div class="habits"></div>`);
    const yesterday = viewIso === addDays(TODAY, -1);
    const lateTick = yesterday && nowMin < 720;              // noon cutoff
    D.habits.forEach((hab, hi) => {
      const dots = [];
      for (let i = 6; i >= 1; i--) dots.push(`<span class="pd ${habitDoneOn(hab, addDays(viewIso, -i)) ? "on" : ""}"></span>`);
      const done = habitDoneOn(hab, viewIso);
      dots.push(`<span class="pd now ${done ? "on" : ""}"></span>`);
      const streak = habitStreak(hab, viewIso);
      const isNew = hab.start && viewIso >= hab.start && streak < 7;
      const broke = streak === 0 && hab.done.some((x) => x < viewIso && x > addDays(viewIso, -9));
      const sLabel = isNew ? `<span class="h-streak new">new</span>`
        : broke ? `<span class="h-streak lost">broken</span>`
        : `<span class="h-streak">${streak}<span class="flame">◆</span></span>`;
      const inner = `<span class="h-name">${esc(hab.name)}</span><span class="h-row"><span class="h-dots">${dots.join("")}</span>${sLabel}</span>`;
      const live = viewIso === TODAY || lateTick;
      const when = viewIso === TODAY ? "today" : "yesterday";
      row.append(live
        ? h(`<button class="habit live ${done ? "on" : ""}" data-action="habit" data-i="${hi}" data-d="${viewIso}" aria-pressed="${done}" aria-label="${esc(hab.name)}: tick for ${when}">${inner}</button>`)
        : h(`<div class="habit ${done ? "on" : ""}">${inner}</div>`));
    });
    return row;
  }

  function weatherDock(viewIso) {
    if (wxMode === "none" || !D.weather) {
      // unavailable: the dock disappears; on today a note explains why
      return viewIso === TODAY ? h(`<div class="dock-nodata">Weather unavailable — dock hidden.</div>`) : null;
    }
    if (viewIso === TODAY) {
      const w = D.weather.current;
      return h(`
        <button class="dock" data-action="wx-open" data-v="daily" aria-label="Open weather details">
          ${icon(w.icon === "rain" ? "rain" : "cloud", 34)}
          <span class="w-temp">${fC(w.temp)}°<small>/${fC(w.low)}°</small></span>
          <span class="w-right">
            <span class="w-cond">${esc(w.cond)}</span><br>
            <span class="w-sub">rain ${w.pop}% · ${esc(w.note || "")}</span>
          </span>
        </button>`);
    }
    const f = D.weather.daily.find((x) => x.date === viewIso); // forecast for the viewed day, never today's conditions
    if (!f) return null;                                        // past days / beyond the forecast: no dock
    return h(`
      <button class="dock" data-action="wx-open" data-v="weekly" aria-label="Open the weekly forecast">
        ${icon(f.icon, 34)}
        <span class="w-temp">${fC(f.hi)}°<small>/${fC(f.lo)}°</small></span>
        <span class="w-right">
          <span class="w-cond">${esc(f.cond)}</span><br>
          <span class="w-sub">rain ${f.pop}% · forecast for ${fmtShort(viewIso)}</span>
        </span>
      </button>`);
  }

  // overlapping blocks share the width side by side (calendar convention)
  function layoutBlocks(blocks) {
    const items = blocks.map((b) => ({ b, s: mins(b.s), e: mins(b.e), col: 0, cols: 1 })).sort((a, b) => a.s - b.s);
    let group = [], groupEnd = -1;
    const flush = () => { const n = Math.max(...group.map((i) => i.col)) + 1; group.forEach((i) => (i.cols = n)); group = []; groupEnd = -1; };
    items.forEach((it) => {
      if (group.length && it.s >= groupEnd) flush();
      const used = group.filter((g) => g.e > it.s).map((g) => g.col);
      let c = 0; while (used.includes(c)) c++;
      it.col = c; group.push(it); groupEnd = Math.max(groupEnd, it.e);
    });
    if (group.length) flush();
    return items;
  }

  function timeline(d, viewIso) {
    const wrap = h(`<div class="timeline-wrap"><div class="tl-scroll fade-y" data-keep="tl"><div class="timeline"></div></div></div>`);
    const tl = wrap.querySelector(".timeline");
    if (!d.blocks.length) {
      tl.append(h(`<div class="empty-note">${viewIso < TODAY ? "No blocks that day." : "No blocks planned."}</div>`));
      return wrap;
    }
    const ppx = 0.92; // px per minute
    const firstS = Math.min(...d.blocks.map((b) => mins(b.s)), mins("08:00")) - 20;
    const lastE = Math.max(...d.blocks.map((b) => mins(b.e)), mins("18:00")) + 20;
    const height = (lastE - firstS) * ppx;
    tl.style.height = height + "px";
    for (let hm = Math.ceil(firstS / 60) * 60; hm <= lastE; hm += 60) {
      tl.append(h(`<div class="tl-hour" style="top:${(hm - firstS) * ppx}px">${hhmm(hm).replace(":00", "")}</div>`));
    }
    const nowTop = (nowMin - firstS) * ppx;
    if (viewIso === TODAY && nowTop > 0 && nowTop < height) tl.append(h(`<div class="tl-now" style="top:${nowTop}px"></div>`));
    layoutBlocks(d.blocks).forEach(({ b, s, e, col, cols }) => {
      const cur = viewIso === TODAY && s <= nowMin && nowMin < e;
      const pastB = viewIso < TODAY || (viewIso === TODAY && e <= nowMin);
      const gap = cols > 1 ? 6 : 0;
      tl.append(h(`
        <div class="tl-block ${b.f ? "focus" : ""} ${cur ? "current" : ""} ${pastB ? "past" : ""} ${cols > 1 ? "split" : ""}"
             style="top:${(s - firstS) * ppx}px;min-height:${Math.max(44, (e - s) * ppx - 8)}px;left:calc(56px + (100% - 74px) * ${col} / ${cols});width:calc((100% - 74px) / ${cols} - ${gap}px)">
          <span class="b-title">${esc(b.t)}</span>
          <span class="b-time">${b.s}–${b.e}</span>
        </div>`));
    });
    return wrap;
  }

  function renderDay() {
    const viewIso = VIEW;
    const st = dayState(viewIso);
    if (st === "night") { renderNight(); return; }
    const d = dayData(viewIso);

    app.append(topbar(viewIso, "day"));
    const main = h(`<main class="day-main"></main>`);
    const left = h(`<section class="col-left"></section>`);
    const right = h(`<section class="col-right"></section>`);
    main.append(left, right);
    app.append(main,
      h(`<div class="swipe-hint l">← ${viewIso === addDays(TODAY, 1) ? "TODAY" : viewIso === TODAY ? "YESTERDAY" : "EARLIER"}</div>`),
      h(`<div class="swipe-hint r">${viewIso === addDays(TODAY, -1) ? "TODAY" : viewIso === TODAY ? "TOMORROW" : "LATER"} →</div>`));

    if (st === "evening") { renderWrap(left, right, d); renderModal(); return; }

    let carried = [];
    if (st === "morning") { // carry section replaces the now strip
      const list = carryOpen();
      left.append(h(`<div class="section-head first"><span class="sh-title">CARRY-OVER</span><span class="sh-meta">${list.length ? "from yesterday" : "none"}</span></div>`),
        carrySection(list));
    } else if (viewIso !== TODAY) { // other day: a summary, not a live now/next
      const doneN = d.goals.filter((g) => g.done).length;
      const box = h(`<section class="nowstrip"></section>`);
      if (viewIso < TODAY) {
        box.innerHTML = `<div class="now-label">THAT DAY</div>
          <div class="now-free">${d.goals.length ? `${doneN} of ${d.goals.length} done` : "Nothing was planned"}</div>
          <div class="now-next">${plural(d.blocks.length, "block")} · read-only</div>`;
      } else {
        if (viewIso === addDays(TODAY, 1)) carried = dayData(TODAY).goals.filter((g) => !g.done).map((g) => g.text);
        box.innerHTML = `<div class="now-label">PLAN</div>
          <div class="now-free">${d.blocks.length ? `${plural(d.blocks.length, "block")} planned` : "Nothing planned yet"}</div>
          <div class="now-next">${plural(d.goals.length, "goal")} waiting${carried.length ? ` · ${carried.length} still open today would carry over` : ""}</div>`;
      }
      left.append(box);
    } else {
      left.append(nowStrip(nowVariant(d), d));
    }

    goalsSection(left, d, viewIso, carried);
    left.append(habitsRow(viewIso));

    right.append(timeline(d, viewIso));
    const dock = weatherDock(viewIso);
    if (dock) right.append(dock);

    renderModal();
  }

  // ---------- evening wrap-up: today stays tickable on the left, tomorrow's picks on the right ----------
  function renderWrap(left, right, d) {
    const doneN = d.goals.filter((g) => g.done).length, total = d.goals.length;
    const kept = D.habits.filter((hab) => habitDoneOn(hab, TODAY)).length;
    const open = D.habits.length - kept;
    left.classList.add("wrap-left");
    left.append(h(`<div class="wrap-title">Wrap up ${Number(TODAY.slice(8))} ${MON[Number(TODAY.slice(5, 7)) - 1]}</div>`), h(`
      <div class="wrap-stats">
        <div class="wstat"><span class="ws-big ${total && doneN === total ? "good" : total && doneN < total / 2 ? "bad" : ""}">${doneN}/${total}</span><span class="ws-label">goals<br>done</span></div>
        <div class="wstat"><span class="ws-big ${kept ? "good" : ""}">${kept}</span><span class="ws-label">habits<br>kept</span></div>
        <div class="wstat"><span class="ws-big ${open ? "bad" : "good"}">${open}</span><span class="ws-label">still open<br>tonight</span></div>
      </div>`));
    goalsSection(left, d, TODAY, []);
    left.append(habitsRow(TODAY));

    const cands = wrapCandidates();
    wrapPicks = wrapPicks.filter((t) => cands.some((c) => c.text === t)); // a goal ticked after picking drops out
    const box = h(`<div class="wrap-right"></div>`);
    right.append(box);
    if (wrapConfirmed()) {
      box.classList.add("wrap-confirmed");
      box.innerHTML = `
        <div class="wc-big">Tomorrow is set.<small>${wrapPicks.length ? `Top ${wrapPicks.length} locked in — the` : "The"} board leads with ${wrapPicks.length === 1 ? "it" : "them"} at ${D.DAY_START}.</small></div>
        <div class="wc-list">${wrapPicks.map((t, i) => `<div class="wc-item"><span class="n">${i + 1}</span><span>${esc(t)}</span></div>`).join("")}</div>
        <div><button class="chip" data-action="wrap-again">Revise</button></div>`;
      return;
    }
    box.append(h(`<div class="section-head first"><span class="sh-title">TOMORROW'S TOP 3</span><span class="sh-meta">${wrapPicks.length ? `${wrapPicks.length} of 3 picked` : "tap to pick"}</span></div>`));
    const list = h(`<div class="wrap-list fade-y" data-keep="picks"></div>`);
    if (!cands.length) list.append(h(`<div class="empty-note">Nothing carried, nothing planned — tomorrow is blank.</div>`));
    cands.forEach((c, i) => {
      const rank = wrapPicks.indexOf(c.text);
      list.append(h(`
        <button class="pick ${rank >= 0 ? "picked" : ""}" data-action="pick" data-i="${i}" aria-pressed="${rank >= 0}">
          <span class="p-rank">${rank >= 0 ? rank + 1 : "＋"}</span>
          <span class="p-text">${esc(c.text)}</span>
          <span class="p-tag">${c.tag}</span>
        </button>`));
    });
    box.append(list, h(`
      <div class="wrap-foot">
        <button class="btn-primary" data-action="wrap-confirm" ${wrapPicks.length ? "" : "disabled"}>Confirm tomorrow</button>
        <span class="wrap-hint">${wrapPicks.length === 3 ? "tap a pick to swap it out" : "pick up to 3"}</span>
      </div>`));
  }

  // ---------- night reduced screen ----------
  function renderNight() {
    const main = h(`<main class="day-main" style="grid-template-columns:1fr"></main>`);
    const c = h(`<section class="night-min"></section>`);
    const nxt = dayData(TODAY).blocks.find((b) => mins(b.s) > nowMin);
    const next = nxt || dayData(addDays(TODAY, 1)).blocks[0];
    c.innerHTML = `
      <div class="nm-clock">${hhmm(nowMin)}</div>
      <div class="nm-date">${DOW[dow(TODAY)]} ${Number(TODAY.slice(8))} ${MON[Number(TODAY.slice(5, 7)) - 1]}</div>
      ${next ? `<div class="nm-next">Next · <span class="nm-when">${next.s}</span> <b>${esc(next.t)}</b> (${nxt ? "today" : "tomorrow"})</div>` : `<div class="nm-next">Nothing scheduled</div>`}
      <div class="nm-wake"><button class="chip" data-action="wake">Full screen</button></div>`;
    main.append(c);
    app.append(main);
  }

  // ---------- error ----------
  function renderError() {
    app.append(topbar(TODAY, "day"));
    const detail = D.error || 'TOMLDecodeError: expected \'=\' after key "day_strt" (line 3)';
    app.append(h(`
      <main class="err-wrap">
        <div class="err-card">
          <h1>Can't read the goals file</h1>
          <p><code>data/goals.toml</code> could not be parsed — it will be retried every minute.</p>
          <p>Fix the file on the Pi and the board recovers by itself; nothing to restart.</p>
          <p class="err-detail"><code>${esc(detail)}</code></p>
        </div>
      </main>`));
  }

  // =================================================================
  // WEEK
  // =================================================================
  function renderWeek() {
    app.append(topbar(TODAY, "week"));
    const t = new Date(TODAY + "T12:00:00");
    const monday = new Date(t); monday.setDate(t.getDate() - ((t.getDay() + 6) % 7));
    const grid = h(`<main class="week"></main>`);
    for (let i = 0; i < 7; i++) {
      const d = new Date(monday); d.setDate(monday.getDate() + i);
      const iso = d.toISOString().slice(0, 10);
      const data = dayData(iso);
      const done = data.goals.filter((g) => g.done).length;
      const when = iso === TODAY ? "today" : iso < TODAY ? "past" : "future";
      const goals = !data.goals.length ? "–" : when === "future" ? `${data.goals.length}<small> planned</small>` : `${done}<span class="sep">/</span>${data.goals.length}`;
      const col = h(`
        <button class="wk-col ${when}" data-action="open-day" data-iso="${iso}">
          <span class="wk-head"><span class="wk-dow">${DOW[d.getDay()].slice(0, 3).toUpperCase()}</span><br><span class="wk-dom">${d.getDate()}</span></span>
          <span class="wk-bars"></span>
          <span class="wk-stats">
            <span class="wk-goals ${when !== "future" && data.goals.length && done === data.goals.length ? "alldone" : ""}">${goals}</span>
            <span class="wk-hdots">${when === "future" ? "" : D.habits.map((hb) => `<i class="${habitDoneOn(hb, iso) ? "on" : ""}"></i>`).join("")}</span>
          </span>
        </button>`);
      const bars = col.querySelector(".wk-bars");
      const lo = 7 * 60, span = 14 * 60;
      data.blocks.forEach((b) => {
        const top = ((mins(b.s) - lo) / span) * 100;
        const hgt = Math.max(2.5, ((mins(b.e) - mins(b.s)) / span) * 100);
        bars.append(h(`<i class="wk-bar ${b.f ? "focus" : ""}" style="top:${top}%;height:${hgt}%"></i>`));
      });
      grid.append(col);
    }
    app.append(grid, h(`
      <div class="legend">
        <span><i class="lg-bar focus"></i>focus block</span>
        <span><i class="lg-bar"></i>other block</span>
        <span><b>2/4</b> goals done</span>
        <span><i class="lg-dot on"></i>habit kept</span>
        <span><i class="lg-dot"></i>habit missed</span>
        <span class="lg-end">tap a day to open it</span>
      </div>`));
  }

  // =================================================================
  // MONTH
  // =================================================================
  function monthStats(y, m) {
    let done = 0, total = 0, best = 0, run = 0;
    const daysIn = new Date(y, m + 1, 0).getDate();
    for (let dd = 1; dd <= daysIn; dd++) {
      const iso = `${y}-${String(m + 1).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
      if (iso > TODAY) break;
      const d = dayData(iso);
      if (d.goals.length) {
        const dn = d.goals.filter((g) => g.done).length;
        done += dn; total += d.goals.length;
        if (dn === d.goals.length) { run++; best = Math.max(best, run); } else run = 0;
      } else run = 0;
    }
    return { done, total, best, pct: total ? Math.round((done / total) * 100) : 0 };
  }

  function renderMonth() {
    const [y, m] = monthKey.split("-").map(Number);
    const first = new Date(y, m - 1, 1);
    const daysIn = new Date(y, m, 0).getDate();
    const lead = (first.getDay() + 6) % 7; // monday-first
    const st = monthStats(y, m - 1);
    const isThis = monthKey === TODAY.slice(0, 7);

    app.append(topbar(TODAY, "month"));
    const wrap = h(`<main class="month"></main>`);
    wrap.append(h(`
      <div class="month-head">
        <span class="month-name">${MON[m - 1]} ${y}</span>
        <span class="month-stats">${st.total ? `<b>${st.pct}%</b> done · ${st.done}/${st.total} goals` : "no goals yet"} · best run <b>${plural(st.best, "day")}</b></span>
        <button class="chip month-nav" data-action="${isThis ? "month-prev" : "month-this"}">${isThis ? `← ${MON[(m === 1 ? 12 : m - 1) - 1]}` : `${MON[m - 1]} →`}</button>
      </div>`));
    const grid = h(`<div class="month-grid"></div>`);
    ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].forEach((d) => grid.append(h(`<div class="mh-dow">${d}</div>`)));
    for (let i = 0; i < lead; i++) grid.append(h(`<div class="m-day empty"></div>`));
    for (let dd = 1; dd <= daysIn; dd++) {
      const iso = `${y}-${String(m).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
      const d = dayData(iso);
      const known = iso >= D.FIRST && iso <= D.LAST;
      const future = iso > TODAY;
      let pct = null;
      if (d.goals.length && !future) pct = Math.round((d.goals.filter((g) => g.done).length / d.goals.length) * 100);
      const cell = h(`
        <button class="m-day ${iso === TODAY ? "today" : ""} ${future ? "future" : ""}" data-action="open-day" data-iso="${iso}" ${known ? "" : "disabled"}>
          <span>${dd}</span>${pct !== null ? `<span class="m-pct">${pct}%</span>` : ""}${pct === 100 ? `<span class="m-badge"></span>` : ""}
        </button>`);
      if (pct !== null) cell.style.background = `color-mix(in srgb, var(--accent) ${Math.round(Math.min(40, 6 + pct * 0.34))}%, var(--bg-raised))`;
      grid.append(cell);
    }
    wrap.append(grid, h(`
      <div class="legend">
        <span><i class="lg-heat lo"></i><i class="lg-heat mid"></i><i class="lg-heat hi"></i>share of goals done</span>
        <span><i class="lg-dot on"></i>every goal done</span>
        <span><i class="lg-cell"></i>upcoming</span>
        <span class="lg-end">tap a day to open it</span>
      </div>`));
    app.append(wrap);
  }

  // =================================================================
  // WEATHER MODAL
  // =================================================================
  function renderModal() {
    if (resetArm && screen === "day") app.append(resetVeil());
    if (!modalMode || !D.weather) return;
    const veil = h(`
      <div class="modal-veil" data-action="veil">
        <div class="modal" role="dialog" aria-label="Weather">
          <div class="modal-head">
            <span class="modal-title">WEATHER · ${fmtShort(TODAY).toUpperCase()}</span>
            <button class="mtab ${modalMode === "daily" ? "on" : ""}" data-action="mtab" data-v="daily">Daily</button>
            <button class="mtab ${modalMode === "weekly" ? "on" : ""}" data-action="mtab" data-v="weekly">Weekly</button>
            <button class="btn-close" data-action="wx-close" aria-label="Close">✕</button>
          </div>
          <div class="modal-body fade-y" data-keep="modal-${modalMode}"></div>
        </div>
      </div>`);
    const body = veil.querySelector(".modal-body");
    if (modalMode === "daily") {
      body.append(h(`<div class="wx-legend">hour · temperature · rain chance · wind</div>`));
      D.weather.hours.forEach((hr) => {
        const w = Math.max(2, 4 + (hr.temp / 14) * 96); // clamp: sub-zero mornings would go negative
        const nowRow = Number(hr.h.slice(0, 2)) === Math.floor(nowMin / 60);
        body.append(h(`
          <div class="wx-hour ${nowRow ? "now" : ""}">
            <span class="wx-h-time">${hr.h}</span>
            <span class="wx-h-temp">${fC(hr.temp)}°</span>
            <span class="wx-h-bar"><i style="width:${w}%"></i></span>
            <span class="wx-h-rain ${hr.precip > 50 ? "rainy" : ""}">${hr.precip}%</span>
            <span class="wx-h-wind">${mph(hr.wind)} mph</span>
          </div>`));
      });
    } else {
      body.append(h(`<div class="wx-legend">day · conditions · high / low · rain chance</div>`));
      D.weather.daily.forEach((d, i) => {
        const day = new Date(d.date + "T12:00:00");
        body.append(h(`
          <div class="wx-day ${d.date === VIEW && VIEW !== TODAY ? "now" : ""}">
            <span class="wx-d-name">${i === 0 ? "Today" : DOW[day.getDay()]}<small>${day.getDate()} ${MON[day.getMonth()].slice(0, 3)}</small></span>
            ${icon(d.icon, 26)}
            <span class="wx-d-cond">${esc(d.cond)}</span>
            <span class="wx-d-range"><span class="hi">${fC(d.hi)}°</span> <span class="lo">/${fC(d.lo)}°</span></span>
            <span class="wx-d-pop ${d.pop > 50 ? "rainy" : ""}">${d.pop}%</span>
          </div>`));
      });
    }
    app.append(veil);
  }

  // reset dialog: every candidate row, tick or delete, nothing committed
  // until Apply. Live counts up top, live summary + Apply in the footer.
  function resetVeil() {
    const live = resetRows.filter((r) => !resetDel.has(resetKey(r)));
    const nG = live.filter((r) => r.kind === "g").length;
    const nB = live.length - nG;
    const days = new Set(live.map((r) => r.from)).size;
    const mvG = live.filter((r) => r.kind === "g" && resetTick.has(resetKey(r))).length;
    const mvB = live.filter((r) => r.kind === "b" && resetTick.has(resetKey(r))).length;
    const nDel = resetDel.size;
    const empty = !resetRows.length;
    let last = "";
    const list = resetRows.map((r, i) => {
      const head = r.from === last ? "" :
        `<div class="rs-day">${fmtShort(r.from)}${r.from === addDays(TODAY, -1) ? " — yesterday" : ""}</div>`;
      last = r.from;
      const k = resetKey(r), del = resetDel.has(k);
      const meta = r.kind === "b" ? `<span class="rs-meta time">${r.s}–${r.e}</span>`
        : r.dropped ? `<span class="rs-meta dropped">dropped</span>` : "";
      return head + `
        <div class="rs-row ${del ? "del" : ""}">
          <button class="rs-main" data-action="rs-tick" data-i="${i}" aria-pressed="${resetTick.has(k)}">
            <span class="rs-box"></span>
            <span class="rs-text">${esc(r.kind === "g" ? r.text : r.t)}</span>
            ${meta}
          </button>
          <button class="rs-x" data-action="rs-del" data-i="${i}"
                  aria-label="${del ? "Keep" : "Delete"} ${esc(r.kind === "g" ? r.text : r.t)}">${del ? "↺" : "✕"}</button>
        </div>`;
    }).join("");
    const moves = mvG + mvB;
    const msum = mvG && mvB ? `Move <b>${plural(mvG, "goal")} · ${plural(mvB, "block")}</b>`
      : moves ? `Move <b>${mvG ? plural(mvG, "goal") : plural(mvB, "block")}</b>` : "Move nothing";
    return h(`
      <div class="modal-veil" data-action="reset-veil">
        <div class="modal reset" role="dialog" aria-label="Reset the board">
          <div class="modal-head">
            <span class="modal-title">RESET · ROLL FORWARD</span>
            <button class="btn-close" data-action="reset-close" aria-label="Close">✕</button>
          </div>
          <div class="rs-body">
            <div class="rs-sum">${empty ? "Nothing left to roll over — the past is clean."
              : `Pick what today inherits.<small>tick = move · ✕ = delete · untick = leave it — newest day first</small>`}</div>
            ${empty ? "" : `
            <div class="rs-bar">
              <span class="rs-count">${plural(nG, "GOAL")} · ${plural(nB, "BLOCK")} FROM ${plural(days, "DAY")}</span>
              <button class="chip" data-action="rs-all">All</button>
              <button class="chip" data-action="rs-none">None</button>
            </div>
            <div class="rs-list fade-y" data-keep="rs">${list}</div>`}
          </div>
          <div class="rs-foot">
            <span class="rs-sumline">${msum}${nDel ? ` — delete ${plural(nDel, "item")}` : ""}</span>
            <button class="chip" data-action="reset-close">Keep as is</button>
            <button class="btn-primary" data-action="reset-run" ${moves + nDel ? "" : "disabled"}>Apply</button>
          </div>
        </div>
      </div>`);
  }

  // =================================================================
  // swipe (day navigation) — one set of listeners for the page's lifetime.
  // CSS gives the page `touch-action: pan-y`, so a horizontal drag anywhere
  // reaches these handlers instead of the browser (no pointercancel, no
  // history-back gesture); a vertical drag on a list scrolls it and cancels us.
  // =================================================================
  let sw = null, suppressClick = false;
  const swipeable = () => screen === "day" && !modalMode && !resetArm && !bad && !D.error && dayState(VIEW) !== "night";
  const hints = (dx) => {
    const l = app.querySelector(".swipe-hint.l"), r = app.querySelector(".swipe-hint.r");
    if (l) l.classList.toggle("show", dx > 24 && VIEW > D.FIRST);
    if (r) r.classList.toggle("show", dx < -24 && VIEW < D.LAST);
  };
  app.addEventListener("pointerdown", (e) => {
    if (!e.isPrimary || !swipeable() || e.target.closest(".toast")) return;
    sw = { id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, dy: 0 };
  });
  window.addEventListener("pointermove", (e) => {
    if (!sw || e.pointerId !== sw.id) return;
    sw.dx = e.clientX - sw.x; sw.dy = e.clientY - sw.y;
    hints(Math.abs(sw.dx) > Math.abs(sw.dy) ? sw.dx : 0);
  });
  const swipeEnd = (e, cancelled) => {
    if (!sw || e.pointerId !== sw.id) return;
    const { dx, dy } = sw;
    sw = null; hints(0);
    if (cancelled || Math.abs(dx) < 90 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
    suppressClick = true; setTimeout(() => { suppressClick = false; }, 350); // the release must not also tick what it landed on
    const to = dx < 0 ? (VIEW < D.LAST ? addDays(VIEW, 1) : null) : (VIEW > D.FIRST ? addDays(VIEW, -1) : null); // stay inside the sampled range
    if (to) go({ day: to === TODAY ? null : to });
  };
  if (desk) window.addEventListener("keydown", (e) => { // arrow keys = day swipe
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!step || !swipeable()) return;
    const to = addDays(VIEW, step);
    if (to >= D.FIRST && to <= D.LAST) go({ day: to === TODAY ? null : to });
  });
  // A sideways touch drag must not leave a fling behind: Chromium swallows the
  // next tap to "stop" it, even though touch-action already blocks the pan.
  let ts = null;
  app.addEventListener("touchstart", (e) => { ts = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null; }, { passive: true });
  app.addEventListener("touchmove", (e) => {
    if (!ts || !e.cancelable) return;
    const t = e.touches[0];
    if (Math.abs(t.clientX - ts.x) > Math.abs(t.clientY - ts.y)) e.preventDefault();
  }, { passive: false });
  window.addEventListener("pointerup", (e) => swipeEnd(e, false));
  window.addEventListener("pointercancel", (e) => swipeEnd(e, true));
  app.addEventListener("click", (e) => { if (suppressClick) { suppressClick = false; e.stopPropagation(); e.preventDefault(); } }, true);

  // =================================================================
  // actions (event delegation)
  // =================================================================
  app.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-action]");
    if (!btn) return;
    const act = btn.dataset.action, i = Number(btn.dataset.i);

    if (act === "gfilter") {
      goalFilter = btn.dataset.v;
    } else if (act === "goal") { // today only (other days render locked rows); works after 18:00 too
      const g = dayData(TODAY).goals[i];
      if (!g) return;
      const done = !g.done;
      setGoal(TODAY, g.text, done);
      showToast(`${done ? "Ticked" : "Unticked"} “${trunc(g.text, 30)}”`,
        () => setGoal(TODAY, g.text, !done));
    } else if (act === "undo") {
      if (!toast) return;
      const t = toast;
      clearTimeout(toastTimer); toast = null;
      if (t.undo) t.undo();
    } else if (act === "habit") {
      const hab = D.habits[i];
      const date = btn.dataset.d || TODAY;
      const was = hab.done.includes(date);
      setHabit(hab.name, date, !was);
      if (was) {
        showToast(`Unticked “${hab.name}”`, () => setHabit(hab.name, date, true));
      } else {
        showToast(`“${hab.name}” ticked — streak ${habitStreak(hab, date)}`,
          () => setHabit(hab.name, date, false));
      }
    } else if (act === "carry-today") {
      const text = carryOpen()[i];
      if (!text) return;
      D.carry.open.splice(D.carry.open.indexOf(text), 1);
      dayData(TODAY).goals.unshift({ text, done: false, added: true, from: D.carry.from }); // top of Today: findable at a glance
      const revertMove = () => {
        const arr = dayData(TODAY).goals, k = arr.findIndex((x) => x.text === text && x.added);
        if (k >= 0) arr.splice(k, 1);
        if (!D.carry.open.includes(text)) D.carry.open.push(text);
      };
      api("/api/carry", { action: "move", text }, revertMove);
      // Undo: back off Today, back into the carry list; if the unmove POST
      // fails, the local revert still shows and the minute refresh heals
      showToast(`“${trunc(text, 26)}” moved to Today`, () => {
        revertMove();
        api("/api/carry", { action: "unmove", text });
      });
    } else if (act === "carry-drop") {
      const text = carryOpen()[i];
      if (!text) return;
      D.carry.dropped.push(text); // archived in the state file, never deleted
      api("/api/carry", { action: "drop", text }, () => { D.carry.dropped.pop(); });
    } else if (act === "carry-restore") {
      const text = carryOpen()[i];
      const k = D.carry.dropped.indexOf(text);
      if (k < 0) return;
      D.carry.dropped.splice(k, 1);
      api("/api/carry", { action: "restore", text }, () => { D.carry.dropped.splice(k, 0, text); });
    } else if (act === "pick") {
      const c = wrapCandidates()[i];
      if (!c) return;
      const at = wrapPicks.indexOf(c.text);
      if (at >= 0) wrapPicks.splice(at, 1);
      else if (wrapPicks.length < 3) wrapPicks.push(c.text);
      picksSave(false); // editing: saved unconfirmed; empty list clears server-side
    } else if (act === "wrap-confirm") {
      D.wrap[addDays(TODAY, 1)] = { picks: wrapPicks.slice(), confirmed: true, set_on: TODAY }; // optimistic
      picksSave(true);
    }
    else if (act === "wrap-again") {
      if (D.wrap[addDays(TODAY, 1)]) D.wrap[addDays(TODAY, 1)].confirmed = false;
      picksSave(false);
    }
    else if (act === "reset-arm") {
      const pv = resetPreview(); // frozen for the dialog's lifetime
      resetRows = pv.rows;
      resetTick = new Set(resetRows.filter((r) => r.tick).map(resetKey));
      resetDel = new Set();
      resetUndone = new Map();
      resetArm = true;
    }
    else if (act === "reset-close") { resetArm = false; }
    else if (act === "reset-veil") { if (e.target === btn) resetArm = false; else return; }
    else if (act === "rs-tick") {
      const r = resetRows && resetRows[i];
      if (!r || resetDel.has(resetKey(r))) return; // a deleted row has no checkbox
      const k = resetKey(r);
      if (resetTick.has(k)) resetTick.delete(k); else resetTick.add(k);
    }
    else if (act === "rs-del") {
      const r = resetRows && resetRows[i];
      if (!r) return;
      const k = resetKey(r);
      if (resetDel.has(k)) { // ↺: the in-dialog undo — back to the tick state it had
        resetDel.delete(k);
        if (resetUndone.get(k)) resetTick.add(k);
        resetUndone.delete(k);
      } else { // a row is rolled or deleted, never both
        resetUndone.set(k, resetTick.has(k));
        resetTick.delete(k);
        resetDel.add(k);
      }
    }
    else if (act === "rs-all") {
      resetRows.forEach((r) => { const k = resetKey(r); if (!resetDel.has(k)) resetTick.add(k); });
    }
    else if (act === "rs-none") { resetTick.clear(); }
    else if (act === "reset-run") {
      const sel = { rollG: [], rollB: [], delG: [], delB: [] };
      resetRows.forEach((r) => {
        const k = resetKey(r);
        if (resetDel.has(k)) (r.kind === "g" ? sel.delG : sel.delB).push(r);
        else if (resetTick.has(k)) (r.kind === "g" ? sel.rollG : sel.rollB).push(r);
      });
      resetArm = false; resetRows = null;
      if (sel.rollG.length + sel.rollB.length + sel.delG.length + sel.delB.length) {
        const revert = resetLocal(sel);
        // the explicit selection is the whole transaction; the server
        // validates it and one undo takes back moves and deletions together
        api("/api/reset", { action: "run",
          roll: { goals: sel.rollG.map((g) => ({ text: g.text, from: g.from })),
                  blocks: sel.rollB.map((b) => ({ s: b.s, e: b.e, t: b.t, f: b.f, from: b.from })) },
          delete: { goals: sel.delG.map((g) => ({ date: g.from, text: g.text })),
                    blocks: sel.delB.map((b) => ({ date: b.from, s: b.s, e: b.e, t: b.t })) } },
          revert, (j) => {
            const nG = j && j.goals !== undefined ? j.goals : sel.rollG.length;
            const nB = j && j.blocks !== undefined ? j.blocks : sel.rollB.length;
            const dG = j && j.deleted ? j.deleted.goals : sel.delG.length;
            const dB = j && j.deleted ? j.deleted.blocks : sel.delB.length;
            let msg = `Moved ${plural(nG, "goal")} and ${plural(nB, "block")}`;
            if (dG || dB) msg += ` · deleted ${[dG ? plural(dG, "goal") : "", dB ? plural(dB, "block") : ""].filter(Boolean).join(" and ")}`;
            showToast(msg, () => {
              revert();
              api("/api/reset", { action: "undo" });
            });
            renderToast(); // async: no renderAll follows this callback
          });
      }
    }
    else if (act === "nav") return go({ screen: btn.dataset.v === "day" ? null : btn.dataset.v, state: null, modal: null });
    else if (act === "today") return go({ day: null });
    else if (act === "open-day") return go({ screen: null, day: btn.dataset.iso === TODAY ? null : btn.dataset.iso });
    else if (act === "wx-open" || act === "mtab") return go({ modal: btn.dataset.v });
    else if (act === "wx-close") return go({ modal: null });
    else if (act === "veil") { if (e.target === btn) go({ modal: null }); return; }
    else if (act === "month-prev") {
      const [y, m] = TODAY.split("-").map(Number);
      const p = m === 1 ? [y - 1, 12] : [y, m - 1];
      return go({ month: `${p[0]}-${String(p[1]).padStart(2, "0")}` });
    }
    else if (act === "month-this") return go({ month: null });
    else if (act === "wake") { woke = true; return go({ state: null }); }
    else return;
    renderAll();
  });

  // =================================================================
  // render
  // =================================================================
  // edge fades only where there is more to scroll (a fade on a list that fits just clips it)
  function fade(el) {
    if (!el.classList || !el.classList.contains("fade-y")) return;
    el.style.setProperty("--ft", el.scrollTop > 2 ? "16px" : "0px");
    el.style.setProperty("--fb", el.scrollTop + el.clientHeight < el.scrollHeight - 2 ? "18px" : "0px");
  }
  app.addEventListener("scroll", (e) => fade(e.target), true);

  function centreTimeline() { // the timeline opens centred on now, not at the top of the morning
    const sc = app.querySelector(".tl-scroll");
    const mark = app.querySelector(".tl-block.current") || app.querySelector(".tl-now");
    if (sc && mark) sc.scrollTop = mark.offsetTop - (sc.clientHeight - mark.clientHeight) / 2;
  }

  function renderAll(reset) {
    const keep = {};
    if (!reset) app.querySelectorAll("[data-keep]").forEach((el) => { keep[el.dataset.keep] = el.scrollTop; });
    app.innerHTML = "";
    if (bad || D.error) renderError();
    else if (screen === "week") renderWeek();
    else if (screen === "month") renderMonth();
    else renderDay();
    renderToast();
    app.querySelectorAll("[data-keep]").forEach((el) => {
      if (el.dataset.keep in keep) el.scrollTop = keep[el.dataset.keep];
      else if (el.dataset.keep === "tl") centreTimeline();
    });
    app.querySelectorAll(".fade-y").forEach(fade);
  }

  renderAll(true);

  // scenario: start scrolled (contact-sheet evidence of the scrolled state)
  if (Q.has("scroll")) {
    const s = app.querySelector(".scroll-y");
    if (s) { s.scrollTop = 74; fade(s); }
  }

  // live clock + server sync: the Now strip, progress bar, now-line and clock
  // follow the wall clock minute by minute — unless the scenario pinned the time
  // with at=. Once a minute the board is re-fetched, so hand edits to
  // goals.toml show up without a reload (writes in flight wait; a pinned clock
  // freezes the capture).
  setInterval(async () => {
    if (sw) return;
    const m = wallMin();
    const minuteChanged = m !== nowMin;
    if (minuteChanged) {
      nowMin = m;
      if (!pinned) readParams();          // the night theme/screen follow the clock
    }
    if (!nightWindow()) woke = false;     // a tap stays effective until morning
    let refreshed = false;
    // the desktop mirror re-reads every tick while visible, so a tick on the
    // glass shows within seconds; the panel keeps its once-a-minute read
    if (!pinned && !pending && (minuteChanged || (desk && !document.hidden))) {
      try {
        const w = writes;
        const r = await fetch("/api/board" + location.search);
        const t = await r.text();
        const j = JSON.parse(t);
        if (w !== writes) throw new Error("stale"); // ticked meanwhile: next pass
        // the UI was deployed while this page was open: load the new code
        if (uiLoaded && j.ui && j.ui !== uiLoaded) { location.reload(); return; }
        if (desk && !minuteChanged && t === lastBoard) return;
        lastBoard = t;
        // a goals.toml that stopped parsing is shown, not hidden behind the
        // last good board: the error screen is how Tim finds the typo
        const wasToday = TODAY;
        D = j; TODAY = D.TODAY || TODAY; refreshed = true;
        if (TODAY !== wasToday) {         // midnight: the board follows the new day
          Q.delete("day"); Q.delete("month");
          try { history.replaceState(null, "", "?" + Q.toString()); } catch (e) { /* view still updates */ }
          readParams();
          wrapPicks = wrapState() ? wrapState().picks.slice() : [];
          toast = null;
        }
      } catch (e) { /* server hiccup: keep the last good board */ }
    }
    if (minuteChanged || refreshed) renderAll();
  }, 5000);
})();
