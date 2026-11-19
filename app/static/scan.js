"use strict";
// Scan: rank every market (Trade) or stock (Invest) for a chosen holding period, best first,
// with the reasons and a chart marked with entry / stop / take-profits for each.
// Invest follows the 3-phase framework (fundamentals gate, then volume-momentum timing).
// Relies on helpers and `state` from app.js / trade.js.

const scan = { cards: [], charts: [], chartAt: {}, observer: null, running: false, horizon: {}, label: "",
  live: {}, liveTimer: null, refreshTimer: null, entered: {}, status: {}, prevRank: {} };
const SCAN_LIVE_MS = 15000;
// Re-rank the whole scan this often (ms), by holding time: shorter holds go stale faster
const SCAN_REFRESH_MS = { "15m": 120e3, "1h": 180e3, hours: 300e3, day: 600e3, week: 900e3, st: 900e3, mt: 1800e3, lt: 1800e3 };

// Keys match quantscreen/scan.py TRADE_HORIZONS / INVEST_HORIZONS
const SCAN_HORIZONS = {
  trade: [["15m", "15 min"], ["1h", "1 hour"], ["hours", "A few hours"], ["day", "1 day"], ["week", "1 week"]],
  invest: [["day", "1 day"], ["week", "1 week"], ["st", "1-8 weeks"], ["mt", "3-6 months"], ["lt", "1+ years"]],
};
const SCAN_DEFAULT = { trade: "hours", invest: "st" };
const SCAN_COPY = {
  trade: { title: "Best setups for your hold", sub: "Indices, gold, oil, FX and crypto ranked for how long you want to be in the trade. The holding time sets which timeframes count as the trend, which chart the entry and stop come from, and how far the targets are." },
  invest: { title: "Best stocks for your hold", sub: "Ranked with your 3-phase framework. Phase 1 (ROIC, balance sheet, O'Glove earnings quality, valuation) counts for more the longer you hold. Phase 3 (RVOL 2-3x, above the 8/20 EMAs, no steep downtrend) sets the timing. Phase 2 (moat, management, growth engine) needs the AI review: tap Ask AI." },
};
const VERDICT_CLASS = { "Definitive Buy": "LONG", "Conditional Buy": "COND", "Sell": "SHORT", "Avoid": "AVOID", LONG: "LONG", SHORT: "SHORT",
  WAIT: "WAIT", "NO EDGE": "AVOID" };
const TERM_NAME = { st: "Short term (1-8 wk)", mt: "Medium (3-6 mo)", lt: "Long (1+ yr)" };

function scanHorizon() {
  if (!scan.horizon[state.mode]) scan.horizon[state.mode] = store.get(`qs_scan_${state.mode}`) || SCAN_DEFAULT[state.mode];
  return scan.horizon[state.mode];
}

function renderHorizonChips() {
  const cur = scanHorizon();
  $("#scanHorizon").innerHTML = SCAN_HORIZONS[state.mode].map(([k, label]) =>
    `<button type="button" role="radio" aria-checked="${k === cur}" class="chip${k === cur ? " on" : ""}" data-h="${k}">${label}</button>`).join("");
  $("#scanHorizon").querySelectorAll("[data-h]").forEach((b) => b.addEventListener("click", () => {
    if (scan.running) return;
    scan.horizon[state.mode] = b.dataset.h;
    store.set(`qs_scan_${state.mode}`, b.dataset.h);
    runScan();
  }));
}

function showScanView() {
  $("#empty").hidden = true;
  $("#dash").hidden = true;
  $("#tdash").hidden = true;
  $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  $("#scanView").hidden = false;
  const c = SCAN_COPY[state.mode];
  $("#scanTitle").textContent = c.title;
  $("#scanSub").textContent = c.sub;
  $("#scanTickers").placeholder = state.mode === "trade" ? "Optional: your own list, e.g. US100, GOLD, EURUSD" : "Optional: your own list, e.g. NVDA, AMD, TSLA";
  renderHorizonChips();
}

function closeScan() {
  stopScanLive();
  clearScanCharts();
  $("#scanView").hidden = true; $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

function clearScanCharts() {
  scan.observer?.disconnect();
  scan.charts.forEach((c) => c.remove());
  scan.charts = [];
  scan.chartAt = {};
}

// quiet: a background re-rank. Keeps the current cards on screen until the new ranking arrives.
async function runScan({ quiet = false } = {}) {
  if (scan.running) return;
  scan.running = true;
  if (!quiet) {
    stopScanLive();
    scan.entered = {};
    scan.status = {};
    scan.prevRank = {};
    scan.startedAt = Date.now() / 1000;
    showScanView();
    clearScanCharts();
    $("#scanList").innerHTML = "";
    $("#scanFoot").textContent = "";
  }
  const prog = $("#scanProgress"), bar = $("#scanBar"), st = $("#scanStatus");
  prog.hidden = quiet;
  bar.style.width = "3%";
  st.textContent = "Starting the scan...";
  if (!quiet) $("#scanView").scrollIntoView({ behavior: "smooth", block: "start" });
  else $("#scanLiveNote").textContent = "Re-ranking with fresh data...";
  const q = new URLSearchParams({ mode: state.mode, horizon: scanHorizon(), tickers: $("#scanTickers").value.trim() });
  try {
    const r = await fetch(`/api/scan?${q}${quiet ? "&fresh=1" : ""}`);
    if (!r.ok) {
      const b = await r.json().catch(() => ({}));
      throw new Error(b.detail || `Scan failed (${r.status})`);
    }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "", result = null;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, i);
        buf = buf.slice(i + 1);
        let ev;
        try { ev = JSON.parse(line); } catch { continue; }
        if (ev.type === "progress") {
          bar.style.width = `${Math.max(3, (ev.done / ev.total) * 100)}%`;
          st.textContent = `Scanned ${ev.done} of ${ev.total} (${ev.symbol})...`;
        } else if (ev.type === "result") {
          result = ev;
        } else if (ev.type === "error") {
          throw new Error(ev.text);
        }
      }
    }
    if (!result) throw new Error("The scan didn't finish. Try again.");
    if (quiet && $("#scanView").hidden) return;  // closed while it ran
    if (quiet) {
      scan.prevRank = Object.fromEntries(scan.cards.map((c, i) => [c.symbol, i + 1]));
      clearScanCharts();
    }
    const y = window.scrollY;
    scan.cards = result.cards;
    scan.label = result.label;
    renderScan(result);
    if (quiet) window.scrollTo(0, y);
    startScanLive();
  } catch (e) {
    if (quiet) $("#scanLiveNote").textContent = `Couldn't re-rank just now (${friendlyErr(e)}); live prices continue.`;
    else $("#scanList").innerHTML = `<div class="card"><p>${esc(friendlyErr(e))}</p></div>`;
  } finally {
    prog.hidden = true;
    scan.running = false;
  }
}

function scoreClass(s) { return s >= 70 ? "good" : s >= 55 ? "ok" : s >= 40 ? "meh" : "bad"; }
function oddsClass(p) { return p >= 60 ? "good" : p >= 50 ? "ok" : p >= 40 ? "meh" : "bad"; }
function oddsRating(p) { return p >= 65 ? "High" : p >= 55 ? "Good" : p >= 45 ? "Fair" : "Low"; }

const fR = (x) => `${x > 0 ? "+" : ""}${num(x, 2)}R`;
const rCls = (x) => (x > 0 ? "up" : x < 0 ? "down" : "");

// Trade: the tested plan's record after spreads, on this market and on all markets
function edgeHtml(c, i) {
  const o = c.odds || {}, pool = o.pooled || {};
  const tag = o.has_edge ? (pool.holds_up ? "In-sample edge" : "This market only") : "No edge";
  const badge = `<div class="score ${o.has_edge ? (c.edge_r >= 0.1 ? "good" : "ok") : "bad"} metric" data-m="podds" data-i="${i}" tabindex="0"
    title="Expected result per trade after spreads, from an earlier in-sample study. Not validated: see Setups."><b>${fR(c.edge_r)}</b><span>${tag}</span></div>`;
  const own = o.n >= 1 ? `<span><b>${o.n}</b> past trades on ${esc(c.symbol)}</span>
      <span><b class="${o.p_profit >= 50 ? "up" : "down"}">${num(o.p_profit, 0)}%</b> profitable</span>
      <span><b class="up">${num(o.p_tp1, 0)}%</b> hit TP1</span><span><b class="down">${num(o.p_stop, 0)}%</b> stopped</span>
      <span><b class="${rCls(o.own_r)}">${fR(o.own_r)}</b> average after spreads</span>
      ${isNum(o.own_is) && isNum(o.own_os) ? `<span class="small muted">older ${fR(o.own_is)} · recent ${fR(o.own_os)}</span>` : ""}`
    : `<span class="small muted">No past trades with this plan on ${esc(c.symbol)}'s history.</span>`;
  const line = `<div class="odds">${own}
    <span class="small muted">All 16 markets, on data the plan wasn't tuned on: <b class="${rCls(pool.os)}">${fR(pool.os)}</b> per trade${isNum(o.cost_r) ? ` · spread costs ${num(o.cost_r, 2)}R here` : ""}</span></div>`;
  return { badge, line };
}

// "Chance of profit" badge and the odds line, from similar past setups on the same chart
function oddsHtml(o, i) {
  if (!o || !(o.n >= 30)) return { badge: "", line: `<p class="odds small muted">Odds: not enough similar past setups on this chart to estimate.</p>` };
  const r = o.exp_r;
  return {
    badge: `<div class="score ${oddsClass(o.p_profit)} metric" data-m="podds" data-i="${i}" tabindex="0" title="Chance of profit"><b>${Math.round(o.p_profit)}%</b><span>${oddsRating(o.p_profit)}</span></div>`,
    line: `<div class="odds"><span class="small muted">In-sample, untested:</span>
      <span><b class="up">${num(o.p_tp1, 0)}%</b> hit TP1</span><span><b class="up">${num(o.p_tp2, 0)}%</b> hit TP2</span>
      <span><b class="down">${num(o.p_stop, 0)}%</b> stopped</span>
      <span><b class="${r > 0 ? "up" : r < 0 ? "down" : ""}">${r > 0 ? "+" : ""}${num(r, 2)}R</b> average</span>
      <span class="small muted">from ${o.n.toLocaleString()} similar past setups</span></div>`,
  };
}

function renderScan({ mode, cards, failed, label }) {
  const list = $("#scanList");
  if (!cards.length) {
    list.innerHTML = `<div class="card"><p>No results. The data source may be busy: try again in a minute.</p></div>`;
    return;
  }
  const edge = mode === "trade" ? cards.filter((c) => c.odds?.has_edge).length : 0;
  const banner = mode === "trade" && scanHorizon() !== "week"
    ? `<div class="card scan-warn small"><b>Testing found no profitable plan for ${/^a /i.test(label) ? "" : "a "}${esc(label.toLowerCase())} hold after spreads.</b>
       Every entry, stop and target rule tried lost money on the part of history it wasn't tuned on (the best one:
       ${fR(cards[0]?.odds?.pooled?.os ?? 0)} per trade). The cards below track the least-bad tested plan live, but treat them as practice.
       The <b>1 week</b> hold is the only one that held up (+0.10R per trade on longs). <button type="button" class="linkish" data-goweek>Switch to 1 week</button></div>`
    : mode === "trade" ? `<div class="card scan-ok small"><b>${edge} of ${cards.length} markets look positive in an earlier in-sample study for this hold.</b> The plan (buy a break of the
       last 20 days' high with the weekly trend, stop 1 ATR, take profit at 3R) made money after spreads across the 16 markets in that study. It has <b>not</b>
       passed the later out-of-sample validation, where nothing was approved: treat every card as a rule-based signal, not a tested edge.</div>` : "";
  list.innerHTML = banner + cards.map((c, i) => scanCard(c, i, mode)).join("");
  list.querySelector("[data-goweek]")?.addEventListener("click", () => {
    scan.horizon[state.mode] = "week";
    store.set(`qs_scan_${state.mode}`, "week");
    runScan();
  });
  list.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => openFromScan(b.dataset.open)));
  list.querySelectorAll("[data-ask]").forEach((b) => b.addEventListener("click", () => askAboutScan(+b.dataset.ask)));
  // Draw each chart only when its card scrolls into view: 30 charts at once is slow on phones
  scan.observer = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      scan.observer.unobserve(en.target);
      drawScanChart(en.target, cards[+en.target.dataset.i]);
    }
  }, { rootMargin: "200px" });
  list.querySelectorAll(".scan-chart").forEach((el) => scan.observer.observe(el));
  const miss = failed?.length ? ` Couldn't load: ${failed.map((f) => f.symbol).join(", ")}.` : "";
  if (mode === "trade") {
    $("#scanFoot").textContent = `Ranked for a ${label} hold: markets with a positive in-sample study result first (not validated), live entries before ` +
      "ones still waiting, then by expected result per trade. Each plan was tested on this market's history one trade at a time: entry at " +
      "the next bar's open, the spread charged, a gap through the stop filled at the open, and a bar touching both the stop and target " +
      "counted as stopped. The expected result blends this market's record with the all-markets result, because one market's record alone " +
      "is mostly noise. It's the past, not a promise. CFDs are leveraged and most retail CFD accounts lose money. Not financial advice." + miss;
    return;
  }
  $("#scanFoot").textContent = `Ranked for a ${label} hold, most likely to be profitable first` +
    (mode === "invest" ? " (anything the framework rates Avoid goes last)" : "") +
    ". The odds come from this market's own history: every past time its trend was set up the same way, the same stop and targets " +
    "(in ATR terms) were tested from the next bar's open over the same holding time. A bar touching both the stop and a target counts as " +
    "stopped. Not hit in time: closed at the end. It's the past, not a promise: news, gaps and spreads change results, and a pullback " +
    "entry may never fill. " + (mode === "trade" ? "CFDs are leveraged and most retail CFD accounts lose money. " :
      "Phase 2 (moat, management) isn't scored. ") + "Not financial advice." + miss;
}

function scanCard(c, i, mode) {
  const p = c.plan || {};
  const ref = c.price;
  const fx = (x) => (mode === "trade" ? fmtPx(x, ref) : isNum(x) ? `$${num(x)}` : "n/a");
  const vcls = VERDICT_CLASS[c.direction] || VERDICT_CLASS[c.verdict] || "WAIT";
  const sub = mode === "trade"
    ? `${esc(c.name || "")} · ${esc(c.trend_label || "")}`
    : `${esc(c.trend_label || "")} · volume ${num(c.rvol, 1)}x` +
      (isNum(c.change_pct) ? ` · <span class="${c.change_pct >= 0 ? "up" : "down"}">${pct(c.change_pct, 2)}</span> today` : "");
  const pros = (c.pros || []).map((t) => `<li class="pro">${esc(t)}</li>`).join("");
  const cons = (c.cons || []).map((t) => `<li class="con">${esc(t)}</li>`).join("");
  const riskTxt = mode === "trade" ? (p.risk_points ? ` · risk ${fmtPx(p.risk_points, ref)}` : "") : (isNum(p.risk_pct) ? ` · ${num(p.risk_pct, 1)}% risk` : "");
  const terms = c.terms ? `<div class="terms">${Object.entries(c.terms).map(([k, v]) =>
    `<span class="term"><span class="small muted">${TERM_NAME[k]}</span><b class="v-${VERDICT_CLASS[v.verdict] || "WAIT"}">${esc(v.verdict)}</b>${isNum(v.p_profit) ? `<span class="small muted">${Math.round(v.p_profit)}% profit odds</span>` : ""}</span>`).join("")}</div>` : "";
  const sideWord = p.side === "short" ? "Short / sell" : "Buy";
  const odds = mode === "trade" ? edgeHtml(c, i) : oddsHtml(c.odds, i);
  const was = scan.prevRank[c.symbol];
  const move = was && was !== i + 1 ? `<span class="rank-move ${was > i + 1 ? "up" : "down"}">${was > i + 1 ? "▲" : "▼"} was #${was}</span>` : "";
  return `<article class="card scan-card" data-sym="${esc(c.symbol)}" data-i="${i}">
    <div class="scan-top">
      <div class="rank">#${i + 1}${move}</div>
      <div class="scan-id">
        <div class="q-name">${esc(c.symbol)} <span class="mono scan-px">${fx(c.price)}</span><span class="scan-tick small"></span></div>
        <div class="q-sub small">${sub}</div>
      </div>
      ${odds.badge || `<div class="score ${scoreClass(c.score)}" title="Setup score out of 100"><b>${c.score}</b><span>${esc(c.grade)}</span></div>`}
    </div>
    ${odds.line}
    <div class="scan-dir"><span class="dir ${vcls}">${esc(c.verdict)}</span>${/LONG|SHORT|Buy|Sell/.test(c.verdict || "") ? nvTag() : ""}${c.pattern ? `<span class="pill bull">${esc(c.pattern)} breakout</span>` : ""}
      <span class="small muted">Hold: ${esc(c.hold)} · setup score ${c.score}/100</span></div>
    ${c.condition ? `<p class="why small">${esc(c.condition)}.</p>` : ""}
    ${p.rule ? `<p class="why small">Plan: ${esc(p.rule)}; stop ${p.stop_atr} ATR, take profit at ${p.rr_tp1}R.</p>` : ""}
    <div class="scan-live small" aria-live="polite"><span class="muted">Connecting to live prices...</span></div>
    ${terms}
    <ul class="reasons">${pros}${cons}</ul>
    <div class="scan-chart" data-i="${i}"></div>
    <div class="legend small"><span class="lentry">Entry</span><span class="lstop">Stop</span><span class="ltp">TP1 / TP2</span>${isNum(c.vwap) ? `<span class="lvw">VWAP</span>` : ""}
      <span>${esc({ "5m": "5-minute", "15m": "15-minute", "1H": "1-hour", "1D": "daily", "1W": "weekly" }[c.tf] || c.tf)} chart</span></div>
    <div class="plan-grid scan-plan">
      <div class="lvl"><div class="k">${sideWord}: entry</div><div class="v mono">${fx(p.entry)}</div><div class="sub">${esc(p.entry_note || "")}</div></div>
      <div class="lvl"><div class="k">Stop-loss${riskTxt}</div><div class="v mono down">${fx(p.stop)}</div></div>
      <div class="lvl"><div class="k">Take-profit 1${isNum(p.rr_tp1) ? ` · ${p.rr_tp1}R` : ""}</div><div class="v mono up">${fx(p.tp1)}</div></div>
      <div class="lvl"><div class="k">Take-profit 2${isNum(p.rr_tp2) ? ` · ${p.rr_tp2}R` : ""}</div><div class="v mono up">${fx(p.tp2)}</div></div>
    </div>
    <div class="claude-actions">
      <button type="button" class="btn small-btn" data-open="${esc(c.symbol)}">Full analysis</button>
      <button type="button" class="btn small-btn ghost" data-ask="${i}">Ask AI about this</button>
    </div>
  </article>`;
}

function drawScanChart(el, c) {
  const p = c.plan || {};
  const lines = [
    { price: p.entry, color: cssVar("--accent"), title: "Entry", style: 2 },
    { price: p.stop, color: cssVar("--bear"), title: "Stop", style: 2 },
    { price: p.tp1, color: cssVar("--bull"), title: "TP1", style: 2 },
    { price: p.tp2, color: cssVar("--bull"), title: "TP2", style: 2 },
  ];
  if (isNum(c.vwap)) lines.push({ price: c.vwap, color: cssVar("--e50"), title: "VWAP", style: 0 });
  const daily = c.tf === "1D" || c.tf === "1W";
  // fit: keep the stop and both targets in view, not just the candles
  const ch = candleChart(el, c.series || [], { intraday: !daily, lines, ema50: daily,
    visible: c.tf === "1W" ? 120 : c.tf === "1D" ? 90 : 80, fit: lines.map((l) => l.price).filter(isNum) });
  if (ch) {
    scan.charts.push(ch);
    scan.chartAt[c.symbol] = ch;
    const d = scan.live[c.symbol];
    if (d?.bars?.length) liveChartUpdate(ch, c.tf, d.bars, { naiveEt: state.mode === "invest" });
  }
}

// ---------- live prices on every card ----------
function startScanLive() {
  stopScanLive();
  if (!scan.cards.length) return;
  scanLiveTick();
  scan.liveTimer = setInterval(scanLiveTick, SCAN_LIVE_MS);
  const every = SCAN_REFRESH_MS[scanHorizon()] || 300e3;
  scan.refreshTimer = setTimeout(() => { if (!$("#scanView").hidden) runScan({ quiet: true }); }, every);
  scan.nextRank = Date.now() + every;
}

function stopScanLive() {
  clearInterval(scan.liveTimer);
  clearTimeout(scan.refreshTimer);
  scan.liveTimer = scan.refreshTimer = null;
}

async function scanLiveTick() {
  if ($("#scanView").hidden || document.hidden || scan.busyLive) return;
  scan.busyLive = true;
  const mode = state.mode;
  try {
    const q = new URLSearchParams({ mode, symbols: scan.cards.map((c) => c.symbol).join(",") });
    const r = await fetch(`/api/livescan?${q}`);
    if (!r.ok) throw new Error(r.status === 429 ? "rate limited" : `HTTP ${r.status}`);
    const data = await r.json();
    if (mode !== state.mode) return;
    for (const c of scan.cards) {
      const d = data[c.symbol];
      if (!d || d.error || !isNum(d.price)) continue;
      const prev = scan.live[c.symbol]?.price;
      scan.live[c.symbol] = d;
      renderScanLive(c, d, prev);
    }
    const left = Math.max(0, Math.round((scan.nextRank - Date.now()) / 60000));
    $("#scanLiveNote").innerHTML = `<span class="live-dot"></span> Live · prices every ${SCAN_LIVE_MS / 1000} s, last at ` +
      `${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })} · re-ranking ${left ? `in ${left} min` : "soon"}`;
  } catch (e) {
    $("#scanLiveNote").textContent = `Live prices paused (${e.message}); retrying.`;
  } finally {
    scan.busyLive = false;
  }
}

// Where the price is against the plan, right now. Entry is tracked from the moment of the scan:
// a stop or target only counts once the entry has actually been touched.
function scanLiveStatus(c, d) {
  const p = c.plan || {}, px = d.price, sgn = p.side === "short" ? -1 : 1;
  const fp = (x) => (state.mode === "trade" ? fmtPx(x, px) : `$${num(x)}`);
  const risk = Math.abs(p.entry - p.stop) || 1;
  const key = `${c.symbol}|${p.side}|${p.entry}`;
  if (!scan.entered[key]) {
    const since = (d.bars || []).filter((b) => b.t >= scan.startedAt - 60);  // 1-minute bars since the scan
    const touched = p.status === "now" || sgn * (px - p.entry) >= 0 ||
      since.some((b) => (sgn > 0 ? b.h >= p.entry : b.l <= p.entry));
    if (touched && (p.status === "now" || p.status === "pending") && (c.direction === "LONG" || c.direction === "SHORT")) scan.entered[key] = true;
  }
  const inTrade = scan.entered[key];
  const openR = (sgn * (px - p.entry)) / risk;
  if (inTrade) {
    if (sgn * (px - p.tp1) >= 0) return { cls: "LONG", call: "TARGET HIT", text: `TP1 ${fp(p.tp1)} reached (${fR(openR)}). Take profit or trail the stop.` };
    if (sgn * (px - p.stop) <= 0) return { cls: "SHORT", call: "STOPPED", text: `Price went through the stop at ${fp(p.stop)}. The setup failed: wait for the next one.` };
    return { cls: openR >= 0 ? "LONG" : "WAIT", call: "IN TRADE", text: `${fR(openR)} open from ${fp(p.entry)} · stop ${fp(p.stop)} · TP1 ${fp(p.tp1)} (${num(Math.abs(p.tp1 - px) / risk, 1)}R to go)` };
  }
  if (c.direction === "NO EDGE") return { cls: "AVOID", call: "NO EDGE", text: `Tracking only: this plan hasn't made money after spreads here.` };
  if (sgn * (px - p.tp1) >= 0 || (p.status === "late")) return { cls: "WAIT", call: "MISSED", text: `Price ran without a fill. Don't chase it: wait for a new setup.` };
  const away = sgn * (p.entry - px);
  const atr = p.atr || risk;
  if (c.direction === "WAIT") return { cls: "WAIT", call: "WAIT", text: isNum(p.trigger)
    ? `No setup yet: needs a break ${sgn > 0 ? "above" : "below"} ${fp(p.trigger)}, now ${num(Math.abs(sgn * (p.trigger - px)) / atr, 1)} ATR away.`
    : p.entry_note || "Waiting for the setup." };
  return { cls: "WAIT", call: away <= 0.25 * atr ? "ABOUT TO TRIGGER" : "ORDER WAITING",
    text: `${sgn > 0 ? "Buy" : "Sell"} stop at ${fp(p.entry)}: ${fp(Math.abs(away))} (${num(Math.abs(away) / atr, 1)} ATR) away.` };
}

function renderScanLive(c, d, prev) {
  const el = document.querySelector(`.scan-card[data-sym="${CSS.escape(c.symbol)}"]`);
  if (!el) return;
  const fp = (x) => (state.mode === "trade" ? fmtPx(x, d.price) : `$${num(x)}`);
  const pxEl = el.querySelector(".scan-px");
  pxEl.textContent = fp(d.price);
  if (isNum(prev) && prev !== d.price) {
    pxEl.classList.remove("tick-up", "tick-down");
    void pxEl.offsetWidth;
    pxEl.classList.add(d.price > prev ? "tick-up" : "tick-down");
  }
  const age = d.age_s > 90 ? ` · <span class="muted">${Math.round(d.age_s / 60)} min delayed</span>` : "";
  el.querySelector(".scan-tick").innerHTML = age;
  const ch = scan.chartAt[c.symbol];
  if (ch && d.bars?.length) liveChartUpdate(ch, c.tf, d.bars, { naiveEt: state.mode === "invest" });
  const box = el.querySelector(".scan-live");
  if (!c.plan || !isNum(c.plan.entry)) { box.innerHTML = ""; return; }
  const s = scanLiveStatus(c, d);
  const f5 = d.flow?.["5m"]?.delta_pct, f15 = d.flow?.["15m"]?.delta_pct;
  const flow = isNum(f5) ? ` <span class="${f5 > 0 ? "up" : "down"}">Flow 5m ${f5 > 0 ? "+" : ""}${num(f5, 0)}%</span>` +
    (isNum(f15) ? ` · <span class="${f15 > 0 ? "up" : "down"}">15m ${f15 > 0 ? "+" : ""}${num(f15, 0)}%</span>` : "") : "";
  const vw = isNum(d.vwap) && state.mode === "trade" ? ` · price ${d.price >= d.vwap ? "above" : "below"} VWAP ${fp(d.vwap)}` : "";
  box.innerHTML = `<span class="dir ${s.cls}">${esc(s.call)}</span> <span>${esc(s.text)}</span><div class="muted">${flow}${vw}</div>`;
  const before = scan.status[c.symbol];
  if (before && before !== s.call && ["IN TRADE", "TARGET HIT", "STOPPED", "ABOUT TO TRIGGER"].includes(s.call)) {
    toast(`${c.symbol}: ${s.call}. ${s.text}`, 6000);
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
  }
  scan.status[c.symbol] = s.call;
}

function openFromScan(sym) {
  stopScanLive();
  clearScanCharts();
  $("#scanView").hidden = true; $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade") loadTrade(sym);
  else analyzeTicker(sym);
}

function scanSummaryLine(c) {
  const p = c.plan || {};
  const o = c.odds || {};
  const odds = o.n >= 30 ? ` Historical odds for this plan on this chart (${o.n} similar past setups): ${o.p_profit}% ended in profit, ${o.p_tp1}% hit TP1, ${o.p_tp2}% TP2, ${o.p_stop}% stopped, average ${o.exp_r}R.` : "";
  const terms = c.terms ? ` Framework verdicts: ${Object.entries(c.terms).map(([k, v]) => `${TERM_NAME[k]} ${v.verdict}`).join(", ")}.` : "";
  const pool = o.pooled;
  const edge = pool ? ` Tested plan (${p.rule}; stop ${p.stop_atr} ATR, target ${p.rr_tp1}R): on ${c.symbol}'s history ${o.n || 0} past trades, ` +
    `${o.p_profit ?? "n/a"}% profitable, ${o.own_r ?? "n/a"}R average after spreads (older half ${o.own_is ?? "n/a"}R, recent ${o.own_os ?? "n/a"}R); ` +
    `all 16 markets on data it wasn't tuned on ${pool.os}R per trade. Blended expectation ${c.edge_r}R per trade (earlier in-sample study, NOT validated: no setup passed the out-of-sample validation).` : odds;
  const d = scan.live[c.symbol];
  const live = d ? ` LIVE NOW (${d.age_s > 90 ? `${Math.round(d.age_s / 60)} min delayed` : "real time"}): price ${d.price}, ` +
    `session high ${d.session_high} / low ${d.session_low}, VWAP ${d.vwap}, flow 5m ${d.flow?.["5m"]?.delta_pct ?? "n/a"}% / 15m ` +
    `${d.flow?.["15m"]?.delta_pct ?? "n/a"}% / 60m ${d.flow?.["60m"]?.delta_pct ?? "n/a"}%, status: ${scan.status[c.symbol] || "n/a"}. ` +
    `Last 1-minute closes: ${(d.bars || []).slice(-10).map((b) => b.c).join(", ")}.` : "";
  return `${c.symbol} (score ${c.score}/100, ${c.verdict}${c.condition ? `: ${c.condition}` : ""}). Plan: ${p.side} entry ${p.entry} (${p.entry_note}), ` +
    `stop ${p.stop}, TP1 ${p.tp1} (${p.rr_tp1}R), TP2 ${p.tp2} (${p.rr_tp2}R).${edge}${live}${terms} ` +
    `For: ${(c.pros || []).join("; ") || "none"}. Against: ${(c.cons || []).join("; ") || "none"}.`;
}

function askAboutScan(i) {
  const c = scan.cards[i];
  if (!c) return;
  if (!state.ai) { toast("AI is off: pick one in AI settings (Gemini and Local are free)"); openAiSettings(); return; }
  const others = scan.cards.slice(0, 5).filter((x) => x !== c).map((x) => `${x.symbol} ${x.score}`).join(", ");
  const head = `I want to hold for ${scan.label} (${c.hold}). My scan ranked ${c.symbol} #${i + 1}. ${scanSummaryLine(c)} Other top scores: ${others}. `;
  const ask = state.mode === "trade"
    ? "Check this against the app's validation results (no setup is approved) and the live data above. Does it match an approved setup? " +
      "If not, say \"No approved setup: no trade\" and tell me what would have to happen for one to appear. Quote no odds that aren't from a " +
      "results file. If I still want to paper-trade it for practice, give the full trade-idea format and log it in the journal."
    : "Run it through my full 3-phase framework (Phase 1 quant screen and valuation safety net, Phase 2 moat, management and growth engine, " +
      "Phase 3 RVOL, 8/20 EMA alignment and timing) and answer in my required format: 1. Strategy Verdict (Definitive Buy / Conditional Buy / Sell / Avoid) " +
      "with Short-Term, Medium-Term and Long-Term lines; 2. Fundamental & Earnings Quality Audit (valuation, FCF vs net income, moat); " +
      "3. Technical & Momentum Status (RVOL, EMA alignment, safety floor); 4. Exact Actionable Trade Plan (entry zone or trigger, stop-loss, " +
      `profit targets 1 and 2, expected holding window). Focus the trade plan on my ${scan.label} hold.`;
  openFromScanThenAsk(c.symbol, head + ask);
}

async function openFromScanThenAsk(sym, text) {
  stopScanLive();
  clearScanCharts();
  $("#scanView").hidden = true; $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade") await loadTrade(sym, { analyze: false });
  else {
    // Invest: load the dashboard without the automatic full write-up, then ask the scan question
    const ai = state.ai;
    state.ai = false;
    try { await analyzeTicker(sym); } finally { state.ai = ai; }
  }
  await sendChat(text, null);
}

function initScan() {
  $("#scanBtn").addEventListener("click", runScan);
  $("#scanCta").addEventListener("click", runScan);
  $("#scanClose").addEventListener("click", closeScan);
  $("#scanForm").addEventListener("submit", (e) => { e.preventDefault(); runScan(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && scan.liveTimer) scanLiveTick(); });
}
