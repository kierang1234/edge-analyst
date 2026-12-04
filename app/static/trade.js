"use strict";
// Trade (day-trading) mode: loading, rendering, broker alignment, sizing, auto-refresh.
// Relies on helpers and `state` defined in app.js (loaded after this file; called later).

const TRADE_QUICK = ["US100", "US500", "US30", "GOLD", "OIL", "EURUSD", "GBPUSD", "BTCUSD", "DE40", "UK100", "QQQ", "SPY"];
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};

async function fetchTrade(symbol, { price = null, keepSession = false, quick = false } = {}) {
  const q = new URLSearchParams({ symbol });
  if (quick && !price) q.set("quick", "1");  // chart first; the Decision Card follows
  if (price) q.set("price", price);
  else if (state.offset) q.set("offset", state.offset);
  if (keepSession && state.sessionId) q.set("session_id", state.sessionId);
  if (typeof riskParam === "function") q.set("risk", riskParam());  // Phase 5: size and limits, enforced on the server
  const r = await fetch(`/api/trade?${q}`);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || (r.status >= 500 ? `server ${r.status}` : `Couldn't load ${symbol}`));
  return body;
}

async function loadTrade(raw, { price = null, analyze = true, keepThread = false } = {}) {
  if (state.busy) return;
  const sym = raw.trim();
  $("#tickerInput").value = sym.toUpperCase();
  setBusy(true);
  toast(`Pulling live levels for ${sym.toUpperCase()}...`, 20000);
  try {
    if (!price && state.tpack && state.tpack.symbol !== sym.toUpperCase()) state.offset = null;
    const { session_id, pack } = await fetchTrade(sym, { price, quick: true });
    state.sessionId = session_id;
    state.offset = pack.broker_offset || null;
    if (!keepThread) $("#thread").innerHTML = "";
    renderTrade(pack);
    if (price) $("#brokerPrice").value = price;
    history.replaceState(null, "", `?m=trade&t=${encodeURIComponent(pack.symbol)}`);
    $("#toast").hidden = true;
    if (pack.partial) {  // the chart is up: now wait for the Decision Card, context and events
      setBusy(false);
      await refreshTrade({ followup: true });
    }
    if (state.ai && analyze) {
      setBusy(false);
      const at = pack.broker_offset ? ` My Trading 212 price is ${pack.price}.` : "";
      await sendChat(`Explain the Decision Card for ${pack.symbol}.${at}`, null);
    }
  } catch (e) {
    toast(errorText(e));
  } finally {
    setBusy(false);
  }
}

async function refreshTrade({ price = null, followup = false } = {}) {
  if (!state.tpack) return;
  try {
    const { pack } = await fetchTrade(state.tpack.symbol, { price, keepSession: true });
    state.offset = pack.broker_offset || null;
    renderTrade(pack, { keepChart: state.ttf === "TV", followup });
  } catch (e) {
    toast(errorText(e));
  }
}

// Called when Claude reads an instrument (and maybe a live price) from a screenshot
async function showTradeFor(symbol, brokerPrice) {
  try {
    const { pack } = await fetchTrade(symbol, { price: brokerPrice || null, keepSession: true });
    state.offset = pack.broker_offset || null;
    renderTrade(pack);
    $("#tickerInput").value = pack.symbol;
  } catch (e) {
    toast(errorText(e));
  }
}

function startAutoRefresh() {
  clearInterval(state.tTimer);
  state.tTimer = setInterval(() => {
    if (state.mode === "trade" && state.tpack && !state.busy && $("#scanView").hidden && document.visibilityState === "visible") refreshTrade();
  }, 60000);
}

// ---------- render ----------
function renderTrade(p, { keepChart = false, followup = false } = {}) {
  // followup: the full pack replacing a chart-first one; the side panels were already loaded for this market
  const same = followup && state.tpack && state.tpack.symbol === p.symbol;
  state.tpack = p;
  Tip.hide();
  $("#empty").hidden = true;
  $("#dash").hidden = true;
  if (!$("#scanView").hidden) { clearScanCharts(); $("#scanView").hidden = true; }
  $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  $("#tdash").hidden = false;
  if (!same) {
    loadOrderFlow("trade", p.symbol, p.price);
    startLive("trade", p.symbol);
  }
  if (!keepChart && !same) loadEventRisk($("#tEvents"), p.symbol);
  $("#tName").textContent = `${p.symbol} · ${p.name}`;
  $("#tSub").textContent = `${p.kind} · data: ${p.feed}`;
  $("#tPrice").textContent = fmtPx(p.price);
  const age = p.data_age_min;
  const a = $("#tAge");
  const dq = p.data || {};
  a.textContent = (dq.badge ? `${dq.badge} · ${p.price_source}` : `Feed ${p.price_source}, ${age < 1 ? "live" : `${Math.round(age)} min old`}`) +
    (p.broker_offset ? ` · aligned to your Trading 212 price (offset ${p.broker_offset > 0 ? "+" : ""}${fmtPx(p.broker_offset)})` : "") +
    (p.closed_through_utc ? ` · signals use bars closed by ${new Date(p.closed_through_utc).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "");
  a.className = `small ${dq.status ? freshClass(dq) : age <= 5 ? "age-ok" : age <= 20 ? "age-warn" : "age-bad"}`;
  clearTimeout(state.tStale);
  if (p.cache_age_s) {  // the server sent its last pack at once and is building a fresh one: fetch it shortly
    const m = Math.round(p.cache_age_s / 60);
    a.textContent += ` · showing the copy from ${m < 1 ? "under a minute" : `${m} min`} ago, updating…`;
    state.tStale = setTimeout(() => {
      if (state.tpack && state.tpack.symbol === p.symbol && !state.busy && state.mode === "trade") refreshTrade();
    }, 20000);
  }
  if (p.partial) {
    const d = $("#tDecision");
    d.hidden = false;
    d.innerHTML = `<div class="card-loading"><span class="spinner" aria-hidden="true"></span> Building the Decision Card (setup, levels, measured edge)… the chart and price are live already.</div>`;
  } else renderDecision("#tDecision", p.decision);
  renderClock("#tClock", p.clock);
  renderContext("#tContext", p);
  if (!same) {
    loadBigMoney();
    if (typeof loadRiskBoard === "function") loadRiskBoard();
    loadNews(p.symbol || p.ticker || "");
  }
  $("#brokerClear").hidden = !p.broker_offset;

  // plan
  const dir = $("#tDir");
  dir.textContent = p.direction === "WAIT" ? `WAIT${p.lean ? ` · ${p.lean} lean` : ""}` : p.direction;
  dir.className = `dir metric ${p.direction}`;
  $("#tDirNv")?.remove();
  if (p.direction !== "WAIT") dir.insertAdjacentHTML("afterend", `<span id="tDirNv"> ${nvTag()}</span>`);
  $("#tWhy").textContent = p.why;
  $("#tRecord")?.remove();
  const rec = p.record;
  if (rec && rec.n) {
    const since = rec.since ? new Date(rec.since * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";
    $("#tWhy").insertAdjacentHTML("afterend", `<p id="tRecord" class="small ${rec.expectancy > 0 ? "age-ok" : "age-bad"}"><b>Measured record of this plan type:</b> ` +
      `${rec.n} plans settled since ${esc(since)}, ${rec.win_rate}% won, ${rec.expectancy > 0 ? "+" : ""}${rec.expectancy}R average after estimated costs ` +
      `(${rec.total_r > 0 ? "+" : ""}${rec.total_r}R in all; forward, from the journal${rec.enough ? "" : "; under 30 is too few to judge"}). ` +
      `${rec.expectancy > 0 ? "" : "These levels have lost money so far: treat them as context, not a trade signal."}</p>`);
  }
  const pl = p.plan;
  const ifThen = (p.armed || []).map((a) => `<li><b>If</b> ${esc(a.if)} → <b>${a.side.toUpperCase()}</b> near <span class="mono">${fmtPx(a.entry)}</span>, ` +
    `stop <span class="mono down">${fmtPx(a.stop)}</span>, T1 <span class="mono up">${fmtPx(a.target_1)}</span> (${a.R_t1}R)${a.note ? ` · ${esc(a.note)}` : ""}</li>`).join("");
  $("#tAlt").innerHTML = ifThen ? `<b>Armed plans</b> <span class="small muted">(approximate levels until they trigger; paper only until measured)</span><ul class="small">${ifThen}</ul>` : "";
  if (!pl) {
    $("#tPlan").innerHTML = `<p class="muted small">No levels: the Decision Card has no setup right now. ${esc(p.why || "")}</p>`;
  } else {
    const sideWord = pl.side === "long" ? "Buy" : "Sell";
    const entryLabel = (pl.style === "breakout" ? `${sideWord} trigger` : `${sideWord} zone`) + (pl.paper_only ? " (paper)" : "");
    const entryVal = pl.style === "breakout" ? fmtPx(pl.entry) : `${fmtPx(pl.entry_zone[0])} – ${fmtPx(pl.entry_zone[1])}`;
    const cell = (id, k, v, sub, cls = "") => `<div class="lvl metric" data-m="${id}" tabindex="0"><div class="k"><i class="dot-${metricLevel(id, p)}" aria-hidden="true"></i>${k}</div><div class="v mono ${cls}">${v}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
    $("#tPlan").innerHTML =
      cell("tentry", entryLabel, entryVal, pl.setup ? esc(pl.setup) : "") +
      cell("tstop", "Stop-loss", fmtPx(pl.stop), `${distLabel(p, pl.risk_points)} risk`, "down") +
      cell("ttp1", "Take-profit 1", fmtPx(pl.tp1), `${pl.rr_tp1}R after costs · take partials`, "up") +
      cell("ttp2", "Take-profit 2", fmtPx(pl.tp2), `${pl.rr_tp2}R · runner`, "up");
  }
  updateSize();

  // bias (map day-trade fields onto the shared renderer)
  renderBias({ overall_bias: p.bias.htf_bias, overall_score: p.bias.htf_score,
    alignment: `${p.bias.alignment}. Swing trend (1H/4H/Daily, sets the trade direction): ${p.bias.htf_bias}. ` +
      `Intraday momentum (5m/15m, sets the timing): ${p.bias.ltf_bias}.` +
      ((p.bias.htf_score <= -2 && p.bias.ltf_score >= 2) ? " Right now that's a bounce inside a down-move: shorts wait for it to fail; longs are counter-trend scalps." :
       (p.bias.htf_score >= 2 && p.bias.ltf_score <= -2) ? " Right now that's a pullback inside an up-move: longs wait for it to turn back up." : "") +
      (p.chart_feed ? ` Charts: ${p.chart_feed}.` : ""),
    timeframes: p.bias.timeframes }, { overall: "#tBiasOverall", align: "#tBiasAlign", grid: "#tBiasGrid" });
  // Two views in the pill: the swing trend and today's momentum
  const pill = $("#tBiasOverall");
  pill.textContent = `Swing ${p.bias.htf_bias} · Intraday ${p.bias.ltf_bias}`;

  if (!keepChart) drawTradeChart();
  renderTradeLevels(p);
  const ctx = [
    ["Price vs VWAP", `${p.price >= p.vwap ? "Above" : "Below"} (${fmtPx(p.vwap)})`, "vwap"],
    ["ATR (15m)", fmtPx(p.atr_15m), "atr15"],
    ["ATR (daily)", fmtPx(p.atr_daily), "atrd"],
    ["Today's range vs ATR", isNum(p.day_range_vs_atr) ? `${Math.round(p.day_range_vs_atr * 100)}%` : "n/a", "rng"],
    ["US cash session", p.in_cash_session ? "Open" : "Closed", null],
  ];
  $("#tCtx").innerHTML = kv(ctx, p);
  $("#tNotes").innerHTML = (p.notes || []).map((n) => `<li>${esc(n)}</li>`).join("");
}

// FX is quoted in pips (0.0001, or 0.01 for JPY pairs); everything else in points (1.0 price move)
const pipSize = (p) => (p.kind === "fx" ? (/JPY/.test(p.symbol) ? 0.01 : 0.0001) : null);
const distLabel = (p, d) => {
  const pip = pipSize(p);
  return pip ? `${(d / pip).toFixed(1)} pips` : `${fmtPx(d)} pts`;
};

function fmtPx(x, ref = state.tpack?.price ?? x) {
  if (!isNum(x)) return "n/a";
  const a = Math.abs(ref);  // decimals follow the instrument's price, not the number itself
  const d = a < 5 ? 5 : a < 50 ? 4 : 2;
  return x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
}

function renderTradeLevels(p) {
  const rows = [];
  let placed = false;
  for (const l of p.levels) {
    if (!placed && l.price < p.price) {
      rows.push(`<tr class="now"><td>Current price</td><td class="num">${fmtPx(p.price)}</td><td class="num">—</td></tr>`);
      placed = true;
    }
    const cls = l.price > p.price ? "down" : "up";
    rows.push(`<tr><td>${esc(l.name)}</td><td class="num ${cls}">${fmtPx(l.price)}</td><td class="num">${l.dist_atr15 > 0 ? "+" : ""}${num(l.dist_atr15, 1)}</td></tr>`);
  }
  if (!placed) rows.push(`<tr class="now"><td>Current price</td><td class="num">${fmtPx(p.price)}</td><td class="num">—</td></tr>`);
  $("#tLevels").innerHTML = `<thead><tr><th>Level</th><th class="num">Price</th><th class="num">ATRs away</th></tr></thead><tbody>${rows.join("")}</tbody>`;
}

function updateSize() {
  const p = state.tpack;
  const out = $("#tSize");
  if (!p) return;
  const acct = parseFloat(($("#acct").value || "").replace(/,/g, ""));
  const pct = parseFloat($("#riskPct").value || "1");
  const cur = $("#cur").value;
  store.set("qs_acct", $("#acct").value);
  store.set("qs_risk", $("#riskPct").value);
  store.set("qs_cur", cur);
  if (!isNum(acct) || !isNum(pct) || acct <= 0 || pct <= 0) { out.innerHTML = ""; return; }
  if (!p.plan || !p.plan.risk_points) { out.innerHTML = `<span class="muted small">No levels to size: the Decision Card has no setup.</span>`; return; }
  const risk = (acct * pct) / 100;
  const qty = risk / p.plan.risk_points;  // units of the instrument: P/L per 1.0 price move
  const pip = pipSize(p);
  const qtyTxt = qty >= 100 ? Math.round(qty).toLocaleString() : qty.toFixed(qty < 1 ? 3 : 2);
  const per = pip ? `${cur}${(qty * pip).toFixed(2)} per pip` : `${cur}${qty < 1 ? qty.toFixed(3) : qty.toFixed(2)} per point`;
  out.innerHTML = `Risking <b>${cur}${risk.toFixed(2)}</b> with a ${distLabel(p, p.plan.risk_points)} stop: ` +
    `quantity ≈ <b class="mono">${qtyTxt} units</b> (${per}). ` +
    `At TP1 that's about <span class="up">+${cur}${(qty * Math.abs(p.plan.tp1 - p.plan.entry)).toFixed(2)}</span>. ` +
    `<span class="muted small">Before currency conversion; check the instrument's quantity rules in Trading 212.</span>`;
}

function drawTradeChart() {
  const el = $("#tchart");
  if (state.tchart) { state.tchart.remove(); state.tchart = null; }
  $("#tLegend").hidden = state.ttf === "TV";
  if (state.ttf === "TV") { drawTradingView(el); return; }
  const p = state.tpack;
  const data = p?.series?.[state.ttf] || [];
  const pl = p.plan;
  // the engine's levels (the call) when the card has them; the older plan's otherwise
  const dc = p.decision || {};
  const lv = pl ? { entry: pl.entry, stop: pl.stop, tp1: pl.tp1, tp2: pl.tp2, tag: pl.paper_only ? " (paper)" : "" } : {};
  const lines = [
    { price: p.vwap, color: cssVar("--e50"), title: "VWAP", style: 0 },
    { price: lv.entry, color: cssVar("--accent"), title: `Entry${lv.tag}`, style: 2 },
    { price: lv.stop, color: cssVar("--bear"), title: "Stop", style: 2 },
    { price: lv.tp1, color: cssVar("--bull"), title: "T1", style: 2 },
    { price: lv.tp2, color: cssVar("--bull"), title: "T2", style: 2 },
  ].filter((x) => isNum(x.price));
  state.tchart = candleChart(el, data, { intraday: state.ttf !== "1D", lines, ema50: false, visible: 160, smc: true });
  renderSmcContext("#tSmcCtx", state.tchart?._zones, p.price);
}

let tvLoading = null;
function drawTradingView(el) {
  el.innerHTML = `<div id="tvw" class="tv-wrap"></div>`;
  const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const make = () => new window.TradingView.widget({
    container_id: "tvw", symbol: state.tpack.tv_symbol, interval: "15", autosize: true,
    theme: dark ? "dark" : "light", style: "1", timezone: "Etc/UTC", allow_symbol_change: true,
    hide_side_toolbar: false, withdateranges: true, studies: ["VWAP@tv-basicstudies"],
  });
  if (window.TradingView) { make(); return; }
  tvLoading = tvLoading || new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = "https://s3.tradingview.com/tv.js";
    s.onload = res;
    s.onerror = rej;
    document.head.appendChild(s);
  });
  tvLoading.then(make).catch(() => { el.innerHTML = `<p class="muted">Couldn't load TradingView. Check your connection.</p>`; });
}

function initTrade() {
  document.querySelectorAll("#ttfTabs button").forEach((b) => b.addEventListener("click", () => {
    state.ttf = b.dataset.tf;
    document.querySelectorAll("#ttfTabs button").forEach((x) => x.classList.toggle("on", x === b));
    drawTradeChart();
  }));
  $("#brokerForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const v = parseFloat(($("#brokerPrice").value || "").replace(/,/g, ""));
    if (!isNum(v) || v <= 0) { toast("Enter your Trading 212 price as a number"); return; }
    await refreshTrade({ price: v });
    toast(`Levels aligned to ${fmtPx(v)}`);
  });
  $("#brokerClear").addEventListener("click", async () => {
    state.offset = null;
    $("#brokerPrice").value = "";
    await refreshTrade();
  });
  $("#tRefresh").addEventListener("click", () => refreshTrade());
  $("#acct").value = store.get("qs_acct") || "";
  $("#riskPct").value = store.get("qs_risk") || "1";
  $("#cur").value = store.get("qs_cur") || "£";
  ["#acct", "#riskPct", "#cur"].forEach((id) => $(id).addEventListener("input", updateSize));
  startAutoRefresh();
}

// Big money panel (research/institutional-methods.md): free readings, each with its test label; context only
async function loadBigMoney() {
  const el = $("#tBigMoney");
  if (!el || el.dataset.loaded === "1") return;
  try {
    const r = await fetch("/api/bigmoney");
    const d = await r.json();
    if (!d.ok) { el.innerHTML = `<p class="small muted">${esc(d.note || "Unavailable")}</p>`; return; }
    el.dataset.loaded = "1";
    $("#tBigAsOf").textContent = `daily closes to ${d.as_of}`;
    const dot = (x) => (x.lean === 1 ? "good" : x.lean === -1 ? "bad" : "ok");
    el.innerHTML = `<p class="small"><b>${esc(d.line)}</b></p>
      <ul class="of-reads">${d.rows.map((x) => `<li title="${esc(x.label)}"><i class="dot-${dot(x)}" aria-hidden="true"></i>${esc(x.name)}: ${esc(x.value)}, ${esc(x.reading)} <small class="muted">(${esc(x.label)})</small></li>`).join("")}</ul>
      <p class="small muted">${esc(d.note)}</p>`;
  } catch (e) { el.innerHTML = ""; }
}

// Early news (quantscreen/news): this market's items plus macro releases, with the price reaction since first seen
async function loadNews(market) {
  const el = $("#tNews");
  if (!el) return;
  try {
    const r = await fetch(`/api/news?market=${encodeURIComponent(market)}&limit=15`);
    const d = await r.json();
    if (!d.ok || !d.items.length) { el.innerHTML = `<p class="small muted">${esc(d.note || "No recent items for this market.")}</p>`; return; }
    const rx = (x) => ["5m", "15m", "1h", "close"].filter((k) => isNum(x[k])).map((k) => `${k} ${x[k] > 0 ? "+" : ""}${num(x[k], 2)}%`).join(" · ");
    el.innerHTML = `<ul class="bullets small">${d.items.map((n) => `<li><b>${esc(n.category)}</b> <span class="muted">${esc(n.impact)} · ${esc(n.source)} · `
      + `${new Date(n.first_seen_utc * 1000).toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</span><br>`
      + `<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>`
      + (rx(n.reaction || {}) ? `<br><span class="muted">${esc(n.reaction.symbol || "")} since first seen: ${esc(rx(n.reaction))}</span>` : "")
      + ` <span class="muted">(${esc(n.sentiment)} by keywords, untested)</span></li>`).join("")}</ul><p class="small muted">${esc(d.note)}</p>${driftLine(d.drift)}`;
  } catch (e) { el.innerHTML = ""; }
}

function driftLine(dr) {
  if (!dr) return "";
  const h = (x, name) => (x ? `${name}: ${x.trades} trades, won ${x.won_pct}%, ${x.avg_r > 0 ? "+" : ""}${num(x.avg_r, 3)}R` : `${name}: no trades yet`);
  return `<p class="small"><b>News drift test</b> (virtual, from ${esc(dr.start)}): ${esc(h(dr.H1_drift, "drift"))} · ${esc(h(dr.H2_fade, "fade"))}. <span class="muted">${esc(dr.note)}</span></p>`;
}
