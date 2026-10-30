"use strict";
// Scan: rank every market (Trade) or stock (Invest) by today's setup score, best first,
// with the reasons and a chart marked with entry / stop / take-profits for each.
// Relies on helpers and `state` from app.js / trade.js.

const scan = { cards: [], charts: [], observer: null, running: false };

const SCAN_COPY = {
  trade: { title: "Today's best day-trade setups", sub: "Indices, gold, oil, FX and crypto ranked by how much lines up right now: trend on 7 timeframes, momentum, VWAP, room left in the day's range and reward vs risk. Charts are 15-minute." },
  invest: { title: "Today's best stock setups", sub: "Liquid US stocks ranked by daily and weekly trend, the 8/20 EMA rule, breakouts, volume and money flow, and stop distance. Charts are daily. Add your own list to scan those instead." },
};

function showScanView() {
  $("#empty").hidden = true;
  $("#dash").hidden = true;
  $("#tdash").hidden = true;
  $("#scanView").hidden = false;
  const c = SCAN_COPY[state.mode];
  $("#scanTitle").textContent = c.title;
  $("#scanSub").textContent = c.sub;
  $("#scanTickers").placeholder = state.mode === "trade" ? "Optional: your own list, e.g. US100, GOLD, EURUSD" : "Optional: your own list, e.g. NVDA, AMD, TSLA";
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
  const q = new URLSearchParams({ mode: state.mode, tickers: $("#scanTickers").value.trim() });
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
    renderScan(result);
  } catch (e) {
    $("#scanList").innerHTML = `<div class="card"><p>${esc(friendlyErr(e))}</p></div>`;
  } finally {
    prog.hidden = true;
    scan.running = false;
  }
}

function scoreClass(s) { return s >= 70 ? "good" : s >= 55 ? "ok" : s >= 40 ? "meh" : "bad"; }

function renderScan({ mode, cards, failed }) {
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
  $("#scanFoot").textContent = "The score (0-100) ranks how many factors line up today. It is not a probability or a guarantee: " +
    (mode === "trade" ? "the intraday levels are mechanical and not backtested. CFDs are leveraged and most retail CFD accounts lose money."
      : "only the V6 breakout pattern has backtest results behind it. Check the full analysis (earnings quality, big money) before buying.") +
    " Not financial advice." + miss;
}

function scanCard(c, i, mode) {
  const p = c.plan || {};
  const ref = c.price;
  const fx = (x) => (mode === "trade" ? fmtPx(x, ref) : isNum(x) ? `$${num(x)}` : "n/a");
  const dir = c.direction === "WAIT" ? `WAIT · ${p.side === "short" ? "short" : "long"} trigger` : c.direction;
  const dirCls = c.direction === "WAIT" ? "WAIT" : c.direction;
  const entryLbl = mode === "trade" ? (p.style === "breakout" ? "Entry (on break)" : "Entry zone") : "Entry";
  const entryVal = mode === "trade" && p.style !== "breakout" && p.entry_zone
    ? `${fx(p.entry_zone[0])} – ${fx(p.entry_zone[1])}` : fx(p.entry);
  const sub = mode === "trade"
    ? `${esc(c.name || "")} · trend ${esc(c.htf_bias || "n/a")}, short-term ${esc(c.ltf_bias || "n/a")}`
    : `Daily ${esc(c.daily_bias || "n/a")} · weekly ${esc(c.weekly_bias || "n/a")} · volume ${num(c.rvol, 1)}x` +
      (isNum(c.change_pct) ? ` · <span class="${c.change_pct >= 0 ? "up" : "down"}">${pct(c.change_pct, 2)}</span> today` : "");
  const pros = (c.pros || []).map((t) => `<li class="pro">${esc(t)}</li>`).join("");
  const cons = (c.cons || []).map((t) => `<li class="con">${esc(t)}</li>`).join("");
  const riskTxt = mode === "trade" ? (p.risk_points ? ` · risk ${fmtPx(p.risk_points, ref)}` : "") : (isNum(p.risk_pct) ? ` · ${p.risk_pct}% risk` : "");
  return `<article class="card scan-card">
    <div class="scan-top">
      <div class="rank">#${i + 1}</div>
      <div class="scan-id">
        <div class="q-name">${esc(c.symbol)} <span class="mono scan-px">${fx(c.price)}</span></div>
        <div class="q-sub small">${sub}</div>
      </div>
      <div class="score ${scoreClass(c.score)}" title="Setup score out of 100"><b>${c.score}</b><span>${esc(c.grade)}</span></div>
    </div>
    <div class="scan-dir"><span class="dir ${dirCls}">${esc(dir)}</span>${c.pattern ? `<span class="pill bull">${esc(c.pattern)} breakout</span>` : ""}</div>
    ${c.why && mode === "trade" ? `<p class="why small">${esc(c.why)}</p>` : ""}
    <ul class="reasons">${pros}${cons}</ul>
    <div class="scan-chart" data-i="${i}"></div>
    <div class="legend small"><span class="lentry">Entry</span><span class="lstop">Stop</span><span class="ltp">TP1 / TP2</span>${mode === "trade" ? `<span class="lvw">VWAP</span>` : ""}</div>
    <div class="plan-grid scan-plan">
      <div class="lvl"><div class="k">${entryLbl}</div><div class="v mono">${entryVal}</div></div>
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
  // fit: keep the stop and both targets in view, not just the candles
  const ch = candleChart(el, c.series || [], { intraday: c.tf !== "1D", lines, ema50: c.tf === "1D",
    visible: c.tf === "1D" ? 90 : 80, fit: lines.map((l) => l.price).filter(isNum) });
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
  return `${c.symbol} (score ${c.score}/100, ${c.direction}${c.direction === "WAIT" ? ` ${p.side} trigger` : ""}): entry ${p.entry}, stop ${p.stop}, TP1 ${p.tp1}, TP2 ${p.tp2}. ` +
    `For: ${(c.pros || []).join("; ") || "none"}. Against: ${(c.cons || []).join("; ") || "none"}.`;
}

function askAboutScan(i) {
  const c = scan.cards[i];
  if (!c) return;
  if (!state.ai) { toast("AI is off: pick one in AI settings (Gemini and Local are free)"); openAiSettings(); return; }
  const others = scan.cards.slice(0, 5).filter((x) => x !== c).map((x) => `${x.symbol} ${x.score}`).join(", ");
  const text = `From my scan, ${c.symbol} ranked #${i + 1}. ${scanSummaryLine(c)} Other top scores: ${others}. ` +
    `Check this setup against the live data: is it worth taking today, where exactly would you enter, put the stop-loss and take profit, and what would make you skip it?`;
  openFromScanThenAsk(c.symbol, text);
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
