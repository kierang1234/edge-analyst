"use strict";
// "Every setup now, with its history" (user's call, 1 Dec 2026): the 15-minute GitHub job's saved list (/api/setuplist).
// Each card: market, side, rule, chart with entry / stop / targets, how often past trades of the rule won, the R to the targets after
// costs, the rule's average result, how many past trades that is, and whether the history made or lost money. Nothing is hidden for
// losing; nothing is called proven unless it is. Relies on $, esc, num, isNum, cssVar, candleChart (app.js).

const SL = { charts: [] };
const SL_TONE = ["good", "ok", "meh", "bad", "muted"];

function slCard(s, i) {
  const h = s.history || {};
  const tone = SL_TONE[s.verdict_rank ?? 4];
  const c = s.cfd_levels;
  const lv = isNum(s.entry) ? `<div class="small mono">Entry ${num(s.entry, 2)} · stop ${num(s.stop, 2)} · T1 ${num(s.t1, 2)}${isNum(s.t2) ? ` · T2 ${num(s.t2, 2)}` : ""}${s.symbol && s.symbol !== s.market ? ` (${esc(s.symbol)})` : ""}</div>` : "";
  const cfd = c ? `<div class="small mono">${esc(s.market)} CFD (approx.): entry ${num(c.entry, 2)} · stop ${num(c.stop, 2)} · T1 ${num(c.t1, 2)} · T2 ${num(c.t2, 2)}</div>` : "";
  const mk = s.history_market ? `<div class="small muted">On ${esc(s.symbol)} alone: ${esc(`${s.history_market.trades} trades, won ${s.history_market.won_pct}%, ${s.history_market.avg_r >= 0 ? "+" : ""}${s.history_market.avg_r}R a trade`)}.</div>` : "";
  return `<div class="card sl-card sl-${tone} sl-c-${s.colour || "orange"}">
    <div class="sl-light ${s.colour || "orange"}">${{ green: "GREEN: passes every quality check", orange: "ORANGE: watch (not proven or too few trades)", red: "RED: skip (losing record, losing live, or late)" }[s.colour || "orange"]}</div>
    ${s.family_label ? `<div class="sl-family ${esc(s.family || "")}"><b>${esc(s.family_label)}</b> · ${esc(s.family_note || "")}</div>` : ""}
    ${String(s.status || "").startsWith("armed") ? `<div class="sl-armed">WAIT FOR TRIGGER: not a trade yet. Enter only if ${esc(s.condition || "its trigger happens")}; if it doesn't, there is no trade.</div>` : ""}
    <div class="sl-badges"><span class="sl-badge ${s.significant ? "sig" : "nosig"}">${esc(s.significance || "")}</span>
      <span class="sl-badge ${(s.yours || {}).avg_r > 0 ? "you-good" : (s.yours ? "you-bad" : "")}">${esc(s.worked_for_you || "")}</span></div>
    ${s.alert ? `<div class="sl-alert">QUALITY SETUP: ${esc(s.alert_why || "")}</div>` : ""}
    ${s.late ? `<div class="sl-late">${esc(s.late_text)}</div>` : ""}
    ${s.matches_yours ? `<div class="sl-yours-badge">Matches your winning trades</div>` : ""}
    <div class="sl-head"><span class="sl-side ${s.side === "LONG" ? "long" : "short"}">${esc(s.side)}</span>
      <div><b>${esc(s.market)}</b> · <b>${esc(s.strategy)}</b> ${esc(s.name)}<div class="small muted">${esc(s.timeframe)} · ${esc(s.source)} · ${esc(s.status || "")}${s.stale ? " · data delayed" : ""}</div></div></div>
    ${slBrief(s)}
    ${(s.chart?.bars || []).length && isNum(s.entry) ? `<div class="sl-chart" id="slChart${i}"></div><div class="small muted">Chart: completed candles. Entry, stop (-1R) and targets (with their R after costs) are drawn as lines.</div>` : ""}
    <div class="sl-stats">
      <div><div class="k">Past win rate</div><div class="v">${isNum(h.won_pct) ? `${num(h.won_pct, 0)}%` : "untested"}</div><div class="sub">${isNum(h.trades) ? `${Number(h.trades).toLocaleString()} past trades` : ""}</div></div>
      <div><div class="k">R to targets (after costs)</div><div class="v">${isNum(s.r_t1) ? `${num(s.r_t1, 2)}R` : "—"}${isNum(s.r_t2) ? ` / ${num(s.r_t2, 2)}R` : ""}</div><div class="sub">${isNum(s.r_t1) ? (isNum(s.r_t2) ? "T1 / T2" : "T1") : "rule exit"}</div></div>
      <div><div class="k">Average result</div><div class="v ${isNum(h.avg_r) ? (h.avg_r > 0 ? "age-ok" : "age-bad") : ""}">${isNum(h.avg_r) ? `${h.avg_r > 0 ? "+" : ""}${num(h.avg_r, 3)}R` : "—"}</div><div class="sub">a trade, historically</div></div>
    </div>
    ${s.yours_text || s.yours_caution ? `<div class="sl-yours small"><b>Your record:</b> ${esc(s.yours_text || "")}${s.yours_caution ? ` <b>${esc(s.yours_caution)}</b>` : ""}</div>` : ""}
    <div class="small"><b class="sl-verdict">History: ${esc(s.verdict)}.</b> ${esc(s.history_text)}</div>
    ${isNum(h.gross_r) && isNum(h.cost_r) ? `<div class="small">Before costs ${h.gross_r > 0 ? "+" : ""}${num(h.gross_r, 3)}R a trade · Trading 212 cost ${num(h.cost_r, 3)}R a trade · after costs ${h.avg_r > 0 ? "+" : ""}${num(h.avg_r, 3)}R.</div>` : ""}
    ${s.history_all && s.source === "engine" && isNum(s.history_all.avg_r) ? `<div class="small muted">All markets incl. single stocks: ${Number(s.history_all.trades).toLocaleString()} trades, ${s.history_all.avg_r > 0 ? "+" : ""}${num(s.history_all.avg_r, 3)}R a trade (stock CFDs cost far more).</div>` : ""}
    ${s.live && s.live.trades ? `<div class="small"><b>Live forward record</b> (CFD markets): ${s.live.trades} trades, ${s.live.avg_r > 0 ? "+" : ""}${num(s.live.avg_r, 3)}R a trade.</div>` : ""}
    ${mk}
    <div class="small"><b>${esc(s.order || "")}</b>${s.condition ? ` · ${esc(s.condition)}` : ""}</div>${lv}${cfd}
    ${s.how ? `<div class="small muted">${esc(s.how)}</div>` : ""}
    ${s.bias_text ? `<div class="small muted">${esc(s.bias_text)}</div>` : ""}
    ${s.invalidation ? `<div class="small muted">Invalidated by: ${esc(String(s.invalidation))}.</div>` : ""}
    ${(s.quality || []).length ? `<details class="sl-ctx"><summary class="small"><b>Quality: ${s.quality_passed} of 8 checks</b>${s.alert ? "" : ` (${esc(s.alert_why || "")})`}</summary><ul class="small">${s.quality.map((q) => `<li>${q.ok ? "✔" : "✘"} ${esc(q.check)}</li>`).join("")}</ul></details>` : ""}
    ${slContext(s.context)}
    ${/^(armed|waiting)/.test(String(s.status || "")) && !s.late ? `<button type="button" class="btn small-btn sl-watch" data-key="${esc(s.key)}">Email me when to take it</button>` : ""}
    ${s.plan && !s.late ? `<div class="sl-plan small"><b>ORDER TICKET: do these in order</b>${s.code ? ` <b class="mono">CODE ${esc(s.code)}</b>` : ""} (${esc(s.plan.type)} order, prices on ${esc(s.plan.where)})${s.plan.headline ? `<div class="mono"><b>${esc(s.plan.headline)}</b></div>` : ""}<ol>${s.plan.steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ol></div>` : ""}
    ${s.platform ? `<div class="sl-platform small"><b>On your Trading 212 platform (approx.):</b> entry ${num(s.platform.entry, 2)} · stop ${num(s.platform.stop, 2)} · T1 ${num(s.platform.t1, 2)}${isNum(s.platform.t2) ? ` · T2 ${num(s.platform.t2, 2)}` : ""} <span class="muted">(${esc(s.platform_note || "")})</span></div>` : ""}
  </div>`;
}

// the plain-English call (user's request, 7 Dec 2026): what to do, why (technical ✔ / ✘, fundamentals), the odds from its past record,
// the payoff, and what each number means. Built in code (setuplist.brief); nothing is a real-money go-ahead until a rule is proven.
function slBrief(s) {
  const b = s.brief;
  if (!b) return "";
  const tone = { "PAPER TRADE": "good", "WATCH ONLY": "meh", "SKIP": "bad" }[b.go] || "muted";
  const mark = (a) => (a === true ? "✔" : a === false ? "✘" : "•");
  const li = (xs) => `<ul class="small">${xs.filter(Boolean).map((x) => `<li>${x}</li>`).join("")}</ul>`;
  return `<div class="sl-brief ${tone}">
    <div class="sl-call">THE CALL: ${esc(b.go)}</div><div class="small">${esc(b.go_text)}</div>
    <div class="sub-h">Why: technical analysis <span class="muted">(${esc(b.technical_summary)})</span></div>
    ${li((b.technical || []).map((t) => `<span class="sl-mk ${t.agrees === true ? "ok" : t.agrees === false ? "no" : ""}">${mark(t.agrees)}</span> ${esc(t.text)}`))}
    <div class="sub-h">Why: fundamentals, news and the rule</div>${li((b.fundamental || []).map(esc))}
    <div class="sub-h">The odds (its past record)</div>${li([esc(b.odds), b.edge ? esc(b.edge) : "", b.breakeven ? esc(b.breakeven) : ""])}
    <div class="sub-h">What it could make</div>${li([esc(b.payoff)])}
    ${b.market_fit ? `<div class="sub-h">Does it suit today's market?</div>${li([`<span class="${b.market_fit_label === "suits today" ? "age-ok" : b.market_fit_label === "loses here" ? "age-bad" : ""}">${esc(b.market_fit)}</span>`])}` : ""}
    <details class="small"><summary>What these numbers mean</summary><ul>${(b.meaning || []).map(([k, v]) => `<li><b>${esc(k)}</b>: ${esc(v)}</li>`).join("")}</ul></details>
  </div>`;
}

// Every strategy ranked by how it did in past markets like today's (user's request, 8 Dec 2026; quantscreen/regime_fit.py)
function slFitCard(d) {
  const rows = d.strategy_fit || [];
  const r = d.regime || {};
  if (!rows.length) return "";
  const cls = { "suits today": "age-ok", "loses here": "age-bad" };
  const rec = (x) => (x && x.trades ? `${x.trades} trades, ${x.avg_r > 0 ? "+" : ""}${num(x.avg_r, 3)}R, won ${num(x.won_pct, 0)}%` : "none");
  const tr = (x) => `<tr><td><b>${esc(x.id)}</b>${x.live_now ? ` <span class="sl-badge sig">setup now</span>` : ""}<div class="small muted">${esc((x.sources || []).join("; "))}</div></td>
    <td class="${cls[x.fit] || ""}"><b>${esc(x.fit)}</b></td><td class="mono small">${rec(x.today)}</td><td class="mono small">${rec(x.all)}</td></tr>`;
  const top = rows.filter((x) => x.fit_rank <= 1);
  return `<div class="card"><div class="card-h"><h2>Today's market and the strategies that suit it</h2></div>
    <p class="small"><b>${esc(r.regime || "unknown")}</b>${r.text ? `: ${esc(r.text.split(": ").slice(1).join(": "))}` : ` (${esc(r.why || "no data")})`}</p>
    <p class="small">${top.length ? `Best suited now: ${top.map((x) => `<b>${esc(x.id)}</b> (${esc(x.fit)})`).join(", ")}.` : "No strategy has a positive record in markets like today's."}
      ${rows.length} strategies with a dated record are listed, best suited first; "setup now" marks those with a setup on this page.</p>
    <p class="small muted">${esc(d.regime_note || "")}</p>
    <details><summary class="small">All ${rows.length} strategies in markets like today's</summary>
    <div class="table-wrap"><table class="small"><thead><tr><th>Strategy</th><th>Fit today</th><th>In markets like today's</th><th>In all markets</th></tr></thead>
    <tbody>${rows.map(tr).join("")}</tbody></table></div></details></div>`;
}

function slContext(c) {
  if (!c) return "";
  const list = (xs) => `<ul class="small">${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  const ev = (c.events || []).length ? list(c.events) : `<span class="small muted"> none found</span>`;
  const nw = (c.news || []).length ? list(c.news) : `<span class="small muted"> none in the last 24h</span>`;
  const fl = (c.filings || []).length ? `<div class="small"><b>Insider / Congress / contracts:</b></div>${list(c.filings)}` : "";
  return `<details class="sl-ctx"><summary class="small"><b>Context:</b> ${(c.events || []).length} event${(c.events || []).length === 1 ? "" : "s"} in the window ·
    ${(c.news || []).length} news item${(c.news || []).length === 1 ? "" : "s"}${fl ? " · filings" : ""}</summary>
    <div class="small"><b>Events in the trade's window:</b>${ev}</div><div class="small"><b>News:</b>${nw}</div>${fl}
    ${c.backdrop ? `<div class="small"><b>Backdrop:</b> ${esc(c.backdrop)}</div>` : ""}</details>`;
}

async function loadSetupList() {
  const el = $("#setupList");
  if (!el) return;
  try {
    const r = await fetch("/api/setuplist");
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Setup list unavailable (${r.status})`);
    SL.charts.forEach((c) => { try { c.remove(); } catch { /* gone */ } });
    SL.charts = [];
    // user's request (1 Dec 2026): highest past win rate first (a past rate, not a forecast); untested last
    // green (passes every quality check) first, then orange (not proven / thin), then red (losing, late or missed); within each, the
    // highest past win rate first (a past rate, not a forecast)
    const ORDER = { green: 0, orange: 1, red: 2 };
    // then how well its strategy suits today's market (8 Dec 2026), then the past win rate
    const rows = (d.setups || []).slice().sort((a, b) => ((ORDER[a.colour] ?? 1) - (ORDER[b.colour] ?? 1))
      || (((a.fit || {}).rank ?? 3) - ((b.fit || {}).rank ?? 3))
      || (((b.history || {}).won_pct ?? -1) - ((a.history || {}).won_pct ?? -1))
      || (((b.history || {}).avg_r ?? -9) - ((a.history || {}).avg_r ?? -9)));
    const pos = rows.filter((s) => s.alert).length;
    const quiet = (d.no_setup || []).length ? `<p class="small muted">No setup right now on ${esc(d.no_setup.join(", "))}.</p>` : "";
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Every setup now, with its history</h2><span class="small muted">${d.built ? `checked ${esc(d.built)} UK${d.saved_age_min != null ? ` (${d.saved_age_min} min ago)` : ""}` : ""}</span></div>
      <p class="small">${rows.length} setup${rows.length === 1 ? "" : "s"} · <b>${pos} pass the quality checks</b> (only these are e-mailed). Sorted by past win rate, highest first: how often past trades of the same rule won (not a forecast; read it with the average R beside it). Under 30 past trades is too few to judge. Paper / demo until a rule is proven.</p>
      ${quiet}${(d.lessons || []).length ? `<div class="sl-lessons small"><b>Your lessons so far</b> (from your journal, updated with every trade you log):<ul>${d.lessons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
      ${d.families ? `<p class="small"><b>Two kinds of setup, labelled on every card:</b> ${d.families.daily_held_up || 0} daily strategy setup${(d.families.daily_held_up || 0) === 1 ? "" : "s"} that held up on unseen data (green label) · ${(d.families.intraday_lost || 0) + (d.families.intraday || 0)} intraday setup${((d.families.intraday_lost || 0) + (d.families.intraday || 0)) === 1 ? "" : "s"} (${d.families.intraday_lost || 0} from rules that lost money in testing, red label). No intraday rule has passed after costs: they're shown for information and virtual tracking.</p>` : ""}
      <p class="small muted">${esc(d.intraday_note || d.note || "")}</p></div>
      ${slFitCard(d)}<div class="sl-list">${rows.map(slCard).join("")}</div><div id="playbookCard"></div>`;
    loadPlaybook();
    rows.forEach((s, i) => {
      const box = $(`#slChart${i}`);
      if (!box) return;
      const lines = [
        { price: s.entry, color: cssVar("--text"), title: "Entry", style: 2 },
        { price: s.stop, color: cssVar("--bear"), title: "Stop -1R", style: 2 },
        { price: s.t1, color: cssVar("--bull"), title: isNum(s.r_t1) ? `T1 +${num(s.r_t1, 1)}R` : "T1", style: 2 },
        { price: s.t2, color: cssVar("--bull"), title: isNum(s.r_t2) ? `T2 +${num(s.r_t2, 1)}R` : "T2", style: 2 },
      ].filter((l) => isNum(l.price));
      const ch = candleChart(box, s.chart.bars, { intraday: true, lines, ema50: false, visible: 80, fit: lines.map((l) => l.price) });
      if (ch) SL.charts.push(ch);
    });
  } catch (e) {
    el.innerHTML = `<div class="card"><p class="small age-bad">${esc(e.message)}</p></div>`;
  }
}

document.addEventListener("DOMContentLoaded", () => {  // loaded when the Scan view opens (showScanView), refreshed while it's open
  setInterval(() => { if (!$("#scanView")?.hidden) loadSetupList(); }, 5 * 60 * 1000);
});


document.addEventListener("click", async (ev) => {
  const b = ev.target.closest(".sl-watch");
  if (!b) return;
  b.disabled = true;
  try {
    const r = await fetch("/api/setuplist/watch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: b.dataset.key }) });
    const d = await r.json().catch(() => ({}));
    b.textContent = r.ok ? "Watching: you'll get an e-mail when it triggers" : (d.detail || "Couldn't watch it");
  } catch { b.textContent = "Couldn't watch it"; b.disabled = false; }
});

async function loadPlaybook() {
  const el = $("#playbookCard");
  if (!el) return;
  try {
    const d = await (await fetch("/api/playbook")).json();
    const strat = (d.strategies || []).map((x) => `<li><b>${esc(x.strategy)}</b>: ${x.reviewed} reviewed (${x.alerts} virtual, ${x.yours} yours), won ${x.won}, average ${x.avg_r ?? "–"}R. ${esc((x.suggestions || []).join(" ") || x.note || "")}<div class="muted">${esc(x.rule || "")}</div></li>`).join("");
    const revs = (d.reviews || []).slice(0, 12).map((r) => `<li><b>${esc(r.side.toUpperCase())} ${esc(r.market)}</b> · ${esc(r.setup)} · ${r.source === "alert" ? "virtual" : "your trade"} · ${r.result_r != null ? `${r.result_r > 0 ? "+" : ""}${num(r.result_r, 2)}R` : "not filled"}${r.mfe_day_r != null ? ` · best move ${num(r.mfe_day_r, 2)}R, worst against ${num(r.mae_day_r, 2)}R` : ""}<ul>${(r.findings || []).map((f) => `<li>${esc(f)}</li>`).join("")}</ul></li>`).join("");
    el.innerHTML = `<div class="card"><div class="card-h"><h2>Playbook: strategies we use, reviewed</h2><span class="small muted">${esc(d.built || "")}</span></div>
      <p class="small muted">${esc(d.note || "")}</p>${strat ? `<div class="sub-h">Findings per strategy</div><ul class="small">${strat}</ul>` : ""}
      ${revs ? `<div class="sub-h">Latest trade reviews</div><ul class="small">${revs}</ul>` : ""}</div>`;
  } catch (e) { el.innerHTML = ""; }
}
