"use strict";
// Trading report (Strategies page) and Outlook by timeframe (Scan page). Display only: neither changes a card, a gate or an alert.
(() => {
  const R = (v, d = 3) => (isNum(v) ? `${v > 0 ? "+" : ""}${num(v, d)}R` : "–");
  const table = (head, rows) => `<div class="table-wrap"><table class="small"><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  const tr = (cells) => `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;

  function reportCard(d) {
    const v = d.virtual, t = v && v.total;
    const best = d.best.map((b) => tr([`<b>${esc(b.id)}</b> ${esc(b.name)}`, esc(b.verdict), esc(b.hold), b.unseen_trades,
      R(b.unseen_avg_r), R(b.worst_lower_95), R(b.since_2010), b.live ? b.live.closed : "–", `${b.ready.passed} of ${b.ready.of}: <b>${b.ready.ready ? "READY" : "NOT READY"}</b>`]));
    const held = d.held.map((x) => tr([`<b>${esc(x.strategy)}</b>`, `${esc(x.market)} ▲ LONG`, esc(x.since), x.entry, x.stop, R(x.now_r, 2), esc(x.exit), esc(x.kind)]));
    const next = d.next.map((x) => tr([`<b>${esc(x.strategy)}</b>`, esc(x.market), esc(x.entry), esc(x.exit), esc(x.stop)]));
    return `<div class="card" id="tradingReport"><div class="card-h"><h2>Trading report</h2><span class="small muted">${esc(d.built)}</span></div>
      <p><b>${esc(d.note)}</b></p>
      <div class="sub-h">What held up on historical data</div>${table(["Strategy", "Verdict", "Hold", "Unseen trades", "Average", "Worst lower 95%", "Since 2010", "Virtual closed", "Real-money checks"], best)}
      <ul class="small muted">${d.best.filter((b) => b.caveat).map((b) => `<li><b>${esc(b.id)}</b>: ${esc(b.caveat)}</li>`).join("")}</ul>
      <p class="small muted">The checks: ${d.ready_rules.map(esc).join("; ")}.</p>
      ${d.intraday ? `<p class="small">Intraday setups on the CFD markets lose: ${d.intraday.n} replayed trades (2016-2026), ${R(d.intraday.expectancy_r)} a trade after costs.</p>` : ""}
      <div class="sub-h">Virtual trades</div>${t ? `<p class="small">${t.n} settled, won ${t.won_pct}%, <b>${R(t.avg_r)}</b> a trade after costs: <b>${esc(t.label)}</b>. Positive with 30+ trades: ${v.positive_30.map((x) => `${esc(x.group)} ${R(x.avg_r)} (${x.n}, ${esc(x.label)})`).join(", ") || "none"}.</p>` : `<p class="small muted">Unavailable right now.</p>`}
      <div class="sub-h">Held now by the best-supported strategies</div>${table(["Strategy", "Market", "Since", "Entry", "Stop", "Now", "Way out", "Kind"], held)}
      <p class="small"><b>ETF-TREND</b> after the ${esc(d.trend.month_end || "–")} month-end: new buys ${esc(d.trend.BUY.join(", ") || "none")}; holds ${esc(d.trend.HOLD.join(", ") || "none")}.</p>
      <div class="sub-h">Next dated entries</div>${table(["Strategy", "Market", "In", "Out", "Stop"], next)}
      <p class="small muted">Paper only. The system never places orders.</p></div>`;
  }

  async function load(where) {
    const el = $(where);
    if (!el) return;
    try {
      const r = await fetch("/api/book/trading_report");
      el.innerHTML = r.ok ? reportCard(await r.json()) : "";
    } catch (e) { el.innerHTML = ""; }
  }

  let asked = 0;
  async function outlook(sym) {
    const el = $("#outlookBody"), id = ++asked;
    el.innerHTML = `<p class="small muted">Loading…</p>`;
    let d;
    try { d = await (await fetch(`/api/outlook?symbol=${encodeURIComponent(sym)}`)).json(); } catch (e) { d = { ok: false, note: "Outlook unavailable." }; }
    if (id !== asked) return;
    if (!d.ok) { el.innerHTML = `<p class="small">${esc(d.note || d.detail || "Outlook unavailable.")}</p>`; $("#outlookAsOf").textContent = ""; return; }
    $("#outlookAsOf").textContent = `${d.market}: close of ${d.as_of}`;
    const px = (v) => num(v, v < 10 ? 4 : 2);
    el.innerHTML = `<p class="small"><b>${esc(d.market)}</b> last completed close ${px(d.last_close)}, ${d.above200 ? "▲ above" : "▼ below"} its 200-day average.</p>
      ${table(["Timeframe", "Chance of a higher close", "Usual range (8 times in 10)", "Did it pass testing?"], d.rows.map((r) => tr([`<b>${esc(r.horizon)}</b>`,
        `${num(r.p_up, 0)}%${r.tested ? ` <span class="muted">(usual ${num(r.base, 0)}%)</span>` : ` <span class="muted">(past average)</span>`}`,
        `${px(r.low)} to ${px(r.high)} <span class="muted">(${num(r.low_pct, 1)}% to +${num(r.high_pct, 1)}%)</span>`,
        `Direction: <b>${r.tested ? "yes" : "no"}</b> · Range: <b>${r.range_ok ? "yes" : "no"}</b>`])))}
      <p class="small muted">Where direction failed its test, the chance is only how often this group of markets rose in the past, and says nothing about ${esc(d.market)} today. The range comes from recent volatility: use it to judge whether a stop or target is realistic. Completed daily bars; a past record, not a forecast you can rely on.</p>`;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const f = $("#outlookForm"), view = $("#scanView");
    if (!f || !view) return;
    f.addEventListener("submit", (e) => { e.preventDefault(); outlook($("#outlookSym").value.trim() || "US500"); });
    const first = () => { if (!view.hidden && !asked) outlook("US500"); };
    new MutationObserver(first).observe(view, { attributes: true, attributeFilter: ["hidden"] });
    first();
  });
  window.TRADING_REPORT = { load };
})();
