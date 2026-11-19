"use strict";
// Backtest library: every development-period trade the pre-registered setups took on QQQ (the US100
// proxy), winners and losers, each with its chart, the confluences present at the signal and why it
// ended as it did, plus the study of which confluences separated winners from losers. In-sample only.
// Relies on helpers from app.js (candleChart, $, esc, num, isNum, cssVar).

const lib = { data: null, chart: null, shown: 60 };
const LIB_NAME = {
  orb_15m: "Opening-range breakout · 15m", orb_1h: "Opening-range breakout · 1h", vwap_pullback_15m: "VWAP pullback · 15m",
  vwap_pullback_1h: "VWAP pullback · 1h", failed_breakout_15m: "Failed breakout · 15m", failed_breakout_1h: "Failed breakout · 1h",
  stochrsi_vol_15m: "Stoch RSI + volume · 15m", stochrsi_vol_1h: "Stoch RSI + volume · 1h",
  daily_pullback_uptrend: "Daily pullback in an uptrend", tight_base_breakout: "Tight-base breakout · daily",
};
const libName = (id) => LIB_NAME[id] || id;
const libR = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 2)}R</span>` : "–");
const libTime = (t, tf) => new Date(t * 1000).toLocaleString([], tf === "1d"
  ? { year: "numeric", month: "short", day: "numeric" } : { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

function showLibrary() {
  if (typeof stopScanLive === "function") stopScanLive();
  for (const id of ["#empty", "#dash", "#tdash", "#scanView", "#journalView", "#setupsView", "#altView", "#edgeView"]) $(id).hidden = true;
  $("#libraryView").hidden = false;
  if (!lib.data) loadLibrary();
  $("#libraryView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeLibrary() {
  closeLibDetail();
  $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

async function loadLibrary() {
  try {
    const r = await fetch("/api/library");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Library unavailable (${r.status})`);
    lib.data = d;
    const m = d.meta;
    $("#libraryIntro").innerHTML = `${m.n} trades the pre-registered setups took on <b>${esc(m.symbol)}</b>, a labelled proxy for the
      ${esc(m.proxy_for)}: <b>winners and losers</b>, so you can see what actually separated them. <b>${esc(m.sample)}</b>
      (${Object.entries(m.dates).map(([tf, [a, b]]) => `${tf} ${a} to ${b}`).join(", ")}): the later data is held out or in the forward test.
      Results use ${esc(m.costs)}. Tap a trade for its chart, confluences and why it won or lost. <span class="nv-tag">Not a trade signal</span>`;
    $("#libSetup").innerHTML = `<option value="">All setups</option>` +
      Object.keys(m.setups).map((s) => `<option value="${esc(s)}">${esc(libName(s))}</option>`).join("");
    $("#libConf").innerHTML = `<option value="">Any confluences</option>` +
      Object.entries(m.confluences).map(([k, c]) => `<option value="${esc(k)}">${esc(c.label)}</option>`).join("");
    renderLibrary();
  } catch (e) {
    $("#libraryIntro").textContent = friendlyErr(e);
  }
}

function libFiltered() {
  const s = $("#libSetup").value, o = $("#libOutcome").value, c = $("#libConf").value, sort = $("#libSort").value;
  let rows = lib.data.trades.filter((t) => (!s || t.setup === s) && (!o || (o === "win" ? t.win : !t.win)) && (!c || t.conf[c] === true));
  const by = { new: (a, b) => b.signal_time - a.signal_time, best: (a, b) => b.net_r - a.net_r, worst: (a, b) => a.net_r - b.net_r,
    conf: (a, b) => b.n_conf - a.n_conf || b.signal_time - a.signal_time };
  return rows.sort(by[sort] || by.new);
}

function renderLibrary() {
  const rows = libFiltered();
  const r = rows.map((t) => t.net_r);
  const wins = r.filter((x) => x > 0).length;
  const exp = r.length ? r.reduce((a, b) => a + b, 0) / r.length : null;
  $("#libStats").innerHTML = rows.length && $("#libOutcome").value ? `<p class="small">${rows.length} ${$("#libOutcome").value === "win" ? "winning" : "losing"} trades
    · average ${libR(exp)} <span class="muted">(showing one outcome only: clear the Outcome filter for the win rate)</span></p>`
    : rows.length ? `<p class="small">${rows.length} trades · ${num(wins / rows.length * 100, 0)}% won · average ${libR(exp)} per trade
    <span class="muted">(in-sample${rows.length < 30 ? "; under 30 trades is too few to judge" : ""})</span></p>` : `<p class="small muted">No trades match.</p>`;
  const conf = lib.data.meta.confluences;
  const shown = rows.slice(0, lib.shown);
  $("#libTrades").innerHTML = `<tr><th>Signal</th><th>Setup</th><th>Side</th><th>Entry · stop</th><th>Exit</th><th>Result</th><th>Confluences present</th><th></th></tr>` +
    shown.map((t) => `<tr><td>${libTime(t.signal_time, t.tf)}</td><td class="small">${esc(libName(t.setup))}</td>
      <td>${t.side === "long" ? "▲ long" : "▼ short"}</td><td class="small mono">${num(t.entry)} · ${num(t.stop)}</td>
      <td class="small">${esc(t.exit_reason)}</td><td>${libR(t.net_r)}</td>
      <td class="small">${Object.entries(t.conf).filter(([, v]) => v).map(([k]) => `<span class="ctag you">${esc(conf[k]?.label || k)}</span>`).join(" ") || `<span class="muted">none</span>`}</td>
      <td><button type="button" class="btn small-btn" data-lib="${esc(t.id)}">View</button></td></tr>`).join("");
  $("#libTrades").querySelectorAll("[data-lib]").forEach((b) => b.addEventListener("click", () => showLibTrade(b.dataset.lib)));
  $("#libMore").innerHTML = rows.length > lib.shown ? `Showing ${lib.shown} of ${rows.length}. <button type="button" class="linkish" id="libMoreBtn">Show more</button>` : "";
  $("#libMoreBtn")?.addEventListener("click", () => { lib.shown += 100; renderLibrary(); });
  renderLibStudy();
}

function renderLibStudy() {
  const st = lib.data.study, s = $("#libSetup").value || "all";
  const g = st[s];
  if (!g) { $("#libStudy").innerHTML = `<p class="muted">No study for this selection.</p>`; return; }
  $("#libStudy").innerHTML = `<p class="small">${s === "all" ? "All setups pooled" : esc(libName(s))}: ${g.n} trades, ${num(g.win_rate, 0)}% won,
      average ${libR(g.expectancy)}. For each confluence: how trades with it did vs trades without it.</p>
    <div class="table-wrap"><table class="jtable"><tr><th>Confluence</th><th>Trades with / without</th><th>Win % with / without</th>
      <th>Avg R with / without</th><th>Difference (95% range)</th><th></th></tr>
    ${g.rows.map((r) => `<tr${r.enough ? "" : ` class="thin"`}><td>${esc(r.label)}</td><td>${r.n_with} / ${r.n_without}</td>
      <td>${num(r.win_with, 0)}% / ${num(r.win_without, 0)}%</td><td>${libR(r.exp_with)} / ${libR(r.exp_without)}</td>
      <td>${libR(r.diff)} <span class="small muted">(${num(r.ci[0], 2)} to ${num(r.ci[1], 2)})</span></td>
      <td class="small">${r.clear ? `<b>${r.diff > 0 ? "helped" : "hurt"}</b>` : `<span class="muted">no clear difference</span>`}${r.enough ? "" : ` <span class="muted">· few trades</span>`}</td></tr>`).join("")}
    </table></div>
    <p class="small muted">${esc(st._note)}</p>`;
}

function closeLibDetail() {
  lib.chart?.remove?.();
  lib.chart = null;
  const box = $("#libraryDetail");
  box.hidden = true;
  box.innerHTML = "";
}

async function showLibTrade(id) {
  const box = $("#libraryDetail");
  box.hidden = false;
  box.innerHTML = `<p class="muted">Loading the chart...</p>`;
  box.scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    const r = await fetch(`/api/library/trade?id=${encodeURIComponent(id)}`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Couldn't load it (${r.status})`);
    renderLibTrade(d);
  } catch (e) {
    box.innerHTML = `<p>${esc(friendlyErr(e))}</p>`;
  }
}

function renderLibTrade(d) {
  const t = d.trade, s = d.setup || {}, lv = t.levels || {}, box = $("#libraryDetail");
  lib.chart?.remove?.();
  const intraday = t.tf !== "1d";
  const conf = Object.entries(d.confluences).map(([k, c]) => {
    const v = t.conf[k];
    return `<li class="${v === true ? "yes" : v === false ? "no" : "na"}" title="${esc(c.rule)}"><b>${v === true ? "✓" : v === false ? "✗" : "–"}</b> ${esc(c.label)}
      <span class="small muted">${v == null ? "(not applicable / not enough history)" : ""}</span></li>`;
  }).join("");
  const tgt = (s.targets || []).map((x, i) => `Target ${i + 1}: +${x.r}R (${Math.round(x.size * 100)}% of the position) at ${num(t.targets[i])}`).join(" · ");
  box.innerHTML = `<div class="card-h"><h2>${esc(libName(t.setup))} · ${t.side === "long" ? "▲ Long" : "▼ Short"} · ${libTime(t.signal_time, t.tf)}${intraday
      ? ` <span class="small muted">(${new Date(t.signal_time * 1000).toLocaleTimeString("en-US", { timeZone: "America/New_York", hour: "2-digit", minute: "2-digit" })} New York)</span>` : ""}</h2>
      <span><button type="button" class="btn small-btn" id="libSave">Save chart image</button>
      <button type="button" class="btn small-btn ghost" id="libClose">Close</button></span></div>
    <p class="jd-result">${t.win ? `<span class="up">win</span>` : `<span class="down">loss</span>`} ${libR(t.net_r)}
      <span class="small muted">· ${esc(t.exit_reason)} · entry ${num(t.entry)} · stop ${num(t.stop)} · risk ${num(t.risk)} · ${esc(d.sample)}</span></p>
    <div class="jd-chart" id="libChart"></div>
    <p class="small muted">QQQ ${esc(t.tf)} bars${intraday ? " (regular session)" : ""}. Lines: entry (blue), stop (red), targets (green),
      prior-day high/low (grey)${intraday ? ", opening range (purple), VWAP (orange)" : ""}${lv.fvg ? ", FVG zone (teal)" : ""}. EMAs 8 / 21 / 50, volume underneath.
      Markers: signal bar, fill, exit.</p>
    <div class="lib-cols">
      <div><h3 class="sub-h">Confluences at the signal</h3><ul class="lib-conf">${conf}</ul>
        ${isNum(lv.rvol) ? `<p class="small muted">RVOL at the signal: ${num(lv.rvol, 2)}x${isNum(lv.atr) ? ` · ATR ${num(lv.atr)}` : ""}</p>` : ""}</div>
      <div><h3 class="sub-h">Why it ended this way</h3><ul class="jlist">${t.explain.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
    </div>
    <h3 class="sub-h">The strategy</h3>
    <p class="small">${esc(s.hypothesis || "")}</p>
    <p class="small muted">Entry rule: ${esc(JSON.stringify(s.entry || {}))} · Stop: ${esc(JSON.stringify(s.stop || {}))} · Exit: ${esc(JSON.stringify(s.exit || {}))}
      <br>${tgt}${s.written ? ` · Rules written ${esc(s.written)}` : ""}</p>
    <p class="small muted">Shown so you can learn what these setups look like. It's in-sample: it can't tell you a setup works, and none of these
      passed validation. ${esc(d.costs)}.</p>`;
  $("#libClose").addEventListener("click", closeLibDetail);
  const lines = [
    { price: t.entry, color: "#2f7ef5", title: "Entry", style: 0 }, { price: t.stop, color: "#e5484d", title: "Stop", style: 0 },
    ...t.targets.map((p, i) => ({ price: p, color: "#22a06b", title: `Target ${i + 1}`, style: 0 })),
    { price: lv.pdh, color: "#8b8b8b", title: "PDH" }, { price: lv.pdl, color: "#8b8b8b", title: "PDL" },
  ];
  if (intraday) lines.push({ price: lv.or_hi, color: "#9b6dff", title: "OR high" }, { price: lv.or_lo, color: "#9b6dff", title: "OR low" });
  if (lv.fvg) lines.push({ price: lv.fvg.top, color: "#14b8a6", title: "FVG", style: 1 }, { price: lv.fvg.bottom, color: "#14b8a6", title: "", style: 1 });
  const fit = [t.entry, t.stop, ...t.targets].filter(isNum);
  lib.chart = candleChart($("#libChart"), d.bars, { intraday, lines, fit, visible: d.bars.length + 2 });
  if (!lib.chart) return;
  if (intraday && d.bars.some((b) => isNum(b.vwap))) {
    const vw = lib.chart.addLineSeries({ color: "#f5a623", lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    // VWAP restarts each session: break the line between sessions
    const out = [];
    d.bars.forEach((b, i) => {
      if (i && new Date(b.t * 1000).toDateString() !== new Date(d.bars[i - 1].t * 1000).toDateString()) out.push({ time: b.t });
      else if (isNum(b.vwap)) out.push({ time: b.t, value: b.vwap });
    });
    vw.setData(out);
  }
  const long = t.side === "long";
  const nearest = (ts) => d.bars.reduce((best, b) => (b.t <= ts ? b.t : best), d.bars[0].t);
  const marks = [
    { time: nearest(t.signal_time), position: long ? "belowBar" : "aboveBar", shape: "circle", color: "#8b8b8b", text: "Signal" },
    { time: nearest(t.fill_time), position: long ? "belowBar" : "aboveBar", shape: long ? "arrowUp" : "arrowDown", color: "#2f7ef5", text: `Fill ${num(t.fill)}` },
    { time: nearest(t.exit_time), position: long ? "aboveBar" : "belowBar", shape: "square", color: t.win ? "#22a06b" : "#e5484d", text: `Exit ${libR(t.net_r).replace(/<[^>]+>/g, "")}` },
  ];
  if (lv.fvg) marks.push({ time: nearest(lv.fvg.time), position: long ? "belowBar" : "aboveBar", shape: "circle", color: "#14b8a6", text: "FVG" });
  const seen = new Set();
  lib.chart._candles.setMarkers(marks.sort((a, b) => a.time - b.time).filter((m) => { const k = m.time + m.text; if (seen.has(k)) return false; seen.add(k); return true; }));
  $("#libSave").addEventListener("click", () => {
    const canvas = lib.chart.takeScreenshot();
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = `${t.setup}_${new Date(t.signal_time * 1000).toISOString().slice(0, 16).replace(/[:T]/g, "-")}_${t.side}.png`;
    a.click();
  });
}

function initLibrary() {
  $("#libraryBtn").addEventListener("click", showLibrary);
  $("#libraryClose").addEventListener("click", closeLibrary);
  for (const id of ["#libSetup", "#libOutcome", "#libConf", "#libSort"]) $(id).addEventListener("change", () => { lib.shown = 60; renderLibrary(); });
}
