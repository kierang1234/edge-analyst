"use strict";
// Setups (Prompt 6): only setups that passed validation may produce a trade. Today none has, so the page
// says "No trade" and shows the closest near-misses with what they still need. Relies on app.js helpers.

const SETUP_NAME = {
  daily_pullback_uptrend: "Daily pullback in an uptrend", tight_base_breakout: "Tight-base breakout",
  weekly_momentum_rotation: "Weekly momentum rotation",
};
const FAIL_TEXT = {
  sample: "too few holdout trades", bootstrap_lower_above_0: "confidence interval includes zero",
  deflated_sharpe: "Deflated Sharpe below 0.95", pbo: "overfitting check (PBO)", costs_doubled: "loses with costs doubled",
  cfd_costs: "loses with CFD costs", not_survivorship_biased: "tested only on today's winners (survivorship bias)",
};

function showSetups() {
  if (typeof stopScanLive === "function") stopScanLive();
  for (const id of ["#empty", "#dash", "#tdash", "#scanView", "#journalView", "#libraryView", "#altView", "#edgeView"]) $(id).hidden = true;
  $("#setupsView").hidden = false;
  loadSetups();
  $("#setupsView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeSetups() {
  $("#setupsView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

async function loadSetups() {
  $("#setupsVerdict").innerHTML = `<p class="muted">Checking today's bars...</p>`;
  $("#setupsList").innerHTML = "";
  try {
    const r = await fetch("/api/setups");
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.detail || `Unavailable (${r.status})`);
    renderSetups(b);
  } catch (e) {
    $("#setupsVerdict").innerHTML = `<p>${esc(friendlyErr(e))}</p>`;
  }
}

function setupsAmount(setup, x) {
  if (!isNum(x)) return "–";
  return setup === "weekly_momentum_rotation" ? `${x > 0 ? "+" : ""}${num(x * 100, 2)}% a week vs QQQ` : `${x > 0 ? "+" : ""}${num(x, 3)}R a trade`;
}

function renderSetups(d) {
  const none = !d.approved.length;
  $("#setupsVerdict").innerHTML = none
    ? `<div class="no-trade"><b>No trade.</b> No setup has passed validation (${esc(d.validated_at)}), so none may produce a trade.
       Every intraday setup tested lost money after costs or had too few trades. See VALIDATION.md for the numbers.</div>`
    : `<div class="ok-trade"><b>${d.approved.length} approved setup${d.approved.length > 1 ? "s" : ""}.</b></div>`;
  $("#setupsList").innerHTML = (d.near_misses || []).map((n) => {
    const ci = n.ci ? `${setupsAmount(n.setup, n.ci[0])} to ${setupsAmount(n.setup, n.ci[1])}` : "–";
    const why = n.failed.map((f) => FAIL_TEXT[f] || f).join("; ");
    let body = "";
    if (n.setup === "weekly_momentum_rotation" && !n.state) {
      body = `<p class="small muted">Price data unavailable right now.</p>`;
    } else if (n.state) {
      body = `<p class="small">This week's basket (completed week to ${esc(n.state.as_of)}): ${n.state.basket.map((s) => `<b>${esc(s)}</b> ${num(n.state.momentum[s], 0)}%`).join(", ")}</p>`;
    } else {
      body = `<table class="jtable"><tr><th>Stock</th><th>Last bar</th><th>Status</th><th>Plan if it triggers</th><th>Checks</th></tr>` +
        n.candidates.map((c) => `<tr><td><b>${esc(c.symbol)}</b></td><td class="small">${esc(c.bar)}</td>
          <td class="small ${c.signal ? "up" : ""}">${esc(c.needs)}</td>
          <td class="small mono">${c.signal ? `stop ${num(c.stop)} · T1 ${num(c.tp1)} · T2 ${num(c.tp2)}` : "–"}</td>
          <td class="small">${(c.checks || []).map((x) => `<span class="down">${esc(x.text)}</span>`).join("<br>") || (c.signal ? "none flagged" : "")}</td></tr>`).join("") +
        `</table>`;
    }
    const clusters = (n.clusters || []).length ? `<p class="small down">Really one bet (returns move together): ${n.clusters.map((g) => g.join(" + ")).join("; ")}</p>` : "";
    return `<div class="card"><div class="card-h"><h2>${esc(SETUP_NAME[n.setup] || n.setup)} <span class="pill">Watch: not approved</span></h2></div>
      <p class="small">Holdout ${n.n} ${n.setup === "weekly_momentum_rotation" ? "weeks" : "trades"} on ${esc(n.market)}: ${setupsAmount(n.setup, n.expectancy)}
        (95% interval ${ci}). Not approved because: ${esc(why)}.</p>
      <div class="table-wrap">${body}</div>${clusters}</div>`;
  }).join("");
  $("#setupsFoot").textContent = `${d.note} Data: completed daily bars to ${d.data_as_of || "n/a"}; checked ${d.generated_at}. ` +
    "Signals on near-misses are logged in your journal as paper plans (on your Mac). Not financial advice.";
}

function initSetups() {
  $("#setupsBtn").addEventListener("click", showSetups);
  $("#setupsClose").addEventListener("click", closeSetups);
}
