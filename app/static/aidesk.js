// Daily AI desk (quantscreen/agents/desk_daily.py): the Mac's free local model reads each market's evidence, four analysts report,
// a bull and a bear argue, a judge says BUY / SELL / HOLD for the next 5 sessions. An untested OPINION, tracked and settled; the
// Decision Card stays the system's call ("no trade" until a strategy is proven).
function aiDeskCard(d) {
  const tone = (c) => (c === "BUY" ? "up" : c === "SELL" ? "down" : "neutral");
  const lean = (a) => `${esc(a.lean || "")}${a.strength ? ` ${a.strength}/5` : ""}`;
  const pts = (xs) => (xs || []).map((x) => `<li>${esc(x)}</li>`).join("");
  const rec = d.record || {};
  const pct = (x) => (x == null ? "–" : `${x > 0 ? "+" : ""}${x}%`);
  const call = (c) => `<div class="card dc-compact"><div class="dc-head"><span class="dc-action ${tone(c.call)}">${esc(c.call)}</span>
    <div class="dc-title"><b>${esc(c.market)}</b> · conviction ${esc(c.conviction)}/5 · next 5 sessions</div></div>
    <div class="small mono">Close ${esc(c.ref_date || "")}: ${c.ref_close ?? "–"}${c.invalidation != null ? ` · invalidated beyond ${c.invalidation} (1.5 daily ATR)` : ""}</div>
    <div class="small"><b>Why:</b></div><ul class="small">${pts(c.reasons)}</ul>
    <div class="small"><b>Risks:</b></div><ul class="small">${pts(c.risks)}</ul>
    <div class="small muted">Would change its mind: ${esc(c.change_mind || "")}</div>
    <details><summary class="small">Analysts and the debate</summary>
      <div class="small">${Object.entries(c.analysts || {}).map(([k, a]) => `<p><b>${esc(k)}</b> (${lean(a)})</p><ul>${pts(a.points)}</ul>`).join("")}
      <p><b>Bull:</b> ${esc(c.bull || "")}</p><p><b>Bear:</b> ${esc(c.bear || "")}</p>
      <p class="muted">${c.numbers_flag ? `Numbers check: ${esc(c.numbers_flag)} not in the evidence (the model's mistakes). ` : "Numbers check passed. "}Model: ${esc(c.model || "")} · made ${esc(c.made_utc || "")} UTC</p></div></details></div>`;
  return `<div class="card" id="aiDeskCard"><div class="card-h"><h2>AI desk: daily buy / sell opinions</h2><span class="small muted">built ${esc(d.built_utc || "")} UTC</span></div>
    <p class="small"><b>${esc(d.label || "")}</b></p>
    <p class="small">Record so far: ${rec.calls || 0} calls (${rec.settled_buy_sell || 0} BUY/SELL settled). ${rec.settled_buy_sell ? `Right ${rec.right_pct}% · average ${pct(rec.avg_signed_return_pct)} a call vs always long ${pct(rec.baseline_always_long_pct)} and the 50-day trend ${pct(rec.baseline_trend_50d_pct)} on the same dates (before costs). ` : ""}<b>${esc(rec.label || "")}</b>.</p>
    ${(d.latest || []).map(call).join("")}</div>`;
}

async function loadAiDesk(where) {
  const el = document.querySelector(where);
  if (!el) return;
  try {
    const r = await fetch("/api/agents/desk");
    el.innerHTML = r.ok ? aiDeskCard(await r.json()) : "";
  } catch (e) { el.innerHTML = ""; }
}
