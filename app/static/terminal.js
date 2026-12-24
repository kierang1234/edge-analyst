// Terminal shell (DESIGN.md, 7 Dec 2026): effects switch, status bar, command bar, keyboard shortcuts, help overlay.
// Visual layer only: commands click the buttons that already exist and never call the API themselves.
"use strict";
(() => {

const T = {
  fx: null,
  tfMap: { "5m": "5m", "15m": "15m", "1h": "1H", "4h": "4H", "1d": "1D", "1w": "1W", "1mo": "1M", "tv": "TV" },
  cmds: {
    scan: "#scanBtn", scanner: "#scannerBtn", live: "#scannerBtn", setups: "#setupsBtn", journal: "#journalBtn", filings: "#filingsBtn", calendar: "#filingsBtn",
    strategies: "#bookBtn", book: "#bookBtn", edge: "#edgeBtn", library: "#libraryBtn", risk: "#riskBtn", alerts: "#alertsBtn", ai: "#aiStatus",
  },
};

// ---------- effects ----------
function tfxInit() {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let saved = null;
  try { saved = localStorage.getItem("qs_fx"); } catch { /* private mode */ }
  tfxSet(saved === null ? !reduce : saved === "1", false);
}
function tfxSet(on, save = true) {
  T.fx = !!on;
  document.body.classList.toggle("fx", T.fx);
  if (save) { try { localStorage.setItem("qs_fx", T.fx ? "1" : "0"); } catch { /* private mode */ } }
  const b = document.getElementById("fxBtn");
  if (b) { b.textContent = T.fx ? "FX on" : "FX off"; b.setAttribute("aria-pressed", T.fx); }
}

// ---------- clocks and sessions ----------
function zoned(tz, d = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: tz, hour12: false, weekday: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" })
    .formatToParts(d).map((x) => [x.type, x.value]));
  return { wd: p.weekday, h: +p.hour % 24, m: +p.minute, s: +p.second, hhmm: `${p.hour}:${p.minute}` };
}
const WEEKEND = new Set(["Sat", "Sun"]);
function inWindow(z, a, b) { const t = z.h * 60 + z.m; return !WEEKEND.has(z.wd) && t >= a && t < b; }
function sessions(d = new Date()) {
  return {
    ASIA: inWindow(zoned("Asia/Tokyo", d), 9 * 60, 15 * 60),
    LONDON: inWindow(zoned("Europe/London", d), 8 * 60, 16 * 60 + 30),
    "NEW YORK": nyseLine(d).open,
  };
}
let SPECIAL = {};  // {"2026-12-24": 780, "2026-12-25": 0}: NYSE half days and holidays ahead, from /api/tape
function nyseLine(d = new Date()) {
  // Regular session 09:30 to 16:00 New York, or the special close; weekends and holidays are skipped.
  const z = zoned("America/New_York", d), t = z.h * 60 + z.m + z.s / 60;
  const ymd = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
  const fmt = (mins) => { const h = Math.floor(mins / 60), m = Math.floor(mins % 60); return `${h}h ${String(m).padStart(2, "0")}m`; };
  const closeOn = (k) => {
    const day = new Date(`${ymd}T12:00:00Z`);
    day.setUTCDate(day.getUTCDate() + k);
    if (day.getUTCDay() === 0 || day.getUTCDay() === 6) return 0;
    return SPECIAL[day.toISOString().slice(0, 10)] ?? 960;
  };
  const end = closeOn(0), half = end && end < 960 ? " (half day)" : "";
  if (end && t >= 570 && t < end) return { open: true, text: `closes in ${fmt(end - t)}${half}` };
  if (end && t < 570) return { open: false, text: `opens in ${fmt(570 - t)}${half}` };
  let k = 1;
  while (!closeOn(k) && k < 10) k++;
  return { open: false, text: `${!end && ymd in SPECIAL ? "holiday, " : ""}opens in ${fmt(k * 1440 - t + 570)}` };
}

function statusBarInit() {
  const bar = document.createElement("div");
  bar.className = "t-status";
  bar.id = "tStatus";
  bar.innerHTML = `<span class="t-sess" aria-label="Trading sessions"></span>
    <span class="t-nyse" title="NYSE regular session 09:30-16:00 New York. Holidays and half days are included."></span>
    <span class="t-clocks muted"></span>
    <span class="t-levels muted"></span>
    <span class="t-right"><span class="t-fresh"></span>
      <button type="button" class="t-mini" id="fxBtn" aria-pressed="true" title="Scanlines, glow and motion">FX on</button>
      <button type="button" class="t-mini" id="helpBtn" title="Commands and keyboard shortcuts (?)" aria-haspopup="dialog">[?]</button></span>`;
  document.querySelector(".topbar").after(bar);
  bar.querySelector("#fxBtn").onclick = () => tfxSet(!T.fx);
  bar.querySelector("#helpBtn").onclick = helpOpen;
  tfxSet(T.fx, false);
  const tick = () => {
    const s = sessions();
    bar.querySelector(".t-sess").innerHTML = Object.entries(s)
      .map(([k, on]) => `<span class="${on ? "on" : ""}">${on ? `[${k}]` : k}</span>`).join("");
    const n = nyseLine();
    bar.querySelector(".t-nyse").innerHTML = `NYSE <b class="${n.open ? "up" : "muted"}">${n.open ? "OPEN" : "CLOSED"}</b> <span class="muted">${n.text}</span>`;
    bar.querySelector(".t-clocks").innerHTML = [["NY", "America/New_York"], ["LDN", "Europe/London"], ["DUB", "Europe/Dublin"]]
      .map(([k, tz]) => `${k} <b>${zoned(tz).hhmm}</b>`).join(" · ");
    tStatusFresh();
  };
  tick();
  setInterval(tick, 15000);
}

// The open dashboard's own freshness line (already on the page), mirrored as a tag.
function tStatusFresh() {
  const el = document.querySelector("#tStatus .t-fresh");
  if (!el) return;
  const src = !document.getElementById("tdash").hidden ? document.getElementById("tAge") : (!document.getElementById("dash").hidden ? document.getElementById("qFresh") : null);
  const txt = (src?.textContent || "").trim();
  if (!txt) { el.innerHTML = ""; return; }
  const bad = /\bstale\b|market closed|\bwaiting\b/i;
  const cls = bad.test(txt) ? "bear" : /delay/i.test(txt) ? "neutral" : "bull";
  const short = (txt.match(/(stale|market closed|waiting|delayed[^·(]*|live)/i) || [txt.slice(0, 24)])[0].trim();
  el.innerHTML = `<span class="pill ${cls}" title="${txt.replace(/"/g, "&quot;")}">${short.toUpperCase()}</span>`;
}

// ---------- ticker tape (/api/tape: Yahoo daily bars, ~15 min delayed, cached 2 min on the server) ----------
const TAPE = { data: null, timer: null };
const fmtPx = (v) => (v == null ? "–" : Math.abs(v) < 10 ? v.toFixed(4) : v.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
function chgHtml(c) {
  if (c == null) return `<span class="muted">–</span>`;
  const up = c >= 0;
  return `<span class="${up ? "up" : "down"}">${up ? "▲ +" : "▼ −"}${Math.abs(c).toFixed(2)}%</span>`;
}
function tapeInit() {
  const el = document.createElement("div");
  el.className = "t-tape";
  el.id = "tTape";
  el.setAttribute("aria-label", "Ticker tape, prices about 15 minutes delayed");
  el.innerHTML = `<div class="t-tape-in"></div>`;
  document.querySelector(".topbar").after(el);
  let last = 0;
  const load = async () => {
    if (document.hidden || Date.now() - last < 60000) return;  // the server caches 2 min: no point asking sooner
    last = Date.now();
    try {
      const r = await fetch("/api/tape");
      const d = await r.json();
      SPECIAL = d.special_days || SPECIAL;
      if (!d.rows?.length) { el.querySelector(".t-tape-in").innerHTML = `<span class="muted">quotes unavailable</span>`; return; }
      TAPE.data = d;
      const today = new Date().toISOString().slice(0, 10);
      const item = (q) => `<span class="t-q"><b>${q.market}</b> ${fmtPx(q.last)} ${chgHtml(q.chg_pct)}${q.running ? "" : `<span class="muted"> close${q.as_of !== today ? " " + q.as_of.slice(5) : ""}</span>`}</span>`;
      const one = d.rows.map(item).join("") + `<span class="t-q muted">· ${d.delay} ·</span>`;
      el.querySelector(".t-tape-in").innerHTML = one + one;  // twice, so the loop is seamless
      document.dispatchEvent(new CustomEvent("t:tape", { detail: d }));
    } catch { /* keep the last tape */ }
  };
  load();
  TAPE.timer = setInterval(load, 120000);  // (a failed fetch waits for the next tick)
  document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
}

// ---------- command bar ----------
function tCommand(raw) {
  const q = raw.trim();
  const low = q.toLowerCase();
  if (!q) return false;
  if (low === "help" || low === "?") { helpOpen(); return true; }
  if (low === "home" || low === "clear") { location.href = state.mode === "trade" ? "/?m=trade" : "/"; return true; }
  if (low === "invest" || low === "trade") { document.querySelector(`.mode button[data-mode="${low}"]`)?.click(); return true; }
  const fx = low.match(/^(?:effects|fx)\s+(on|off)$/);
  if (fx) { tfxSet(fx[1] === "on"); return true; }
  if (T.cmds[low]) { document.querySelector(T.cmds[low])?.click(); return true; }
  const m = q.match(/^([\w.^=$-]+)\s+(5m|15m|1h|4h|1d|1w|1mo|tv)$/i);
  if (m) { tPendingTf(T.tfMap[m[2].toLowerCase()]); document.getElementById("tickerInput").value = m[1]; }
  return false;  // a ticker (with or without a timeframe) goes on to the normal search
}

// After a "US100 15m" command: click that timeframe tab once the dashboard is up (waits up to 40 s).
function tPendingTf(tf) {
  const until = Date.now() + 40000;
  const timer = setInterval(() => {
    const dash = !document.getElementById("tdash").hidden ? "#ttfTabs" : (!document.getElementById("dash").hidden ? "#tfTabs" : null);
    const b = dash && document.querySelector(`${dash} [data-tf="${tf}"]`);
    if (b && !state.busy) { clearInterval(timer); if (!b.classList.contains("on")) b.click(); }
    else if (Date.now() > until) clearInterval(timer);
  }, 400);
}

function commandInit() {
  const input = document.getElementById("tickerInput");
  input.setAttribute("autocomplete", "off");
  input.setAttribute("spellcheck", "false");
  const pfx = document.createElement("span");
  pfx.className = "t-prompt";
  pfx.setAttribute("aria-hidden", "true");
  pfx.textContent = ">";
  input.before(pfx);
  const base = input.placeholder;
  const ph = () => { input.placeholder = `${input.dataset.basePh || base}  ·  or: scan, journal, risk, US100 15m  (⌘K)`; };
  new MutationObserver(() => { if (!input.placeholder.includes("⌘K")) { input.dataset.basePh = input.placeholder; ph(); } })
    .observe(input, { attributes: true, attributeFilter: ["placeholder"] });
  ph();
  // capture phase on the document runs before app.js's own submit handler on the form
  document.addEventListener("submit", (e) => {
    if (e.target.id !== "searchForm") return;
    if (tCommand(input.value)) { e.preventDefault(); e.stopImmediatePropagation(); input.value = ""; input.blur(); }
  }, true);
}

// ---------- keyboard ----------
const VIEWS = [["#scannerView", "#scannerClose"], ["#scanView", "#scanClose"], ["#bookView", "#bookClose"], ["#edgeView", "#edgeClose"], ["#libraryView", "#libraryClose"],
  ["#altView", "#altClose"], ["#setupsView", "#setupsClose"], ["#journalView", "#journalClose"]];
function keysInit() {
  let g = 0;
  document.addEventListener("keydown", (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); tFocusCmd(); return; }
    if (typing || e.metaKey || e.ctrlKey || e.altKey) return;
    if (document.querySelector("dialog[open]") && e.key !== "Escape") return;
    if (e.key === "/") { e.preventDefault(); tFocusCmd(); return; }
    if (e.key === "?") { e.preventDefault(); helpOpen(); return; }
    if (e.key === "Escape") {
      const v = VIEWS.find(([s]) => document.querySelector(s) && !document.querySelector(s).hidden);
      if (v) document.querySelector(v[1])?.click();
      return;
    }
    if (e.key === "g") { g = Date.now(); return; }
    if (Date.now() - g < 1200) {
      const go = { s: "#scanBtn", v: "#scannerBtn", u: "#setupsBtn", j: "#journalBtn", r: "#riskBtn", b: "#bookBtn", e: "#edgeBtn", l: "#libraryBtn", f: "#filingsBtn", a: "#alertsBtn" }[e.key];
      g = 0;
      if (go) { e.preventDefault(); document.querySelector(go)?.click(); }
      return;
    }
    if (/^[1-6]$/.test(e.key)) {
      const tabs = !document.getElementById("tdash").hidden ? "#ttfTabs" : (!document.getElementById("dash").hidden ? "#tfTabs" : null);
      const b = tabs && document.querySelectorAll(`${tabs} [data-tf]`)[+e.key - 1];
      if (b && b.dataset.tf !== "TV") { e.preventDefault(); b.click(); }
    }
  });
}
function tFocusCmd() { const i = document.getElementById("tickerInput"); window.scrollTo({ top: 0 }); i.focus(); i.select(); }

function helpOpen() {
  let d = document.getElementById("helpDialog");
  if (!d) {
    d = document.createElement("dialog");
    d.id = "helpDialog";
    d.className = "dialog t-help";
    d.setAttribute("aria-labelledby", "helpTitle");
    const row = (k, v) => `<tr><td><kbd>${k}</kbd></td><td>${v}</td></tr>`;
    d.innerHTML = `<h2 id="helpTitle">help --keys</h2>
      <table><tbody>
        ${row("⌘K / Ctrl+K", "command bar")}${row("/", "command bar")}${row("?", "this help")}${row("Esc", "close the open view")}
        ${row("g s", "Scan")}${row("g v", "Live scanner")}${row("g u", "Setups")}${row("g j", "Journal")}${row("g r", "Risk")}${row("g b", "Strategies")}
        ${row("g e", "Edge report")}${row("g l", "Library")}${row("g f", "Filings")}${row("g a", "Alerts")}${row("1 … 6", "chart timeframe tabs")}
      </tbody></table>
      <h2>commands</h2>
      <table><tbody>
        ${row("US100", "open a market")}${row("US100 15m", "open it on a timeframe (5m 15m 1h 4h 1d 1w 1mo tv)")}
        ${row("scan · scanner · setups · journal · risk", "open that view")}${row("strategies · edge · library · filings · alerts · ai", "open that view")}
        ${row("invest · trade", "switch mode")}${row("fx on · fx off", "scanlines, glow and motion")}${row("home", "start screen")}
      </tbody></table>
      <p class="muted small">Commands only open what the buttons open. Effects are off automatically when your device asks for reduced motion.</p>
      <div class="risk-actions"><button type="button" class="btn" id="helpClose">Close</button></div>`;
    document.body.appendChild(d);
    d.querySelector("#helpClose").onclick = () => d.close();
    d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  }
  if (!d.open) d.showModal();
}

document.addEventListener("DOMContentLoaded", () => {
  tfxInit();
  statusBarInit();
  tapeInit();
  commandInit();
  keysInit();
});

window.TERM = { tfxSet, helpOpen, tStatusFresh, chgHtml, fmtPx, TAPE };
})();
