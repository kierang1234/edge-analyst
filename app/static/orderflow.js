"use strict";
// Order flow visualiser: candles with estimated buy-minus-sell volume (delta) per bar, cumulative
// delta, a volume profile (POC / value area) and large prints, for the stock or market on screen.
// One card in each dashboard (data-of="invest" / "trade"). Relies on helpers in app.js / trade.js.

const oflow = { invest: { range: "today", chart: null, key: null, seq: 0 }, trade: { range: "today", chart: null, key: null, seq: 0 } };

function ofCard(mode) { return document.querySelector(`[data-of="${mode}"]`); }

function compactVol(x) {
  const a = Math.abs(x);
  return a >= 1e9 ? `${(x / 1e9).toFixed(1)}B` : a >= 1e6 ? `${(x / 1e6).toFixed(1)}M` : a >= 1e3 ? `${(x / 1e3).toFixed(0)}K` : `${Math.round(x)}`;
}

// symbol: ticker or market; price: the price the dashboard shows (futures feeds are shifted onto it)
async function loadOrderFlow(mode, symbol, price = null) {
  const card = ofCard(mode);
  if (!card || !symbol) return;
  const st = oflow[mode];
  const key = `${symbol}|${st.range}`;
  const seq = ++st.seq;
  if (st.key !== key) card.querySelector(".of-body").innerHTML = `<p class="muted small">Loading order flow...</p>`;
  const q = new URLSearchParams({ symbol, mode, range: st.range });
  if (price) q.set("price", price);
  try {
    const r = await fetch(`/api/orderflow?${q}`);
    const d = await r.json().catch(() => ({}));
    if (seq !== st.seq) return;  // a newer request (other symbol or range) has started
    if (!r.ok) throw new Error(d.detail || "Order flow unavailable");
    st.key = key;
    renderOrderFlow(mode, d);
  } catch (e) {
    if (seq !== st.seq) return;
    st.key = null;
    if (st.chart) { st.chart.remove(); st.chart = null; }
    card.querySelector(".of-body").innerHTML = `<p class="muted small">${esc(friendlyErr(e))}</p>`;
  }
}

function renderOrderFlow(mode, d) {
  const card = ofCard(mode), st = oflow[mode];
  const pf = d.profile || {};
  const dp = d.price < 5 ? 5 : d.price < 50 ? 4 : 2;
  const fp = (x) => (isNum(x) ? num(x, dp) : "n/a");
  const sell = 100 - d.buy_pct;
  const reads = (d.reads || []).map((x) => `<li class="r-${x.level}"><i class="dot-${x.level}" aria-hidden="true"></i>${esc(x.text)}</li>`).join("");
  const prints = (d.large_prints || []).map((p) =>
    `<tr><td>${new Date(p.t * 1000).toLocaleString([], d.range === "today" ? { hour: "2-digit", minute: "2-digit" } : { weekday: "short", hour: "2-digit", minute: "2-digit" })}</td><td class="num">${fp(p.price)}</td><td class="num">${d.proxy ? "n/a" : compactVol(p.volume)}</td>` +
    `<td class="${p.side === "buy" ? "up" : p.side === "sell" ? "down" : ""}">${p.side === "mixed" ? "Mixed" : p.side === "buy" ? "Buy" : "Sell"} (${p.buy_pct}% buy)</td></tr>`).join("");
  card.querySelector(".of-body").innerHTML = `
    <div class="of-stats">
      <div class="of-split" title="Estimated share of volume bought vs sold">
        <div class="of-bar"><i class="b" style="width:${d.buy_pct}%"></i><i class="s" style="width:${sell}%"></i></div>
        <div class="of-split-l small"><span class="up">Buy ${num(d.buy_pct, 0)}%</span><span class="down">Sell ${num(sell, 0)}%</span></div>
      </div>
      <div class="kv-mini"><span class="small muted">Net delta</span><b class="mono ${d.net_delta >= 0 ? "up" : "down"}">${d.net_delta >= 0 ? "+" : ""}${d.proxy ? num(d.net_delta / 1000, 1) : compactVol(d.net_delta)}</b></div>
      <div class="kv-mini"><span class="small muted">Latest flow</span><b class="mono ${d.tail_delta_pct >= 0 ? "up" : "down"}">${pct(d.tail_delta_pct, 0)}</b></div>
      <div class="kv-mini"><span class="small muted">POC</span><b class="mono">${fp(pf.poc)}</b></div>
      <div class="kv-mini"><span class="small muted">Value area</span><b class="mono">${fp(pf.val)} – ${fp(pf.vah)}</b></div>
    </div>
    <div class="of-wrap">
      <div class="of-chart"></div>
      <div class="of-profile" aria-label="Volume profile"></div>
    </div>
    <div class="legend small"><span class="lof-b">Buy delta</span><span class="lof-s">Sell delta</span><span class="lof-c">Cumulative delta</span><span class="lof-poc">POC</span><span class="lof-va">Value area</span></div>
    <ul class="of-reads">${reads}</ul>
    ${prints ? `<div class="sub-h">Large prints (5x a normal bar's volume, your local time)</div><div class="table-wrap"><table><thead><tr><th>Time</th><th class="num">Price</th><th class="num">Volume</th><th>Side</th></tr></thead><tbody>${prints}</tbody></table></div>` : ""}
    <p class="muted small">${esc(d.interval)} bars, ${esc(d.from)} to ${esc(d.to)} New York time · feed ${esc(d.feed)}${d.shift ? ` shifted ${d.shift > 0 ? "+" : ""}${d.shift} to the price shown` : ""}. ${esc(d.method)}</p>`;
  drawOrderFlowChart(mode, card.querySelector(".of-chart"), d);
  drawProfile(card.querySelector(".of-profile"), d, fp);
}

function drawOrderFlowChart(mode, el, d) {
  const st = oflow[mode];
  if (st.chart) { st.chart.remove(); st.chart = null; }
  const bars = d.bars || [];
  if (!bars.length || !window.LightweightCharts) { el.innerHTML = `<p class="muted">No bars.</p>`; return; }
  const text = cssVar("--muted"), grid = cssVar("--border"), bull = cssVar("--bull"), bear = cssVar("--bear");
  const chart = LightweightCharts.createChart(el, {
    autoSize: true,
    layout: { background: { type: "solid", color: "transparent" }, textColor: text, fontFamily: "JetBrains Mono, ui-monospace, Menlo, monospace" },
    grid: { vertLines: { color: grid }, horzLines: { color: grid } },
    rightPriceScale: { borderColor: grid, scaleMargins: { top: 0.04, bottom: 0.42 } },
    timeScale: { borderColor: grid, timeVisible: true, secondsVisible: false },
    localization: { timeFormatter: (t) => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) },
    crosshair: { mode: 0 },
    handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: true },
  });
  const candles = chart.addCandlestickSeries({ upColor: bull, downColor: bear, borderVisible: false, wickUpColor: bull, wickDownColor: bear,
    priceFormat: { type: "price", precision: d.price < 5 ? 5 : 2, minMove: d.price < 5 ? 0.00001 : 0.01 } });
  candles.setData(bars.map((b) => ({ time: b.t, open: b.o, high: b.h, low: b.l, close: b.c })));
  const pf = d.profile || {};
  if (isNum(pf.poc)) candles.createPriceLine({ price: pf.poc, color: cssVar("--accent"), lineWidth: 2, lineStyle: 0, title: "POC" });
  if (isNum(pf.vah)) candles.createPriceLine({ price: pf.vah, color: cssVar("--neutral"), lineWidth: 1, lineStyle: 2, title: "VAH" });
  if (isNum(pf.val)) candles.createPriceLine({ price: pf.val, color: cssVar("--neutral"), lineWidth: 1, lineStyle: 2, title: "VAL" });
  // Per-bar delta (buy minus sell) below the candles, cumulative delta under that
  const delta = chart.addHistogramSeries({ priceScaleId: "delta", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
  chart.priceScale("delta").applyOptions({ scaleMargins: { top: 0.62, bottom: 0.2 } });
  // Clip the few giant bars (the open, news spikes) so the rest of the delta stays readable
  const mags = bars.map((b) => Math.abs(b.buy - b.sell)).sort((a, b) => a - b);
  const cap = mags[Math.floor(mags.length * 0.97)] || Infinity;
  delta.setData(bars.map((b) => {
    const v = b.buy - b.sell;
    return { time: b.t, value: Math.max(-cap, Math.min(cap, v)), color: v >= 0 ? `${bull}cc` : `${bear}cc` };
  }));
  const cum = chart.addLineSeries({ priceScaleId: "cum", color: cssVar("--e21"), lineWidth: 2, priceFormat: { type: "volume" },
    lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
  chart.priceScale("cum").applyOptions({ scaleMargins: { top: 0.83, bottom: 0.02 } });
  cum.setData(bars.map((b) => ({ time: b.t, value: b.cum })));
  chart.timeScale().fitContent();
  st.chart = chart;
}

// Volume profile: one row per price level, buy (green) and sell (red) stacked, POC and value area marked
function drawProfile(el, d, fp) {
  const pf = d.profile || {};
  const lv = (pf.levels || []).slice().reverse();  // highest price at the top
  const pocI = lv.findIndex((x) => Math.abs(x.price - pf.poc) <= (pf.step || 0) / 2 + 1e-12);
  if (!lv.length) { el.innerHTML = ""; return; }
  const max = Math.max(...lv.map((x) => x.buy + x.sell)) || 1;
  const half = (pf.step || 0) / 2;
  el.innerHTML = `<div class="of-prof-h small muted">Volume at price</div>` + lv.map((x, i) => {
    const poc = Math.abs(x.price - pf.poc) <= half + 1e-12;
    const inVa = x.price >= pf.val && x.price <= pf.vah;
    const w = ((x.buy + x.sell) / max) * 100, bw = (x.buy / (x.buy + x.sell || 1)) * w;
    const label = poc || (i % 5 === 0 && Math.abs(i - pocI) > 2) ? `<span class="pl mono">${fp(x.price)}</span>` : "";
    return `<div class="pr${poc ? " poc" : ""}${inVa ? " va" : ""}" title="${fp(x.price)}: ${compactVol(x.buy)} buy / ${compactVol(x.sell)} sell">` +
      `<i class="b" style="width:${bw}%"></i><i class="s" style="width:${w - bw}%"></i>${label}</div>`;
  }).join("");
}

function initOrderFlow() {
  for (const mode of ["invest", "trade"]) {
    const card = ofCard(mode);
    card?.querySelectorAll("[data-r]").forEach((b) => b.addEventListener("click", () => {
      oflow[mode].range = b.dataset.r;
      card.querySelectorAll("[data-r]").forEach((x) => x.classList.toggle("on", x === b));
      if (mode === "trade" && state.tpack) loadOrderFlow("trade", state.tpack.symbol, state.tpack.price);
      if (mode === "invest" && state.pack) loadOrderFlow("invest", state.pack.ticker);
    }));
  }
}
