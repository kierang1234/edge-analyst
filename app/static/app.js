"use strict";

const $ = (s) => document.querySelector(s);
const state = {
  sessionId: null, pack: null, tf: "1D", chart: null, ai: false, serverAI: false, userKey: null, busy: false, attach: null,
  mode: "invest", tpack: null, ttf: "15m", tchart: null, offset: null, tTimer: null,
};
const INVEST_QUICK = ["NVDA", "AAPL", "MSFT", "AVGO", "TSLA", "SPY", "QQQ", "AMD"];
const MODE_COPY = {
  invest: { title: "Read the market like an institution.", text: "Enter a ticker or upload a chart screenshot. You get a multi-timeframe bias, earnings quality, big-money footprints and a trade plan, and you can ask follow-up questions.", ph: "Ticker, e.g. NVDA", drop: "or tap to choose a photo", chat: "Ask about this stock or chart..." },
  trade: { title: "Day-trade with a plan.", text: "Look up an index, commodity, FX pair, crypto or ETF (US100, GOLD, EURUSD, BTCUSD, QQQ), or send a Trading 212 / TradingView screenshot. You get the bias from 5-minute to monthly, key intraday levels, and entry, stop-loss and take-profit points.", ph: "Market, e.g. US100, GOLD, EURUSD", drop: "Trading 212 or TradingView screenshots work best", chat: "Ask about this trade, or send a screenshot..." },
};

// ---------- formatting ----------
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const isNum = (x) => typeof x === "number" && isFinite(x);
const num = (x, d = 2) => (isNum(x) ? x.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }) : "n/a");
const pct = (x, d = 1) => (isNum(x) ? `${x > 0 ? "+" : ""}${x.toFixed(d)}%` : "n/a");
const ratioPct = (x, d = 1) => (isNum(x) ? `${(x * 100).toFixed(d)}%` : "n/a");
const money = (x) => {
  if (!isNum(x)) return "n/a";
  const a = Math.abs(x);
  if (a >= 1e12) return `$${(x / 1e12).toFixed(2)}T`;
  if (a >= 1e9) return `$${(x / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `$${(x / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `$${(x / 1e3).toFixed(0)}K`;
  return `$${x.toFixed(0)}`;
};
const biasClass = (label) => (/bull/i.test(label || "") ? "bull" : /bear/i.test(label || "") ? "bear" : "neutral");
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

// Every BUY / SELL / LONG / SHORT the site shows is a rule-based signal, not a validated edge: no setup
// passed validation (VALIDATION.md, 5 Nov 2026). The tag says so and opens the Setups page.
const NV_TITLE = "Not validated: no setup passed the out-of-sample validation (5 Nov 2026). This is a rule-based signal, not a tested edge. Tap for Setups.";
function nvTag() {
  return `<button type="button" class="nv-tag" data-nv title="${NV_TITLE}">NOT VALIDATED</button>`;
}
document.addEventListener("click", (e) => { if (e.target.closest("[data-nv]") && typeof showSetups === "function") showSetups(); });

function toast(msg, ms = 3500) {
  const t = $("#toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), ms);
}

// ---------- init ----------
// If the site-wide access cookie expires, API calls return 401: send the user to the login screen.
// The journal's own password also answers 401: journal.js asks for it on the page, so leave those alone.
const _fetch = window.fetch.bind(window);
window.fetch = async (...args) => {
  const r = await _fetch(...args);
  const url = String(args[0]);
  if (r.status === 401 && url.startsWith("/api/") && !url.startsWith("/api/journal") && !url.startsWith("/api/push")) {
    location.href = `/login?next=${encodeURIComponent(location.pathname + location.search)}`;
  }
  return r;
};

async function init() {
  initTrade();
  initScan();
  initJournal();
  initSetups();
  initLibrary();
  initFilings();
  initSmc();
  initLive();
  initOrderFlow();
  document.querySelectorAll(".mode button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  try {
    const s = await (await fetch("/api/status")).json();
    state.serverAI = !!s.ai;
  } catch { state.serverAI = false; }
  try { state.userKey = localStorage.getItem("qs_ak") || null; } catch { state.userKey = null; }
  initProviderSettings();
  refreshAi();
  const params = new URLSearchParams(location.search);
  let saved = null;
  try { saved = localStorage.getItem("qs_mode"); } catch { /* private mode */ }
  setMode(params.get("m") || saved || "invest", { load: params.get("t") });

  $("#searchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const t = $("#tickerInput").value.trim();
    if (t) (state.mode === "trade" ? loadTrade(t) : analyzeTicker(t));
  });
  for (const id of ["#chartUpload", "#dropInput"]) {
    $(id).addEventListener("change", (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (f) startChartSession(f);
    });
  }
  const dz = $("#dropzone");
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("over"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("over"));
  dz.addEventListener("drop", (e) => {
    e.preventDefault();
    dz.classList.remove("over");
    const f = e.dataTransfer.files[0];
    if (f) startChartSession(f);
  });
  $("#attachInput").addEventListener("change", (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (f) setAttach(f);
  });
  const ta = $("#msgInput");
  ta.addEventListener("input", () => { ta.style.height = "auto"; ta.style.height = `${Math.min(ta.scrollHeight, 140)}px`; });
  ta.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
  });
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = ta.value.trim();
    if (!text && !state.attach) return;
    const file = state.attach;
    ta.value = "";
    ta.style.height = "auto";
    setAttach(null);
    if (file && !state.ai) { readScreenshotOnDevice(file); return; }  // no key: read it on-device instead
    sendChat(text || "Analyze this chart.", file);
  });
  document.querySelectorAll("#tfTabs button").forEach((b) => b.addEventListener("click", () => {
    state.tf = b.dataset.tf;
    document.querySelectorAll("#tfTabs button").forEach((x) => x.classList.toggle("on", x === b));
    drawChart();
  }));
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (state.pack) drawChart();
    if (state.tpack) drawTradeChart();
  });
  Tip.bind(document.body);
  initClaudeHandoff();
  if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(() => {});
}

// ---------- AI provider (Claude / Gemini / Local / off) ----------
function refreshAi() {
  state.ai = providerReady();
  const pill = $("#aiStatus");
  pill.textContent = state.ai ? `AI: ${PROVIDER_LABEL[state.provider]}` : "AI off";
  pill.className = `ai-status ${state.ai ? "on" : "off"}`;
  pill.title = "AI settings";
  $("#msgInput").placeholder = state.desk ? "Ask the research desk" : state.ai ? MODE_COPY[state.mode].chat : "AI is off: tap AI at the top to pick one";
}

function openAiSettings() { openProviderSettings(); }

// ---------- mode ----------
function setMode(mode, { load = null, keepThread = false } = {}) {
  mode = mode === "trade" ? "trade" : "invest";
  const changed = mode !== state.mode;
  state.mode = mode;
  try { localStorage.setItem("qs_mode", mode); } catch { /* private mode */ }
  document.querySelectorAll(".mode button").forEach((b) => {
    const on = b.dataset.mode === mode;
    b.classList.toggle("on", on);
    b.setAttribute("aria-selected", on);
  });
  const c = MODE_COPY[mode];
  $("#emptyTitle").textContent = c.title;
  $("#emptyText").textContent = c.text;
  $("#tickerInput").placeholder = c.ph;
  $("#dropHint").textContent = c.drop;
  if (state.serverAI !== undefined) refreshAi();
  const qp = $("#quickPicks");
  qp.innerHTML = "";
  (mode === "trade" ? TRADE_QUICK : INVEST_QUICK).forEach((t) => {
    const b = document.createElement("button");
    b.className = "chip";
    b.type = "button";
    b.textContent = t;
    b.onclick = () => (state.mode === "trade" ? loadTrade(t) : analyzeTicker(t));
    qp.appendChild(b);
  });
  if ((changed || load) && !keepThread) {
    Tip.hide();
    state.sessionId = null;
    $("#thread").innerHTML = "";
    $("#tickerInput").value = "";
    $("#dash").hidden = true;
    $("#tdash").hidden = true;
    $("#scanView").hidden = true; $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
    clearScanCharts();
    stopLive();
    if (typeof stopScanLive === "function") stopScanLive();
    $("#empty").hidden = false;
    history.replaceState(null, "", mode === "trade" ? "?m=trade" : "/");
  }
  if (load) (mode === "trade" ? loadTrade(load) : analyzeTicker(load));
}

// ---------- ticker flow ----------
async function loadPack(ticker) {
  const r = await fetch(`/api/analyze?ticker=${encodeURIComponent(ticker)}`);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || (r.status >= 500 ? `server ${r.status}` : `Couldn't load ${ticker}`));
  return body;
}

async function analyzeTicker(raw, { keepThread = false } = {}) {
  if (state.busy) return;
  const t = raw.trim().toUpperCase().replace(/^\$/, "");
  $("#tickerInput").value = t;
  setBusy(true);
  toast(`Pulling live data for ${t}...`, 20000);
  try {
    const { session_id, pack } = await loadPack(t);
    state.sessionId = session_id;
    if (!keepThread) $("#thread").innerHTML = "";
    renderPack(pack);
    history.replaceState(null, "", `?t=${encodeURIComponent(t)}`);
    $("#toast").hidden = true;
    if (state.ai && !keepThread) {
      setBusy(false);
      await sendChat(`Explain the Decision Card for ${t}, with the research behind it.`, null);
    }
  } catch (e) {
    // an index, commodity or FX pair typed in Invest mode: open it where it works instead of stopping at an error
    if (/Switch to Trade mode/.test(e.message)) { setTimeout(() => setMode("trade", { load: t }), 0); toast(`${t} is a market: opening it in Trade mode.`); }
    else toast(errorText(e));
  } finally {
    setBusy(false);
  }
}

async function startChartSession(file) {
  if (state.ai && state.provider !== "claude") {  // Gemini / local model: they identify the market first
    $("#thread").innerHTML = "";
    $("#dash").hidden = true;
    $("#tdash").hidden = true;
    $("#empty").hidden = true;
    state.pack = null;
    state.tpack = null;
    state.offset = null;
    const ask = state.mode === "trade"
      ? "Read this chart screenshot and give me the bias on every timeframe and a trade plan with entry, stop-loss and take-profits."
      : "Analyze this chart screenshot: read the trend, levels, patterns and volume, then give the verdict and a trade plan.";
    await clientChat(ask, file);
    return;
  }
  if (!state.ai) {  // no key: read the screenshot's text on-device instead
    $("#thread").innerHTML = "";
    $("#empty").hidden = true;
    await readScreenshotOnDevice(file);
    return;
  }
  $("#thread").innerHTML = "";
  $("#dash").hidden = true;
  $("#tdash").hidden = true;
  $("#empty").hidden = true;
  state.pack = null;
  state.tpack = null;
  state.offset = null;
  state.sessionId = null;
  const msg = state.mode === "trade"
    ? "Read this screenshot and pull out every data point you can (instrument, live price, bid/ask, spread, timeframe, levels, indicators, any open positions or orders). Use its live price as my current price, get the live setup, then give me the bias on every timeframe and a trade plan with entry, stop-loss and take-profits."
    : "Analyze this chart screenshot: identify the ticker and timeframe, read the trend, key levels, patterns and volume, then give the market bias and a trade plan.";
  await sendChat(msg, file);
}

function setBusy(b) {
  state.busy = b;
  document.querySelectorAll("#searchForm button, #composer .send").forEach((x) => (x.disabled = b));
}

// ---------- image prep ----------
async function prepImage(file) {
  // Downscale to <= 2000px JPEG so phone screenshots stay well under the API's 5 MB limit
  try {
    const bmp = await createImageBitmap(file);
    const scale = Math.min(1, 2000 / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * scale);
    c.height = Math.round(bmp.height * scale);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
    return await new Promise((res) => c.toBlob(res, "image/jpeg", 0.88));
  } catch {
    return file;
  }
}

function setAttach(file) {
  state.attach = file;
  const p = $("#attachPreview");
  if (!file) { p.hidden = true; p.innerHTML = ""; return; }
  const url = URL.createObjectURL(file);
  p.innerHTML = `<img src="${url}" alt="Attached chart"><span>${esc(file.name || "chart")}</span><button type="button">Remove</button>`;
  p.querySelector("button").onclick = () => setAttach(null);
  p.hidden = false;
}

// ---------- chat ----------
function addMsg(cls, html) {
  const d = document.createElement("div");
  d.className = `msg ${cls}`;
  d.innerHTML = html;
  $("#thread").appendChild(d);
  return d;
}

const renderMd = (text) => DOMPurify.sanitize(marked.parse(text, { breaks: false, gfm: true }));

async function sendChat(text, file) {
  if (!state.ai) { toast("AI is off: pick one in AI settings"); openAiSettings(); return; }
  if (state.provider === "gemini" || state.provider === "local") return clientChat(text, file);
  if (state.busy) return;
  setBusy(true);
  try {
    if (!state.sessionId) {
      state.sessionId = (await (await fetch(`/api/session?mode=${state.mode}`, { method: "POST" })).json()).session_id;
    }
    const img = file ? await prepImage(file) : null;
    const userHtml = (img ? `<img src="${URL.createObjectURL(img)}" alt="Uploaded chart">` : "") + esc(text);
    addMsg("user", userHtml);
    const ai = addMsg("ai", `<div class="status"><span class="dot"></span><span class="st">Thinking...</span></div><div class="body"></div>`);
    ai.scrollIntoView({ behavior: "smooth", block: "start" });

    const fd = new FormData();
    fd.append("session_id", state.sessionId);
    fd.append("message", text + (typeof liveSummary === "function" ? liveSummary() : ""));  // what the screen shows right now
    if (img) fd.append("image", img, "chart.jpg");
    const headers = state.userKey ? { "X-Anthropic-Key": state.userKey } : {};
    const r = await fetch("/api/chat", { method: "POST", body: fd, headers });
    if (!r.ok) {
      const b = await r.json().catch(() => ({}));
      throw new Error(b.detail || `Request failed (${r.status})`);
    }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "", acc = "", pending = false;
    const body = ai.querySelector(".body");
    const flush = () => { body.innerHTML = renderMd(acc); pending = false; };
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const line = buf.slice(0, i).replace(/^data: /, "");
        buf = buf.slice(i + 2);
        let ev;
        try { ev = JSON.parse(line); } catch { continue; }
        if (ev.type === "text") {
          acc += ev.text;
          if (!pending) { pending = true; requestAnimationFrame(flush); }
          ai.querySelector(".st") && (ai.querySelector(".st").textContent = "Writing...");
        } else if (ev.type === "status") {
          const st = ai.querySelector(".st");
          if (st) st.textContent = ev.text;
        } else if (ev.type === "trade") {
          if (!state.tpack || state.tpack.symbol !== ev.symbol || ev.broker_price) showTradeFor(ev.symbol, ev.broker_price);
        } else if (ev.type === "ticker") {
          if (!state.pack || state.pack.ticker !== ev.ticker) showDashboardFor(ev.ticker);
        } else if (ev.type === "error") {
          addMsg("err", esc(ev.text));
        } else if (ev.type === "cost") {
          ai.dataset.cost = isNum(ev.usd) ? `about $${ev.usd.toFixed(3)}${ev.partial ? "+" : ""}` : "cost unknown";
          ai.dataset.prompt = (ev.prompt_version || "").split(" (")[0];
        }
      }
    }
    flush();
    markSecondOpinion(body);
    if (ai.dataset.cost) ai.insertAdjacentHTML("beforeend", `<div class="small muted">${esc(ai.dataset.cost)} · prompt ${esc(ai.dataset.prompt || "")} · explains the engine's card; it doesn't make the call</div>`);
    ai.querySelector(".status")?.remove();
    if (!acc.trim()) ai.remove();
  } catch (e) {
    addMsg("err", esc(e.message));
  } finally {
    setBusy(false);
  }
}

async function showDashboardFor(ticker) {
  try {
    const { pack } = await loadPack(ticker);  // keep the current chat session
    renderPack(pack);
    $("#tickerInput").value = ticker;
  } catch (e) {
    toast(e.message);
  }
}

// ---------- dashboard ----------
function renderPack(p) {
  if ($("#qFresh")) { $("#qFresh").textContent = p.data?.badge || ""; $("#qFresh").className = `small ${freshClass(p.data)}`; }
  renderDecision("#qDecision", p.decision);
  renderClock("#qClock", p.clock);
  renderContext("#qContext", p);
  state.pack = p;
  Tip.hide();
  $("#tdash").hidden = true;
  $("#empty").hidden = true;
  if (!$("#scanView").hidden) { clearScanCharts(); $("#scanView").hidden = true; }
  $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  $("#dash").hidden = false;
  loadOrderFlow("invest", p.ticker);
  startLive("invest", p.ticker);
  loadEventRisk($("#qEvents"), p.ticker);
  const q = p.quote || {};
  $("#qName").textContent = p.name && p.name !== p.ticker ? `${p.ticker} · ${p.name}` : p.ticker;
  $("#qSub").textContent = [p.sector, p.industry, q.market_cap ? `Mkt cap ${money(q.market_cap)}` : null].filter(Boolean).join(" · ");
  $("#qPrice").textContent = isNum(q.price) ? `$${num(q.price)}` : "";
  const chg = isNum(q.price) && isNum(q.prev_close) ? (q.price / q.prev_close - 1) * 100 : null;
  const qc = $("#qChg");
  qc.textContent = chg === null ? "" : pct(chg, 2);
  qc.className = `mono ${chg > 0 ? "up" : chg < 0 ? "down" : ""}`;

  renderBias(p.bias || {});
  drawChart();
  renderLevels(p.levels);
  renderMomentum(p);
  renderBigMoney(p.big_money || {});
  renderFundamentals(p.fundamentals || {});
}

function renderBias(b, ids = { overall: "#biasOverall", align: "#biasAlign", grid: "#biasGrid" }) {
  const o = $(ids.overall);
  o.textContent = b.overall_bias ? `${b.overall_bias} (${b.overall_score > 0 ? "+" : ""}${b.overall_score})` : "n/a";
  o.className = `pill metric ${biasClass(b.overall_bias)}`;
  $(ids.align).textContent = (b.alignment || b.error || "") +
    " Tested on 12 markets and 20 stocks: the weekly reading predicted the next 1-3 months modestly; 5m-4H readings did not predict direction on their own, so use them for timing.";
  $(ids.grid).innerHTML = (b.timeframes || []).map((f) => {
    if (f.error) return `<div class="tf"><div class="tf-name">${esc(f.timeframe)}</div><div class="muted small">${esc(f.error)}</div></div>`;
    const w = Math.min(50, (Math.abs(f.score) / 7) * 50);
    const color = f.score > 0 ? "var(--bull)" : f.score < 0 ? "var(--bear)" : "var(--muted)";
    const pos = f.score >= 0 ? `left:50%;width:${w}%` : `right:50%;width:${w}%`;
    return `<div class="tf metric" data-m="bias" data-tf="${esc(f.timeframe)}" tabindex="0">
      <div class="tf-h"><span class="tf-name">${esc(f.timeframe)}</span><span class="tf-label" style="color:${color}">${esc(f.bias)}</span></div>
      <div class="meter" role="img" aria-label="Score ${f.score} of 7"><i style="${pos};background:${color}"></i></div>
      <ul>${(f.reasons || []).slice(0, 4).map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      <div class="lv mono">S ${num(f.support)} · R ${num(f.resistance)}</div>
    </div>`;
  }).join("");
}

function drawChart() {
  const el = $("#chart");
  if (state.chart) { state.chart.remove(); state.chart = null; }
  const data = state.pack?.series?.[state.tf] || [];
  const lv = state.pack?.levels;
  const lines = [];
  if (lv && state.tf !== "1M") {
    if (isNum(lv.stop)) lines.push({ price: lv.stop, color: cssVar("--bear"), title: "Stop", style: 2 });
    if (isNum(lv.t1)) lines.push({ price: lv.t1, color: cssVar("--bull"), title: "T1", style: 2 });
  }
  const n = { "1H": 120, "1D": 130, "1W": 120, "1M": 120 }[state.tf];
  state.chart = candleChart(el, data, { intraday: state.tf === "1H", lines, visible: n, smc: true });
  renderSmcContext("#smcCtx", state.chart?._zones, state.pack?.quote?.price ?? data[data.length - 1]?.c);
}

function candleChart(el, data, { intraday = false, lines = [], ema50 = true, visible = 130, fit = null, smc = false } = {}) {
  if (!data.length || !window.LightweightCharts) { el.innerHTML = `<p class="muted">No chart data.</p>`; return null; }
  el.innerHTML = "";
  const text = cssVar("--muted"), grid = cssVar("--border");
  const chart = LightweightCharts.createChart(el, {
    autoSize: true,
    layout: { background: { type: "solid", color: "transparent" }, textColor: text, fontFamily: "JetBrains Mono, ui-monospace, Menlo, monospace" },
    grid: { vertLines: { color: grid }, horzLines: { color: grid } },
    rightPriceScale: { borderColor: grid },
    timeScale: { borderColor: grid, timeVisible: intraday, secondsVisible: false },
    localization: { timeFormatter: (t) => new Date(t * 1000).toLocaleString([], intraday ? { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" } : { year: "numeric", month: "short", day: "numeric" }) },
    crosshair: { mode: 0 },
    // Let the mouse wheel and vertical swipes scroll the page; drag and pinch still pan/zoom the chart
    handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true },
  });
  const bull = cssVar("--bull"), bear = cssVar("--bear");
  const prec = Math.abs(data[data.length - 1].c) < 5 ? 5 : 2;
  const candles = chart.addCandlestickSeries({ upColor: bull, downColor: bear, borderVisible: false, wickUpColor: bull, wickDownColor: bear,
    priceFormat: { type: "price", precision: prec, minMove: 1 / 10 ** prec } });
  if (fit?.length) {  // widen the autoscale range to include these prices (e.g. a plan's stop and targets)
    candles.applyOptions({ autoscaleInfoProvider: (orig) => {
      const r = orig();
      if (!r) return r;
      return { ...r, priceRange: { minValue: Math.min(r.priceRange.minValue, ...fit), maxValue: Math.max(r.priceRange.maxValue, ...fit) } };
    } });
  }
  candles.setData(data.map((d) => ({ time: d.t, open: d.o, high: d.h, low: d.l, close: d.c })));
  chart._candles = candles;  // for live updates and smart-money overlays
  chart._last = { ...data[data.length - 1] };
  const line = (key, color) => {
    const s = chart.addLineSeries({ color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    s.setData(data.map((d) => ({ time: d.t, value: d[key] })));
  };
  line("e8", cssVar("--e8"));
  line("e21", cssVar("--e21"));
  if (ema50) line("e50", cssVar("--e50"));
  if (data.some((d) => d.v > 0)) {
    const vol = chart.addHistogramSeries({ priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
    vol.setData(data.map((d) => ({ time: d.t, value: d.v, color: d.c >= d.o ? `${bull}55` : `${bear}55` })));
  }
  for (const l of lines) {
    if (isNum(l.price)) candles.createPriceLine({ price: l.price, color: l.color, lineWidth: 1, lineStyle: l.style ?? 2, title: l.title });
  }
  const frame = () => chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, data.length - visible), to: data.length + 2 });
  frame();
  // A chart created before its box has a real width (hidden tab, page still laying out) keeps a tiny
  // bar spacing and shows a mostly empty chart: re-frame it when the width first settles
  if (window.ResizeObserver) {
    let w = el.clientWidth;
    const ro = new ResizeObserver(() => { if (Math.abs(el.clientWidth - w) > 40) { w = el.clientWidth; frame(); } });
    ro.observe(el);
    setTimeout(() => ro.disconnect(), 4000);
  }
  if (smc) chart._zones = applySmc(chart, data.slice(-300));
  return chart;
}

function renderLevels(lv) {
  if (!lv) { $("#levels").innerHTML = `<p class="muted">Not available.</p>`; return; }
  const cell = (k, v, cls = "", id = "") => `<div class="lvl metric" data-m="${id}" tabindex="0"><div class="k"><i class="dot-${metricLevel(id, state.pack)}" aria-hidden="true"></i>${k}</div><div class="v mono ${cls}">${v}</div></div>`;
  $("#levels").innerHTML =
    cell("Entry (last close)", isNum(lv.entry) ? `$${num(lv.entry)}` : "n/a", "", "entry") +
    cell(`Stop${isNum(lv.risk_pct) ? ` · ${lv.risk_pct}% risk` : ""}`, isNum(lv.stop) ? `$${num(lv.stop)}` : "n/a", "down", "stop") +
    cell("Target 1 (2R)", isNum(lv.t1) ? `$${num(lv.t1)}` : "n/a", "up", "t1") +
    cell("Target 2", isNum(lv.t2) ? `$${num(lv.t2)}` : "n/a", "up", "t2");
}

function kv(rows, pack = state.pack) {
  return rows.map(([k, v, id]) => {
    const lvl = id ? metricLevel(id, pack) : "";
    const attrs = id ? ` class="metric" data-m="${id}" tabindex="0"` : "";
    return `<div${attrs}><span>${id ? `<i class="dot-${lvl}" aria-hidden="true"></i>` : ""}${esc(k)}</span><span class="mono v-${lvl}">${esc(v)}</span></div>`;
  }).join("");
}

function renderMomentum(p) {
  const d = p.technicals?.daily || {};
  const o = p.technicals?.options_positioning || {};
  const e = p.technicals?.earnings_volume || {};
  const m = p.technicals?.estimate_momentum || {};
  const yes = (x) => (x === true ? "Yes" : x === false ? "No" : "n/a");
  $("#momentum").innerHTML = kv([
    ["RVOL (50d)", `${num(d.rvol50)}x${d.rvol_basis && d.rvol_basis !== "full session" ? " proj." : ""}`, "rvol"],
    ["Max RVOL 10d", `${num(d.max_rvol_last10)}x`, "rvol10"],
    ["Above 8 EMA", yes(d.above_ema8), "ema8"],
    ["Above 20 EMA", yes(d.above_ema20), "ema20"],
    ["From 52w high", pct(d.pct_from_52w_high), "hi52"],
    ["Money flow (CMF)", num(d.cmf20), "cmf"],
    ["Up/down volume", num(d.updown_vol20), "updown"],
    ["Put/call volume", num(o.put_call_volume), "pcr"],
    ["Analyst revisions 30d", isNum(m.analyst_score_30d) ? (m.analyst_score_30d > 0 ? `+${m.analyst_score_30d}` : `${m.analyst_score_30d}`) : "n/a", "revisions"],
    ["Next earnings", e.next_earnings ? e.next_earnings.slice(0, 10) : "n/a", "earnings"],
  ]);
}

function table(el, head, rows, empty) {
  const th = head.map(([h, c]) => `<th class="${c || ""}">${esc(h)}</th>`).join("");
  const body = rows.length
    ? rows.map((r) => `<tr>${r.map(([v, c]) => `<td class="${c || ""}">${v}</td>`).join("")}</tr>`).join("")
    : `<tr><td class="empty-row" colspan="${head.length}">${esc(empty)}</td></tr>`;
  el.innerHTML = `<thead><tr>${th}</tr></thead><tbody>${body}</tbody>`;
}

// Data-source errors read better as a plain sentence than a Python exception
// Phase 9 error states: say what went wrong and what to do, in plain words
function errorText(e) {
  const m = String(e?.message || e || "");
  if (/Failed to fetch|Load failed|NetworkError|server (502|503|504)/i.test(m))
    return "Can't reach Edge Analyst's server right now. On the free hosting it sleeps when idle and takes about 40 seconds to wake: try again shortly.";
  if (/returned no data|isn't a market I recognise|No price data found|doesn't look like a ticker|not found/i.test(m))
    return `No data for that symbol. Check it (e.g. US100, GOLD, NVDA); if it's right, the data source may be limiting requests: try again in a minute.`;
  if (/Too Many Requests|rate.?limit/i.test(m))
    return "The market data source is limiting requests right now. Wait a minute and try again.";
  if (/Data source error|unavailable/i.test(m))
    return `The data provider failed for this request: ${m} Try again in a minute.`;
  return m || "Something went wrong.";
}

function friendlyErr(e) {
  if (!e) return "";
  return /Too Many Requests|Rate limit|401|403/i.test(e)
    ? "Temporarily unavailable from the data source (Yahoo limits requests from cloud servers). The price-based analysis still works; try again in a few minutes."
    : `Not available: ${e}`;
}

function renderBigMoney(b) {
  const ad = b.acc_dist || {};
  const pill = $("#adPill");
  pill.textContent = ad.verdict ? `${ad.verdict} · ${ad.accumulation_days}A / ${ad.distribution_days}D` : "n/a";
  pill.className = `pill metric ${ad.verdict === "Accumulation" ? "bull" : ad.verdict === "Distribution" ? "bear" : "neutral"}`;
  $("#bmSummary").innerHTML = (b.summary || [b.error ? friendlyErr(b.error) : "No data"]).map((s) => `<li>${esc(s)}</li>`).join("");
  const readCls = (r) => (r === "Buying" ? "up" : r === "Selling" ? "down" : "");
  table($("#fpTable"), [["Date"], ["Read"], ["RVOL", "num"], ["Change", "num"], ["Close in range", "num"]],
    (b.volume_footprints || []).map((f) => [[esc(f.date)], [`<span class="${readCls(f.read)}">${esc(f.read)}</span>`],
      [`${num(f.rvol)}x`, "num"], [pct(f.change_pct, 2), "num"], [`${f.close_in_range_pct}%`, "num"]]),
    "No sessions above 2x average volume.");
  table($("#optTable"), [["Side"], ["Expiry"], ["Strike", "num"], [""], ["Volume", "num"], ["OI", "num"], ["Premium", "num"]],
    (b.big_options_trades || []).map((o) => [[`<span class="${o.side === "CALL" ? "up" : "down"}">${esc(o.side)}</span>`],
      [`${esc(o.exp)} (${o.dte}d)`], [num(o.strike), "num"], [esc(o.moneyness)], [num(o.volume, 0), "num"], [num(o.oi, 0), "num"], [money(o.premium_usd), "num"]]),
    (b.options && b.options.put_call_volume != null) ? "No unusual trades over $250K premium today." : "Options data is temporarily unavailable from the data source.");
  table($("#instTable"), [["Holder"], ["% held", "num"], ["Value", "num"], ["Change", "num"]],
    (b.top_institutions || []).map((h) => [[esc(h.holder)], [`${num(h.pct_held)}%`, "num"], [money(h.value_usd), "num"],
      [`<span class="${h.change_pct > 0 ? "up" : h.change_pct < 0 ? "down" : ""}">${pct(h.change_pct)}</span>`, "num"]]),
    b.holders_unavailable ? "Holder data is temporarily unavailable from the data source." : "No 13F data.");
  table($("#insTable"), [["Date"], ["Insider"], ["Type"], ["Value", "num"]],
    (b.insider_transactions || []).slice(0, 10).map((t) => [[esc(t.date)], [`${esc(t.insider)}<br><span class="muted small">${esc(t.role)}</span>`],
      [`<span class="${t.type === "Buy" ? "up" : t.type === "Sale" ? "down" : ""}">${esc(t.type)}</span>`], [t.value_usd ? money(t.value_usd) : "n/a", "num"]]),
    b.holders_unavailable ? "Insider data is temporarily unavailable from the data source." : "No recent insider filings.");
  const o6 = b.insider_6m;
  $("#bmNote").textContent = [o6 ? `Insiders, last 6 months: net ${num(o6.net_shares, 0)} shares.` : "", b.not_covered || ""].filter(Boolean).join(" ");
}

function renderFundamentals(f) {
  const og = f.oglove || {}, sn = f.safety_net || {}, mf = f.magic_formula || {};
  const pill = $("#ogPill");
  pill.textContent = og.verdict ? `O'Glove: ${og.verdict}` : "n/a";
  pill.className = `pill metric ${og.verdict === "PASS" ? "bull" : og.verdict === "FAIL" ? "bear" : "neutral"}`;
  $("#fundKv").innerHTML = f.error ? `<p class="muted">${esc(friendlyErr(f.error))}</p>` : kv([
    ["ROIC", ratioPct(sn.roic), "roic"],
    ["PEG", num(sn.peg_yahoo ?? sn.peg_forward), "peg"],
    ["Forward P/E", num(sn.forward_pe, 1), "fpe"],
    ["FCF yield", ratioPct(sn.fcf_yield, 2), "fcfy"],
    ["FCF / net income (3y)", num(og.fcf_to_ni_3y), "fcfni"],
    ["Accruals ratio", ratioPct(og.accruals_ratio), "accruals"],
    ["Current ratio", num(sn.current_ratio), "curr"],
    ["Net debt / FCF", num(sn.net_debt_to_fcf, 1), "ndfcf"],
    ["Earnings yield (EBIT/EV)", ratioPct(mf.earnings_yield), "ey"],
    ["Return on capital", ratioPct(mf.return_on_capital, 0), "roc"],
  ]);
  const flags = [...(og.flags || []), ...(sn.flags || [])];
  $("#flags").innerHTML = flags.map(([sev, msg]) => `<li class="${esc(sev)}"><b>${esc(sev)}</b>${esc(msg)}</li>`).join("");
}

init();

// Smart-money read under a chart
function renderSmcContext(sel, zones, price) {
  const el = $(sel);
  if (!el) return;
  const items = isNum(price) ? smcContext(zones, price) : [];
  el.innerHTML = items.length ? items.map((x) => `<li><i class="dot-${x.level}" aria-hidden="true"></i>${esc(x.text)}</li>`).join("")
    : `<li class="muted">No active order blocks, gaps or liquidity pools near the price on this timeframe.</li>`;
}


// ---------- Phase 1: freshness badge, clock and market context (shared by both dashboards) ----------
function freshClass(d) { return !d ? "age-bad" : d.status === "live" ? "age-ok" : d.status === "delayed" ? "age-warn" : "age-bad"; }

function renderClock(sel, c) {
  const el = $(sel);
  if (el) el.textContent = c ? `${c.dublin} Dublin · ${c.new_york} · US ${c.us_phase}` : "";
}

function renderContext(sel, p) {
  const el = $(sel);
  if (!el) return;
  const c = p.context || {};
  const ew = p.events_window || {};
  const lines = (c.summary || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const soon = (ew.soon || []).map((e) => `<li class="age-bad"><b>Within ${ew.soon_min} min:</b> ${esc(e.event)} (${esc(e.when_et)})</li>`).join("");
  const inWin = (ew.events || []).length
    ? `<div class="sub-h">Scheduled events inside this ${p.mode === "trade" ? "trade's window (until today's US close)" : "14-day window"}</div><ul class="bullets small">` +
      ew.events.slice(0, 6).map((e) => `<li>${esc(e.when_et)} · ${esc(e.event)}${e.symbol ? ` (${esc(e.symbol)})` : ""} <span class="muted">${esc(e.source)}</span></li>`).join("") + "</ul>"
    : `<p class="small muted">No scheduled events found inside this ${p.mode === "trade" ? "trade's window" : "window"}${ew.stale ? " (calendar data is out of date: check manually)" : ""}.</p>`;
  el.innerHTML = (soon ? `<ul class="bullets small">${soon}</ul>` : "") +
    (lines ? `<ul class="bullets small">${lines}</ul>` : `<p class="small muted">Market context unavailable right now.</p>`) + inWin +
    `<p class="muted small">${esc(c.note || "")}</p>`;
}

// Phase 8: put the AI's "AI second opinion" section in its own labelled box, so it's never read as the call
function markSecondOpinion(body) {
  const mark = [...body.querySelectorAll("strong, h2, h3, h4, p")].find((el) => /AI second opinion/i.test(el.textContent || ""));
  if (!mark) return;
  const start = mark.closest("p, h2, h3, h4") || mark;
  const box = document.createElement("div");
  box.className = "second-opinion";
  start.before(box);
  let n = start;
  while (n) {
    const next = n.nextElementSibling;
    if (n !== start && /^H[1-4]$/.test(n.tagName)) break;
    box.appendChild(n);
    n = next;
  }
}
