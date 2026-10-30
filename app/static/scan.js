"use strict";
// Scan: rank every market (Trade) or stock (Invest) for a chosen holding period, best first,
// with the reasons and a chart marked with entry / stop / take-profits for each.
// Invest follows the 3-phase framework (fundamentals gate, then volume-momentum timing).
// Relies on helpers and `state` from app.js / trade.js.

const scan = { cards: [], charts: [], observer: null, running: false, horizon: {}, label: "" };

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
const VERDICT_CLASS = { "Definitive Buy": "LONG", "Conditional Buy": "COND", "Sell": "SHORT", "Avoid": "AVOID", LONG: "LONG", SHORT: "SHORT" };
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
  $("#scanView").hidden = false;
  const c = SCAN_COPY[state.mode];
  $("#scanTitle").textContent = c.title;
  $("#scanSub").textContent = c.sub;
  $("#scanTickers").placeholder = state.mode === "trade" ? "Optional: your own list, e.g. US100, GOLD, EURUSD" : "Optional: your own list, e.g. NVDA, AMD, TSLA";
  renderHorizonChips();
}

function closeScan() {
  clearScanCharts();
  $("#scanView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

function clearScanCharts() {
  scan.observer?.disconnect();
  scan.charts.forEach((c) => c.remove());
  scan.charts = [];
}

async function runScan() {
  if (scan.running) return;
  scan.running = true;
  showScanView();
  clearScanCharts();
  $("#scanList").innerHTML = "";
  $("#scanFoot").textContent = "";
  const prog = $("#scanProgress"), bar = $("#scanBar"), st = $("#scanStatus");
  prog.hidden = false;
  bar.style.width = "3%";
  st.textContent = "Starting the scan...";
  $("#scanView").scrollIntoView({ behavior: "smooth", block: "start" });
  const q = new URLSearchParams({ mode: state.mode, horizon: scanHorizon(), tickers: $("#scanTickers").value.trim() });
  try {
    const r = await fetch(`/api/scan?${q}`);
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
    scan.cards = result.cards;
    scan.label = result.label;
    renderScan(result);
  } catch (e) {
    $("#scanList").innerHTML = `<div class="card"><p>${esc(friendlyErr(e))}</p></div>`;
  } finally {
    prog.hidden = true;
    scan.running = false;
  }
}

function scoreClass(s) { return s >= 70 ? "good" : s >= 55 ? "ok" : s >= 40 ? "meh" : "bad"; }
function oddsClass(p) { return p >= 60 ? "good" : p >= 50 ? "ok" : p >= 40 ? "meh" : "bad"; }
function oddsRating(p) { return p >= 65 ? "High" : p >= 55 ? "Good" : p >= 45 ? "Fair" : "Low"; }

// "Chance of profit" badge and the odds line, from similar past setups on the same chart
function oddsHtml(o, i) {
  if (!o || !(o.n >= 30)) return { badge: "", line: `<p class="odds small muted">Odds: not enough similar past setups on this chart to estimate.</p>` };
  const r = o.exp_r;
  return {
    badge: `<div class="score ${oddsClass(o.p_profit)} metric" data-m="podds" data-i="${i}" tabindex="0" title="Chance of profit"><b>${Math.round(o.p_profit)}%</b><span>${oddsRating(o.p_profit)}</span></div>`,
    line: `<div class="odds">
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
  list.innerHTML = cards.map((c, i) => scanCard(c, i, mode)).join("");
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
  const vcls = VERDICT_CLASS[c.verdict] || "WAIT";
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
  const odds = oddsHtml(c.odds, i);
  return `<article class="card scan-card">
    <div class="scan-top">
      <div class="rank">#${i + 1}</div>
      <div class="scan-id">
        <div class="q-name">${esc(c.symbol)} <span class="mono scan-px">${fx(c.price)}</span></div>
        <div class="q-sub small">${sub}</div>
      </div>
      ${odds.badge || `<div class="score ${scoreClass(c.score)}" title="Setup score out of 100"><b>${c.score}</b><span>${esc(c.grade)}</span></div>`}
    </div>
    ${odds.line}
    <div class="scan-dir"><span class="dir ${vcls}">${esc(c.verdict)}</span>${c.pattern ? `<span class="pill bull">${esc(c.pattern)} breakout</span>` : ""}
      <span class="small muted">Hold: ${esc(c.hold)} · setup score ${c.score}/100</span></div>
    ${c.condition ? `<p class="why small">${esc(c.condition)}.</p>` : ""}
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
  if (ch) scan.charts.push(ch);
}

function openFromScan(sym) {
  clearScanCharts();
  $("#scanView").hidden = true;
  if (state.mode === "trade") loadTrade(sym);
  else analyzeTicker(sym);
}

function scanSummaryLine(c) {
  const p = c.plan || {};
  const o = c.odds || {};
  const odds = o.n >= 30 ? ` Historical odds for this plan on this chart (${o.n} similar past setups): ${o.p_profit}% ended in profit, ${o.p_tp1}% hit TP1, ${o.p_tp2}% TP2, ${o.p_stop}% stopped, average ${o.exp_r}R.` : "";
  const terms = c.terms ? ` Framework verdicts: ${Object.entries(c.terms).map(([k, v]) => `${TERM_NAME[k]} ${v.verdict}`).join(", ")}.` : "";
  return `${c.symbol} (score ${c.score}/100, ${c.verdict}${c.condition ? `: ${c.condition}` : ""}). Plan: ${p.side} entry ${p.entry} (${p.entry_note}), ` +
    `stop ${p.stop}, TP1 ${p.tp1} (${p.rr_tp1}R), TP2 ${p.tp2} (${p.rr_tp2}R).${odds}${terms} ` +
    `For: ${(c.pros || []).join("; ") || "none"}. Against: ${(c.cons || []).join("; ") || "none"}.`;
}

function askAboutScan(i) {
  const c = scan.cards[i];
  if (!c) return;
  if (!state.ai) { toast("AI is off: pick one in AI settings (Gemini and Local are free)"); openAiSettings(); return; }
  const others = scan.cards.slice(0, 5).filter((x) => x !== c).map((x) => `${x.symbol} ${x.score}`).join(", ");
  const head = `I want to hold for ${scan.label} (${c.hold}). My scan ranked ${c.symbol} #${i + 1}. ${scanSummaryLine(c)} Other top scores: ${others}. `;
  const ask = state.mode === "trade"
    ? "Check this setup against the live data for that holding time: is it worth taking, exactly where to enter, put the stop-loss and take profit, and what would make you skip it?"
    : "Run it through my full 3-phase framework (Phase 1 quant screen and valuation safety net, Phase 2 moat, management and growth engine, " +
      "Phase 3 RVOL, 8/20 EMA alignment and timing) and answer in my required format: 1. Strategy Verdict (Definitive Buy / Conditional Buy / Sell / Avoid) " +
      "with Short-Term, Medium-Term and Long-Term lines; 2. Fundamental & Earnings Quality Audit (valuation, FCF vs net income, moat); " +
      "3. Technical & Momentum Status (RVOL, EMA alignment, safety floor); 4. Exact Actionable Trade Plan (entry zone or trigger, stop-loss, " +
      `profit targets 1 and 2, expected holding window). Focus the trade plan on my ${scan.label} hold.`;
  openFromScanThenAsk(c.symbol, head + ask);
}

async function openFromScanThenAsk(sym, text) {
  clearScanCharts();
  $("#scanView").hidden = true;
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
}
