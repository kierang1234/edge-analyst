"use strict";
// Edge Report: the latest replay of the decision engine (python -m quantscreen.edge run), out-of-sample, after costs.
// Plus the Scorecard (live results of logged Decision Cards vs the backtest) when the journal has them.
// Every number comes from the server; this file lays it out. Relies on $, esc, num, isNum, cssVar, candleChart-free helpers.

const edgeState = { data: null, chart: null };
const fmtR = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 3)}R</span>` : "–");
const pctx = (x) => (isNum(x) ? `${Math.round(x * 100)}%` : "–");

function hideOtherViews() {
  if (typeof stopScanLive === "function") stopScanLive();
  for (const id of ["#empty", "#dash", "#tdash", "#scanView", "#journalView", "#setupsView", "#libraryView", "#altView", "#edgeView", "#bookView", "#scannerView"]) { const e = $(id); if (e) e.hidden = true; }
}

async function showEdge() {
  hideOtherViews();
  $("#edgeView").hidden = false;
  $("#edgeBody").innerHTML = `<p class="muted small">Loading the latest backtest...</p>`;
  try {
    const r = await fetch("/api/edge");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Edge report unavailable (${r.status})`);
    edgeState.data = d;
    renderEdge(d);
  } catch (e) { $("#edgeBody").innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
  $("#edgeView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeEdge() {
  $("#edgeView").hidden = true;
  if (edgeState.chart) { edgeState.chart.remove(); edgeState.chart = null; }
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

function statRow(label, s) {
  return `<tr><td>${esc(label)}</td><td class="num">${s.n ?? 0}</td><td class="num">${pctx(s.win_rate)}</td><td class="num">${fmtR(s.expectancy_r)}</td>` +
    `<td class="num">${s.profit_factor ?? "–"}</td><td class="num">${isNum(s.max_drawdown_r) ? num(s.max_drawdown_r, 1) + "R" : "–"}</td>` +
    `<td class="num">${s.longest_losing_streak ?? "–"}</td><td class="num">${s.ci95 ? `${s.ci95[0] ?? "–"} to ${s.ci95[1] ?? "–"}` : "–"}</td></tr>`;
}
const STAT_HEAD = `<thead><tr><th></th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">PF</th><th class="num">Max DD</th><th class="num">Losing run</th><th class="num">95% interval</th></tr></thead>`;

function heat(h, title) {
  if (!h || !h.rows?.length) return "";
  const cell = (c) => {
    if (!c.n) return `<td class="num muted">·</td>`;
    const a = Math.max(-1, Math.min(1, (c.avg || 0) / 0.5));
    const bg = a >= 0 ? `color-mix(in srgb, var(--bull) ${Math.round(a * 45)}%, transparent)` : `color-mix(in srgb, var(--bear) ${Math.round(-a * 45)}%, transparent)`;
    return `<td class="num" style="background:${bg}" title="${c.n} trades">${c.avg > 0 ? "+" : ""}${num(c.avg, 2)}<small class="muted"> ${c.n}</small></td>`;
  };
  return `<div class="sub-h">${esc(title)}</div><div class="table-wrap"><table class="jtable"><thead><tr><th></th>${h.cols.map((c) => `<th class="num">${esc(c)}</th>`).join("")}</tr></thead>` +
    `<tbody>${h.rows.map((r, i) => `<tr><td>${esc(r)}</td>${h.cells[i].map(cell).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function bars(values, labels, fmt = (x) => x) {
  const max = Math.max(1, ...values.map((v) => Math.abs(v || 0)));
  return `<div class="edge-bars">${values.map((v, i) => `<div class="eb" title="${esc(labels[i])}: ${fmt(v)}"><i style="height:${Math.round(100 * Math.abs(v || 0) / max)}%" class="${labels[i].startsWith("-") ? "down" : "up"}"></i><small>${esc(labels[i])}</small></div>`).join("")}</div>`;
}

function renderEdge(d) {
  const s = d.backtest;
  if (!s) { $("#edgeBody").innerHTML = `<p class="small muted">No backtest has been run yet: run <code>python -m quantscreen.edge run</code> on the Mac.</p>`; return; }
  const run = s.run || {};
  const o = s.overall || {};
  const rb = s.baselines?.random_entries || {}, qb = s.baselines?.qqq_long_same_windows || {};
  const lb = (s.leaderboard || []).map((x) => statRow(x.setup, x)).join("");
  const by = (k, t) => (s.by?.[k] || []).length ? `<div class="sub-h">${t}</div><div class="table-wrap"><table class="jtable">${STAT_HEAD}<tbody>${s.by[k].map((x) => statRow(x.key, x)).join("")}</tbody></table></div>` : "";
  const cal = s.calibration || {};
  const mc = s.monte_carlo || {};
  const dir = s.directional || {};
  const histLabels = Array.from({ length: (s.r_hist || []).length }, (_, i) => `${(-2 + i * 0.25).toFixed(2)}`);
  const score = d.scorecard;
  const ex = d.exits;
  $("#edgeBody").innerHTML = `${researchCard(d.research)}
    <div class="card"><div class="card-h"><h2>Verdict</h2><span class="small muted">run ${esc(run.run_id || "")} · engine v${esc(run.engine_version ?? "?")} · ${esc(run.universe || "")}</span></div>
      <ul class="bullets">${(s.summary || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <p class="small muted">${esc(run.out_of_sample || "")} ${esc(run.survivorship || "")}</p></div>
    <div class="card"><div class="card-h"><h2>Setup leaderboard</h2><span class="small muted">out-of-sample, after costs</span></div>
      <div class="table-wrap"><table class="jtable">${STAT_HEAD}<tbody>${statRow("All setups", { ...o, ci95: o.ci95 })}${lb}${statRow("Random entries (baseline)", rb)}</tbody></table></div>
      <p class="small muted">Always-long QQQ over the same windows: ${isNum(qb.qqq_long_avg_pct) ? qb.qqq_long_avg_pct + "% a trade" : "–"} vs the trades' ${isNum(qb.trades_avg_pct) ? qb.trades_avg_pct + "%" : "–"}. A setup has an edge only with 100+ trades and a 95% interval above zero.</p></div>
    ${validationCard(d.validation)}
    ${exitsCard(ex)}
    <div class="card"><div class="card-h"><h2>Equity curve</h2><span class="small muted">cumulative R, all setups</span></div><div id="edgeEquity" class="chart" style="height:240px"></div>
      <div class="sub-h">R per trade</div>${bars(s.r_hist || [], histLabels)}</div>
    <div class="card"><div class="card-h"><h2>Calibration</h2><span class="small muted">do better grades win more?</span></div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Grade</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Predicted</th><th class="num">Avg</th></tr></thead><tbody>
      ${(cal.grades || []).map((g) => `<tr><td>${esc(g.grade)}</td><td class="num">${g.n}</td><td class="num">${pctx(g.win_rate)}</td><td class="num">${pctx(g.predicted_win_rate)}</td><td class="num">${fmtR(g.expectancy_r)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small">${cal.monotonic === false ? "<b class='age-bad'>The grades don't separate outcomes:</b> a lower grade did as well or better. They were removed from the cards (29 Nov 2026, your call); cards now show each setup's measured edge instead." : cal.monotonic ? "Better grades had better results." : ""} ${isNum(cal.brier) ? `Brier score ${cal.brier} (second half, forecasts from the first half).` : ""}</p></div>
    <div class="card"><div class="card-h"><h2>Where it works and where it doesn't</h2></div>
      ${heat(s.heatmaps?.setup_x_hour, "Setup × hour (ET): average R, trades")}${heat(s.heatmaps?.setup_x_regime, "Setup × 1h regime")}
      <div class="sub-h">Worst conditions (20+ trades)</div><ul class="bullets small">${(s.worst_conditions || []).map((w) => `<li>${esc(w.key)}: ${fmtR(w.expectancy_r)} over ${w.n}</li>`).join("") || "<li>none with 20+ trades</li>"}</ul>
      ${by("ticker", "By market")}${by("vix", "By VIX move")}${by("qqq", "By QQQ trend")}${by("weekday", "By weekday (0 = Monday)")}</div>
    <div class="card"><div class="card-h"><h2>Stability and risk</h2></div>
      <div class="sub-h">Time slices (walk-forward)</div><div class="table-wrap"><table class="jtable">${STAT_HEAD}<tbody>${(s.folds || []).map((f) => statRow(`${f.fold}: ${f.from} to ${f.to}`, f)).join("")}</tbody></table></div>
      <p class="small">Monte Carlo (${mc.runs || 0} reshuffles of ${mc.trades_per_run || 0} trades at ${mc.risk_pct || 0.5}% risk): worst drawdown median ${mc.max_drawdown_pct?.p50 ?? "–"}%, 95th percentile ${mc.max_drawdown_pct?.p95 ?? "–"}% (${mc.max_drawdown_r?.p95 ?? "–"}R).</p>
      <div class="sub-h">Stops and targets (best / worst excursion)</div><div class="table-wrap"><table class="jtable"><thead><tr><th>Setup</th><th class="num">Median best</th><th class="num">Median worst</th><th class="num">Losers that reached +1R</th><th class="num">Winners that went -0.8R</th></tr></thead><tbody>
      ${(s.excursions || []).map((x) => `<tr><td>${esc(x.setup)}</td><td class="num">${x.median_mfe_r}R</td><td class="num">${x.median_mae_r}R</td><td class="num">${pctx(x.losers_that_reached_1r)}</td><td class="num">${pctx(x.winners_that_went_minus_0_8r)}</td></tr>`).join("")}</tbody></table></div></div>
    <div class="card"><div class="card-h"><h2>Directional accuracy</h2><span class="small muted">every card, WAIT included</span></div>
      <p class="small">${["1h", "4h", "eod", "5d"].map((h) => dir[h] ? `${h}: ${pctx(dir[h].accuracy)} of ${dir[h].n}` : "").filter(Boolean).join(" · ")}. ${dir.wait_was_right ? `WAIT was right ${pctx(dir.wait_was_right.share)} of ${dir.wait_was_right.n} times (${esc(dir.wait_was_right.note)}).` : ""}</p>
      <p class="small muted">Calls: ${Object.entries(s.calls?.by_action || {}).map(([k, v]) => `${esc(k)} ${v}`).join(" · ")}. Most common reasons to wait: ${Object.keys(s.calls?.top_wait_reasons || {}).slice(0, 4).map(esc).join("; ")}.</p></div>
    ${score ? `<div class="card"><div class="card-h"><h2>Scorecard: live vs backtest</h2><span class="small muted">logged Decision Cards, settled from later prices</span></div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Setup</th><th class="num">Live trades</th><th class="num">Live avg</th><th class="num">Last 20</th><th class="num">Last 50</th><th class="num">Backtest avg</th><th>Status</th></tr></thead><tbody>
      ${(score.setups || []).map((x) => `<tr><td>${esc(x.setup)}</td><td class="num">${x.n}</td><td class="num">${fmtR(x.avg_r)}</td><td class="num">${fmtR(x.rolling_20)}</td><td class="num">${fmtR(x.rolling_50)}</td><td class="num">${fmtR(x.backtest_avg_r)}</td><td>${esc(x.status || "")}</td></tr>`).join("") || `<tr><td colspan="7" class="muted">No settled live cards yet.</td></tr>`}</tbody></table></div>
      <p class="small muted">${esc(score.note || "")}</p></div>` : ""}`;
  drawEquity(s.equity || []);
}

function validationCard(v) {
  // Phase 6: the one-time holdout (validation/phase6.json); before (Phase 1) vs development vs holdout, per setup
  if (!v || !v.setups) return "";
  const ci = (e) => (e && e.ci95 ? `${e.ci95[0] ?? "–"} to ${e.ci95[1] ?? "–"}` : "–");
  const grp = (title, rows) => `<div class="sub-h">${esc(title)}</div><div class="table-wrap"><table class="jtable"><thead><tr><th></th><th class="num">Trades</th><th class="num">Avg</th><th class="num">95% interval</th></tr></thead><tbody>` +
    rows.map((g) => `<tr><td>${esc(g.key)}</td><td class="num">${g.n}</td><td class="num">${fmtR(g.expectancy_r)}</td><td class="num">${g.ci95 ? `${g.ci95[0]} to ${g.ci95[1]}` : "–"}</td></tr>`).join("") + `</tbody></table></div>`;
  const s = v.system || {}, mc = v.monte_carlo_12m || {};
  return `<div class="card"><div class="card-h"><h2>Final validation</h2><span class="small muted">holdout ${esc(v.holdout.from)} to ${esc(v.holdout.to)} · read once for ${esc(v.release)}</span></div>
    <ul class="bullets small">${v.verdict.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <p class="small">Whole system at 0.5% risk: ${fmtR(s.r_per_month)} a month (${isNum(s.pct_per_month_at_risk) ? num(s.pct_per_month_at_risk, 2) : "–"}% a month); 12-month worst drawdown median ${mc.max_drawdown_pct?.p50 ?? "–"}%, 95th percentile ${mc.max_drawdown_pct?.p95 ?? "–"}%.</p>
    <div class="table-wrap"><table class="jtable"><thead><tr><th>Setup</th><th class="num">Before (Phase 1)</th><th class="num">Development</th><th class="num">Holdout</th><th class="num">Holdout 95% interval</th><th>Meets objective</th></tr></thead><tbody>
    ${v.setups.map((x) => `<tr><td>${esc(x.setup)}</td><td class="num">${fmtR(x.before_r)}<small class="muted"> ${x.before_n ?? ""}</small></td><td class="num">${fmtR(x.dev_r)}<small class="muted"> ${x.dev_n}</small></td>
      <td class="num">${fmtR(x.holdout.expectancy_r)}<small class="muted"> ${x.holdout.n}</small></td><td class="num">${ci(x.holdout)}</td><td>${x.holdout.meets ? "yes" : "no"}</td></tr>`).join("")}</tbody></table></div>
    <details class="dc-details"><summary>Holdout by regime, hour and market group</summary>${grp("By regime", v.by_regime)}${grp("By hour (ET)", v.by_hour)}${grp("By market group", v.by_ticker_group)}</details>
    <p class="small muted">Before = Phase 1 as published (it still had the overnight-hold bug and covered every period). The engine's own setups on this period were already in the Phase 1 report, so only the forward test can promote them.</p></div>`;
}

function exitsCard(ex) {
  // Phase 2: the same entries under other exit rules, walk-forward by quarter (python -m quantscreen.edge exits)
  if (!ex || !ex.walk_forward) return "";
  const w = ex.walk_forward;
  const row = (label, e) => `<tr><td>${esc(label)}</td><td class="num">${e.n}</td><td class="num">${fmtR(e.expectancy_r)}</td>` +
    `<td class="num">${e.ci95 ? `${e.ci95[0] ?? "–"} to ${e.ci95[1] ?? "–"}` : "–"}</td><td class="num">${fmtR(e.r_per_month)}</td>` +
    `<td class="num">${pctx(e.win_rate_reported_not_optimised)}</td><td>${e.meets ? "yes" : "no"}</td></tr>`;
  const stops = (ex.by_stop || []).map((k) => `<tr><td>${esc(k.rule.split(",")[0])}</td><td class="num">${fmtR(k.expectancy_r)}</td><td class="num">${fmtR(k.gross_r)}</td><td class="num">${num(k.cost_r, 3)}R</td></tr>`).join("");
  return `<div class="card"><div class="card-h"><h2>Exits</h2><span class="small muted">same entries, other exit rules · walk-forward ${esc(w.test_from)} to ${esc(w.test_to)} · run ${esc(ex.run_id)}</span></div>
    <p class="small"><b>${esc(ex.verdict)}</b></p>
    <div class="table-wrap"><table class="jtable"><thead><tr><th>Exit rules</th><th class="num">Trades</th><th class="num">Avg</th><th class="num">95% interval</th><th class="num">R a month</th><th class="num">Won</th><th>Meets objective</th></tr></thead><tbody>
    ${row("Current: half at T1, breakeven, T2, time stop", w.baseline)}${row("Walk-forward pick per setup", w.selected)}${row("Walk-forward pooled pick", w.pooled_pick)}</tbody></table></div>
    <p class="small">Gain of the per-setup pick: ${fmtR(w.gain_r_per_trade)} a trade (95% interval ${w.gain_ci95?.[0] ?? "–"} to ${w.gain_ci95?.[1] ?? "–"}). Each quarter's rules were picked from earlier quarters only.</p>
    ${stops ? `<div class="sub-h">Stop width (whole period, in-sample, description only)</div><div class="table-wrap"><table class="jtable"><thead><tr><th>Stop</th><th class="num">After costs</th><th class="num">Before costs</th><th class="num">Costs</th></tr></thead><tbody>${stops}</tbody></table></div>
    <p class="small muted">Costs are a fixed number of points, so a wider stop pays less of them per R. Before costs every exit rule is near zero: the entries carry no signal for exits to work with.</p>` : ""}</div>`;
}

function drawEquity(eq) {
  const el = $("#edgeEquity");
  if (!el || !eq.length || typeof LightweightCharts === "undefined") return;
  if (edgeState.chart) edgeState.chart.remove();
  const ch = LightweightCharts.createChart(el, { height: 240, layout: { background: { color: "transparent" }, textColor: cssVar("--muted") },
    grid: { vertLines: { visible: false }, horzLines: { color: cssVar("--border") } }, rightPriceScale: { borderVisible: false }, timeScale: { borderVisible: false } });
  const s = ch.addLineSeries({ color: cssVar("--accent"), lineWidth: 2 });
  const seen = new Set();
  s.setData(eq.map((p, i) => ({ time: Math.floor(new Date(p.t + "Z").getTime() / 1000) + i, value: p.r })).filter((p) => !seen.has(p.time) && seen.add(p.time)));
  ch.timeScale().fitContent();
  edgeState.chart = ch;
}

document.addEventListener("DOMContentLoaded", () => {
  $("#edgeBtn")?.addEventListener("click", showEdge);
  $("#edgeClose")?.addEventListener("click", closeEdge);
});

function researchCard(r) {
  // research/results/<date>/REPORT.md as served from backtests/research/leaderboard.json: every strategy tested, walk-forward, after costs
  if (!r || !r.rows) return "";
  const passed = r.rows.filter((x) => x.status === "PASS");
  const tag = (s) => `<b class="${s === "PASS" ? "up" : s === "PROMISING" ? "" : "down"}">${esc(s)}</b>`;
  const ci = (c) => (c && isNum(c[0]) ? `${num(c[0], 3)} to ${num(c[1], 3)}` : "–");
  const row = (x) => `<tr title="${esc((x.why_not || []).join("; "))}"><td>${esc(x.id)} ${esc(x.name || "")}</td><td>${esc(x.group)}</td><td class="small">${esc(x.hold || "")}</td>` +
    `<td class="num">${x.trades ?? 0}</td><td class="num">${isNum(x.win_pct) ? x.win_pct + "%" : "–"}</td><td class="num">${fmtR(x.avg_r)}</td><td class="num">${fmtR(x.avg_r_stress)}</td>` +
    `<td class="num">${ci(x.ci95)}</td><td class="num">${x.pf ?? "–"}</td><td class="num">${isNum(x.mc_dd_12m_p95_pct) ? x.mc_dd_12m_p95_pct + "%" : "–"}</td>` +
    `<td class="num">${x.max_losing_run ?? "–"}</td><td class="num">${x.dsr ?? "–"}</td><td>${tag(x.status)}</td></tr>`;
  const shown = r.rows.filter((x) => x.trades > 0);
  const empty = r.rows.filter((x) => !x.trades);
  return `<div class="card"><div class="card-h"><h2>Strategies that passed</h2><span class="small muted">research ${esc(r.built || "")} · ${r.trials} counted trials · ${esc(r.validation || "")}</span></div>
    <p class="small">${passed.length ? passed.map((x) => `<b>${esc(x.id)}</b> ${esc(x.group)}`).join(", ") : "<b>None.</b> No strategy meets the bar (100+ walk-forward trades, 95% interval above zero, deflated Sharpe 0.95+, PF 1.2+, drawdown, 1.5x costs, beats random / flipped / buy-and-hold). The answer stays <b>no trade</b>; PROMISING strategies trade virtually only."}</p>
    <ul class="bullets small">${(r.summary || []).map((s) => `<li>${esc(s.replace(/\*\*/g, ""))}</li>`).join("")}</ul>
    <div class="sub-h">Leaderboard (walk-forward, after Trading 212 costs; hover a row for why it isn't PASS)</div>
    <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th>Markets</th><th>Hold</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">At 1.5x costs</th><th class="num">95% interval</th><th class="num">PF</th><th class="num">MC DD 12m</th><th class="num">Losing run</th><th class="num">Defl. Sharpe</th><th>Status</th></tr></thead>
    <tbody>${shown.map(row).join("")}</tbody></table></div>
    <p class="small muted">No walk-forward trades (every variant lost on its training years, so the strategy sat out): ${empty.map((x) => `${esc(x.id)} ${esc(x.group)}`).join(", ") || "none"}.
    Not testable today: ${(r.untestable || []).map((u) => esc(u[0])).join("; ")}. Full report: ${esc(r.folder || "")}/REPORT.md.</p></div>`;
}
