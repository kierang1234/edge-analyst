"use strict";
// Strategy book (22 Nov 2026): the numbered strategies, how each works, its data and its out-of-sample walk-forward record
// (/api/book, from backtests/book/book.json), plus today's signals on the Scan page (/api/book/signals). Every number comes from
// those files. Relies on $, esc, num, isNum (app.js) and hideOtherViews (edge.js).

const STATUS_TONE = { proven: "up", trial: "neutral", "too few": "muted", watch: "neutral", against: "down", loses: "down", "sits out": "muted", "no trades": "muted" };
// Shown status (user's call, 22 Nov 2026): a strategy whose out-of-sample record made money after costs reads TRIAL (trade small);
// one whose record lost reads LOSES. Proven stays proven. Trade calls in scans and emails are unchanged (proven only).
function shownStatus(c) {
  const r = c.record || {};
  if (c.status === "proven") return "proven";
  if (r.trades && isNum(r.net_r) && r.net_r <= 0) return "loses";
  if (r.trades >= 30 && isNum(r.net_r)) return "trial";
  if (r.trades) return "too few";
  return c.status;
}
// ranked by net R a trade; records under 30 trades (too few to judge) rank after every record with 30 or more
const cellScore = (c) => { const r = c.record || {}; return !(r.trades && isNum(r.net_r)) ? -99 : r.trades >= 30 ? r.net_r : r.net_r - 50; };
const pctTxt = (x) => (isNum(x) ? `${num(x, 0)}%` : "–");
const rTxt = (x, d = 3) => (isNum(x) ? `${x > 0 ? "+" : ""}${num(x, d)}R` : "–");

function sparkline(eq) {
  if (!eq || eq.length < 2) return "";
  const ys = eq.map((p) => p[2]), lo = Math.min(0, ...ys), hi = Math.max(0, ...ys), w = 220, h = 40;
  const x = (i) => (i / (eq.length - 1)) * w, y = (v) => h - ((v - lo) / (hi - lo || 1)) * h;
  const pts = ys.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return `<svg class="book-spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Cumulative net R of the out-of-sample record">
    <line x1="0" x2="${w}" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" stroke-opacity=".25"/>
    <polyline fill="none" stroke="currentColor" stroke-width="1.5" points="${pts}"/></svg>`;
}

function cellRow(c) {
  const r = c.record || {};
  const pick = (c.current_pick || {}).variant || "sits out";
  const ci = r.ci95 ? `${rTxt(r.ci95[0])} to ${rTxt(r.ci95[1])}` : "–";
  return `<tr><td>${esc(c.group)} <span class="muted">(${c.markets_traded}/${c.markets})</span></td><td class="mono">${r.trades || 0}</td>
    <td class="small">${esc(r.from || "–")} to ${esc(r.to || "–")}</td><td class="mono">${pctTxt(r.won_pct)}</td><td class="mono">${rTxt(r.net_r)}</td>
    <td class="mono small">${ci}</td><td class="mono">${isNum(c.random_pctl) ? num(c.random_pctl, 0) : "–"}</td><td class="small">${esc(pick)}</td>
    <td><span class="dc-action ${STATUS_TONE[shownStatus(c)] || "neutral"}">${esc(shownStatus(c).toUpperCase())}</span></td>
    <td>${sparkline(c.equity_monthly)}</td>
    <td>${r.trades ? `<a class="small" href="/api/book/export/${encodeURIComponent(c.strategy)}/${encodeURIComponent(c.group)}">CSV</a>` : ""}</td></tr>
    ${c.why_not && c.why_not.length && c.status !== "proven" ? `<tr><td colspan="11" class="small muted">${shownStatus(c) === "trial" ? "TRIAL: made money after costs in its unseen years, but not yet proven" : "Why not proven"}: ${esc(c.why_not.join("; "))}${c.replication ? ` · ${esc(c.replication)}` : ""}</td></tr>` : ""}`;
}

function renderBook(d) {
  const cells = d.cells || [];
  // most effective first: each strategy ranked by its best market group's out-of-sample net R a trade; never-traded ones last
  const best = (id) => Math.max(-99, ...cells.filter((c) => c.strategy === id).map(cellScore));
  const ordered = [...(d.strategies || [])].sort((a, b) => best(b.id) - best(a.id));
  const strat = ordered.map((s, k) => {
    const mine = cells.filter((c) => c.strategy === s.id).sort((a, b) => cellScore(b) - cellScore(a));
    const groups = Object.entries(s.groups).map(([g, v]) => `<li><b>${esc(g)}</b>: ${esc(v.t212 || (Array.isArray(v.markets) ? v.markets.join(", ") : v.markets))}; filters on the menu: ${esc((v.filters || []).join(", "))}</li>`).join("");
    return `<div class="card book-strat"><div class="card-h"><h2>${best(s.id) > -40 ? `#${k + 1} ` : ""}${esc(s.id)} ${esc(s.name)}</h2><span class="small muted">${esc(s.timeframe)} · v${s.version} · <code>${esc(s.file)}</code></span></div>
      <p class="small">${esc(s.how_it_works)}</p>
      <ul class="bullets small">${groups}</ul>
      ${mine.length ? `<div class="table-wrap"><table class="small"><thead><tr><th>Markets</th><th>Trades</th><th>Dates</th><th>Won</th><th>Net a trade</th><th>95% interval</th><th>Random pctl</th><th>Today's variant</th><th>Status</th><th>Record</th><th></th></tr></thead>
        <tbody>${mine.map(cellRow).join("")}</tbody></table></div>` : `<p class="small muted">Not run yet.</p>`}</div>`;
  }).join("");
  const eng = (d.engine || []).map((e) => `<li><b>${esc(e.id)} ${esc(e.name)}</b>: ${e.trades ? `won ${pctTxt(e.won_pct)} of ${e.trades} out-of-sample replay trades (${esc(e.from || "")} to ${esc(e.to || "")}), ${rTxt(e.net_r, 2)} a trade; status ${esc(e.status || "–")}` : "untested"}</li>`).join("");
  $("#bookBody").innerHTML = `
    <div class="card"><p class="small"><b>Order:</b> most effective first, by the best market group's out-of-sample net R a trade after costs.
      <b>TRIAL</b> = made money after costs in years that were not used to pick its settings, but not proven: trade it small, if at all.
      <b>LOSES</b> = lost money in those years. <b>TOO FEW</b> = under 30 trades, too few to judge. <b>SITS OUT</b> = never looked good enough on earlier data to be traded. Scans and emails still give
      LONG / SHORT only for proven strategies.</p>
      <p class="small">Bars to <b>${esc(d.data_end)}</b>, built ${esc(d.built)} UTC. Proof rule: ${esc(d.proof_rule)}.
      Every figure is out-of-sample: each year's (daily) or quarter's (hourly) variant is picked from earlier data only, then scored on that period.
      Costs are estimates; won % is a past rate, not a promise for the next trade. Download any record as CSV to step through it in FX Replay or TradingView.</p></div>
    ${d.combined && d.combined.trades ? `<div class="card"><div class="card-h"><h2>All strategies combined</h2></div><p class="small">Every out-of-sample record trade taken together
      (${esc(d.combined.from)} to ${esc(d.combined.to)}): <b>${d.combined.trades}</b> trades, won ${pctTxt(d.combined.won_pct)}, ${rTxt(d.combined.net_r)} a trade.
      Without S1 on stocks (most of the trades): ${d.combined.without_S1_stocks.trades} trades, ${rTxt(d.combined.without_S1_stocks.net_r)}.
      ${esc(d.combined.note)}.</p></div>` : ""}
    ${strat}
    <div class="card"><div class="card-h"><h2>S12–S18 Decision engine setups</h2></div>
      <p class="small muted">The engine's intraday setups, judged by its own out-of-sample replay (Edge Report).</p><ul class="bullets small">${eng}</ul></div>`;
}

function etfTrendCard(d, compact) {
  if (!d || !d.rows) return "";
  const rec = d.record || {}, lk = rec.locked_years, dv = rec.development;
  const list = (a) => d.rows.filter((r) => r.action === a);
  const chips = (rows, withStop) => rows.length ? rows.map((r) => `<span class="mono">${esc(r.market)}${withStop ? ` (≈${num(r.last_close, 2)}, stop ${num(r.stop_if_bought_now, 2)})` : ""}</span>`).join(", ") : "none";
  const recTxt = [lk ? `locked 2024–2026 test: <b>${lk.trades}</b> trades, won ${pctTxt(lk.won_pct)}, <b>${rTxt(lk.net_r, 2)}</b> a trade (95% range ${rTxt(lk.ci95[0], 2)} to ${rTxt(lk.ci95[1], 2)})` : "",
    dv ? `development ${esc(dv.from)} to ${esc(dv.to)}: ${dv.trades} walk-forward trades, ${rTxt(dv.net_r, 2)} a trade` : ""].filter(Boolean).join("; ");
  const prev = d.rows.filter((r) => r.would_qualify_today !== null && (r.would_qualify_today !== (r.action === "BUY" || r.action === "HOLD")));
  return `<div class="card" id="etfTrendCard"><div class="card-h"><h2>Monthly ETF trend (Invest) <span class="dc-action neutral">${esc(d.label)}</span></h2>
      <span class="small muted">month-end ${esc(d.month_end || "–")}${d.built ? ` · built ${esc(d.built)} UTC` : ""}${d.stale ? " · stale" : ""}</span></div>
    <p class="small">${esc(d.how)}</p>
    <p class="small">Record: ${recTxt || "untested"}. ${esc(d.why_label)}.</p>
    <div class="small"><b>Buy</b> (turned yes at the month-end, ${list("BUY").length}): ${chips(list("BUY"), !compact)}</div>
    <div class="small"><b>Sell</b> (turned no, ${list("SELL").length}): ${chips(list("SELL"), false)}</div>
    ${compact ? `<div class="small muted">Hold ${d.counts.HOLD} · out ${d.counts.OUT}. Full list on the Strategies page.</div>` :
      `<div class="small"><b>Hold</b> (${list("HOLD").length}): ${chips(list("HOLD"), false)}</div>
       <div class="small muted">Would change if the month ended today (preview, not a signal): ${prev.length ? prev.map((r) => esc(r.market)).join(", ") : "none"}.</div>`}
    <p class="small muted">${esc(d.instrument)}. ${esc(d.note)}</p></div>`;
}

function breakoutHoldCard(d) {
  if (!d || !d.rows) return "";
  const rec = d.record || {}, lk = rec.locked_years, wf = rec.walk_forward_etfs_wide, un = rec.unseen_markets || {};
  const list = (a) => d.rows.filter((r) => r.action === a);
  const buy = list("BUY").map((r) => `<span class="mono">${esc(r.market)} (close ${num(r.last_close, 2)}, stop ≈${num(r.stop_if_filled_at_close, 2)})</span>`).join(", ") || "none";
  const hold = list("HOLD").map((r) => `<tr><td><b>${esc(r.market)}</b></td><td>${esc(r.entry_date)}</td><td class="mono">${num(r.fill, 2)}</td><td class="mono">${num(r.last_close, 2)}</td>
      <td class="mono">${num(r.stop_next, 2)}</td><td class="mono">${rTxt(r.open_r, 2)}</td><td class="mono">${r.bars_held}</td></tr>`).join("");
  const sold = list("SOLD").map((r) => `<span class="mono">${esc(r.market)} (${esc(r.exit_date)}, ${esc(r.exit_reason)}, ${rTxt(r.net_r, 2)})</span>`).join(", ") || "none";
  const unTxt = Object.entries(un).map(([k, v]) => `${esc(k.replace(/_/g, " "))} ${rTxt(v.net_r, 2)} over ${v.trades} (since 2010 ${rTxt(v.from_2010_net_r, 2)})`).join("; ");
  const recTxt = [wf ? `walk-forward ${esc(wf.from)} to ${esc(wf.to)}: ${wf.trades} trades, ${rTxt(wf.net_r, 2)} a trade, won ${pctTxt(wf.won_pct)}` : "",
    lk ? `locked 2024–2026, one look: ${lk.trades} trades, ${rTxt(lk.net_r, 2)} a trade (${esc(lk.note)})` : "",
    unTxt ? `unseen markets: ${unTxt}` : ""].filter(Boolean).join("; ");
  return `<div class="card" id="breakoutHoldCard"><div class="card-h"><h2>Breakout long hold on ETFs (Invest, X2501) <span class="dc-action neutral">${esc(d.label)}</span></h2>
      <span class="small muted">bars to ${esc(d.last_bar || "–")}${d.built ? ` · built ${esc(d.built)} UTC` : ""}${d.stale ? " · stale" : ""}</span></div>
    <p class="small">${esc(d.how)}</p>
    <p class="small">Record (in-sample and one-look tests, not live): ${recTxt || "untested"}. ${esc(d.why_label)}.</p>
    <div class="small"><b>Breakout on the last close</b> (buy at the next open, ${list("BUY").length}): ${buy}</div>
    <div class="small"><b>Sold in the last 5 sessions</b> (${list("SOLD").length}): ${sold}</div>
    <details class="small"><summary><b>Holding</b> (${list("HOLD").length}): what the rule holds now, with the stop for the next session</summary>
      <div class="table-wrap"><table class="small"><thead><tr><th>ETF</th><th>Bought</th><th>Fill</th><th>Last close</th><th>Stop next session</th><th>Open R</th><th>Days held</th></tr></thead>
      <tbody>${hold}</tbody></table></div></details>
    <p class="small muted">${esc(d.instrument)}. ${esc(d.note)} Paper only until its forward test is judged.</p></div>`;
}

function forwardCard(f) {
  if (!f || !f.cells) return "";
  const rows = f.cells.map((c) => c.error ? `<tr><td>${esc(c.strategy)}</td><td colspan="4" class="small age-bad">${esc(c.error)}</td></tr>` :
    `<tr><td><b>${esc(c.strategy)}</b> <span class="muted small">${esc(c.group)}</span></td><td class="small">${esc(c.variant)}</td>
      <td class="mono">${c.trades} / ${c.trigger}</td><td class="small">${esc(c.estimated_judging_date || "–")}</td>
      <td class="small">${c.verdict ? (c.verdict.pass ? "<b>PASS</b>" : "<b>FAIL</b>") + ` (${c.verdict.trades} trades, ${rTxt(c.verdict.net_r, 2)} a trade)` : "in progress"}</td></tr>`).join("");
  const logs = f.cells.filter((c) => c.paper && c.paper.trades).map((c) => {
    const p = c.paper;
    const lines = p.log.slice().reverse().map((x) => `<tr><td>${esc(x.day)}</td><td><b>${esc(x.market)}</b> ${esc(x.side)}</td><td class="mono">${num(x.entry, 2)}</td>
      <td class="mono">${num(x.stop, 2)}</td><td class="small">${esc(x.exit_reason)}</td><td class="mono">${rTxt(x.net_r, 2)}</td><td class="small muted">${x.signals_that_day}</td></tr>`).join("");
    return `<details class="small"><summary><b>${esc(c.strategy)}</b>: ${p.trades} paper trade${p.trades === 1 ? "" : "s"}, ${p.won} won, total ${rTxt(p.total_r, 2)}${p.trades < 30 ? " · too few to judge" : ""}</summary>
      <div class="table-wrap"><table class="small"><thead><tr><th>Day</th><th>Trade</th><th>Entry</th><th>Stop</th><th>Exit</th><th>Result</th><th>Signals that day</th></tr></thead><tbody>${lines}</tbody></table></div></details>`;
  }).join("");
  return `<div class="card" id="forwardCard"><div class="card-h"><h2>Forward test: the strategies with a positive record</h2>
      <span class="small muted">from ${esc(f.forward_start)} · updated ${esc(f.built || "–")} UTC</span></div>
    <p class="small">Each strategy is frozen as it is today (rule and settings) and scored on new bars only. It is judged once, at ${f.trigger} trades;
      until then this shows progress, not a win rate (too few trades mean nothing). Improvements are tested on old data first and join as new rows.</p>
    <div class="table-wrap"><table class="small"><thead><tr><th>Strategy</th><th>Frozen settings</th><th>Trades</th><th>Judged about</th><th>Result</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    <h3 class="small">Daily paper trades</h3>
    <p class="small muted">Each night, for each strategy that fired that day, its best setup (the most reward after costs) is taken as an imaginary
      trade and settled on the bars that follow. No signal, no trade. Under 30 trades a total means little.</p>
    ${logs || `<p class="small muted">No paper trades yet: the first ones come from signals on or after ${esc(f.forward_start)}.</p>`}</div>`;
}

function fairCell(f) {  // finished signals only (book/fairscore.py): information, never a status
  if (!f) return "–";
  if (!f.trades) return `<span class="muted">none finished yet</span>`;
  return `<b>${rTxt(f.avg_r, 2)}</b> a trade<br><span class="muted">${f.trades} trades, ${f.signal_days} days${f.enough ? "" : ": too few"}</span>`;
}

function scoreboardCard(d) {
  if (!d || !d.rows) return "";
  const cls = { KEPT: "up", "STILL IN": "neutral", TESTING: "neutral", DROPPED: "down", ERROR: "down" };
  const row = (r) => `<tr><td><span class="dc-action ${cls[r.status] || "neutral"}" style="font-size:11px;padding:1px 6px">${esc(r.status)}</span></td>
    <td><b>${esc(r.strategy)}</b> ${esc(r.name || "")}</td><td class="small">${esc(r.group)}${r.timeframe ? ` · ${esc(r.timeframe)}` : ""}</td>
    <td class="mono">${r.trades || 0} / 100</td>
    <td class="mono">${r.trades ? rTxt(r.total_r, 2) : "–"}${r.trades && r.trades < 30 ? ' <span class="muted">(too few)</span>' : ""}</td>
    <td class="small">${fairCell(r.fair)}</td>
    <td class="small">${r.dropped_at ? `trade ${r.dropped_at.trade}, ${esc(r.dropped_at.date)}: ${esc(r.dropped_at.why)}` : r.error ? esc(r.error) : ""}</td></tr>`;
  const live = d.rows.filter((r) => r.status !== "DROPPED"), gone = d.rows.filter((r) => r.status === "DROPPED");
  const c = d.counts || {};
  return `<div class="card" id="scoreboardCard"><div class="card-h"><h2>Scoreboard: every strategy, virtually traded</h2>
      <span class="small muted">from ${esc((d.start || {}).forward_all || "")} · updated ${esc(d.built || "–")} UTC</span></div>
    <p class="small"><b>${c.KEPT || 0} kept · ${c["STILL IN"] || 0} still in · ${c.TESTING || 0} testing · ${c.DROPPED || 0} dropped.</b> ${esc(d.rules)}</p>
    <p class="small muted">${esc(d.note)} The live scanner stops showing a strategy once it is dropped.</p>
    ${d.fair_note ? `<p class="small muted">${esc(d.fair_note)}</p>` : ""}
    <div class="table-wrap"><table class="small"><thead><tr><th>Status</th><th>Strategy</th><th>Markets</th><th>Trades</th><th>Total R so far</th><th>Fair score</th><th></th></tr></thead>
    <tbody>${live.map(row).join("")}</tbody></table></div>
    ${gone.length ? `<details class="small"><summary>Dropped (${gone.length})</summary><div class="table-wrap"><table class="small"><thead><tr><th>Status</th><th>Strategy</th><th>Markets</th><th>Trades</th><th>Total R so far</th><th>Fair score</th><th>Dropped at</th></tr></thead><tbody>${gone.map(row).join("")}</tbody></table></div></details>` : ""}</div>`;
}

function labMd(t) {  // the lab's plain Markdown: headings, bullets, bold, code; everything escaped first
  const inline = (x) => esc(x).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
  let html = "", list = false;
  for (const line of String(t || "").split("\n")) {
    const li = /^\s*[-*] (.*)/.exec(line);
    if (li) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(li[1])}</li>`; continue; }
    if (list) { html += "</ul>"; list = false; }
    const h = /^(#{1,4}) (.*)/.exec(line);
    if (h) html += `<h3 class="small">${inline(h[2])}</h3>`;
    else if (line.trim().startsWith("|")) html += `<div class="mono small">${inline(line)}</div>`;
    else if (line.trim()) html += `<p class="small">${inline(line)}</p>`;
  }
  return html + (list ? "</ul>" : "");
}

function labCard(d) {
  const when = d.updated ? new Date(d.updated * 1000).toLocaleString() : "";
  const body = !d.exists || !d.entries.length
    ? `<p class="small muted">No lab notes yet. The lab runs on your Mac every night after the US close (00:30, Tuesday to Saturday) and its first notes appear here the next morning.</p>`
    : `${labMd(d.entries[0])}${d.entries.length > 1 ? `<details class="small"><summary>Earlier entries (${d.entries.length - 1})</summary>${d.entries.slice(1).map((e) => `<div style="border-top:1px solid var(--border,#ddd);margin-top:8px">${labMd(e)}</div>`).join("")}</details>` : ""}`;
  return `<div class="card" id="labCard"><div class="card-h"><h2>Strategy lab: nightly notes</h2><span class="small muted">${when ? `updated ${esc(when)}` : ""}</span></div>
    <p class="small muted">Written each night by the lab on your Mac: the day's virtual trades, the scoreboard, and (Saturdays) the strategies it tried.
      Forward numbers under 100 trades are progress, not evidence. Paper only.</p>${body}</div>`;
}

async function loadLab(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/lab");
    el.innerHTML = r.ok ? labCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

function ladderCard(d) {
  if (!d || !d.rows) return "";
  const gcls = { PASS: "up", POSITIVE: "neutral", FAIL: "down", MISSING: "neutral" };
  const vcls = { CONSISTENT: "up", "HELD UP, FADED SINCE 2010": "neutral", "PROMISING, NOT CONFIRMED": "neutral", "FAILED ON UNSEEN DATA": "down" };
  const chip = (t, c) => `<span class="dc-action ${c}" style="font-size:11px;padding:1px 6px">${esc(t)}</span>`;
  const test = (t) => `<li>${chip(t.grade, gcls[t.grade])} ${esc(t.test)}${t.trades ? `: <b>${t.trades}</b> trades, <b>${rTxt(t.avg_r, 3)}</b> a trade${t.ci95 ? ` (95% range ${rTxt(t.ci95[0], 3)} to ${rTxt(t.ci95[1], 3)})` : ""}${t.from ? `, ${esc(String(t.from).slice(0, 4))}-${esc(String(t.to || "").slice(0, 4))}` : ""}` : ": no result file"}</li>`;
  const row = (r) => `<details class="small" ${r.verdict === "CONSISTENT" ? "open" : ""}><summary>${chip(r.verdict, vcls[r.verdict])} <b>${esc(r.id)}</b> ${esc(r.name)} · ${esc(r.markets)} · ${esc(r.hold)} · passed <b>${r.passes} of ${r.of}</b> tests${r.caveat ? ` · <span class="muted">${esc(r.caveat)}</span>` : ""}</summary>
    <ul>${r.tests.map(test).join("")}
    ${r.since_2010 ? `<li>Since 2010: ${r.since_2010.trades} trades, ${rTxt(r.since_2010.avg_r, 3)} a trade</li>` : ""}
    <li>Live virtual trades: ${r.live ? `${r.live.trades}${r.live.trades ? `, ${rTxt(r.live.total_r, 2)} in all` : ""} (${esc(r.live.label)})` : "not tracked"}</li>
    <li class="muted">Costs: ${esc(r.cost)}</li></ul></details>`;
  const c = d.counts || {};
  return `<div class="card" id="ladderCard"><div class="card-h"><h2>Test ladder: every strategy that showed +R, and every test it faced</h2></div>
    <p class="small"><b>${c.CONSISTENT || 0} consistent · ${c["HELD UP, FADED SINCE 2010"] || 0} faded since 2010 · ${c["PROMISING, NOT CONFIRMED"] || 0} not confirmed · ${c["FAILED ON UNSEEN DATA"] || 0} failed on unseen data.</b>
      Core set: <b>${d.core.length ? d.core.map(esc).join(", ") : "none"}</b>.</p>
    ${(d.best || []).length ? `<h3 style="margin:10px 0 4px">Best strategies, ranked (most cautious reading first)</h3>
    <p class="small muted">Only strategies that never failed on data they weren't built on, and passed at least one such test. Ranked by the worst 95% lower bound across those tests. R a trade isn't comparable across different holds.</p>
    <div class="table-wrap"><table class="small"><thead><tr><th>#</th><th>Strategy</th><th>Hold</th><th>Unseen trades</th><th>Avg R</th><th>Worst lower 95%</th><th>Since 2010</th><th>Costs</th></tr></thead><tbody>
    ${d.best.map((b) => `<tr><td>${b.rank}</td><td><b>${esc(b.id)}</b> ${esc(b.name)}<br>${chip(b.verdict, vcls[b.verdict])}</td><td>${esc(b.hold)}</td><td class="mono">${b.unseen_trades}</td><td class="mono">${rTxt(b.unseen_avg_r, 3)}</td><td class="mono">${rTxt(b.worst_lower_95, 3)}</td><td class="mono">${b.since_2010 == null ? "–" : rTxt(b.since_2010, 3)}</td><td class="small">${esc(b.cost)}</td></tr>`).join("")}
    </tbody></table></div>` : ""}
    <p class="small muted">${esc(d.rules)} ${esc(d.note)}</p>${d.rows.map(row).join("")}</div>`;
}

async function loadLadder(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/ladder");
    el.innerHTML = r.ok ? ladderCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

function shortCard(d) {
  if (!d || !d.cells) return "";
  const cls = { SIGNIFICANT: "up", TESTING: "neutral", DROPPED: "down" };
  const yrs = (c) => c.trades_needed_if_backtest_edge_holds && c.backtest && c.backtest.trades_per_year ? (c.trades_needed_if_backtest_edge_holds / c.backtest.trades_per_year).toFixed(c.trades_needed_if_backtest_edge_holds / c.backtest.trades_per_year < 10 ? 1 : 0) : null;
  const row = (c) => `<tr><td><span class="dc-action ${cls[c.status] || "neutral"}" style="font-size:11px;padding:1px 6px">${esc(c.status)}</span></td>
    <td><b>${esc(c.id)}</b> ${esc(c.name)}<br><span class="muted">${esc(c.hold)} · ${c.markets} markets</span></td>
    <td class="mono">${c.closed}${c.open ? ` <span class="muted">(+${c.open} open)</span>` : ""}</td>
    <td class="mono">${c.closed ? rTxt(c.total_r, 2) : "–"}${c.closed && c.next_checkpoint ? ' <span class="muted">(progress)</span>' : ""}</td>
    <td class="mono">${c.next_checkpoint ? `${c.next_checkpoint} trades, ~${esc(c.next_checkpoint_est || "?")}` : "–"}</td>
    <td class="small">${c.backtest && c.backtest.trades ? `${c.backtest.trades_per_year}/yr, ${rTxt(c.backtest.avg_r, 3)} a trade` : "–"}</td>
    <td class="small">${c.trades_needed_if_backtest_edge_holds ? `~${c.trades_needed_if_backtest_edge_holds.toLocaleString()} trades (~${yrs(c)} years)` : "never: backtest average is not above 0"}</td></tr>`;
  return `<div class="card" id="shortCard"><div class="card-h"><h2>Short-term daily trial: the road to significance</h2>
      <span class="small muted">from ${esc((d.cells[0] || {}).start || "")} · updated ${esc(d.built)} UTC</span></div>
    <p class="small">The short-term daily strategies that held up, frozen, virtually traded on ${(d.cells[0] || {}).markets || 19} index markets at once so evidence arrives faster. Judged only at ${d.checkpoints.join(", ")} trades, at ${(d.confidence * 100).toFixed(2)}% confidence (corrected for ${d.strategies} strategies × ${d.checkpoints.length} looks).</p>
    <p class="small muted">${esc(d.note)} "Trades to prove it" assumes the 2015-2026 backtest edge is real and ignores same-day clustering: it is the best case.</p>
    <div class="table-wrap"><table class="small"><thead><tr><th>Status</th><th>Strategy</th><th>Closed</th><th>Total R</th><th>Next checkpoint</th><th>Backtest since 2015</th><th>Trades to prove it</th></tr></thead>
    <tbody>${d.cells.map(row).join("")}</tbody></table></div></div>`;
}

async function loadShort(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/short");
    el.innerHTML = r.ok ? shortCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

function btLabCard(d) {
  if (!d || !d.rows) return "";
  const cls = { VALIDATED: "up", PROMISING: "neutral", "INSUFFICIENT SAMPLE": "neutral", REJECTED: "down" };
  const ci = (c) => c && c[0] != null ? `${rTxt(c[0], 2)} to ${rTxt(c[1], 2)}` : "–";
  const row = (x) => `<tr><td><span class="dc-action ${cls[x.status] || "neutral"}" style="font-size:11px;padding:1px 6px">${esc(x.status)}</span></td>
    <td><b>${esc(x.strategy)}</b> ${esc(x.name)}<br><span class="muted">batch ${x.batch || 1} · ${esc(x.tf)} · ${esc(x.markets || "")}</span></td>
    <td class="mono">${x.oos_trades ?? "–"}</td><td class="mono">${x.oos_avg_r == null ? "–" : rTxt(x.oos_avg_r, 3)}</td>
    <td class="mono small">${ci(x.oos_ci95)}</td><td class="small muted">${esc(x.why || "")}</td></tr>`;
  const car = (c) => `<li><b>#${esc(String(c.catalogue))} ${esc(c.name)}</b>: ${esc(c.verdict)}. <span class="muted">${esc(c.result)}</span></li>`;
  return `<div class="card"><div class="card-h"><h2>Backtest lab: the 112-strategy brief</h2><span class="small muted">run ${esc(d.run)}</span></div>
    <p class="small"><b>${esc(d.summary)}</b></p><p class="small muted">${esc(d.note)} Out-of-sample: intraday 2023 on, daily 2017 on (FINRA short volume 2023 on, QQQ tape 2025 on); average R after Trading 212 costs.</p>
    <div class="table-wrap"><table class="small"><thead><tr><th>Status</th><th>Strategy</th><th>OOS trades</th><th>Avg R</th><th>95% interval</th><th>Why</th></tr></thead>
    <tbody>${d.rows.map(row).join("")}</tbody></table></div>
    ${(d.not_run || []).length ? `<details><summary class="small">Not run yet, and why (${d.not_run.length})</summary><ul class="small">${d.not_run.map((n) => `<li><b>#${esc(n.catalogue)} ${esc(n.name)}</b>: ${esc(n.status)}. <span class="muted">${esc(n.why)}</span></li>`).join("")}</ul></details>` : ""}
    <details><summary class="small">Tested before, carried over (${d.carried.length})</summary><ul class="small">${d.carried.map(car).join("")}</ul></details></div>`;
}

// Strategy library A-S playbook (user's call, 7 Dec 2026: keep every strategy, keep testing it live, try adjusted versions, deliver
// what qualifies to the Scan page and alerts). /api/research/library reads committed files only.
function libraryPlaybookCard(d) {
  const tone = { "MEETS THE CRITERIA": "age-ok", PROMISING: "age-ok", "NOT SUPPORTED": "age-bad" };
  const oos = (o) => (o.trades ? `${o.trades} trades, won ${o.win_pct}%, ${rTxt(o.avg_r, 3)} a trade (before costs ${rTxt(o.avg_r_gross, 3)}), ${esc(String(o.from || "").slice(0, 7))} to ${esc(String(o.to || "").slice(0, 7))}` : "no out-of-sample trades");
  const cell = (c) => `<li><b>${esc(c.group)}</b>: <span class="${tone[c.status] || ""}"><b>${esc(c.status)}</b></span> · ${oos(c.oos)}
    <span class="muted">(sat out ${c.folds_sat_out} of ${c.folds} folds${c.best_in_sample ? `; best in-sample variant ${c.best_in_sample.trades} trades ${rTxt(c.best_in_sample.avg_r, 3)}, ${rTxt(c.best_in_sample.avg_r_gross, 3)} before costs` : ""})</span>
    · live: ${c.live.trades ? `${c.live.trades} trades over ${c.live.tests} variants` : "no closed trades yet"}</li>`;
  const strat = (s) => `<details class="small"><summary><b>${esc(s.id)} ${esc(s.name)}</b> · ${esc(s.family)} · ${esc(s.horizon)} · <b>${esc(s.status)}</b>
      ${s.cells.map((c) => `<span class="${tone[c.status] || "muted"}"> [${esc(c.status)}]</span>`).join("")}${s.adjusted.length ? ` · ${s.adjusted.length} adjusted live` : ""}</summary>
      <ul>${s.cells.map(cell).join("")}${s.adjusted.map((a) => `<li>Adjusted <b>${esc(a.test)}</b> (${esc(a.group)}): ${a.trades} live trades, ${rTxt(a.avg_r, 3)} · ${esc(a.status)} · ${esc(a.label)}</li>`).join("")}</ul></details>`;
  const adj = Object.entries(d.adjusted_versions || {}).map(([id, a]) => `<li><b>${esc(id)}</b> (${esc(a.base)}, ${esc(a.group)}, from ${esc(a.start)}): ${esc(Object.entries(a.tweaks).map(([k, v]) => `${k} ${JSON.stringify(v)}`).join(", "))}. <span class="muted">${esc(a.why)}</span></li>`).join("");
  const f = d.forward || {};
  const q = (d.live || {}).qualifying || [];
  return `<div class="card"><div class="card-h"><h2>Strategy library A-S: playbook</h2><span class="small muted">backtest ${esc(d.written || "")} · ${d.n_variants || 0} variants</span></div>
    <p class="small">${Object.entries(d.counts || {}).map(([k, v]) => `${esc(k)} ${v}`).join(" · ")} (strategy x market cells). <b>${q.length ? `${q.length} qualify for the Scan page and alerts` : "Nothing qualifies for the Scan page or alerts yet"}</b>.</p>
    <p class="small">Live virtual test from ${esc(f.start || "8 Dec 2026")}: ${f.trades || 0} closed trades over ${f.n_tests || 0} tests${f.counts ? ` (testing ${f.counts.TESTING || 0}, dropped ${f.counts.DROPPED || 0}, kept ${f.counts.KEPT || 0})` : ""}${f.built ? `, updated ${esc(f.built)}` : ""}.</p>
    <p class="small muted">${esc(d.note || "")}</p>
    ${(d.strategies || []).map(strat).join("")}
    ${adj ? `<details class="small"><summary><b>Adjusted versions being tested live</b> (${Object.keys(d.adjusted_versions).length})</summary><ul>${adj}</ul></details>` : ""}</div>`;
}

async function loadLibraryPlaybook(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/library");
    el.innerHTML = r.ok ? libraryPlaybookCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

async function loadBtLab(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/lab");
    el.innerHTML = r.ok ? btLabCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

function plusRCard(d) {
  if (!d) return "";
  const row = (r) => `<tr><td><b>${esc(r.strategy)}</b> ${esc(r.name || "")}</td><td class="small">${esc(r.source)}${r.group ? ` · ${esc(r.group)}` : ""}</td>
    <td class="mono">${r.trades}</td><td class="mono">${rTxt(r.total_r, 2)}</td><td class="mono">${r.avg_r == null ? "–" : rTxt(r.avg_r, 3)}</td>
    <td class="mono">${r.won_pct == null ? "–" : r.won_pct + "%"}</td><td class="small muted">${esc(r.label)}${r.status ? ` · ${esc(r.status)}` : ""}</td></tr>`;
  const head = `<thead><tr><th>Strategy</th><th>Where</th><th>Trades</th><th>Total R</th><th>Avg R</th><th>Won</th><th></th></tr></thead>`;
  return `<div class="card" id="plusRCard"><div class="card-h"><h2>What's bringing +R (virtual trades)</h2>
      <span class="small muted">${d.with_trades} of ${d.strategies} strategies have closed trades · ${d.trades_all} trades, ${rTxt(d.total_r_all, 1)} in all</span></div>
    <p class="small muted">${esc(d.note)}${d.journal ? "" : " The live scanner's journal wasn't reachable, so its rows are missing."}</p>
    ${d.plus_r.length ? `<div class="table-wrap"><table class="small">${head}<tbody>${d.plus_r.slice(0, 40).map(row).join("")}</tbody></table></div>` : `<p class="small">Nothing is ahead yet.</p>`}
    ${d.minus_r.length ? `<details class="small"><summary>Behind or flat (${d.minus_r.length})</summary><div class="table-wrap"><table class="small">${head}<tbody>${d.minus_r.map(row).join("")}</tbody></table></div></details>` : ""}</div>`;
}

async function loadPlusR(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/plus_r");
    el.innerHTML = r.ok ? plusRCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

async function loadWorking(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/working");
    const d = await r.json();
    if (!r.ok || d.unavailable) { el.innerHTML = ""; return; }
    const R = (v) => (isNum(v) ? `${v > 0 ? "+" : ""}${num(v, 3)}R` : "–");
    const ci = (x) => (x.ci95 ? `${R(x.ci95[0])} to ${R(x.ci95[1])}` : "–");
    const t = d.total || {};
    const names = { family: "By source", side: "Long or short", entry: "Entry type", time: "Time of the fill (New York)", family_30d: "Last 30 days, by source",
      market: "By market (30+ trades)", strategy: "By strategy (30+ trades)" };
    const table = (k) => {
      let rows = (d.groups || {})[k] || [];
      if (k === "market" || k === "strategy") rows = rows.filter((x) => x.n >= 30);
      if (!rows.length) return "";
      return `<div class="sub-h">${esc(names[k])}</div><div class="table-wrap"><table class="small"><thead><tr><th>Group</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg</th><th class="num">95% range</th><th>Verdict</th></tr></thead><tbody>
        ${rows.map((x) => `<tr><td>${esc(x.group)}</td><td class="num">${x.n}</td><td class="num">${isNum(x.won_pct) ? x.won_pct + "%" : "–"}</td><td class="num">${R(x.avg_r)}</td><td class="num">${ci(x)}</td><td><b>${esc(x.label || "")}</b></td></tr>`).join("")}</tbody></table></div>`;
    };
    const hist = (d.history || []).slice(-10).map((h) => `${esc(h.date)}: ${h.total?.n ?? 0} trades, ${R(h.total?.avg_r)}${h.working?.length ? ` · working: ${esc(h.working.join(", "))}` : ""}`).join("<br>");
    el.innerHTML = `<div class="card"><div class="card-h"><h2>What's working (every virtual trade)</h2><span class="small muted">updated ${esc(d.built || "")} UK, hourly</span></div>
      <p>All settled virtual trades: <b>${t.n ?? 0}</b>, won ${t.won_pct ?? "–"}%, <b>${R(t.avg_r)}</b> a trade after costs (${ci(t)}): <b>${esc(t.label || "")}</b>.
      ${(d.working || []).length ? `Flagged WORKING: ${d.working.map((x) => esc(x.dimension + ": " + x.group)).join(", ")}.` : "Nothing is flagged WORKING yet."}</p>
      ${["family", "family_30d", "side", "entry", "time", "market", "strategy"].map(table).join("")}
      ${hist ? `<div class="sub-h">Day by day</div><p class="small mono">${hist}</p>` : ""}
      ${d.your_trades ? `<p class="small">${esc(d.your_trades.note)} ${d.your_trades.n} trades, ${R(d.your_trades.avg_r)} a trade.</p>` : ""}
      <p class="small muted">${esc(d.note || "")} Groups checked: ${d.checked_groups ?? "–"}.</p></div>`;
  } catch (e) { el.innerHTML = ""; }
}

// Trade gallery (11 Dec 2026, user's pick): a frozen chart of every settled virtual trade, filterable by strategy and outcome
const gallery = { charts: [], strategy: "", outcome: "", offset: 0 };
async function loadGallery(where, more = false) {
  const el = $(where);
  if (!el) return;
  if (!more) { gallery.charts.forEach((c) => c?.remove?.()); gallery.charts = []; gallery.offset = 0; }
  try {
    const q = new URLSearchParams({ strategy: gallery.strategy, outcome: gallery.outcome, limit: 12, offset: gallery.offset });
    const r = await fetch(`/api/book/gallery?${q}`);
    const d = await r.json();
    if (!r.ok || d.unavailable) { if (!more) el.innerHTML = ""; return; }
    const R = (v) => (isNum(v) ? `${v > 0 ? "+" : ""}${num(v, 2)}R` : "–");
    const tile = (it, k) => `<figure class="gal-tile"><div class="gal-chart" id="galC${gallery.offset + k}"></div>
      <figcaption class="small"><b>${esc(it.market)} ${it.direction === "long" ? "▲ LONG" : "▼ SHORT"}</b> · ${esc(it.strategy)} ·
        <span class="${it.realised_r > 0 ? "pos" : "neg"}">${it.realised_r > 0 ? "won" : "lost"} ${R(it.realised_r)}</span> (${esc(it.exit_reason || "")})
        <br><span class="muted">${esc(it.setup_id || "")} · closed ${new Date(it.settled_utc * 1000).toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</span></figcaption></figure>`;
    if (!more) {
      const opts = (d.strategies || []).map((s) => `<option value="${esc(s.strategy)}"${s.strategy === gallery.strategy ? " selected" : ""}>${esc(s.strategy)} (${s.trades} trades, ${s.won} won)</option>`).join("");
      el.innerHTML = `<div class="card"><div class="card-h"><h2>Trade gallery (every virtual trade, drawn)</h2><span class="small muted">${d.total} trades</span></div>
        <div class="gal-filters small"><label>Strategy <select id="galStrat"><option value="">all</option>${opts}</select></label>
          <label>Outcome <select id="galOut"><option value="">all</option><option value="win"${gallery.outcome === "win" ? " selected" : ""}>winners</option><option value="loss"${gallery.outcome === "loss" ? " selected" : ""}>losers</option></select></label></div>
        <div class="gal-grid" id="galGrid"></div><p id="galMore"></p>
        <p class="small muted">${esc(d.note || "")} Lines: entry (blue), stop (red), targets (green); markers: made, filled, exit.</p></div>`;
      $("#galStrat").addEventListener("change", (e) => { gallery.strategy = e.target.value; loadGallery(where); });
      $("#galOut").addEventListener("change", (e) => { gallery.outcome = e.target.value; loadGallery(where); });
    }
    const grid = $("#galGrid");
    if (!d.items.length && !more) grid.innerHTML = `<p class="muted">No drawn trades for this filter yet.</p>`;
    grid.insertAdjacentHTML("beforeend", d.items.map(tile).join(""));
    d.items.forEach((it, k) => {
      const ch = it.chart || {};
      const c = candleChart($(`#galC${gallery.offset + k}`), ch.bars || [], { intraday: ch.intraday, visible: (ch.bars || []).length + 2, ema50: false,
        fit: (ch.lines || []).map((l) => l.price).filter(isNum), lines: (ch.lines || []).map((l) => ({ price: l.price, color: l.color, title: l.title, style: 0 })) });
      c?._candles?.setMarkers(ch.markers || []);
      gallery.charts.push(c);
    });
    gallery.offset += d.items.length;
    $("#galMore").innerHTML = gallery.offset < d.total ? `<button type="button" class="btn small-btn" id="galMoreBtn">Show 12 more (${d.total - gallery.offset} left)</button>` : "";
    $("#galMoreBtn")?.addEventListener("click", () => loadGallery(where, true));
  } catch (e) { if (!more) el.innerHTML = ""; }
}

async function loadScoreboard(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/scoreboard");
    el.innerHTML = r.ok ? scoreboardCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

function wideCard(d) {
  const c = d.counts || {};
  const row = (r) => `<tr><td>${esc(r.strategy)}</td><td>${esc(r.name || "")}</td><td>${esc(r.group)}</td><td class="mono small">${esc(r.variant)}</td>
    <td>${esc(r.status)}</td><td>${r.trades}</td><td>${r.signal_days ?? ""}</td><td>${r.avg_r_so_far == null ? "" : num(r.avg_r_so_far, 2) + "R"}</td></tr>`;
  const best = (d.best_so_far || []).slice(0, 15);
  const fr = d.fair, fl = (fr && fr.list) || [];
  const fair = !fr ? "" : `<div class="sub-h">Fair score: strategies that hold for a week or more</div>
    <p class="small">${fr.dropped} of ${fr.long_hold_variants} such variants are dropped. ${fr.dropped_with_30_finished} of those have 30+ finished trades, and ${fr.dropped_but_positive} average above 0R on them.</p>
    <p class="small muted">${esc(fr.note)}</p>
    ${fl.length ? `<div class="table-wrap"><table class="small"><tr><th>Strategy</th><th></th><th>Markets</th><th>Variant</th><th>Closed-trades avg</th><th>Fair score</th></tr>${fl.map((r) =>
      `<tr><td>${esc(r.strategy)}</td><td>${esc(r.name || "")}</td><td>${esc(r.group)}</td><td class="mono small">${esc(r.variant)}</td><td>${rTxt(r.avg_r_so_far, 2)}</td><td>${fairCell(r.fair)}</td></tr>`).join("")}</table></div>` : ""}`;
  return `<div class="card"><div class="card-h"><h2>Wide test: every variant of every strategy</h2><span class="small muted">built ${esc(d.built || "")} · from ${esc(d.forward_start || "")}</span></div>
    <p class="small">${d.n_tests} strategy variants on every market group, virtually traded with fixed rules. KEPT ${c.KEPT || 0} · STILL IN ${c["STILL IN"] || 0} ·
      TESTING ${c.TESTING || 0} · DROPPED ${c.DROPPED || 0}. ${d.variants_with_trades || 0} variants have traded (${d.trades || 0} trades).</p>
    <p class="small muted">Kept only at 100 trades and 20 signal days with the interval above 0 at ${esc(d.bar || "")}: with this many variants, some look good by luck.
      ${esc(d.note || "")}</p>
    ${best.length ? `<table class="small"><tr><th>Strategy</th><th></th><th>Markets</th><th>Variant</th><th>Status</th><th>Trades</th><th>Days</th><th>Avg so far</th></tr>${best.map(row).join("")}</table>` : `<p class="small">No trades yet.</p>`}${fair}</div>`;
}

async function loadLog(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/log?limit=20");
    if (!r.ok) { el.innerHTML = ""; return; }
    const d = await r.json();
    if (!d.variants_logged) { el.innerHTML = ""; return; }
    const row = (x) => `<tr><td>${esc(x.strategy)}</td><td>${esc(x.name)}</td><td>${esc(x.group)}</td><td class="mono small">${esc(x.variant)}</td>
      <td>${x.trades}</td><td>${esc(x.from)} to ${esc(x.to)}</td><td>${num(x.won_pct, 1)}%</td><td>${num(x.gross_r, 2)}R</td><td>${num(x.net_r, 2)}R</td>
      <td>${x.ci95[0] == null ? "" : num(x.ci95[0], 2) + " to " + num(x.ci95[1], 2)}</td></tr>`;
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Backtest log: every strategy, variant and market</h2><span class="small muted">data to ${esc(d.data_end || "")}</span></div>
      <p class="small">${d.variants_logged} variants backtested over their whole history; ${d.with_min_trades} with 100+ trades, ${d.positive_after_costs} positive after
        costs, ${d.interval_above_0} with the 95% interval above 0. Top 20 by net R:</p>
      <table class="small"><tr><th>Strategy</th><th></th><th>Markets</th><th>Variant</th><th>Trades</th><th>Dates</th><th>Won</th><th>Gross</th><th>Net</th><th>95% interval</th></tr>
      ${(d.top || []).map(row).join("")}</table><p class="small muted">${esc(d.note)}</p></div>`;
  } catch (e) { el.innerHTML = ""; }
}

async function loadWide(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/wide");
    el.innerHTML = r.ok ? wideCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

async function loadForward(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/forward");
    el.innerHTML = r.ok ? forwardCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

async function loadEtfTrend(where, compact) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/etf_trend");
    if (!r.ok) { el.innerHTML = ""; return; }
    el.innerHTML = etfTrendCard(await r.json(), compact);
  } catch (e) { el.innerHTML = ""; }
}

async function loadBreakoutHold(where) {
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/book/breakout_hold");
    el.innerHTML = r.ok ? breakoutHoldCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}

async function showBook() {
  hideOtherViews();
  $("#bookView").hidden = false;
  $("#bookBody").innerHTML = `<p class="muted small">Loading the strategy book...</p>`;
  try {
    const r = await fetch("/api/book");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Strategy book unavailable (${r.status})`);
    renderBook(d);
    $("#bookBody").insertAdjacentHTML("afterbegin", `<div id="tradingReportBook"></div><div id="aiDeskBook"></div><div id="ladderBook"></div><div id="workingBook"></div><div id="galleryBook"></div><div id="plusRBook"></div><div id="shortBook"></div><div id="libraryBook"></div><div id="btLabBook"></div><div id="deskBook"></div><div id="trackerBook"></div><div id="calendarBook"></div><div id="rulebookBook"></div><div id="researchBook"></div><div id="scoreboardBook"></div><div id="wideBook"></div><div id="logBook"></div><div id="labBook"></div><div id="etfTrendBook"></div><div id="breakoutHoldBook"></div><div id="forwardBook"></div>`);
    window.TRADING_REPORT?.load("#tradingReportBook");
    if (typeof loadAiDesk === "function") loadAiDesk("#aiDeskBook");
    loadLadder("#ladderBook");
    loadPlusR("#plusRBook");
    loadWorking("#workingBook");
    loadGallery("#galleryBook");
    loadShort("#shortBook");
    loadLibraryPlaybook("#libraryBook");
    loadBtLab("#btLabBook");
    if (typeof loadDeskRecord === "function") loadDeskRecord("#deskBook");
    loadTracker("#trackerBook");
    loadCalendar("#calendarBook");
    if (typeof loadRulebook === "function") loadRulebook("#rulebookBook");
    loadResearch("#researchBook");
    loadScoreboard("#scoreboardBook");
    loadWide("#wideBook");
    loadLog("#logBook");
    loadLab("#labBook");
    loadEtfTrend("#etfTrendBook", false);
    loadBreakoutHold("#breakoutHoldBook");
    loadForward("#forwardBook");
  } catch (e) { $("#bookBody").innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
  $("#bookView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function signalCard(c) {
  const rec = c.record || {};
  const acc = rec.trades ? `won <b>${pctTxt(rec.won_pct)}</b> of ${rec.trades} past out-of-sample trades (${esc(rec.from)} to ${esc(rec.to)}), ${rTxt(rec.net_r, 2)} a trade` : "historical accuracy untested";
  const ev = (c.event_risk || []).slice(0, 3).map((e) => esc(e.name || e.kind || "")).join(", ");
  return `<div class="card dc-compact"><div class="dc-head"><span class="dc-action ${c.action === "WATCH" ? "neutral" : c.action === "LONG" ? "up" : "down"}">${esc(c.action)}</span>
    <div class="dc-title"><b>${esc(c.market)}</b> · <b>${esc(c.setup_id)} ${esc(c.strategy)}</b> (${esc(c.side)}, ${esc(c.timeframe)})</div></div>
    <div class="small mono">Entry ≈ ${num(c.entry, 2)} (${esc(c.entry_trigger)}) · stop ${num(c.stop, 2)} · ${isNum(c.t2) ? `T1 ${num(c.t1, 2)} · T2 ${num(c.t2, 2)} · R:R after costs ${num(c.rr_cost_adjusted, 2)}` : "no fixed target: sold at the close"}</div>
    <div class="small"><b>${esc(c.holding || "")}</b>${c.instrument ? ` · ${esc(c.instrument)}` : ""}</div>
    <div class="small">Strategy ${esc(c.setup_id)}: ${acc}. Variant: ${esc(c.variant)}.</div>
    <div class="small muted">Invalidated if ${esc(c.invalidation)}. Event risk: ${ev || "none listed"}. ${esc(c.why)}</div></div>`;
}

async function loadLiveSetups() {
  const el = $("#liveSetups");
  if (!el) return;
  try {
    const r = await fetch("/api/live_setups");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Live setups unavailable (${r.status})`);
    const rows = (d.setups || []).filter((s) => !s.bias_variant).sort((a, b) => (b.with_bias ? 1 : 0) - (a.with_bias ? 1 : 0)).map((s) => {
      const c = s.cfd_levels;
      return `<div class="card dc-compact"><div class="dc-head"><span class="dc-action neutral">${esc(s.order || s.side)}</span>
        <div class="dc-title"><b>${esc(s.cfd)}</b> · <b>${esc(s.strategy)}</b> ${esc(s.name)} · TRIAL, paper</div></div>
        ${s.how ? `<div class="small"><b>${esc(s.how)}</b></div>` : ""}
        ${c ? `<div class="small mono">CFD (approx.): limit ${num(c.entry, 2)} · stop ${num(c.stop, 2)} · T1 ${num(c.t1, 2)} · T2 ${num(c.t2, 2)}</div>` : ""}
        <div class="small mono">${esc(s.market)}: limit ${num(s.entry, 2)} · stop ${num(s.stop, 2)} · T1 ${num(s.t1, 2)} · T2 ${num(s.t2, 2)}</div>
        <div class="small">Signal ${esc(s.signal_bar)} UK · valid until ${esc(String(s.valid_until))} · <b>${esc(s.status)}</b></div>
        ${s.bias_text ? `<div class="small">${s.with_bias ? "<b>With the bias.</b> " : ""}${esc(s.bias_text)}</div>` : ""}
        <div class="small muted">${esc(s.record_text || "")}</div></div>`;
    }).join("");
    const strats = (d.strategies || []).join(", "), mkts = Object.values(d.markets || {}).join(", ");
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Live setups (every day-trade strategy under test)</h2><span class="small muted">${d.building ? "checking now" : `checked ${esc(d.built || "")} UK${d.saved_age_min != null ? ` (${d.saved_age_min} min ago, by the hourly scan)` : ""}`}</span></div>
      <p class="small muted">${strats ? `${esc(strats)}, each with its frozen settings and with every signal (no filters), on ${esc(mkts)}.` : ""} ${esc(d.note || "")}</p>
      ${rows || `<p class="small"><b>${d.building ? "Checking every market: refresh in a minute." : "No setup today yet."}</b></p>`}</div>`;
  } catch (e) { el.innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
}

async function loadIctLive() {
  const el = $("#ictLive");
  if (!el) return;
  try {
    const r = await fetch("/api/ict_live");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `ICT setups unavailable (${r.status})`);
    const rows = (d.setups || []).map((s) => {
      const c = s.cfd_levels;
      return `<div class="card dc-compact"><div class="dc-head"><span class="dc-action neutral">${esc(s.side)}</span>
        <div class="dc-title"><b>${esc(s.cfd)}</b> · <b>${esc(s.cell)}</b> ${esc(s.name)} · NOT PROVEN, paper</div></div>
        <div class="small">Swept ${esc(s.sweep)}, MSS + ${esc(String(s.zone).toUpperCase())}, signal ${esc(s.signal_uk)} UK · entry ${esc(s.entry_type)} · <b>${esc(s.status)}</b></div>
        ${c ? `<div class="small mono">CFD (approx.): entry ${num(c.entry, 2)} · stop ${num(c.stop, 2)} · T1 ${num(c.t1, 2)} · T2 ${num(c.t2, 2)}</div>` : ""}
        <div class="small mono">${esc(s.market)}: entry ${num(s.entry, 2)} · stop ${num(s.stop, 2)} · T1 (2R, half off, then breakeven) ${num(s.t1, 2)} · T2 ${num(s.t2, 2)} · flat by 15:30 New York</div></div>`;
    }).join("");
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Your ICT model: today's setups</h2><span class="small muted">${d.built ? `checked ${esc(d.built)} UK${d.saved_age_min != null ? ` (${d.saved_age_min} min ago)` : ""}` : "not checked yet"}</span></div>
      <p class="small muted">${esc(d.note || "")} New setups are pushed to your devices once.</p>
      ${rows || `<p class="small"><b>No setup today.</b> It is rare: about one alert every few weeks across US100, US500, gold and oil.</p>`}</div>`;
  } catch (e) { el.innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
}

async function loadBookSignals() {
  const body = $("#bookScanBody");
  if (!body) return;
  try {
    const r = await fetch("/api/book/signals");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Signals unavailable (${r.status})`);
    $("#bookScanAge").textContent = d.built ? `built ${d.built} UTC${d.stale ? " · stale" : ""}` : "";
    const cards = d.cards || [];
    const proven = cards.filter((c) => c.action !== "WATCH");
    body.innerHTML = (proven.length ? "" : `<p class="small"><b>No trade</b> from a proven strategy right now.${cards.length ? " Watch-only signals:" : ""}</p>`) +
      cards.slice(0, 12).map(signalCard).join("") + `<div id="etfTrendScan"></div>`;
    loadEtfTrend("#etfTrendScan", true);
  } catch (e) { body.innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#bookBtn")?.addEventListener("click", showBook);
  $("#bookClose")?.addEventListener("click", () => { $("#bookView").hidden = true; });
  // Both cards live on the Scan page: load them when it opens (and refresh while it's open), not on every page load
  // (/api/book/signals is ~650 KB).
  const scanView = $("#scanView"), last = { sig: 0, live: 0 };
  const scanOpen = () => scanView && !scanView.hidden && !document.hidden;
  const refresh = () => {
    if (!scanOpen()) return;
    const now = Date.now();
    if (now - last.sig > 10 * 60 * 1000) { last.sig = now; loadBookSignals(); }
    if (now - last.live > 5 * 60 * 1000) { last.live = now; loadLiveSetups(); loadIctLive(); }
  };
  if (scanView) new MutationObserver(refresh).observe(scanView, { attributes: true, attributeFilter: ["hidden"] });
  refresh();
  setInterval(refresh, 60 * 1000);
});

async function loadResearch(where) {
  // research forward test (research/forward_research.json): the PROMISING research strategies' virtual trades vs their backtest
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/forward");
    if (!r.ok) { el.innerHTML = ""; return; }
    const d = await r.json();
    const R = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 3)}R</span>` : "–");
    const ci = (c) => (c && isNum(c[0]) ? `${num(c[0], 2)} to ${num(c[1], 2)}` : "–");
    const rows = (d.cells || []).map((c) => `<tr><td>${esc(c.id)}</td><td class="num">${c.closed}${c.open ? ` <small class="muted">+${c.open} open</small>` : ""}</td>` +
      `<td class="num">${isNum(c.win_pct) ? c.win_pct + "%" : "–"}</td><td class="num">${R(c.avg_r)}</td><td class="num">${ci(c.ci95)}</td><td class="num">${c.profit_factor ?? "–"}</td>` +
      `<td class="num">${isNum(c.max_dd_r) ? c.max_dd_r + "R" : "–"}</td><td class="num">${c.current_losing_run ?? "–"}</td><td class="num">${R(c.last20)}</td><td class="num">${R(c.last50)}</td>` +
      `<td class="num">${R(c.backtest?.avg_r)} <small class="muted">${c.backtest?.trades ?? 0}</small></td><td>${esc(c.vs_backtest || "–")}</td><td title="${esc(c.status_note || "")}"><b>${esc(c.status === "VALIDATED" ? "ON TRACK, NOT PROVEN" : c.status)}</b></td></tr>`).join("");
    const open = (d.open || []).map((o) => `<li>${esc(o.strategy)} ${esc(o.side)} ${esc(o.symbol)} from ${esc(o.fill)} (stop ${esc(o.stop)}): ${R(o.mark_r)} now, ${o.nights} night(s), financing so far ${R(o.financing_r)} (€${o.financing_eur})</li>`).join("");
    const calls = [...(d.callouts || []).map((c) => `${esc(c.strategy)}: ${esc(c.side)} ${esc(c.symbol)} at ${esc(c.entry)}, stop ${esc(c.stop_distance)} away (${esc(c.exit)})`),
      ...(d.scheduled || []).map((c) => `${esc(c.strategy)}: ${esc(c.side)} ${esc(c.symbol)} at ${esc(c.entry)}, out at ${esc(c.exit)}; stop ${esc(c.stop)}`)].map((x) => `<li>${x}</li>`).join("");
    const p = d.portfolio || {};
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Research strategies: live vs backtest</h2><span class="small muted">virtual trades from ${esc(d.start)} · data to ${esc(d.data_to || "")} · TRIAL</span></div>
      <p class="small"><b>Best strategy right now:</b> ${d.best_now ? `${esc(d.best_now.id)} ${R(d.best_now.avg_r)} over ${d.best_now.closed} (interval ${ci(d.best_now.ci95)})` : "none yet"}. ${esc(d.best_note || "")}</p>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Closed</th><th class="num">Won</th><th class="num">Avg</th><th class="num">95% interval</th><th class="num">PF</th><th class="num">Max DD</th><th class="num">Losing run</th><th class="num">Last 20</th><th class="num">Last 50</th><th class="num">Backtest avg</th><th>vs backtest</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="sub-h">Next entries (virtual; place them yourself only if you choose to)</div><ul class="bullets small">${calls || "<li>none due</li>"}</ul>
      ${open ? `<div class="sub-h">Open virtual trades</div><ul class="bullets small">${open}</ul>` : ""}
      <p class="small">Portfolio account (${esc(p.rules || "")}): ${p.closed ?? 0} closed, ${R(p.avg_r)} a trade, ${isNum(p.equity_eur) ? "€" + p.equity_eur : "–"} at ${esc(d.sizing || "")}.</p>
      <p class="small muted">All multi-day (up to 5 days): overnight CFD financing is charged every night held, as in the backtest. Under 30 closed trades a figure is too few to judge; ON TRACK, NOT PROVEN = 30+ trades, positive and in line with the backtest, which can still be luck: never an automatic switch. Rules: research/forward_research.json.</p></div>`;
  } catch (e) { el.innerHTML = ""; }
}

async function loadCalendar(where) {
  // the strategies that held up on unseen data (research/results/2026-11-29/REPLICATION.md) and their virtual trades
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/calendar");
    if (!r.ok) { el.innerHTML = ""; return; }
    const d = await r.json();
    const f = d.forward || {}, rep = (d.replication || {}).results || {};
    const R = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 3)}R</span>` : "–");
    const ci = (c) => (c && isNum(c[0]) ? `${num(c[0], 2)} to ${num(c[1], 2)}` : "–");
    const repRows = Object.entries(rep).flatMap(([sid, ds]) => Object.entries(ds).map(([k, x]) =>
      `<tr><td>${esc(sid)}</td><td>${esc(k)}</td><td class="num">${x.trades}</td><td class="num">${x.win_pct}%</td><td class="num">${R(x.avg_r)}</td><td class="num">${ci(x.ci95)}</td><td><b>${esc(x.verdict)}</b></td></tr>`)).join("");
    const cells = (f.cells || []).map((c) => `<tr><td>${esc(c.id)} ${esc(c.name)}</td><td>${esc(c.hold)}</td><td class="num">${c.closed}${c.open ? ` <small class="muted">+${c.open} open</small>` : ""}</td><td class="num">${isNum(c.win_pct) ? c.win_pct + "%" : "–"}</td><td class="num">${R(c.avg_r)}</td><td><b>${esc(c.status === "VALIDATED" ? "ON TRACK, NOT PROVEN" : c.status)}</b></td></tr>`).join("");
    const mk = Object.entries(f.markets || {}).map(([m, s]) => `<tr><td>${esc(m)}</td><td>${esc(s.trend_condition_now || "–")}${s.trend?.position ? ` <small class="muted">rule: ${esc({ buy: "new signal", hold: "in", stopped: "stopped out " + (s.trend.stopped_on || ""), out: "out" }[s.trend.position] || s.trend.position)}</small>` : ""}</td><td>${esc(s.next_turn_of_month_entry || "–")}</td><td class="small muted">${esc(s.data_to || "")}</td></tr>`).join("");
    const open = (f.open || []).map((o) => `<li>${esc(o.strategy)} ${esc(o.market)} from ${o.fill} (${esc(o.fill_time)}), stop ${o.stop}: ${R(o.mark_r)} now, ${o.nights} nights, financing ${R(o.financing_r)} (€${o.financing_eur})</li>`).join("");
    const pf = d.portfolio || {}, best = d.best || {};
    const pfRows = Object.entries(pf.strategies || {}).map(([k, x]) => `<tr><td>${esc(k)}</td><td class="num">${x.signals ?? x.trades}</td><td class="num">${x.r_per_year > 0 ? "+" : ""}${x.r_per_year}</td><td class="num">${x.max_drawdown_pct}%</td><td class="num">${isNum(pf.eras?.["2010-2026"]?.[k]) ? (pf.eras["2010-2026"][k] > 0 ? "+" : "") + pf.eras["2010-2026"][k] : "–"}</td></tr>`).join("");
    const pc = pf.combined || {}, recent = pf.eras?.["2010-2026"]?.combined || {};
    const bestRows = (best.cells || []).map((c) => `<tr><td>${esc(c.id)} ${esc(c.name)}</td><td>${esc(c.hold)}</td><td class="num">${c.closed}${c.open ? ` <small class="muted">+${c.open} open</small>` : ""}</td><td class="num">${R(c.avg_r)}</td><td><b>${esc(c.status === "VALIDATED" ? "ON TRACK, NOT PROVEN" : c.status)}</b></td></tr>`).join("");
    const rot = best.rotation || {};
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Best strategies: the ones that held up, combined</h2><span class="small muted">results/2026-11-30-new/BEST_STRATEGIES.md</span></div>
      <p class="small">Combined at 0.5% risk per signal: <b>${pc.pct_per_year_at_0_5 > 0 ? "+" : ""}${pc.pct_per_year_at_0_5 ?? "–"}% a year</b> since 1980 (max drawdown ${pc.max_drawdown_pct ?? "–"}%), <b>${recent.pct_per_year_at_0_5 > 0 ? "+" : ""}${recent.pct_per_year_at_0_5 ?? "–"}% a year since 2010</b>. The strategies barely move together, which is why combining helps.</p>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th class="num">Signals</th><th class="num">R a year</th><th class="num">Max DD</th><th class="num">R a year since 2010</th></tr></thead><tbody>${pfRows}</tbody></table></div>
      <div class="sub-h">New ones in virtual trading (from ${esc(best.start || "")})</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th>Hold</th><th class="num">Closed</th><th class="num">Avg</th><th>Status</th></tr></thead><tbody>${bestRows}</tbody></table></div>
      <p class="small">Index rotation holds now: <b>${esc((rot.hold_cfd || []).join(", ") || "–")}</b> (after the ${esc(rot.month_end || "")} month-end).</p></div>
    <div class="card"><div class="card-h"><h2>What held up on unseen data</h2><span class="small muted">one-look replication · virtual trades from ${esc(f.start || "")}</span></div>
      <p class="small">Every strategy that had shown positive R was re-run, rules frozen, on data none had seen: US indices 1962-92, 15 international indices, 2016-19 and new markets for U17 / H1. Turn of the month and the monthly index trend replicated; the dip-buy only abroad; the ensemble, U17 and H1 failed.</p>
      ${(d.replication || {}).era_note ? `<p class="small age-warn"><b>But:</b> ${esc(d.replication.era_note)}</p>` : ""}
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th>New data</th><th class="num">Trades</th><th class="num">Won</th><th class="num">Avg after costs</th><th class="num">95% interval</th><th>Verdict</th></tr></thead><tbody>${repRows}</tbody></table></div>
      <div class="sub-h">Their virtual trades on your index CFDs</div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Strategy</th><th>Hold</th><th class="num">Closed</th><th class="num">Won</th><th class="num">Avg</th><th>Status</th></tr></thead><tbody>${cells}</tbody></table></div>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Market</th><th>Trend rule now</th><th>Next turn-of-month entry (open)</th><th>Data to</th></tr></thead><tbody>${mk}</tbody></table></div>
      ${open ? `<div class="sub-h">Open virtual trades</div><ul class="bullets small">${open}</ul>` : ""}
      <p class="small muted">Trend rule: in at the open after a month-end close above its 210-day average and above its level a year earlier; out after the first month-end that fails (long hold: CFD financing every night). Under 30 closed trades a figure is too few to judge. ${esc(f.sizing || "")}</p></div>`;
  } catch (e) { el.innerHTML = ""; }
}

async function loadTracker(where) {
  // live profitability tracker: every promising strategy's virtual record next to its backtest (research/tracker.py, nightly)
  const el = $(where);
  if (!el) return;
  try {
    const r = await fetch("/api/research/tracker");
    if (!r.ok) { el.innerHTML = ""; return; }
    const d = await r.json();
    const R = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 3)}R</span>` : "–");
    const eur = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}€${num(x, 0)}</span>` : "–");
    const tierName = { 1: "Tier 1: core (steady since 2010)", 2: "Tier 2: held up, faded since 2010", 3: "Tier 3: watch" };
    const rows = (t) => d.rows.filter((x) => x.tier === t).map((x) => `<tr title="${esc(x.evidence)}"><td>${esc(x.id)} ${esc(x.name)}</td><td>${esc(x.hold)}</td>` +
      `<td class="num">${x.closed}</td><td class="num">${isNum(x.win_pct) ? x.win_pct + "%" : "–"}</td><td class="num">${R(x.avg_r)}</td><td class="num">${R(x.total_r)}</td>` +
      `<td class="num">${eur(x.eur)}</td><td class="num">${isNum(x.max_dd_r) ? x.max_dd_r + "R" : "–"}</td><td class="num">${x.ci95 ? `${num(x.ci95[0], 2)} to ${num(x.ci95[1], 2)}` : "–"}</td>` +
      `<td class="num">${R(x.backtest_avg_r)}</td><td>${esc(x.vs_backtest || "–")}</td><td title="${esc(x.note || "")}"><b>${esc(x.status)}</b></td></tr>`).join("");
    const head = `<thead><tr><th>Strategy</th><th>Hold</th><th class="num">Closed</th><th class="num">Won</th><th class="num">Avg</th><th class="num">Total</th><th class="num">€ at 0.5%</th><th class="num">Max DD</th><th class="num">95% interval</th><th class="num">Backtest avg</th><th>vs backtest</th><th>Status</th></tr></thead>`;
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Live test: profitability tracker</h2><span class="small muted">virtual trades · updated ${esc(d.built)} UTC</span></div>
      <p class="small">${d.summary.closed_trades} closed virtual trades so far. Core strategies: ${R(d.summary.tier1_total_r)} (${eur(d.summary.tier1_eur)} on €${num(d.account_eur, 0)} at ${d.risk_pct}% a trade).</p>
      ${[1, 2, 3].map((t) => `<div class="sub-h">${tierName[t]}</div><div class="table-wrap"><table class="jtable">${head}<tbody>${rows(t)}</tbody></table></div>`).join("")}
      <p class="small muted">${esc(d.note)}</p></div>`;
  } catch (e) { el.innerHTML = ""; }
}
