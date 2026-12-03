/* Goalboard touch mockups — behaviour.
   Every screen/state is reachable via query params (the scenario switch):
     ?screen=day|week|month
     &state=auto|morning|in|between|before|after|evening|empty|alldone|night
     &theme=dim|night          &at=YYYY-MM-DDTHH:MM   (or HH:MM on today)
     &day=YYYY-MM-DD           (view another day via swipe equivalent)
     &carried=0|1|many         &habit=… (informational only)
     &toast=1                  (freeze the undo toast for capture)
     &wx=none                  (weather unavailable → no dock)
     &modal=daily|weekly      &scroll=1 &edge=titles,overlap &bad=1
     &month=YYYY-MM            (month view month)
   Nothing persists; the sample data lives in memory (js/data.js). */

(function () {
  "use strict";

  const D = window.DATA;
  const app = document.getElementById("app");

  // ---------- query ----------
  const Q = new URLSearchParams(location.search);
  const q = (k, dflt) => (Q.has(k) ? Q.get(k) : dflt);

  // ---------- time helpers ----------
  const mins = (hm) => { const [h, m] = hm.split(":").map(Number); return h * 60 + m; };
  const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
  const DOW = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const dow = (iso) => new Date(iso + "T12:00:00").getDay();
  const fmtLong = (iso) => { const d = new Date(iso + "T12:00:00"); return `${DOW[d.getDay()]} ${d.getDate()} ${MON[d.getMonth()]}`; };
  const fmtShort = (iso) => { const d = new Date(iso + "T12:00:00"); return `${DOW[d.getDay()].slice(0, 3)} ${d.getDate()} ${MON[d.getMonth()].slice(0, 3)}`; };

  // ---------- resolve "now" ----------
  const TODAY = D.TODAY;                    // real today, for read-only + marker logic
  const VIEW = Q.has("day") ? Q.get("day") : D.TODAY;  // day being viewed
  let nowIso = D.TODAY, nowMin = 10 * 60 + 42;
  const atRaw = q("at", null);
  if (atRaw) {
    if (atRaw.includes("T")) { const [d, t] = atRaw.split("T"); nowIso = d; nowMin = mins(t); }
    else nowMin = mins(atRaw);
  }

  const screen = q("screen", "day");
  const theme = q("theme", "dim");
  const state = q("state", "auto");
  const bad = Q.has("bad");
  const scrollX = Q.has("scroll");
  const edges = (q("edge", "") || "").split(",").filter(Boolean);
  const carriedMode = q("carried", "many");
  const wxMode = q("wx", "ok");
  const modalMode = q("modal", "");        // daily | weekly | ""
  const monthKey = q("month", nowIso.slice(0, 7));

  document.body.classList.toggle("theme-night", theme === "night");

  // ---------- transient UI state ----------
  let toast = null;            // { msg, undo(), sticky }
  let modalTab = modalMode || "daily";
  let wrapPicks = [];          // goal keys picked for tomorrow
  let wrapDone = Q.has("wrapDone");
  const droppedCarry = new Set();

  // ---------- data views ----------
  function dayData(iso) {
    return D.days[iso] || { goals: [], blocks: [] };
  }
  function allDone(d) {
    return d.goals.length > 0 && d.goals.every((g) => g.done);
  }
  function habitDoneOn(h, iso) { return h.done.includes(iso); }
  function habitStreak(h, iso) { // run ending at iso (or iso-1 if iso not done)
    let n = 0, cur = habitDoneOn(h, iso) ? iso : addDays(iso, -1);
    while (habitDoneOn(h, cur)) { n++; cur = addDays(cur, -1); }
    return n;
  }
  function carriedFrom(iso) { // goals unticked the day before `iso`
    const prev = dayData(addDays(iso, -1));
    let list = prev.goals.filter((g) => !g.done).map((g) => g.text);
    if (carriedMode === "0") list = [];
    else if (carriedMode === "1" && list.length > 1) list = list.slice(0, 1);
    return list;
  }

  // ---------- derived day state ----------
  function dayState(iso) {
    if (state !== "auto") return state;
    const d = dayData(iso);
    if (d.goals.length === 0 && d.blocks.length === 0) return "empty";
    const ds = mins(D.DAY_START), de = mins(D.DAY_END);
    if (iso === TODAY && minsNow() < ds) return "morning";
    if (iso === TODAY && minsNow() >= de) return "evening";
    if (iso < TODAY || iso > TODAY) return "day"; // other days never auto-wrap
    return "day";
  }
  const minsNow = () => nowMin;

  function nowVariant(d) { // which Now/Next strip applies
    const blocks = d.blocks;
    if (!blocks.length) return "none";
    const cur = blocks.find((b) => mins(b.s) <= minsNow() && minsNow() < mins(b.e));
    if (cur) return { kind: "in", cur };
    const next = blocks.find((b) => mins(b.s) > minsNow());
    const last = blocks[blocks.length - 1];
    if (minsNow() < mins(blocks[0].s)) return { kind: "before", next };
    if (minsNow() > mins(last.e)) return { kind: "after" };
    return { kind: "between", next };
  }

  // ---------- tiny dom helper ----------
  function h(html) {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
  }
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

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

  // ---------- navigation (mutates the query = the scenario switch) ----------
  function go(patch) {
    const u = new URLSearchParams(location.search);
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === undefined || v === "") u.delete(k);
      else u.set(k, v);
    }
    location.search = u.toString();
  }

  // ---------- top bar ----------
  function topbar(viewIso, active) {
    const marker = [];
    if (viewIso !== D.TODAY && screen === "day") {
      const rel = viewIso < D.TODAY ? "YESTERDAY" : viewIso === addDays(D.TODAY, 1) ? "TOMORROW" : null;
      const label = rel ? rel : viewIso > D.TODAY ? "UPCOMING" : "PAST";
      const ro = viewIso < D.TODAY ? `<span class="ro">· read-only</span>` : "";
      marker.push(`<div class="tb-marker">← ${esc(label)} · ${fmtShort(viewIso)} ${ro}</div>`,
        `<button class="btn-today" data-action="today">Today</button>`);
    }
    return h(`
      <header class="topbar">
        <div class="tb-date">
          <div class="dow">${esc(DOW[dow(viewIso)])}</div>
          <div class="dmy">${viewIso.split("-")[2]} ${MON[Number(viewIso.slice(5, 7)) - 1]} ${viewIso.slice(0, 4)}</div>
        </div>
        ${marker.join("")}
        <div class="tb-spacer"></div>
        <nav class="seg" aria-label="Screens">
          <button data-action="nav" data-v="day" class="${active === "day" ? "on" : ""}">Day</button>
          <button data-action="nav" data-v="week" class="${active === "week" ? "on" : ""}">Week</button>
          <button data-action="nav" data-v="month" class="${active === "month" ? "on" : ""}">Month</button>
        </nav>
        <div class="tb-clock">${hhmm(minsNow())}</div>
      </header>`);
  }

  // ---------- toast ----------
  function showToast(msg, undoFn, sticky) {
    toast = { msg, undo: undoFn, sticky: !!sticky || Q.has("toast") };
    renderToast();
    if (!toast.sticky) {
      const prev = toast;
      setTimeout(() => { if (toast === prev) { toast = null; const t = document.querySelector(".toast"); if (t) t.remove(); } }, 5000);
    }
  }
  function renderToast() {
    document.querySelectorAll(".toast").forEach((t) => t.remove());
    if (!toast) return;
    const el = h(`
      <div class="toast" role="status">
        <span class="t-msg">${esc(toast.msg)}</span>
        <button class="t-undo" data-action="undo">Undo</button>
        <span class="t-timer"><i style="width:100%"></i></span>
      </div>`);
    (app.querySelector(".day-main") || app).appendChild(el);
  }

  // =================================================================
  // DAY SCREEN
  // =================================================================

  function nowStripHTML(v, d) {
    const box = h(`<section class="nowstrip"></section>`);
    if (state === "morning") {
      box.append(h(`<div class="now-label">GOOD MORNING</div>`),
        h(`<div class="now-free">Day starts ${D.DAY_END && D.DAY_START}</div>`));
      return box;
    }
    if (!v || v.kind === "none") {
      box.append(h(`<div class="now-label">TODAY</div>`), h(`<div class="now-free">No blocks today</div>`));
      return box;
    }
    if (v.kind === "in") {
      const cur = v.cur;
      const total = mins(cur.e) - mins(cur.s);
      const left = mins(cur.e) - minsNow();
      const pct = Math.round(((minsNow() - mins(cur.s)) / total) * 100);
      const nxt = d.blocks.find((b) => mins(b.s) >= mins(cur.e));
      box.innerHTML = `
        <div><span class="now-label">NOW</span><span class="now-span">${cur.s}–${cur.e}</span></div>
        <div class="now-title">${esc(cur.t)}</div>
        <div class="now-progress">
          <div class="now-bar"><i style="width:${pct}%"></i></div>
          <span class="now-left">${left} min left</span>
        </div>
        ${nxt ? `<div class="now-next">Then ${nxt.s} <b>${esc(nxt.t)}</b> · next up at ${nxt.s}</div>` : `<div class="now-next">Last block of the day</div>`}
      `;
      return box;
    }
    if (v.kind === "between" || v.kind === "before") {
      const nxt = v.next;
      const freeMins = nxt ? mins(nxt.s) - minsNow() : mins(D.DAY_END) - minsNow();
      box.innerHTML = `
        <div class="now-label">FREE SLOT</div>
        <div class="now-free">Free until ${nxt ? nxt.s : D.DAY_END}</div>
        ${nxt ? `<div class="now-next">Next up at ${nxt.s} — <b>${esc(nxt.t)}</b> · in ${freeMins} min</div>` : ""}
      `;
      return box;
    }
    // after
    box.innerHTML = `
      <div class="now-label">DONE FOR THE DAY</div>
      <div class="now-free">All blocks done</div>
      <div class="now-next">Evening wrap-up from 18:00</div>
    `;
    return box;
  }

  function goalsListHTML(d, viewIso, opts) {
    const wrap = h(`<div class="goals" role="list"></div>`);
    const past = viewIso < D.TODAY;
    if (!d.goals.length) {
      wrap.append(h(`<div class="empty-note">${viewIso < D.TODAY ? "Nothing was planned." : "Nothing planned — enjoy the open day."}</div>`));
      return wrap;
    }
    d.goals.forEach((g, i) => {
      const overdue = !g.done && past === false && g.due && false; // placeholder, not used
      const b = h(`
        <button class="goal ${g.done ? "done" : ""}" data-action="goal" data-i="${i}" role="listitem" aria-pressed="${g.done}">
          <span class="box"></span>
          <span class="g-text">${esc(g.text)}</span>
        </button>`);
      if (past) b.setAttribute("data-locked", "1");
      wrap.append(b);
    });
    return wrap;
  }

  function carryHTML(list, viewIso) {
    const wrap = h(`<div></div>`);
    if (!list.length) {
      wrap.append(h(`<div class="carry-note">Nothing carried over from yesterday — clean slate.</div>`));
      return wrap;
    }
    wrap.append(h(`<div class="carry-note">${list.length === 1 ? "1 goal" : `${list.length} goals`} left from yesterday:</div>`));
    list.forEach((text, i) => {
      if (droppedCarry.has(text)) {
        wrap.append(h(`<div class="goal carry dropped"><span class="box"></span><span class="g-text">${esc(text)}</span>
          <span class="carry-actions"><button class="chip" data-action="carry-restore" data-i="${i}">Keep?</button></span></div>`));
      } else {
        wrap.append(h(`
          <div class="goal carry">
            <span class="box"></span>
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

  function habitsHTML(viewIso) {
    const row = h(`<div class="habits"></div>`);
    D.habits.forEach((hab, hi) => {
      const dots = [];
      for (let i = 6; i >= 1; i--) {
        const iso = addDays(viewIso, -i);
        dots.push(`<span class="pd ${habitDoneOn(hab, iso) ? "on" : ""}"></span>`);
      }
      const doneToday = habitDoneOn(hab, viewIso);
      const streak = habitStreak(hab, viewIso);
      const isNew = hab.start && viewIso >= hab.start && streak < 7;
      const broke = streak === 0 && hab.done.some((x) => x < viewIso && x > addDays(viewIso, -9));
      const sLabel = isNew ? `<span class="h-streak new">new</span>`
        : broke ? `<span class="h-streak lost">broken</span>`
        : `<span class="h-streak">${streak}<span class="flame">◆</span></span>`;
      const todayCtl = viewIso === TODAY
        ? `<button class="dot today ${doneToday ? "on" : ""}" data-action="habit" data-i="${hi}" aria-label="Tick ${esc(hab.name)} for today"><i></i></button>`
        : `<span class="dot today ${doneToday ? "on" : ""}" style="width:26px;height:26px"><i></i></span>`;
      const el = h(`
        <div class="habit">
          <div class="h-top">
            <span class="h-name" title="${esc(hab.name)}">${esc(hab.name)}</span>
            ${sLabel}
          </div>
          <div class="h-row">
            <span class="h-dots">${dots.join("")}</span>
            ${todayCtl}
          </div>
        </div>`);
      row.append(el);
    });
    return row;
  }

  function weatherDock() {
    if (wxMode === "none") {
      return h(`<div></div>`);
    }
    const w = D.weather.current;
    return h(`
      <button class="dock" data-action="wx-open" aria-label="Open weather details">
        ${icon(w.icon === "rain" ? "rain" : "cloud", 34)}
        <span class="w-temp">${w.temp}°<small>/${w.low}°</small></span>
        <span class="w-right">
          <span class="w-cond">${esc(w.cond)}</span><br>
          <span class="w-sub">rain ${w.pop}% · ${esc(w.note || "")}</span>
        </span>
      </button>`);
  }

  function dayErrors(d) {
    // decorative overlap / long-title transforms for the edge-case scenarios
    if (edges.includes("overlap") && d.blocks.length) {
      d.blocks.splice(3, 0, { s: "14:00", e: "15:30", t: "Offsite sync (overlaps)", f: 0, o: 1 });
    }
    if (edges.includes("titles")) {
      d.goals.unshift({ text: "Write the long-form retrospective of the enclosure print failure and document every clearance change for the reprint", done: false });
      if (d.blocks[1]) d.blocks[1].t = "Deep work: finish the quarterly planning document and send it round for comments before the freeze";
    }
    if (scrollX) {
      const extra = ["Clear inbox to zero", "Label the parts boxes", "Back up photo library", "Renew domain name", "Water the plants"];
      extra.forEach((t, i) => d.goals.push({ text: t, done: i < 2 }));
      d.blocks.push({ s: "18:10", e: "19:00", t: "Late call: supplier", f: 0 });
      d.blocks.push({ s: "19:30", e: "20:30", t: "Side project: renderer spike", f: 1 });
    }
  }

  function renderDay() {
    const viewIso = VIEW;
    const st = dayState(viewIso);
    const d = dayData(viewIso);
    const clone = { goals: d.goals.map((g) => ({ ...g })), blocks: d.blocks.map((b) => ({ ...b })) };

    if (bad) { renderError(); return; }
    if (st === "night") { renderNight(); return; }

    app.append(topbar(viewIso, "day"));
    const main = h(`<main class="day-main"></main>`);
    const left = h(`<section class="col-left"></section>`);
    const right = h(`<section class="col-right"></section>`);
    main.append(left, right);
    app.append(main);

    const layer = h(`<div class="drag-layer" style="display:contents"></div>`);
    main.replaceWith(layer); layer.append(main);

    if (st === "evening") { main.remove(); renderWrap(layer, viewIso, clone); return; }

    // --- morning: carry section replaces the now strip ---
    if (st === "morning") {
      left.append(h(`<div style="height:6px"></div>`));
      const carryHead = h(`<div class="section-head" style="border-top:none;padding-top:2px"><span class="sh-title">CARRY-OVER</span><span class="sh-meta">${carriedFrom(viewIso).length ? "from yesterday" : "none"}</span></div>`);
      left.append(carryHead, carryHTML(carriedFrom(viewIso), viewIso));
    } else if (viewIso !== TODAY) {
      // other-day strip: summary instead of a live now/next
      const doneN = clone.goals.filter((g) => g.done).length;
      const box = h(`<section class="nowstrip"></section>`);
      if (viewIso < TODAY) {
        box.innerHTML = `<div class="now-label">THAT DAY</div>
          <div class="now-free">${clone.goals.length ? `${doneN} of ${clone.goals.length} done` : "Nothing was planned"}</div>
          <div class="now-next">${clone.blocks.length} blocks · read-only</div>`;
      } else {
        box.innerHTML = `<div class="now-label">PLAN</div>
          <div class="now-free">${clone.blocks.length} blocks planned</div>
          <div class="now-next">${clone.goals.length} goals waiting · ${carriedFrom(addDays(viewIso,1)).length} carried from today</div>`;
      }
      left.append(box);
    } else {
      let v = nowVariant(clone);
      if (state === "in") v = { kind: "in", cur: clone.blocks.find((b) => b.f) || clone.blocks[0] };
      if (state === "between") v = { kind: "between", next: clone.blocks.find((b) => mins(b.s) > minsNow()) };
      if (state === "before") v = { kind: "before", next: clone.blocks[0] };
      if (state === "after") v = { kind: "after" };
      left.append(nowStripHTML(v, clone));
    }

    // goals
    dayErrors(clone);
    const doneN = clone.goals.filter((g) => g.done).length;
    const allDoneNow = clone.goals.length > 0 && doneN === clone.goals.length;
    if (st === "alldone") { clone.goals.forEach((g) => (g.done = true)); }
    const doneN2 = clone.goals.filter((g) => g.done).length;
    left.append(h(`
      <div class="section-head">
        <span class="sh-title">${viewIso === TODAY ? "TODAY" : "GOALS"}</span>
        <span class="sh-meta ${doneN2 === clone.goals.length && clone.goals.length ? "alldone" : ""}">${clone.goals.length ? `${doneN2} of ${clone.goals.length} done` : "no goals"}</span>
      </div>`));
    const sc = h(`<div class="scroll-y"></div>`);
    sc.append(goalsListHTML(clone, viewIso, st));
    left.append(sc);

    if (st === "alldone") {
      left.append(h(`<div class="empty-note" style="padding-top:2px">Everything done — well earned.</div>`));
    }

    // habits
    left.append(habitsHTML(viewIso));

    // timeline
    const tlwrap = h(`<div class="timeline-wrap"><div class="tl-scroll"><div class="timeline"></div></div></div>`);
    right.append(tlwrap);
    const tl = layer.querySelector(".timeline") || tlwrap.querySelector(".timeline");
    const ppx = 0.92; // px per minute
    const firstS = Math.min(...clone.blocks.map((b) => mins(b.s)), mins("08:00")) - 20;
    const lastE = Math.max(...clone.blocks.map((b) => mins(b.e)), mins("18:00")) + 20;
    if (clone.blocks.length) {
      const height = (lastE - firstS) * ppx;
      tl.style.height = height + "px";
      for (let hm = Math.ceil(firstS / 60) * 60; hm <= lastE; hm += 60) {
        const lab = h(`<div class="tl-hour" style="top:${(hm - firstS) * ppx}px">${hhmm(hm).replace(":00", "")}</div>`);
        tl.append(lab);
      }
      const nowTop = (minsNow() - firstS) * ppx;
      if (viewIso === D.TODAY && nowTop > 0 && nowTop < height) {
        tl.append(h(`<div style="position:absolute;left:52px;right:6px;top:${nowTop}px;border-top:2px solid var(--accent);opacity:.7"></div>`));
      }
      clone.blocks.forEach((b) => {
        const top = (mins(b.s) - firstS) * ppx;
        const hgt = Math.max(44, (mins(b.e) - mins(b.s)) * ppx - 8);
        const cur = viewIso === D.TODAY && mins(b.s) <= minsNow() && minsNow() < mins(b.e);
        const pastB = viewIso < D.TODAY || mins(b.e) <= minsNow();
        tl.append(h(`
          <div class="tl-block ${b.f ? "focus" : ""} ${cur ? "current" : ""} ${pastB ? "past" : ""} ${b.o ? "overlap2" : ""}"
               style="position:absolute;top:${top}px;min-height:${hgt}px;left:${b.o ? 26 : 0}px;right:0">
            <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(b.t)}</span>
            <span class="b-time">${b.s}–${b.e}</span>
          </div>`));
      });
    } else {
      tl.append(h(`<div class="empty-note">No blocks today.</div>`));
    }

    // weather dock
    right.append(weatherDock());
    if (wxMode === "none") right.append(h(`<div class="dock-nodata">Weather unavailable — dock hidden.</div>`));

    renderToast();
    renderModal();
    wireSwipe(layer, viewIso);
  }

  // ---------- evening wrap-up ----------
  function renderWrap(layer, viewIso, d) {
    const doneN = d.goals.filter((g) => g.done).length;
    const total = d.goals.length;
    const kept = D.habits.filter((hab) => habitDoneOn(hab, viewIso)).length;
    const risk = D.habits.length - kept;
    const carry = carriedFrom(addDays(viewIso, 1)); // tomorrow's carry = today's unticked
    const tomorrow = dayData(addDays(viewIso, 1)).goals.map((g) => g.text);
    const candidates = [];
    const seen = {};
    d.goals.filter((g) => !g.done).forEach((g) => { if (!seen[g.text]) { seen[g.text] = 1; candidates.push({ text: g.text, tag: "carried" }); } });
    tomorrow.forEach((t) => { if (!seen[t]) { seen[t] = 1; candidates.push({ text: t, tag: "planned tomorrow" }); } });

    const wrap = h(`<section class="wrap"></section>`);
    const head = h(`<div></div>`);
    head.innerHTML = `
      <div class="wrap-title">Wrap up ${fmtShort(viewIso).split(" ").slice(1).join(" ")}</div>
      <div class="wrap-sub">The day is done. Here's how it went — then pick tomorrow's top 3.</div>
      <div class="wrap-stats">
        <div class="wstat"><div class="ws-big ${total && doneN === total ? "good" : total && doneN < total / 2 ? "bad" : ""}">${doneN}/${total}</div><div class="ws-label">goals done</div></div>
        <div class="wstat"><div class="ws-big ${kept ? "good" : ""}">${kept} kept</div><div class="ws-label">habit streaks</div></div>
        <div class="wstat"><div class="ws-big ${risk ? "bad" : "good"}">${risk} open</div><div class="ws-label">still possible tonight</div></div>
      </div>
      <div class="wrap-pick-head">TOMORROW'S TOP 3 — TAP TO PICK, TAP AGAIN TO UNPICK</div>
    `;
    while (head.firstChild) wrap.append(head.firstChild);
    const list = h(`<div class="wrap-list"></div>`);
    if (!candidates.length) list.append(h(`<div class="empty-note">Nothing carried, nothing planned — tomorrow is blank.</div>`));
    candidates.forEach((c, i) => {
      const idx = wrapPicks.indexOf(i);
      list.append(h(`
        <button class="pick ${idx >= 0 ? "picked" : ""}" data-action="pick" data-i="${i}">
          <span class="p-rank">${idx >= 0 ? idx + 1 : "＋"}</span>
          <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(c.text)}</span>
          <span class="p-tag">${c.tag}</span>
        </button>`));
    });
    wrap.append(list);
    if (wrapDone) { wrap.innerHTML = ""; renderWrapInto(wrap); }
    else {
      const cbs = h(`
        <div class="wrap-foot">
          <button class="btn-primary" data-action="wrap-confirm" ${wrapPicks.length ? "" : "disabled"}>Confirm tomorrow</button>
          <span class="wrap-hint">${wrapPicks.length ? `${wrapPicks.length} of 3 picked` : "pick up to 3"}</span>
        </div>`);
      wrap.append(cbs);
    }
    layer.append(wrap);

    renderToast();
    wireSwipe(layer, viewIso, true);
  }

  function renderWrapInto(wrap) {
    const picks = wrapPicks.map((i) => wrapCandidatesCache[i]).filter(Boolean);
    wrap.classList.add("wrap-confirmed");
    wrap.innerHTML = `
      <div class="wc-big">Tomorrow is set.<small>Top 3 locked in — the board leads with them at ${D.DAY_START}.</small></div>
      <div class="wc-list">
        ${picks.map((t, i) => `<div class="wc-item"><span class="n">${i + 1}</span><span>${esc(t)}</span></div>`).join("")}
      </div>
      <div><button class="btn-primary" data-action="wrap-again" style="background:none;border:1px solid var(--line);color:var(--ink-mid)">Revise</button></div>
    `;
  }
  let wrapCandidatesCache = [];

  // capture candidate texts when rendering the picker
  const _origRenderWrap = renderWrap;

  // ---------- all done / empty handled inline; night reduced: ----------
  function renderNight() {
    const main = h(`<main class="day-main" style="grid-template-columns:1fr"></main>`);
    const c = h(`<section class="night-min"></section>`);
    const d = dayData(D.TODAY);
    const nxt = d.blocks.find((b) => mins(b.s) > minsNow());
    const tomorrowFirst = dayData(addDays(D.TODAY, 1)).blocks[0];
    const next = nxt || tomorrowFirst;
    const when = nxt ? "today" : "tomorrow";
    c.innerHTML = `
      <div class="nm-clock">${hhmm(minsNow())}</div>
      <div class="nm-date">${DOW[dow(D.TODAY)]} ${Number(D.TODAY.slice(8))} ${MON[Number(D.TODAY.slice(5, 7)) - 1]}</div>
      ${next ? `<div class="nm-next">Next · <span class="nm-when">${next.s}</span> <b>${esc(next.t)}</b> (${when})</div>` : `<div class="nm-next">Nothing scheduled</div>`}
      <div style="margin-top:34px"><button class="chip" data-action="wake">Full screen</button></div>
    `;
    main.append(c);
    app.append(main);
  }

  // ---------- error ----------
  function renderError() {
    app.append(topbar(D.TODAY, "day"));
    app.append(h(`
      <main class="err-wrap">
        <div class="err-card">
          <h1>Can't read the goals file</h1>
          <p><code>data/goals.toml</code> could not be parsed — it will be retried every minute.</p>
          <p>Fix the file on the Pi and the board recovers by itself; nothing to restart.</p>
          <p style="margin-top:14px"><code>TOMLDecodeError: expected '=' after key "day_strt" (line 3)</code></p>
        </div>
      </main>`));
  }

  // =================================================================
  // WEEK
  // =================================================================
  function renderWeek() {
    app.append(topbar(D.TODAY, "week"));
    // monday..sunday of the week containing today
    const t = new Date(D.TODAY + "T12:00:00");
    const monday = new Date(t); monday.setDate(t.getDate() - ((t.getDay() + 6) % 7));
    const grid = h(`<main class="week"></main>`);
    for (let i = 0; i < 7; i++) {
      const d = new Date(monday); d.setDate(monday.getDate() + i);
      const iso = d.toISOString().slice(0, 10);
      const data = dayData(iso);
      const isToday = iso === D.TODAY;
      const isPast = iso < D.TODAY;
      const done = data.goals.filter((g) => g.done).length;
      const col = h(`
        <button class="wk-col ${isToday ? "today" : ""} ${isPast ? "past" : ""}" data-action="open-day" data-iso="${iso}">
          <span class="wk-head"><span class="wk-dow">${DOW[d.getDay()].slice(0, 3).toUpperCase()}</span><br><span class="wk-dom">${d.getDate()}</span></span>
          <span class="wk-bars"></span>
          <span class="wk-stats">
            <span class="wk-goals ${data.goals.length && done === data.goals.length ? "alldone" : ""}">${data.goals.length ? done + '<span class="sep">/</span>' + data.goals.length : "–"}</span>
            <span class="wk-hdots">${D.habits.map((hb) => `<i class="${habitDoneOn(hb, iso) ? "on" : ""}"></i>`).join("")}</span>
          </span>
        </button>`);
      const bars = col.querySelector(".wk-bars");
      const lo = 7 * 60, hi = 21 * 60, span = hi - lo;
      data.blocks.forEach((b) => {
        const top = ((mins(b.s) - lo) / span) * 100;
        const hgt = Math.max(2.5, ((mins(b.e) - mins(b.s)) / span) * 100);
        bars.append(h(`<i class="wk-bar ${b.f ? "focus" : ""}" style="top:${top}%;height:${hgt}%"></i>`));
      });
      grid.append(col);
    }
    app.append(grid);
  }

  // =================================================================
  // MONTH
  // =================================================================
  function monthStats(y, m) {
    let done = 0, total = 0, best = 0, run = 0;
    const daysIn = new Date(y, m + 1, 0).getDate();
    for (let dd = 1; dd <= daysIn; dd++) {
      const iso = `${y}-${String(m + 1).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
      if (iso > D.LAST) break;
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

    app.append(topbar(D.TODAY, "month"));
    const wrap = h(`<main class="month"></main>`);
    wrap.append(h(`
      <div class="month-head">
        <span class="month-name">${MON[m - 1]} ${y}</span>
        <span class="month-stats">${st.total ? `<b>${st.pct}%</b> done · ${st.done}/${st.total} goals` : "no goals yet"} · best streak <b>${st.best} days</b>
          ${m - 1 === 11 ? `· <button class="chip" style="min-width:0;height:40px;padding:0 14px" data-action="month-prev">see November</button>` : `· <button class="chip" style="min-width:0;height:40px;padding:0 14px" data-action="month-this">back to December</button>`}
        </span>
      </div>`));
    const grid = h(`<div class="month-grid"></div>`);
    ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].forEach((d) => grid.append(h(`<div class="mh-dow">${d}</div>`)));
    for (let i = 0; i < lead; i++) grid.append(h(`<div class="m-day empty"></div>`));
    for (let dd = 1; dd <= daysIn; dd++) {
      const iso = `${y}-${String(m).padStart(2, "0")}-${String(dd).padStart(2, "0")}`;
      const d = dayData(iso);
      const known = iso <= D.LAST;
      const future = iso > D.TODAY;
      let pct = null, badge = false;
      if (d.goals.length && !future) {
        pct = Math.round((d.goals.filter((g) => g.done).length / d.goals.length) * 100);
        badge = pct === 100;
      }
      const shade = pct === null ? "transparent" : `color-mix(in srgb, var(--accent) ${Math.round(6 + pct * 0.5)}%, var(--bg-raised))`;
      const cell = h(`
        <button class="m-day ${iso === D.TODAY ? "today" : ""} ${future ? "future" : ""}" data-action="open-day" data-iso="${iso}" ${known ? "" : "disabled"}>
          <span>${dd}</span>${pct !== null ? `<span class="m-pct">${pct}%</span>` : ""}${badge ? `<span class="m-badge"></span>` : ""}
        </button>`);
      cell.style.background = shade;
      grid.append(cell);
    }
    wrap.append(grid);
    app.append(wrap);
  }

  // =================================================================
  // WEATHER MODAL
  // =================================================================
  function renderModal() {
    if (!modalMode) return;
    const veil = h(`
      <div class="modal-veil" data-action="veil">
        <div class="modal" role="dialog" aria-label="Weather">
          <div class="modal-head">
            <span class="modal-title">WEATHER · ${D.TODAY}</span>
            <button class="mtab ${modalTab === "daily" ? "on" : ""}" data-action="mtab" data-v="daily">Daily</button>
            <button class="mtab ${modalTab === "weekly" ? "on" : ""}" data-action="mtab" data-v="weekly">Weekly</button>
            <button class="btn-close" data-action="wx-close" aria-label="Close">✕</button>
          </div>
          <div class="modal-body"></div>
        </div>
      </div>`);
    const body = veil.querySelector(".modal-body");
    if (modalTab === "daily") {
      body.append(h(`<div class="wx-legend">hour · temperature · rain chance · wind</div>`));
      const tmax = Math.max(...D.weather.hours.map((x) => x.temp));
      D.weather.hours.forEach((hr) => {
        const w = 4 + (hr.temp / 14) * 96;
        body.append(h(`
          <div class="wx-hour">
            <span class="wx-h-time">${hr.h}</span>
            <span class="wx-h-temp">${hr.temp}°</span>
            <span class="wx-h-bar"><i style="width:${w}%"></i></span>
            <span class="wx-h-rain ${hr.precip > 50 ? "rainy" : ""}">${hr.precip}%</span>
            <span class="wx-h-wind">${hr.wind} km/h</span>
          </div>`));
      });
    } else {
      body.append(h(`<div class="wx-legend">day · conditions · high / low · rain chance</div>`));
      D.weather.daily.forEach((d, i) => {
        const day = new Date(d.date + "T12:00:00");
        body.append(h(`
          <div class="wx-day">
            <span class="wx-d-name">${i === 0 ? "Today" : DOW[day.getDay()]}<small>${day.getDate()} ${MON[day.getMonth()].slice(0, 3)}</small></span>
            ${icon(d.icon, 26)}
            <span class="wx-d-cond">${esc(d.cond)}</span>
            <span class="wx-d-range"><span class="hi">${d.hi}°</span> <span class="lo">/${d.lo}°</span></span>
            <span class="wx-d-pop ${d.pop > 50 ? "rainy" : ""}">${d.pop}%</span>
          </div>`));
      });
    }
    app.append(veil);
  }

  // =================================================================
  // swipe (day navigation)
  // =================================================================
  function wireSwipe(layer, viewIso, noNav) {
    if (noNav) { /* wrap-up: no day swipe */ }
    let sx = 0, sy = 0, dx = 0, active = false, fired = false;
    const hintL = h(`<div class="swipe-hint l">← YESTERDAY</div>`);
    const hintR = h(`<div class="swipe-hint r">TOMORROW →</div>`);
    app.append(hintL, hintR);
    layer.addEventListener("pointerdown", (e) => {
      if (e.target.closest(".modal, .seg, .toast, .chip, .wrap-foot")) return;
      active = true; fired = false; sx = e.clientX; sy = e.clientY; dx = 0;
      layer.classList.add("live");
    });
    window.addEventListener("pointermove", (e) => {
      if (!active) return;
      dx = e.clientX - sx;
      const dy = e.clientY - sy;
      if (!fired && Math.abs(dx) > 10 && Math.abs(dx) > Math.abs(dy)) {
        hintL.classList.toggle("show", dx > 0 && viewIso > addDays(D.TODAY, -1));
        hintR.classList.toggle("show", dx < 0 && viewIso < addDays(D.TODAY, 1) || dx < 0);
      }
    });
    window.addEventListener("pointerup", () => {
      if (!active) return;
      active = false;
      layer.classList.remove("live");
      hintL.classList.remove("show"); hintR.classList.remove("show");
      if (Math.abs(dx) > 90 && Math.abs(dx) > 60) {
        if (dx < 0) go({ day: addDays(viewIso, 1) });
        else go({ day: addDays(viewIso, -1) });
      }
      dx = 0;
    });
  }

  // =================================================================
  // actions (event delegation)
  // =================================================================
  app.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-action]");
    if (!btn) return;
    const act = btn.dataset.action;

    if (act === "goal") {
      const iso = VIEW;
      if (iso < D.TODAY) return; // past is read-only
      const d = dayData(iso);
      const g = d.goals[Number(btn.dataset.i)];
      g.done = !g.done;
      if (g.done) showToast(`Ticked “${trunc(g.text, 34)}”`, () => { g.done = false; renderAll(); });
      renderAll();
      return;
    }
    if (act === "undo") { if (toast) { toast.undo(); toast = null; } return; }
    if (act === "habit") {
      if (VIEW < D.TODAY) return;
      const hab = D.habits[Number(btn.dataset.i)];
      if (habitDoneOn(hab, D.TODAY)) hab.done = hab.done.filter((x) => x !== D.TODAY);
      else { hab.done.push(D.TODAY); hab.done.sort(); showToast(`Habit ticked — streak ${habitStreak(hab, D.TODAY)}◆`, () => { hab.done = hab.done.filter((x) => x !== D.TODAY); renderAll(); }); }
      renderAll();
      return;
    }
    if (act === "carry-today") {
      const text = carriedFrom(D.TODAY)[Number(btn.dataset.i)];
      const prev = dayData(addDays(D.TODAY, -1));
      const g = prev.goals.find((x) => x.text === text);
      if (g) { g.done = true; } // it's handled now — move visually
      dayData(D.TODAY).goals.push({ text, done: false });
      showToast("Moved to today", () => { const gg = dayData(D.TODAY).goals.pop(); if (g) g.done = false; renderAll(); });
      renderAll(); return;
    }
    if (act === "carry-drop") {
      const text = carriedFrom(D.TODAY)[Number(btn.dataset.i)];
      droppedCarry.add(text);
      renderAll(); return;
    }
    if (act === "carry-restore") { const t = carriedFrom(D.TODAY)[Number(btn.dataset.i)]; droppedCarry.delete(t); renderAll(); return; }
    if (act === "nav") { go({ screen: btn.dataset.v, state: null }); return; }
    if (act === "today") { go({ day: null }); return; }
    if (act === "open-day") { go({ screen: "day", day: btn.dataset.iso }); return; }
    if (act === "wx-open") { go({ modal: "daily" }); return; }
    if (act === "wx-close") { go({ modal: null }); return; }
    if (act === "veil") { if (e.target === btn) go({ modal: null }); return; }
    if (act === "mtab") { modalTab = btn.dataset.v; renderAll(); return; }
    if (act === "pick") {
      const i = Number(btn.dataset.i);
      const at = wrapPicks.indexOf(i);
      if (at >= 0) wrapPicks.splice(at, 1);
      else if (wrapPicks.length < 3) wrapPicks.push(i);
      renderAll(); return;
    }
    if (act === "wrap-confirm") { wrapDone = true; renderAll(); return; }
    if (act === "wrap-again") { wrapDone = false; renderAll(); return; }
    if (act === "month-prev") { go({ month: "2026-11" }); return; }
    if (act === "month-this") { go({ month: D.TODAY.slice(0, 7) }); return; }
    if (act === "wake") { go({ state: null }); return; }
  });

  const trunc = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);

  // ---------- scenario presets (for contact-sheet captures) ----------
  if (Q.has("tick")) { // tick the first unticked goal and raise the undo toast
    const g = dayData(D.TODAY).goals.find((x) => !x.done);
    if (g) { g.done = true; showToast(`Ticked “${trunc(g.text, 34)}”`, () => { g.done = false; }); }
  }
  if (Q.has("pick")) { wrapPicks = Q.get("pick").split(",").map(Number); }

  // ---------- boot ----------
  function renderAll() {
    app.innerHTML = "";
    toast = Q.has("toast") ? toast : toast; // keep across re-render if sticky
    if (bad) { renderError(); return; }
    if (screen === "week") { renderWeek(); if (toast) renderToast(); return; }
    if (screen === "month") { renderMonth(); return; }
    renderDay();
    // wrap picker needs the candidate cache
  }

  // capture wrap candidates for the confirmed panel
  const _wrap = renderWrap;
  renderWrap = function (layer, viewIso, d) { 
    wrapCandidatesCache = [];
    const seen = {};
    d.goals.filter((g) => !g.done).forEach((g) => { if (!seen[g.text]) { seen[g.text] = 1; wrapCandidatesCache.push(g.text); } });
    dayData(addDays(viewIso, 1)).goals.forEach((g) => { if (!seen[g.text]) { seen[g.text] = 1; wrapCandidatesCache.push(g.text); } });
    _wrap(layer, viewIso, d);
  };

  renderAll();

  // scenario: start scrolled (contact-sheet evidence of the scrolled state)
  if (scrollX || edges.length) {
    requestAnimationFrame(() => {
      if (scrollX) {
        const s = app.querySelector(".scroll-y");
        if (s) s.scrollTop = 74;
      }
      if (edges.includes("overlap")) {
        const t = app.querySelector(".tl-scroll");
        if (t) t.scrollTop = 210; // bring the overlapped blocks into view
      }
    });
  }

  // live clock only when the time isn't pinned by the scenario
  if (!Q.has("at")) {
    setInterval(() => {
      const now = new Date();
      const c = app.querySelector(".tb-clock");
      if (c) c.textContent = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
    }, 30000);
  }
})();
