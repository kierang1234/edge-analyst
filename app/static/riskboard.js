"use strict";
// Risk board, crowd odds and DCF what-if (ported from TradingAgents, Tauric Research, Apache-2.0; free data only, no Tauric key).
// /api/riskboard, /api/predictions, /api/valuation. Descriptive and context only: none of it changes a card. Relies on $, esc, num, isNum.

function rbPct(x, d = 1) { return isNum(x) ? `${num(x, d)}%` : "—"; }

async function loadRiskBoard() {
  const el = $("#tRiskBoard");
  if (!el || el.dataset.loaded === "1") return;
  el.dataset.loaded = "1";
  el.innerHTML = `<p class="small muted">Loading…</p>`;
  try {
    const d = await (await fetch("/api/riskboard")).json();
    if (!d.ok) { el.innerHTML = `<p class="small muted">${esc(d.note || "Unavailable")}</p>`; el.dataset.loaded = ""; return; }
    const rows = d.markets.map((m) => `<tr><td><b>${esc(m.market)}</b></td><td>${rbPct(m.volatility_pct)}</td><td>${rbPct(m.volatility_20d_pct)}</td>
      <td>${rbPct(m.var_95_1d_pct, 2)}</td><td>${rbPct(m.max_drawdown_pct)}</td><td>${isNum(m.beta_to_us500) ? num(m.beta_to_us500, 2) : "—"}</td></tr>`).join("");
    const c = d.correlation || {};
    let pairs = [];
    (c.labels || []).forEach((a, i) => c.labels.forEach((b, j) => { const v = (c.matrix[i] || [])[j]; if (j > i && isNum(v) && Math.abs(v) >= 0.6) pairs.push([a, b, v]); }));
    pairs.sort((x, y) => Math.abs(y[2]) - Math.abs(x[2]));
    const al = d.allocations || {};
    const w = (o) => o ? Object.entries(o.weights).filter(([, x]) => x >= 0.005).sort((x, y) => y[1] - x[1]).map(([k, x]) => `${esc(k)} ${num(x * 100, 0)}%`).join(", ") : "—";
    const t = d.trades || {};
    const trades = t.trades ? `<p class="small"><b>Trades you're in:</b> ${t.trades} · if every stop is hit €${num(t.total_at_stops_eur, 0)} · moving together about €${num(t.adjusted_eur, 0)}${(t.pairs || []).map((p) => `<br>${esc(p.a)} + ${esc(p.b)}: correlation ${num(p.correlation, 2)}, acts as ${esc(p.acts_as)}`).join("")}${t.note ? `<br><span class="muted">${esc(t.note)}</span>` : ""}</p>`
      : `<p class="small muted">No trades tracked right now (give Claude a card's code when you enter one).</p>`;
    el.innerHTML = `${trades}
      <div class="tbl-wrap"><table class="tbl small"><thead><tr><th>Market</th><th>Vol (1y)</th><th>Vol (20d)</th><th>1-day VaR 95%</th><th>Max drawdown</th><th>Beta to US500</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="small"><b>Move together</b> (daily returns, |corr| ≥ 0.6): ${pairs.slice(0, 8).map((p) => `${esc(p[0])}/${esc(p[1])} ${num(p[2], 2)}`).join(" · ") || "none"}</p>
      <p class="small"><b>Lowest-variance mix</b> (cap 35%): ${w(al.min_variance)}<br><b>Equal-risk mix</b>: ${w(al.risk_parity)}<br><span class="muted">${esc(al.note || "")}</span></p>
      <p class="small muted">${esc(d.window)}. ${esc(d.note)} Futures (gold, silver, oil, gas) are Yahoo's continuous contracts, which jump at each roll.</p>`;
    $("#tRiskAsOf").textContent = d.markets.length ? `closes to ${d.markets[0].to}` : "";
  } catch (e) { el.innerHTML = ""; el.dataset.loaded = ""; }
  loadPredictions();
}

async function loadPredictions() {
  const el = $("#tPredictions");
  if (!el) return;
  try {
    const d = await (await fetch("/api/predictions")).json();
    if (!d.ok) { el.innerHTML = `<p class="small muted">${esc(d.note || "Unavailable")}</p>`; return; }
    el.innerHTML = `<ul class="of-reads">${d.markets.map((m) => `<li><span><b>${esc(m.lead)}</b>: ${m.url ? `<a href="${esc(m.url)}" target="_blank" rel="noopener noreferrer">${esc(m.question)}</a>` : esc(m.question)}
      <small class="muted">(${esc(m.topic)}, resolves ${esc(m.resolves)}${isNum(m.volume) ? `, $${Math.round(m.volume).toLocaleString()} traded` : ""})</small></span></li>`).join("")}</ul>
      ${d.failed && d.failed.length ? `<p class="small muted">Not fetched: ${esc(d.failed.join(", "))}</p>` : ""}<p class="small muted">${esc(d.note)}</p>`;
  } catch (e) { el.innerHTML = ""; }
}

async function runValuation(ev) {
  ev.preventDefault();
  const out = $("#tValOut");
  const f = ev.target;
  const q = new URLSearchParams({ symbol: f.symbol.value, growth: f.growth.value, years: f.years.value, terminal: f.terminal.value });
  out.innerHTML = `<p class="small muted">Working…</p>`;
  try {
    const d = await (await fetch(`/api/valuation?${q}`)).json();
    if (d.detail || d.error) { out.innerHTML = `<p class="small">${esc(d.detail || d.error)}</p>`; return; }
    const v = d.dcf, fu = d.fundamentals;
    if (v.error) { out.innerHTML = `<p class="small">${esc(v.error)}</p>`; return; }
    const g = v.grid;
    const grid = g ? `<table class="tbl small"><thead><tr><th>Discount \\ growth</th>${g.growth_pcts.map((x) => `<th>${num(x, 1)}%</th>`).join("")}</tr></thead><tbody>${g.discount_pcts.map((r, i) => `<tr><td>${num(r, 2)}%</td>${g.equity_values[i].map((x) => `<td>${isNum(x) && fu.shares ? num(x / fu.shares, 2) : "—"}</td>`).join("")}</tr>`).join("")}</tbody></table>` : "";
    out.innerHTML = `<p class="small"><b>${esc(fu.name || fu.symbol)}</b>: price ${isNum(fu.price) ? num(fu.price, 2) : "—"} ${esc(fu.currency || "")} · DCF value a share <b>${isNum(v.per_share) ? num(v.per_share, 2) : "—"}</b>
      ${isNum(v.vs_market_cap_pct) ? ` (${v.vs_market_cap_pct > 0 ? "+" : ""}${num(v.vs_market_cap_pct, 1)}% vs market cap)` : ""} · discount ${num(d.assumptions.discount_pct, 2)}%${d.wacc ? " (WACC from Yahoo's beta)" : ""} · terminal ${num(v.terminal_share_pct, 0)}% of the value</p>
      ${grid}${(v.notes || []).map((n) => `<p class="small muted">${esc(n)}</p>`).join("")}<p class="small muted">${esc(d.caveat)}</p>`;
  } catch (e) { out.innerHTML = `<p class="small">Valuation unavailable.</p>`; }
}

document.addEventListener("DOMContentLoaded", () => { const f = $("#tValForm"); if (f) f.addEventListener("submit", runValuation); });
