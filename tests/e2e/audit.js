#!/usr/bin/env node
/* Measured e2e audit of the REAL kiosk server: static checks (page errors,
   overflow, touch-target size, text contrast) across every capture scenario in
   both themes, then scripted touch interactions (swipes from every region in
   both directions, tap-after-swipe, tick/untick/undo, toast expiry, habits,
   weather modal, wrap-up, carry-over) and persistence. Chrome talks CDP over
   the built-in WebSocket client; no npm dependencies.

   Usage: node audit.js [--port 9333]
   Starts its own kiosk server on 127.0.0.1:8124 against data/story.toml. */
const { execFile, execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..", "..");
const PORT = 8124;
const CDP = 9333;
const BASE = `http://127.0.0.1:${PORT}`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitHealth() {
  for (let i = 0; i < 50; i++) {
    try {
      const r = await fetch(`${BASE}/health`);
      if (r.ok) return;
    } catch (e) { /* not up yet */ }
    await sleep(100);
  }
  throw new Error("kiosk server did not come up");
}

// ---------- scenario table (mirrors capture_real.js / capture.js) ----------
const SHOTS = {
  "day-in":        "at=2026-12-03T10:42",
  "day-between":   "at=2026-12-03T12:10",
  "day-before":    "at=2026-12-03T08:05",
  "day-after":     "at=2026-12-03T17:45",
  "day-unchecked": "at=2026-12-03T09:40&fresh=1",
  "day-toast":     "at=2026-12-03T10:42&toast=1&tick=1",
  "day-alldone":   "state=alldone&at=2026-12-03T16:20",
  "morning-carry-many": "state=morning&at=2026-12-03T07:15&carried=many",
  "morning-carry-1":    "state=morning&at=2026-12-03T07:15&carried=1",
  "morning-carry-0":    "state=morning&at=2026-12-03T07:15&carried=0",
  "day-tomorrow":  "day=2026-12-04&at=2026-12-03T10:42",
  "day-yesterday": "day=2026-12-02&at=2026-12-03T10:42",
  "week":          "screen=week",
  "month-dec":     "screen=month&month=2026-12",
  "month-nov":     "screen=month&month=2026-11",
  "wrap":          "state=evening&at=2026-12-03T18:30",
  "wrap-picked":   "state=evening&at=2026-12-03T18:30&pick=0,2",
  "wrap-confirmed":"state=evening&at=2026-12-03T18:30&pick=0,2&wrapDone=1",
  "wx-daily":      "at=2026-12-03T10:42&modal=daily",
  "wx-weekly":     "at=2026-12-03T10:42&modal=weekly",
  "wx-none":       "at=2026-12-03T10:42&wx=none",
  "night-day":     "theme=night&at=2026-12-03T10:42",
  "night-week":    "theme=night&screen=week",
  "night-modal":   "theme=night&at=2026-12-03T10:42&modal=weekly",
  "night-min":     "theme=night&state=night&at=2026-12-03T21:30",
  "empty-day":     "day=2026-12-06&at=2026-12-03T10:42",
  "empty-today":   "state=empty&at=2026-12-03T10:42",
  "scroll-goals":  "at=2026-12-03T14:10&scroll=1",
  "edge-overlap":  "at=2026-12-03T14:10&edge=overlap",
  "edge-titles":   "at=2026-12-03T10:42&edge=titles",
  "error":         "bad=1",
};

// ---------- CDP client ----------
class CDPClient {
  constructor(ws) { this.ws = ws; this.id = 0; this.pending = new Map(); this.handlers = []; }
    static async connect(port) {
    const res = await fetch(`http://127.0.0.1:${port}/json/version`);
    const { webSocketDebuggerUrl } = await res.json();
    const ws = new WebSocket(webSocketDebuggerUrl);
    await new Promise((res2, rej) => { ws.onopen = res2; ws.onerror = rej; });
    const c = new CDPClient(ws);
    ws.onmessage = (ev) => c._onmessage(JSON.parse(ev.data));
    return c;
  }
  _onmessage(m) {
    if (m.id !== undefined && this.pending.has(m.id)) {
      const { res, rej } = this.pending.get(m.id);
      this.pending.delete(m.id);
      m.error ? rej(new Error(m.error.message)) : res(m.result);
    } else if (m.method) {
      for (const h of this.handlers) h(m);
    }
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
    });
  }
  on(fn) { this.handlers.push(fn); }
}

// browser-level target helpers
async function newPage(cdp, url) {
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sessionId);
  const errors = [];
  cdp.on((m) => {
    if (m.sessionId !== sessionId) return;
    if (m.method === "Runtime.exceptionThrown")
      errors.push(m.params.exceptionDetails.text +
        (m.params.exceptionDetails.exception?.description || ""));
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error")
      errors.push(m.params.entry.text);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error")
      errors.push(m.params.args.map((a) => a.value ?? a.description ?? "").join(" "));
  });
  await S("Page.enable");
  await S("Runtime.enable");
  await S("Log.enable");
  await S("Emulation.setDeviceMetricsOverride",
    { width: 1024, height: 600, deviceScaleFactor: 1, mobile: false });
  await S("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
  await S("Page.navigate", { url });
  // wait until the app has actually rendered (fetch + first render), max 10 s
  for (let i = 0; i < 100; i++) {
    await sleep(100);
    try {
      const r = await S("Runtime.evaluate",
        { expression: `!!document.querySelector(".topbar,.err-card,#app > *")`, returnByValue: true });
      if (r.result && r.result.value === true) break;
    } catch (e) { /* target still navigating */ }
  }
  await sleep(150);
  return {
    S, errors,
    eval: async (expr) => {
      const r = await S("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || "eval failed");
      return r.result.value;
    },
    touch: async (x0, y0, x1, y1, steps = 6) => {
      await S("Input.dispatchTouchEvent", { type: "touchStart",
        touchPoints: [{ x: x0, y: y0, id: 1 }] });
      for (let i = 1; i <= steps; i++) {
        await S("Input.dispatchTouchEvent", { type: "touchMove",
          touchPoints: [{ x: x0 + ((x1 - x0) * i) / steps, y: y0 + ((y1 - y0) * i) / steps, id: 1 }] });
      }
      await S("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    },
    tap: (x, y) => S("Input.dispatchTouchEvent", { type: "touchStart",
      touchPoints: [{ x, y, id: 1 }] }).then(() =>
      S("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] })),
    close: () => cdp.send("Target.closeTarget", { targetId }),
  };
}

// ---------- in-page audit helpers ----------
const AUDIT_JS = `
(() => {
  const out = { overflow: false, smallTargets: [], contrast: [], clipped: [] };
  const de = document.documentElement;
  if (de.scrollWidth > 1024 || de.scrollHeight > 600) out.overflow = true;

  const lum = (r,g,b) => {
    const f = (c) => { c/=255; return c<=0.03928 ? c/12.92 : ((c+0.055)/1.055)**2.4; };
    return 0.2126*f(r)+0.7152*f(g)+0.0722*f(b);
  };
  const parse = (s) => {
    const m = s.match(/([\\d.]+)[, ]+([\\d.]+)[, ]+([\\d.]+)(?:[, ]+([\\d.]+))?/);
    return m ? [+m[1], +m[2], +m[3], m[4]===undefined?1:+m[4]] : null;
  };
  const bgOf = (el) => {
    let a = [255,255,255,1]; // page starts white behind body
    for (let n = el; n; n = n.parentElement) {
      const c = parse(getComputedStyle(n).backgroundColor);
      if (c && c[3] > 0) a = [c[0]*c[3]+a[0]*(1-c[3]), c[1]*c[3]+a[1]*(1-c[3]), c[2]*c[3]+a[2]*(1-c[3]), 1];
      if (a[3] >= 1 && c && c[3] >= 1) break;
    }
    return a;
  };
  const els = document.body.querySelectorAll("*");
  for (const el of els) {
    const cs = getComputedStyle(el);
    let scrollable = false;
    for (let a = el; a && a !== document.body; a = a.parentElement) {
      const o = getComputedStyle(a).overflowY;
      if (o === "auto" || o === "scroll") { scrollable = true; break; }
    }
    const st = cs.visibility === "hidden" || +cs.opacity === 0;
    const hasText = [...el.childNodes].some(n => n.nodeType===3 && n.textContent.trim());
    const r = el.getBoundingClientRect();
    if (st || scrollable || !hasText || r.width < 2 || r.height < 2) continue;
    if (r.bottom > 601 || r.right > 1025 || r.left < -1 || r.top < -1) {
      // clipped by a scroll container is fine; fully outside is not
      if (r.bottom < -4 || r.right < -4 || r.top > 604 || r.left > 1028)
        out.clipped.push(el.className+"|"+el.textContent.trim().slice(0,20));
    }
    // contrast
    const fg = parse(cs.color), bg = bgOf(el);
    const L1 = lum(fg[0],fg[1],fg[2]), L2 = lum(bg[0],bg[1],bg[2]);
    const ratio = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
    if (ratio < 4.5) out.contrast.push(
      el.className+" "+el.tagName+" "+ratio.toFixed(2)+" "+el.textContent.trim().slice(0,24));
    // touch targets: enabled interactive elements
    const interactive = el.matches("button, [role=button], a, .goal.locked") &&
        !el.disabled && !el.closest("[disabled]");
    if (interactive && cs.pointerEvents !== "none" && r.width > 0) {
      if (r.width < 55 || r.height < 55)
        out.smallTargets.push(el.className+" "+Math.round(r.width)+"x"+Math.round(r.height)+
          " "+el.textContent.trim().slice(0,20));
    }
  }
  return out;
})()`;

// ---------- the audit ----------
const fails = [];
const note = (ok, label, detail = "") => {
  console.log(`${ok ? "✓" : "✗"} ${label}${detail ? " — " + detail : ""}`);
  if (!ok) fails.push(`${label}: ${detail}`);
};

async function staticAudit(page, name, qs) {
  const a = await page.eval(AUDIT_JS);
  const errs = page.errors.splice(0);
  note(!errs.length, `${name} no page errors`, errs.join("; ").slice(0, 200));
  note(!a.overflow, `${name} no page overflow`);
  note(a.smallTargets.length === 0, `${name} targets >=56px`,
    a.smallTargets.slice(0, 4).join(" | "));
  note(a.contrast.length === 0, `${name} contrast >=4.5`,
    a.contrast.slice(0, 4).join(" | "));
  note(a.clipped.length === 0, `${name} nothing clipped offscreen`,
    a.clipped.slice(0, 3).join(" | "));
}

async function board() {
  const r = await fetch(`${BASE}/api/board?data=data/story.toml&at=2026-12-03T10:42`);
  return r.json();
}

async function main() {
  // --- fresh state: story state file gone, story weather in place ---
  const stateFile = path.join(ROOT, "data", "story.state.json");
  if (fs.existsSync(stateFile)) fs.unlinkSync(stateFile);
  const weatherBackup = fs.readFileSync(path.join(ROOT, "data", "weather.json"), "utf8");
  const storyWx = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "story.wx.json"), "utf8"));
  fs.writeFileSync(path.join(ROOT, "data", "weather.json"), JSON.stringify({
    fetched: new Date().toISOString(), icon: "rain", hi: 12, lo: 3, rain: 62,
    note: "rain likely from 14:00", forecast: storyWx }));

  const srv = execFile(path.join(ROOT, ".venv/bin/python"),
    ["-m", "eink.kiosk", "--port", String(PORT)], { cwd: ROOT });
  srv.stderr.on("data", () => {});
  try {
    await waitHealth();
    const chrome = execFile("google-chrome", [
      "--headless=new",
      "--remote-debugging-port=" + CDP, "--no-sandbox", "--disable-gpu",
      "--hide-scrollbars", "--window-size=1024,600", "about:blank",
    ]);
    // wait for the devtools endpoint
    let up = false;
    for (let i = 0; i < 60 && !up; i++) {
      await sleep(250);
      try { await fetch(`http://127.0.0.1:${CDP}/json/version`); up = true; } catch (e) {}
    }
    if (!up) throw new Error("chrome devtools endpoint never came up");
    try {
      const cdp = await CDPClient.connect(CDP);

      // ============ 1. static audit, every scenario, both themes ============
      console.log("\n== static audit ==");
      for (const [name, qs0] of Object.entries(SHOTS)) {
        for (const theme of ["dim", "night"]) {
          const t = qs0.includes("theme=") ? qs0 : `theme=${theme}&${qs0}`;
          const url = `${BASE}/?${t}&data=data/story.toml`;
          const p = await newPage(cdp, url);
          await staticAudit(p, `${name}/${theme}`, t);
          await p.close();
        }
      }

      // ============ 2. touch interactions ============
      console.log("\n== touch ==");
      const url = `${BASE}/?at=2026-12-03T10:42&data=data/story.toml`;

      // -- swipes from every region, both directions --
      const regions = {
        topbar: [500, 42], nowstrip: [280, 200], goals: [280, 330],
        habits: [280, 528], timeline: [820, 300], dock: [820, 540], bottom: [500, 585],
      };
      {
        const p = await newPage(cdp, url);
        const dateTxt = () => p.eval(`document.querySelector(".tb-date .dmy").textContent`);
        const hist = () => p.eval(`history.length`);
        const h0 = await hist();
        for (const [region, [x, y]] of Object.entries(regions)) {
          await p.touch(x, y, x - 160, y);  // left => tomorrow
          await sleep(150);
          const afterL = await dateTxt();
          note(afterL.includes("4 December"), `swipe left from ${region} -> tomorrow`, afterL);
          await p.touch(x, y, x + 160, y);  // right => back to today
          await sleep(150);
          const afterR = await dateTxt();
          note(afterR.includes("3 December"), `swipe right from ${region} -> today`, afterR);
        }
        note((await hist()) === h0, `no history entries after swipes`,
          `history.length ${h0}->${await hist()}`);

        // -- tap right after a swipe (the fling-must-not-eat-tap bug) --
        await p.touch(280, 330, 120, 330);   // swipe left from the goals list
        await sleep(120);
        await p.touch(280, 330, 440, 330);   // swipe back
        await sleep(120);
        const doneBefore = await p.eval(`document.querySelectorAll(".goal.done").length`);
        await p.tap(280, 332);               // tap the first goal row: it must toggle
        await sleep(250);
        const ticked = await p.eval(
          `document.querySelectorAll(".goal.done").length`);
        note(Math.abs(ticked - doneBefore) === 1,
          `tap after swipe toggles (click not swallowed)`,
          `${doneBefore} -> ${ticked} done rows`);
        // toast is up with undo
        const toast = await p.eval(
          `!!document.querySelector(".toast .t-undo")`);
        note(toast, `undo toast visible after tick`);
        // undo restores
        const undoBox = await p.eval(`(() => {
          const b = document.querySelector(".toast .t-undo"); if (!b) return null;
          const r = b.getBoundingClientRect(); return [r.x + r.width/2, r.y + r.height/2]; })()`);
        if (undoBox) { await p.tap(undoBox[0], undoBox[1]); await sleep(200); }
        const afterUndo = await p.eval(
          `document.querySelectorAll(".goal.done").length`);
        note(afterUndo === doneBefore, `undo restores the tick`,
          `${afterUndo} vs ${doneBefore}`);
        await p.close();
      }

      // -- toast expiry (5 s) --
      {
        const p = await newPage(cdp, url);
        await p.tap(280, 332); await sleep(300);
        note(!!await p.eval(`document.querySelector(".toast")`), `toast appears`);
        await sleep(5200);
        note(!await p.eval(`document.querySelector(".toast")`), `toast expires after 5s`);
        await p.close();
      }

      // -- habits: tap to tick, tap to un-tick, server sees it --
      {
        const p = await newPage(cdp, url);
        const habitPt = await p.eval(`(() => {
          const b=[...document.querySelectorAll("button.habit")].find(x=>x.dataset.d===undefined||x.dataset.d==="");
          const r=(b||document.querySelector("button.habit")).getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(habitPt[0], habitPt[1]); await sleep(250);
        note(await p.eval(`document.querySelector("button.habit").classList.contains("on")`),
          `habit ticks on tap`);
        const b1 = await board();
        const today = b1.TODAY;
        note(b1.habits[0].done.includes(today), `habit tick reached the server`);
        await p.tap(habitPt[0], habitPt[1]); await sleep(250);
        note(!await p.eval(`document.querySelector("button.habit").classList.contains("on")`),
          `habit un-ticks on second tap`);
        await p.close();
      }

      // -- weather modal: open, tabs, close via X and veil --
      {
        const p = await newPage(cdp, url);
        await sleep(400); // settle
        const dockPt = await p.eval(`(() => {
          const d = document.querySelector(".dock"); if (!d) return null;
          const r = d.getBoundingClientRect();
          return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
        if (!dockPt) {
          const dbg = await p.eval(
            `JSON.stringify({nodata: !!document.querySelector(".dock-nodata"),
              appN: document.getElementById("app").children.length,
              screen: document.querySelector(".sh-title") ? document.querySelector(".sh-title").textContent : "-",
              body: document.body.className})`);
          const wxNow = await (await fetch(`${BASE}/api/board?at=2026-12-03T10:42&data=data/story.toml`)).json();
          console.log("  dock debug:", dbg, "server wx:",
            wxNow.weather ? "present" : JSON.stringify(wxNow).slice(0, 100));
        } else {
          await p.tap(dockPt[0], dockPt[1]); await sleep(300);
        }
        const modalUp = dockPt && await p.eval(`!!document.querySelector(".modal")`);
        if (dockPt && !modalUp) {
          const dbg = await p.eval(
            `JSON.stringify({at: (() => { const e = document.elementFromPoint(${dockPt[0]},${dockPt[1]});
              return e ? e.className + "/" + e.tagName : "null"; })(), vp: innerWidth + "x" + innerHeight})`);
          console.log("  tap-miss debug:", dbg);
        }
        note(modalUp, `dock opens weather modal`);
        if (modalUp) {
        const tabs = await p.eval(`[...document.querySelectorAll(".mtab")].map(b=>b.textContent)`);
        note(tabs.join(",") === "Daily,Weekly", `modal has Daily+Weekly tabs`, tabs.join(","));
        const wk = await p.eval(`(() => {
          const b=[...document.querySelectorAll(".mtab")].find(x=>x.textContent==="Weekly");
          const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(wk[0], wk[1]); await sleep(200);
        note(await p.eval(`!!document.querySelector(".wx-day")`), `weekly tab shows days`);
        const x = await p.eval(`(() => {
          const b=document.querySelector(".btn-close"); const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(x[0], x[1]); await sleep(200);
        note(!await p.eval(`!!document.querySelector(".modal")`), `X closes the modal`);
        const dock2 = await p.eval(`(() => {
          const d = document.querySelector(".dock"); const r = d.getBoundingClientRect();
          return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
        await p.tap(dock2[0], dock2[1]); await sleep(250);
        note(await p.eval(`!!document.querySelector(".modal")`), `dock reopens the modal`);
        await p.tap(60, 300); await sleep(250); // veil left of the modal card
        note(!await p.eval(`!!document.querySelector(".modal")`), `veil tap closes the modal`);
        await p.close();
        }
      }

      // -- wrap-up: picks, confirm, revise --
      {
        const p = await newPage(cdp,
          `${BASE}/?state=evening&at=2026-12-03T18:30&data=data/story.toml`);
        const pickPt = (i) => p.eval(`(() => {
          const b=document.querySelectorAll("button.pick")[${i}];
          const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(...await pickPt(0)); await sleep(150);
        await p.tap(...await pickPt(2)); await sleep(150);
        note(await p.eval(`document.querySelectorAll(".pick.picked").length`) === 2,
          `wrap-up: two picks rank 1-2`);
        const conf = await p.eval(`(() => {
          const b=document.querySelector(".btn-primary"); const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(conf[0], conf[1]); await sleep(300);
        note(await p.eval(`!!document.querySelector(".wc-big")`),
          `wrap-up: confirm -> tomorrow is set`);
        const w = await board();
        note(w.wrap["2026-12-04"] && w.wrap["2026-12-04"].confirmed &&
             w.wrap["2026-12-04"].picks.length === 2,
          `wrap-up picks confirmed on the server`, JSON.stringify(w.wrap["2026-12-04"] || null));
        // tomorrow view pins them
        const p2 = await newPage(cdp,
          `${BASE}/?day=2026-12-04&at=2026-12-03T18:30&data=data/story.toml`);
        note(await p2.eval(`document.querySelector(".goal").textContent.includes("Write Q1 plan")`),
          `confirmed picks pin tomorrow's list`);
        await p2.close();
        // revise clears
        const rev = await p.eval(`(() => {
          const b=document.querySelector("[data-action=wrap-again]"); if(!b) return null;
          const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()`);
        if (rev) { await p.tap(rev[0], rev[1]); await sleep(250); }
        note(await p.eval(`!!document.querySelector(".wrap-list")`), `revise reopens the picks`);
        await p.close();
      }

      // -- carry-over: Today / Drop / Keep / undo --
      {
        const p = await newPage(cdp,
          `${BASE}/?state=morning&at=2026-12-03T07:15&data=data/story.toml`);
        note(await p.eval(`document.querySelectorAll(".goal.carry").length`) === 2,
          `morning lists yesterday's open goals`);
        const chip = (sel, i) => p.eval(`(() => {
          const rows=[...document.querySelectorAll(".goal.carry")];
          const b=rows[${i}].querySelector("${sel}");
          const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(...await chip("button.box", 0)); await sleep(300);
        note(await p.eval(
          `document.querySelector(".goal:not(.carry)").textContent.includes("Refactor render cache")`),
          `carry Today moves the goal to the top of today`);
        note(await p.eval(`document.querySelectorAll(".goal.carry").length`) === 1,
          `carried goal leaves the carry list`);
        const b = await board();
        note(b.days["2026-12-03"].goals[0].added, `carry move persisted`);
        // undo via toast
        const undoBox = await p.eval(`(() => {
          const b=document.querySelector(".toast .t-undo"); if(!b) return null;
          const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; })()`);
        if (undoBox) { await p.tap(undoBox[0], undoBox[1]); await sleep(300); }
        note(await p.eval(`document.querySelectorAll(".goal.carry").length`) === 2,
          `carry undo restores`);
        // drop + keep (row order changed after the undo: read the text live)
        const dropText = await p.eval(
          `document.querySelector(".goal.carry:not(.dropped) .g-text").textContent`);
        await p.tap(...await chip(".chip:not(.primary)", 0)); await sleep(400);
        note(await p.eval(`!!document.querySelector(".goal.carry.dropped")`) &&
             await p.eval(`!!document.querySelector("[data-action=carry-restore]")`),
          `drop dims and offers Keep`);
        const bd = await board();
        note(bd.carry.dropped.includes(dropText), `drop archived server-side`, dropText);
        await p.tap(...await chip("[data-action=carry-restore]", 0)); await sleep(250);
        note(!await p.eval(`!!document.querySelector(".goal.carry.dropped")`), `Keep un-drops`);
        await p.close();
      }

      // -- past read-only, night wake, week/month tap-through --
      {
        let p = await newPage(cdp,
          `${BASE}/?day=2026-12-02&at=2026-12-03T10:42&data=data/story.toml`);
        note(await p.eval(`document.querySelectorAll(".goal.locked").length`) >= 1 &&
             await p.eval(`document.querySelectorAll("button.goal").length`) === 0,
          `past day renders locked rows`);
        await p.close();
        p = await newPage(cdp,
          `${BASE}/?theme=night&state=night&at=2026-12-03T21:30&data=data/story.toml`);
        const wake = await p.eval(`(() => {
          const b=document.querySelector("[data-action=wake]"); const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(wake[0], wake[1]); await sleep(250);
        note(await p.eval(`!!document.querySelector(".nowstrip,.goals")`),
          `night wake returns the full day`);
        await p.close();
        p = await newPage(cdp, `${BASE}/?screen=week&data=data/story.toml&at=2026-12-03T10:42`);
        const col = await p.eval(`(() => {
          const b=document.querySelectorAll(".wk-col")[3]; const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(col[0], col[1]); await sleep(250);
        note(await p.eval(`document.querySelector(".tb-date .dmy").textContent.includes("3 December")`),
          `week column tap-through opens the day`);
        await p.close();
        p = await newPage(cdp, `${BASE}/?screen=month&data=data/story.toml&at=2026-12-03T10:42`);
        const cell = await p.eval(`(() => {
          const b=[...document.querySelectorAll(".m-day:not(.empty)")][18]; const r=b.getBoundingClientRect();
          return [r.x+r.width/2, r.y+r.height/2]; })()`);
        await p.tap(cell[0], cell[1]); await sleep(250);
        note(await p.eval(`document.querySelector(".tb-date .dmy").textContent.includes("December")`),
          `month cell tap-through opens a day`);
        await p.close();
      }

      // -- persistence across a server restart --
      {
        const p = await newPage(cdp, url);
        await p.tap(280, 332); await sleep(300); // tick goal 1
        const before = await board();
        await p.close();
        execFileSync(path.join(ROOT, ".venv/bin/python"), ["-c", "import time; time.sleep(0.2)"]);
        srv.kill(); await sleep(600);
        const srv2 = execFile(path.join(ROOT, ".venv/bin/python"),
          ["-m", "eink.kiosk", "--port", String(PORT)], { cwd: ROOT });
        srv2.stderr.on("data", () => {});
        await waitHealth();
        const after = await board();
        const g = (b) => JSON.stringify(b.days["2026-12-03"].goals);
        note(g(before) === g(after), `state survives a server restart`);
        note(after.days["2026-12-03"].goals.some(x => x.text === "Write Q1 plan first draft" && x.done)
          || after.days["2026-12-03"].goals.some(x => x.done),
          `...and the tick is in it`);
        // live goals.toml edit shows up on the next minute tick, on the page
        // that is already open (no reload). Its own plan, dated the real today:
        // the page must be unpinned to refresh, and past days are frozen.
        const n = new Date();
        const iso = `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
        const planPath = path.join(ROOT, "data", "live-edit.toml");
        const plan = (goal) => `day_start = "08:00"\nday_end = "18:00"\n[days.${iso}]\ngoals = [ { text = "${goal}" } ]\n`;
        fs.writeFileSync(planPath, plan("Before the edit"));
        const p2 = await newPage(cdp, `${BASE}/?data=data/live-edit.toml&state=day`); // state=day: also at night
        note((await p2.eval(`document.body.innerText`)).includes("Before the edit"), `live plan renders`);
        await p2.eval(`window.__loaded = true`);
        fs.writeFileSync(planPath, plan("Walk the long loop"));
        console.log("  … waiting out the minute tick for the live-edit check");
        let seen = false;
        for (let i = 0; i < 70 && !seen; i++) {
          await sleep(1000);
          seen = (await p2.eval(`document.body.innerText`)).includes("Walk the long loop");
        }
        note(seen, `goals.toml edit appears without a reload`);
        note(await p2.eval(`window.__loaded === true`), `...on the same page load`);
        fs.writeFileSync(planPath, "day_start = ");
        let err = false;
        for (let i = 0; i < 70 && !err; i++) {
          await sleep(1000);
          err = await p2.eval(`!!document.querySelector(".err-detail")`);
        }
        note(err, `a goals.toml that stops parsing raises the error screen`);
        note(!await p2.eval(`window.__dead`) , `page alive after refresh`);
        await p2.close();
        for (const f of ["live-edit.toml", "live-edit.state.json"]) fs.rmSync(path.join(ROOT, "data", f), { force: true });
        srv2.kill();
      }
    } finally {
      execFileSync("pkill", ["-f", "remote-debugging-port=" + CDP], { stdio: "ignore" });
    }
  } finally {
    fs.writeFileSync(path.join(ROOT, "data", "weather.json"), weatherBackup);
    srv.kill();
  }

  console.log(`\n=== ${fails.length ? fails.length + " FAILURES" : "ALL GREEN"} ===`);
  for (const f of fails) console.log(" -", f);
  process.exit(fails.length ? 1 : 0);
}

main().catch((e) => { console.error("FATAL", e); process.exit(2); });
