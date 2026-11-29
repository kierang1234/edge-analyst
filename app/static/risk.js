"use strict";
// Phase 5: risk settings and today's ledger, kept on this device. They're sent with every analysis; the server sizes the
// Decision Card and enforces the limits (lockout, max open, correlated exposure). Relies on $, esc from app.js.

const RISK_DEFAULTS = { account: "", currency: "EUR", risk_pct: 0.5, max_daily_loss_r: 2, max_weekly_loss_r: 5, max_trades: 2, max_open: 2, max_correlated: 2, leverage: "" };
const riskStore = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
};

function riskSettings() { return { ...RISK_DEFAULTS, ...riskStore.get("qs_risk_settings", {}) }; }

function dayLedger() {
  const today = new Date().toLocaleDateString("en-CA");
  const d = riskStore.get("qs_day", null);
  return d && d.date === today ? d : { date: today, r: 0, trades: 0, open: [], closed: [] };
}
function weekKey(dt = new Date()) {  // Monday of this week, local time
  const m = new Date(dt); m.setDate(m.getDate() - ((m.getDay() + 6) % 7));
  return m.toLocaleDateString("en-CA");
}
function weekLedger() {
  const w = riskStore.get("qs_week", null);
  return w && w.week === weekKey() ? w : { week: weekKey(), r: 0 };
}
function saveLedger(d) { riskStore.set("qs_day", d); renderLedger(); }

function riskParam() {
  const s = riskSettings(), d = dayLedger();
  const settings = Object.fromEntries(Object.entries(s).filter(([, v]) => v !== "" && v !== null));
  return JSON.stringify({ settings, state: { day_r: d.r, week_r: weekLedger().r, day_trades: d.trades, day_wins: (d.closed || []).filter((c) => c.r > 0).length, open: d.open } });
}

function renderLedger() {
  const el = $("#riskLedger");
  if (!el) return;
  const d = dayLedger(), s = riskSettings();
  const w = weekLedger();
  const weekLocked = w.r <= -s.max_weekly_loss_r;
  const locked = d.r <= -s.max_daily_loss_r || d.trades >= s.max_trades || weekLocked;
  el.innerHTML = `This week: <b class="mono">${w.r >= 0 ? "+" : ""}${(+w.r).toFixed(2)}R</b> · Today: <b class="mono">${d.r >= 0 ? "+" : ""}${(+d.r).toFixed(2)}R</b> over ${d.trades} trade(s), ${d.open.length} open` +
    (d.open.length ? ` (${d.open.map((o) => `${esc(o.symbol)} ${esc(o.side)}`).join(", ")})` : "") +
    (locked ? ` · <b class="age-bad">LOCKED until the next session</b>` : "");
  const banner = $("#lockBanner");
  if (banner) {
    banner.hidden = !locked;
    banner.innerHTML = locked ? `<b>Trading locked for today.</b> ${weekLocked ? `Weekly loss limit reached (${w.r.toFixed(2)}R of -${s.max_weekly_loss_r}R): no new trades until next week.` : d.r <= -s.max_daily_loss_r ? `Daily loss limit reached (${d.r.toFixed(2)}R of -${s.max_daily_loss_r}R).` : `Trade limit reached (${d.trades} of ${s.max_trades}).`} New calls show as WAIT until tomorrow.` : "";
  }
}

function recordOpen(symbol, side) {
  const d = dayLedger();
  if (!d.open.some((o) => o.symbol === symbol && o.side === side)) d.open.push({ symbol, side, at: Date.now() });
  d.trades += 1;
  saveLedger(d);
}

function recordClose(symbol, side, r) {
  const d = dayLedger();
  d.open = d.open.filter((o) => !(o.symbol === symbol && o.side === side));
  d.r = +(d.r + r).toFixed(3);
  d.closed.push({ symbol, side, r, at: Date.now() });
  const w = weekLedger();
  w.r = +(w.r + r).toFixed(3);
  riskStore.set("qs_week", w);
  saveLedger(d);
}

async function openRiskSettings() {
  const s = riskSettings();
  const dlg = $("#riskDialog");
  const f = $("#riskForm");
  for (const [k, v] of Object.entries(s)) if (f.elements[k]) f.elements[k].value = v;
  dlg.showModal();
  $("#riskMc").textContent = "Loading the backtest's drawdown range...";
  try {
    const e = await (await fetch("/api/edge")).json();
    const mc = e.backtest?.monte_carlo;
    const pct = +f.elements.risk_pct.value || 0.5;
    $("#riskMc").textContent = mc?.runs ? `At ${pct}% a trade, the engine's backtest trades (reshuffled ${mc.runs} times, ${mc.trades_per_run} trades) give a worst drawdown of about ` +
      `${(mc.max_drawdown_r.p50 * pct).toFixed(1)}% (median) to ${(mc.max_drawdown_r.p95 * pct).toFixed(1)}% (1 in 20). Those trades are paper results of untested setups unless the Edge Report says otherwise.`
      : "No backtest drawdown range yet.";
  } catch { $("#riskMc").textContent = "Drawdown range unavailable."; }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#riskBtn")?.addEventListener("click", openRiskSettings);
  $("#riskForm")?.addEventListener("submit", (e) => {
    const f = e.target;
    if (e.submitter?.value === "cancel") return;
    const out = {};
    for (const k of Object.keys(RISK_DEFAULTS)) out[k] = f.elements[k]?.value ?? "";
    out.risk_pct = Math.min(1, Math.max(0.05, +out.risk_pct || 0.5));
    riskStore.set("qs_risk_settings", out);
    renderLedger();
    if (typeof refreshTrade === "function" && state.tpack) refreshTrade();
  });
  renderLedger();
});

// the position checker's record buttons (decision.js draws them)
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-record]");
  if (!b) return;
  const box = b.closest(".dc-pos-out");
  const sym = b.dataset.sym, side = b.dataset.side;
  if (b.dataset.record === "open") { recordOpen(sym, side); box.insertAdjacentHTML("beforeend", `<div class="small age-ok">Recorded as an open ${esc(side)}.</div>`); }
  else {
    const r = parseFloat(box.querySelector("[name=closed_r]").value);
    if (!Number.isFinite(r)) return;
    recordClose(sym, side, r);
    box.insertAdjacentHTML("beforeend", `<div class="small age-ok">Recorded: closed at ${r >= 0 ? "+" : ""}${r}R.</div>`);
  }
});
