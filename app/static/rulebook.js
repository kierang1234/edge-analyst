"use strict";
// My strategies: the user's rulebook (docs/strategy-rulebook.md) tested honestly, its virtual record, and checklist mode.
// Every number comes from the server (/api/rulebook, /api/rulebook/checklist). Relies on $, esc, num, isNum from app.js.

const rbR = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 3)}R</span>` : "–");
const rbCI = (c) => (c && isNum(c[0]) ? `${num(c[0], 2)} to ${num(c[1], 2)}` : "–");

async function loadRulebook(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/rulebook");
    if (!r.ok) { el.innerHTML = ""; return; }
    const d = await r.json();
    const b = d.backtest || {}, f = d.forward || {};
    const board = (b.board || []).map((x) => `<tr title="${esc((x.why_not || []).join("; "))}"><td>${esc(x.id)} ${esc(x.name)}</td><td class="num">${x.trades ?? 0}</td>` +
      `<td class="num">${isNum(x.win_pct) ? x.win_pct + "%" : "–"}</td><td class="num">${rbR(x.avg_r)}</td><td class="num">${rbR(x.avg_r_stress)}</td><td class="num">${rbCI(x.ci95)}</td>` +
      `<td class="num">${x.profit_factor ?? "–"}</td><td class="num">${x.max_losing_run ?? "–"}</td><td class="num">${x.hold_hours_median ?? "–"}</td><td><b>${esc(x.status)}</b></td></tr>`).join("");
    const abl = (b.ablation || []).filter((a) => a.trades).map((a) => `<tr><td>${esc(a.what)}</td><td class="num">${a.trades}</td><td class="num">${a.win_pct}%</td><td class="num">${rbR(a.avg_r)}</td><td class="num">${rbR(a.delta_r)}</td><td>${esc(a.verdict)}</td></tr>`).join("");
    const p3 = ((b.phase3 || {}).results || []).map((x) => `<tr><td>${esc(x.id)} ${esc(x.name)}</td><td class="num">${x.record?.trades ?? 0}</td><td class="num">${rbR(x.record?.avg_r)}</td><td class="num">${rbCI(x.record?.ci95)}</td><td><b>${esc(x.status)}</b></td></tr>`).join("");
    const ic = d.ict || {};
    const ict = (ic.cells || []).map((c) => `<tr title="${esc(c.why || "")}"><td>${esc(c.id)} ${esc(c.name)}</td><td class="num">${c.closed}</td><td class="num">${isNum(c.win_pct) ? c.win_pct + "%" : "–"}</td><td class="num">${rbR(c.avg_r)}</td><td class="num">${rbCI(c.ci95)}</td><td class="small">${esc(c.development || "")}</td><td><b>${esc(c.status)}</b></td></tr>`).join("");
    const fw = (f.cells || []).map((c) => `<tr><td>${esc(c.id)} ${esc(c.name)}</td><td class="num">${c.closed}</td><td class="num">${isNum(c.win_pct) ? c.win_pct + "%" : "–"}</td><td class="num">${rbR(c.avg_r)}</td><td class="num">${rbCI(c.ci95)}</td><td class="num">${rbR(c.last20)}</td><td class="num">${rbR(c.last50)}</td><td class="num">${rbR(c.backtest_avg_r)}</td><td>${esc(c.vs_backtest || "–")}</td><td><b>${esc(c.status === "VALIDATED" ? "ON TRACK, NOT PROVEN" : c.status)}</b></td></tr>`).join("");
    el.innerHTML = `<div class="card"><div class="card-h"><h2>My strategies (your rulebook)</h2><span class="small muted">backtest ${esc(b.built || "")} · ${b.trials ?? 0} counted runs</span></div>
      <ul class="bullets small">${(b.summary || []).map((s) => `<li>${esc(s.replace(/\*\*/g, ""))}</li>`).join("")}</ul>
      <div class="sub-h">Checklist mode: does a strategy's every rule pass right now?</div>
      <div class="row small" style="gap:8px;flex-wrap:wrap"><select id="rbMarket">${["US100", "US500", "GOLD", "OIL"].map((m) => `<option>${m}</option>`).join("")}</select>
        <select id="rbStrategy">${["U19", "U17", "U1", "U2", "U3", "U4"].map((s) => `<option>${s}</option>`).join("")}</select>
        <button type="button" class="btn small-btn" id="rbCheck">Check the rules</button></div>
      <div id="rbChecklist"></div>
      <div class="sub-h">U1-U19 as written (after Trading 212 costs; hover a row for why it isn't PASS)</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">At 1.5x costs</th><th class="num">95% interval</th><th class="num">PF</th><th class="num">Losing run</th><th class="num">Median hold (h)</th><th>Status</th></tr></thead><tbody>${board}</tbody></table></div>
      ${(b.extended?.rows || []).length ? `<div class="sub-h">More backtest trades: rules unchanged, plus 2016-2019 and US30 / US2000 (all data)</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">95% interval</th><th class="num">Losing run</th><th>Status</th></tr></thead><tbody>
      ${b.extended.rows.map((x) => `<tr title="${esc(x.under_30_reason || (x.why_not || []).join("; "))}"><td>${esc(x.id)} ${esc(x.name)}</td><td class="num">${x.all?.trades ?? 0}</td><td class="num">${isNum(x.all?.win_pct) ? x.all.win_pct + "%" : "–"}</td><td class="num">${rbR(x.all?.avg_r)}</td><td class="num">${rbCI(x.all?.ci95)}</td><td class="num">${x.all?.max_losing_run ?? "–"}</td><td><b>${esc(x.status)}</b></td></tr>`).join("")}</tbody></table></div>` : ""}
      <div class="sub-h">Which building blocks add edge (core sweep → BOS model)</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Change</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">vs baseline</th><th>Verdict</th></tr></thead><tbody>${abl}</tbody></table></div>
      ${p3 ? `<div class="sub-h">Improved versions and hybrids (walk-forward)</div><div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Trades</th><th class="num">Avg</th><th class="num">95% interval</th><th>Status</th></tr></thead><tbody>${p3}</tbody></table></div>` : ""}
      <div class="sub-h">Virtual trades: live vs backtest (from ${esc(f.start || "30 Nov 2026")})</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Closed</th><th class="num">Won</th><th class="num">Avg</th><th class="num">95% interval</th><th class="num">Last 20</th><th class="num">Last 50</th><th class="num">Backtest avg</th><th>vs backtest</th><th>Status</th></tr></thead><tbody>${fw || `<tr><td colspan="10" class="muted">No virtual trades yet.</td></tr>`}</tbody></table></div>
      ${ict ? `<div class="sub-h">Your ICT model: virtual trades on new data (from ${esc(ic.start || "11 Dec 2026")}; US100, US500, gold, oil)</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Version</th><th class="num">Closed</th><th class="num">Won</th><th class="num">Avg</th><th class="num">95% interval</th><th>Backtest 2016-2023</th><th>Status</th></tr></thead><tbody>${ict}</tbody></table></div>
      <p class="small muted">${esc(ic.note || "")}</p>` : ""}
      <div id="rbShadow"></div>
      <p class="small muted">Under 30 closed trades a figure is too few to judge. VALIDATED is a flag for you, never an automatic switch. Full report: research/results/2026-11-29/MY_STRATEGIES.md.</p></div>`;
    $("#rbCheck").addEventListener("click", runChecklist);
    loadRbShadow();
  } catch (e) { el.innerHTML = ""; }
}

// Shadow log (11 Dec 2026): every plan the checklists drew live, PASS or FAIL, and how it would have gone
async function loadRbShadow() {
  const el = $("#rbShadow");
  if (!el) return;
  try {
    const r = await fetch("/api/rulebook/shadow");
    const d = await r.json();
    if (!r.ok || d.unavailable) return;
    const t = d.total || {};
    const row = (name, g) => `<td class="num">${g.plans ?? 0}</td><td class="num">${g.filled ?? 0}</td><td class="num">${isNum(g.won_pct) ? g.won_pct + "%" : "–"}</td><td class="num">${rbR(g.avg_gross_r)}</td><td class="num">${rbR(g.avg_net_r)}</td><td class="small">${esc(g.label || "")}</td>`;
    const head = `<thead><tr><th>Group</th><th class="num">Plans</th><th class="num">Filled</th><th class="num">Won</th><th class="num">Avg before costs</th><th class="num">Avg after costs</th><th></th></tr></thead>`;
    const strat = (d.by_strategy || []).map((x) => `<tr><td>${esc(x.strategy)} ${x.verdict === "PASS" ? "✓ every rule met" : "✗ a rule failed"}</td>${row("", x)}</tr>`).join("");
    const rules = (d.by_failed_rule || []).map((x) => `<tr><td>✗ ${esc(x.rule)}</td>${row("", x)}</tr>`).join("");
    const fun = Object.entries(d.funnel || {}).map(([s, m]) => `${esc(s)}: ${Object.entries(m).map(([k, n]) => `${esc(k)} ${n}`).join(", ")}`).join(" · ");
    const recent = (d.recent || []).slice(0, 10).map((x) => `<tr><td>${esc(x.day)}</td><td>${esc(x.market)}</td><td>${esc(x.strategy)}</td><td>${x.plan?.side === "long" ? "▲ LONG" : "▼ SHORT"}</td><td>${x.verdict === "PASS" ? "✓ PASS" : "✗ " + esc(x.failed)}</td><td class="num">${isNum(x.plan?.entry) ? num(x.plan.entry, 2) : "–"}</td><td>${esc(x.status === "open" ? "open" : (x.exit_reason || ""))}</td><td class="num">${rbR(x.net_r)}</td></tr>`).join("");
    el.innerHTML = `<div class="sub-h">Shadow log: every plan the checklists drew live, rules met or not${d.since ? ` (from ${esc(d.since)})` : ""}</div>
      <p class="small">${t.plans ?? 0} plans (${t.open ?? 0} open). Every rule met: ${d.pass?.filled ?? 0} filled, ${rbR(d.pass?.avg_net_r)} a trade. A rule failed: ${d.fail?.filled ?? 0} filled, ${rbR(d.fail?.avg_net_r)} a trade.</p>
      ${strat ? `<div class="table-wrap"><table class="jtable">${head}<tbody>${strat}</tbody></table></div>` : ""}
      ${rules ? `<div class="sub-h">By the required rule that failed</div><div class="table-wrap"><table class="jtable">${head}<tbody>${rules}</tbody></table></div>` : ""}
      ${recent ? `<div class="table-wrap"><table class="jtable"><thead><tr><th>Day</th><th>Market</th><th>Rule set</th><th>Side</th><th>Rules</th><th class="num">Entry</th><th>Outcome</th><th class="num">R after costs</th></tr></thead><tbody>${recent}</tbody></table></div>` : `<p class="small muted">No plans yet: it starts with the next New York session.</p>`}
      ${fun ? `<p class="small">Days with no plan, by the first required rule that failed: ${fun}</p>` : ""}
      <p class="small muted">${esc(d.note || "")}</p>`;
  } catch (e) { /* section stays empty */ }
}

async function runChecklist() {
  const out = $("#rbChecklist");
  out.innerHTML = `<p class="small muted">Checking the rules on live candles...</p>`;
  try {
    const q = new URLSearchParams({ market: $("#rbMarket").value, strategy: $("#rbStrategy").value });
    const r = await fetch(`/api/rulebook/checklist?${q}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Checklist unavailable");
    if (d.supported === false) { out.innerHTML = `<p class="small">${esc(d.note)}</p>`; return; }
    const mark = (ok) => (ok === true ? `<b class="up">✓</b>` : ok === false ? `<b class="down">✗</b>` : `<b class="muted">?</b>`);
    const p = d.plan || {};
    const acct = (typeof riskSettings === "function") ? riskSettings() : {};
    const size = isNum(+acct.account) && +acct.account > 0 && isNum(p.risk_points) && p.risk_points > 0
      ? `Size at ${acct.risk_pct || 0.5}% of ${acct.account}: ${num((+acct.account * (+acct.risk_pct || 0.5) / 100) / p.risk_points, 2)} per point (check Trading 212's value per point).` : "Set your account in Risk to see the size.";
    out.innerHTML = `<p class="small"><b>${esc(d.verdict)}</b>${d.failed?.length ? `: failed ${esc(d.failed.join("; "))}` : ""}</p>
      ${d.story ? `<p class="small mono">${esc(d.story)}</p>` : ""}
      ${d.replay ? `<p class="small age-bad">${esc(d.replay)}</p>` : ""}
      <ul class="bullets small">${d.steps.map((s) => `<li>${mark(s.ok)} ${esc(s.rule)}${s.required ? " <small class='muted'>(required)</small>" : ""}: ${esc(s.detail || "")}</li>`).join("")}</ul>
      ${p.entry ? `<p class="small">Plan (${esc(p.side)}): entry ${p.entry}, stop ${p.stop}, T1 ${p.t1 ?? "–"}, T2 ${p.t2 ?? "–"} · ${isNum(p.rr_t2) ? p.rr_t2 + "R to T2" : ""}. ${esc(size)}</p>` : ""}
      <p class="small muted">${esc(d.data?.source || "")} (delayed), last candle ${esc(d.data?.last_bar_et || "–")}. ${esc(d.note || "")}</p>`;
  } catch (e) { out.innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
}
