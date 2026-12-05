"use strict";
// The Decision Card: the engine's one call for this market, drawn at the top of both dashboards.
// Every number comes from the server (quantscreen/engine); this file only lays it out. Relies on $, esc from app.js.

const ACTION_TONE = { LONG: "bull", BUY: "bull", ADD: "bull", SHORT: "bear", EXIT: "bear", TRIM: "neutral", WAIT: "neutral", HOLD: "neutral", AVOID: "muted" };
const dnum = (x, ref) => (x === null || x === undefined || !Number.isFinite(+x) ? "–" :
  (+x).toLocaleString(undefined, { maximumFractionDigits: Math.abs(ref ?? x) < 5 ? 5 : Math.abs(ref ?? x) < 50 ? 4 : 2 }));

// Strategy book (22 Nov 2026): every card names its numbered strategy and how often it worked out-of-sample
function strategyLine(st) {
  if (!st) return "";
  if (!st.trades) return `<b>Strategy ${esc(st.id)} ${esc(st.name)}</b>: historical accuracy untested.`;
  return `<b>Strategy ${esc(st.id)} ${esc(st.name)}</b>: won <b>${num(st.won_pct, 0)}%</b> of ${st.trades} past out-of-sample trades ` +
    `(${esc(st.from || "")} to ${esc(st.to || "")}), ${st.net_r > 0 ? "+" : ""}${num(st.net_r, 2)}R a trade after costs. A past rate, not a promise.`;
}

function edgeLine(e) {
  if (!e || !e.backtest_trades) return `<b>Measured edge: untested.</b> No out-of-sample backtest of this setup yet, so it's paper only.`;
  const live = e.live_trades ? ` Live: ${e.live_trades} trades, ${e.live_avg_R >= 0 ? "+" : ""}${e.live_avg_R}R.` : "";
  const sg = (x) => (x >= 0 ? "+" : "") + x;
  const ci = e.ci_low != null && e.ci_high != null ? ` (95% interval ${sg(e.ci_low)} to ${sg(e.ci_high)}R)` : "";
  const when = e.from && e.to ? `, ${esc(e.from)} to ${esc(e.to)}` : "";
  const pm = e.r_per_month != null ? ` <b>${sg(e.r_per_month)}R a month</b> at ${e.trades_per_month} trades a month.` : "";
  const why = e.why_not && e.why_not.length ? ` Not proven: ${esc(e.why_not.join("; "))}.` : "";
  return `<b>Measured edge</b> (out-of-sample backtest after estimated costs${when}): ${e.backtest_trades} trades, ` +
    `${sg(e.avg_R)}R a trade${ci}, ${Math.round((e.win_rate || 0) * 100)}% won (reported, not the goal).${pm}${why}${live}`;
}

function groupBars(g) {
  if (!g) return "";
  return `<div class="dc-groups">` + Object.entries(g).map(([k, v]) => {
    const s = +v.score || 0, w = Math.round(Math.abs(s) * 50);
    return `<div class="dc-g"><span>${esc(k)}</span><div class="dc-bar"><i class="${s >= 0 ? "up" : "down"}" style="width:${w}%;${s >= 0 ? "left:50%" : `left:${50 - w}%`}"></i></div><b class="mono">${s >= 0 ? "+" : ""}${s.toFixed(2)}</b></div>`;
  }).join("") + `</div>`;
}

const shownCards = {};
// v2 (20 Nov 2026): where the setup is in its life (armed / triggered / in play / expired) and how much room is left today
function stateLine(c) {
  const bits = [];
  if (c.setup_state) bits.push(`<b>Setup state:</b> ${esc(c.setup_state)}${c.setup_state === "in-play" ? " (it fired earlier and hasn't hit its stop or target 1: re-entry levels, untested)" : ""}`);
  const rm = c.room_to_target;
  if (rm) bits.push(`<b>Room today:</b> about <span class="mono">${num(rm.left, 2)}</span> left (daily ATR ${num(rm.atr_d, 2)}, ${num(rm.done, 2)} done)`);
  const rec = (c.setups_recent || []).filter((x) => x.state !== "expired").slice(0, 3)
    .map((x) => `${esc(x.setup)} ${esc(x.side)} at ${esc(x.signal_bar_et)} ET: ${esc(x.state)}`);
  if (rec.length) bits.push(`<b>Recent signals:</b> ${rec.join("; ")}`);
  return bits.length ? `<p class="small">${bits.join(" · ")}</p>` : "";
}

function armedList(a, ref) {
  if (!a || !a.length) return "";
  const li = a.slice(0, 4).map((x) => `<li><b>If</b> ${esc(x.if)} → <b>${esc(x.side.toUpperCase())}</b>: entry ≈ <span class="mono">${dnum(x.entry, ref)}</span>, ` +
    `stop <span class="mono down">${dnum(x.stop, ref)}</span>, T1 <span class="mono up">${dnum(x.target_1, ref)}</span> (${x.R_t1}R before costs)${x.note ? ` · ${esc(x.note)}` : ""}</li>`).join("");
  return `<div class="sub-h">Armed plans (if / then)</div><ul class="bullets small">${li}</ul><p class="small muted">Approximate until they trigger; paper only until measured.</p>`;
}

// Phase 5: regime, expected R there, P(target 1), size by edge, the top drivers and the best trade elsewhere
function playbookLine(c) {
  if (c.mode !== "trade") return "";
  const pb = c.playbook || {};
  const parts = [];
  if (c.market_regime) parts.push(`<b>Regime:</b> ${esc(c.market_regime)}`);
  if (c.setup && pb.expected_r != null) parts.push(`expected R here ${pb.expected_r > 0 ? "+" : ""}${num(pb.expected_r, 3)} (${pb.n} past trades, shrunk toward 0; a description, not proof)` +
    (pb.p_t1 != null ? ` · reached target 1 in ${Math.round(pb.p_t1 * 100)}% of them (not a win chance)` : ""));
  else if (c.setup) parts.push("expected R here: untested");
  const drv = (c.drivers || []).length ? `<p class="small"><b>Top drivers:</b> ${c.drivers.map(esc).join(" · ")} <span class="muted">(descriptive: the factor audit found none predictive)</span></p>` : "";
  const be = c.best_elsewhere ? `<p class="small"><b>Best trade elsewhere:</b> ${esc(c.best_elsewhere.text)}</p>` : "";
  return (parts.length ? `<p class="small">${parts.join(" · ")}</p>` : "") + drv + be;
}

function renderDecision(sel, c) {
  const el = $(sel);
  if (!el) return;
  shownCards[sel] = c;
  if (!c) { el.hidden = true; return; }
  el.hidden = false;
  const tone = ACTION_TONE[c.action] || "neutral";
  const ref = c.price || c.entry?.price;
  const lvl = (k, v, sub) => `<div class="lvl"><div class="k">${k}</div><div class="v mono">${v}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div>`;
  const t = c.targets || [];
  const levels = c.entry ? `<div class="plan-grid">` +
    lvl(`Entry (${esc(c.entry.type)})`, `${dnum(c.entry.zone?.[0], ref)} – ${dnum(c.entry.zone?.[1], ref)}`, `valid until ${esc(c.entry.valid_until || "")}`) +
    lvl("Stop", dnum(c.stop?.price, ref), esc(c.stop?.reason || "")) +
    (t[0] ? lvl("Target 1", dnum(t[0].price, ref), `${t[0].R}R after costs · ${esc(t[0].reason)} · ${esc(t[0].action || "")}`) : "") +
    (t[1] ? lvl("Target 2", dnum(t[1].price, ref), `${t[1].R}R · ${esc(t[1].reason)}`) : "") + `</div>` : "";
  const ps = c.position_size || {};
  const money = Object.entries(ps).find(([k]) => k.startsWith("risk_") && k !== "risk_pct");
  const size = ps.size_factor === 0 && ps.size_why ? `<b class="mono">0</b> (size by edge: ${esc(ps.size_why)}${ps.units_full ? `; full size would be ${ps.units_full} units` : ""})` : ps.units ? `<b class="mono">${ps.units}</b> units (risking ${ps.risk_pct}%${money ? `, ${money[1]} ${esc(money[0].slice(5).toUpperCase())}` : ""}). ${esc(ps.note || "")}` +
    (ps.margin_estimate ? ` Margin about ${ps.margin_estimate} at ${ps.leverage}:1.` : "") + (ps.margin_warning ? ` <b class="age-bad">${esc(ps.margin_warning)}</b>` : "") : esc(ps.note || "");
  const rk = c.risk || {};
  const rr = c.risk_reward_t1 !== undefined ? `<span>R:R to target 1 after costs <b class="mono">${c.risk_reward_t1}</b>${c.cost_confirmed === false ? " (costs are estimates)" : ""}</span>` : "";
  const reasons = [...(c.avoid_reasons || []).map((x) => `<li class="age-bad">AVOID: ${esc(x)}</li>`), ...(c.wait_reasons || []).map((x) => `<li>${esc(x)}</li>`)].join("");
  const list = (xs, cls, mark) => (xs || []).slice(0, 8).map((x) => `<li class="${cls}"><span aria-hidden="true">${mark}</span> ${esc(x)}</li>`).join("");
  const regime = c.regime ? Object.entries(c.regime).map(([k, v]) => `${k}: ${esc(v.regime || "–")}`).join(" · ") : "";
  el.innerHTML = `
    <div class="dc-head">
      <span class="dc-action ${tone}" role="status">${esc(c.action)}${c.side && c.action !== "LONG" && c.action !== "SHORT" && c.setup ? ` <small>(${esc(c.side)} setup)</small>` : ""}</span>
      <div class="dc-title"><b>${esc(c.setup || "No setup")}</b>${isNum(c.conviction_score) ? ` · conviction <b>${c.conviction_score}</b>/100` : ""}${c.paper_only ? ` <span class="dc-paper">PAPER ONLY</span>` : ""}
        <div class="small muted">${esc(c.ticker)} · ${c.mode === "invest" ? "Invest (weekly trend, daily timing)" : "Trade (daily bias, 1h structure, 15m trigger)"} · engine v${esc(c.engine_version ?? "?")}</div></div>
      <span class="small ${c.data?.stale ? "age-bad" : c.data?.delayed ? "age-warn" : "age-ok"}">${esc(c.data?.badge || "")}</span>
    </div>
    ${rk.lockout ? `<div class="lock-banner small"><b>Locked for today:</b> ${esc(rk.reasons[0])}</div>` : ""}
    <p class="dc-plain">${esc(c.plain_english || "")}</p>
    <p class="small"><b>Measured edge:</b> ${esc(c.edge_text || "untested")}. <span class="muted">${isNum(c.conviction_score) ? "Conviction comes from the measured edge only." : "No conviction score: only a proven setup gets one, and no market reading has been shown to add edge."}</span></p>
    ${reasons ? `<div class="sub-h">Why not a trade${c.action === "AVOID" ? "" : " yet"}</div><ul class="bullets small">${reasons}</ul>` : ""}
    ${levels}
    <div class="dc-meta small">${rr}${c.time_stop ? `<span>Time stop: ${esc(c.time_stop)}</span>` : ""}${size ? `<span>Size: ${size}</span>` : ""}</div>
    ${c.strategy ? `<p class="small">${strategyLine(c.strategy)}</p>` : ""}
    <p class="small">${edgeLine(c.edge)}</p>
    ${playbookLine(c)}
    ${(c.confluences || c.against) ? `<div class="grid2 dc-why"><div><div class="sub-h">For the ${esc(c.side || c.lean || "")} side</div><ul class="bullets small">${list(c.confluences, "up", "✓")}</ul></div>
      <div><div class="sub-h">Against it</div><ul class="bullets small">${list(c.against, "down", "✗")}</ul></div></div>` : ""}
    ${c.flip_condition || c.invalidation ? `<p class="small"><b>What changes it:</b> ${esc(c.flip_condition || c.invalidation)}</p>` : ""}
    ${stateLine(c)}
    ${armedList(c.armed, c.price)}
    ${c.data?.volume_note ? `<p class="small age-warn">${esc(c.data.volume_note)}</p>` : ""}
    ${(c.notes || []).map((n) => `<p class="small age-warn">${esc(n)}</p>`).join("")}
    ${c.thesis ? `<p class="small"><b>Thesis:</b> ${esc(c.thesis)} · <b>Valuation:</b> ${esc(c.valuation_check || "")}</p>` : ""}
    ${c.groups ? `<details class="dc-details"><summary>Factor groups and regime</summary>${groupBars(c.groups)}<p class="small muted">${esc(regime)}${c.rvol != null ? ` · RVOL ${c.rvol}` : ""}</p></details>` : ""}
    ${c.mode === "trade" ? `<details class="dc-details"><summary>I'm already in this trade</summary>
      <form class="dc-pos" data-sym="${esc(c.ticker)}" autocomplete="off">
        <select name="side" aria-label="Side"><option value="long">Long</option><option value="short">Short</option></select>
        <input name="entry" inputmode="decimal" placeholder="Entry price" aria-label="Entry price" required>
        <input name="stop" inputmode="decimal" placeholder="Your stop (optional)" aria-label="Your stop">
        <button class="btn small-btn" type="submit">Check</button>
      </form><div class="dc-pos-out small"></div></details>` : ""}
    <div class="dc-actions">${c.entry && c.mode === "trade" ? `<button type="button" class="btn small-btn ghost" data-log-card="${esc(sel)}">Log this trade in the journal</button>` : ""}
      <button type="button" class="btn small-btn ghost" data-explain="${esc(c.ticker)}" data-mode="${esc(c.mode)}">Explain (AI)</button>
      <button type="button" class="btn small-btn ghost" data-desk="${esc(c.ticker)}" title="Research desk: specialist agents check this card with sourced evidence (your Claude key)">Ask the desk</button></div>
    <div class="dc-explain"></div>
    ${c.error ? `<p class="small age-bad">${esc(c.error)}</p>` : ""}
    <p class="muted small">Rule-based engine, deterministic; no AI in the call. Not financial advice. CFDs are leveraged and most retail CFD accounts lose money.</p>`;
}

document.addEventListener("submit", async (e) => {
  const f = e.target.closest(".dc-pos");
  if (!f) return;
  e.preventDefault();
  const out = f.parentElement.querySelector(".dc-pos-out");
  const d = Object.fromEntries(new FormData(f));
  out.textContent = "Checking...";
  try {
    const r = await fetch("/api/position", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: f.dataset.sym, side: d.side, entry: d.entry, stop: d.stop || null }) });
    const b = await r.json();
    if (!r.ok) throw new Error(b.detail || "Couldn't check the position");
    const p = b.position;
    out.innerHTML = `<b class="dc-action ${ACTION_TONE[p.action] || "neutral"}">${esc(p.action)}</b> Open P&amp;L <b class="mono">${p.open_R >= 0 ? "+" : ""}${p.open_R}R</b>` +
      (p.new_stop ? ` · move your stop to <b class="mono">${p.new_stop}</b>` : "") + `<div>${esc(p.why || "")}</div>` +
      `<div class="dc-pos" style="margin-top:6px"><button type="button" class="btn small-btn" data-record="open" data-sym="${esc(f.dataset.sym)}" data-side="${esc(d.side)}">I took this trade</button>` +
      `<input name="closed_r" inputmode="decimal" placeholder="Closed at ... R" aria-label="Closed result in R"><button type="button" class="btn small-btn ghost" data-record="close" data-sym="${esc(f.dataset.sym)}" data-side="${esc(d.side)}">Record close</button></div>`;
  } catch (err) { out.textContent = err.message; }
});


// ---------- Phase 6: engine scan (compact cards) ----------
function compactCard(c, paper) {
  const t = (c.targets || [])[0] || {};
  return `<div class="card dc-compact" data-sym="${esc(c.ticker)}">
    <div class="dc-head"><span class="dc-action ${ACTION_TONE[c.action] || "neutral"}">${esc(c.action)}</span>
      <div class="dc-title"><b>${esc(c.ticker)}</b> · ${esc(c.setup || "")}${c.side ? ` (${esc(c.side)})` : ""} · ${esc(c.edge_text || "untested")}${paper ? ` <span class="dc-paper">PAPER ONLY</span>` : ""}</div>
      <span class="small ${c.data?.stale ? "age-bad" : "age-ok"}">${esc(c.data?.badge || "")}</span></div>
    ${c.entry ? `<div class="small mono">Entry ${esc(c.entry.type)} ${dnum(c.entry.zone?.[0], c.price)}–${dnum(c.entry.zone?.[1], c.price)} (until ${esc(c.entry.valid_until || "")}) · stop ${dnum(c.stop?.price, c.price)} · T1 ${dnum(t.price, c.price)} (${t.R}R) · T2 ${dnum((c.targets || [])[1]?.price, c.price)}</div>` : ""}
    <div class="small">${esc(paper ? (c.wait_reasons || [])[0] || c.plain_english : c.plain_english)}</div>
    ${c.strategy ? `<div class="small">${strategyLine(c.strategy)}</div>` : ""}
    <button type="button" class="btn small-btn ghost" data-open-trade="${esc(c.ticker)}">Open</button></div>`;
}

async function runEngineScan() {
  const body = $("#engineScanBody");
  body.innerHTML = `<p class="small muted">Running the engine on 20 markets (about 20 seconds the first time)...</p>`;
  try {
    const q = new URLSearchParams();
    if (typeof riskParam === "function") q.set("risk", riskParam());
    const r = await fetch(`/api/enginescan?${q}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Engine scan failed");
    body.innerHTML = `<p><b>${esc(d.summary)}</b></p>` + (d.top || []).map((c) => compactCard(c, false)).join("") +
      ((d.near || []).length ? `<div class="sub-h">Closest paper setups (not trades)</div>` + d.near.map((c) => compactCard(c, true)).join("") : "") +
      `<p class="small muted">Scanned ${d.scanned} at ${esc(d.built_utc)} UTC${(d.errors || []).length ? `; couldn't load ${esc(d.errors.join(", "))}` : ""}.</p>`;
  } catch (e) { body.innerHTML = `<p class="small age-bad">${esc(e.message)}</p>`; }
}

document.addEventListener("click", (e) => {
  if (e.target.closest("#engineScanBtn")) runEngineScan();
  const o = e.target.closest("[data-open-trade]");
  if (o) { if (state.mode !== "trade") setMode("trade", { load: o.dataset.openTrade }); else loadTrade(o.dataset.openTrade); }
});

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-log-card]");
  if (b && typeof logFromCard === "function") logFromCard(shownCards[b.dataset.logCard]);
});

// Phase 8: the AI explains the card (structured JSON); its disagreement shows only in a labelled second-opinion box
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-explain]");
  if (!b) return;
  const box = b.closest(".decision-card").querySelector(".dc-explain");
  box.innerHTML = `<p class="small muted">Asking Claude to explain the card (it can't change it)...</p>`;
  try {
    const key = (() => { try { return localStorage.getItem("qs_ak") || ""; } catch { return ""; } })();
    const r = await fetch("/api/explain", { method: "POST", headers: { "Content-Type": "application/json", ...(key ? { "x-anthropic-key": key } : {}) },
      body: JSON.stringify({ symbol: b.dataset.explain, mode: b.dataset.mode }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "No explanation");
    const li = (xs) => (xs || []).map((x) => `<li>${esc(x)}</li>`).join("");
    box.innerHTML = `<div class="sub-h">AI explanation</div><p>${esc(d.summary)}</p>
      ${(d.why || []).length ? `<ul class="bullets small">${li(d.why)}</ul>` : ""}
      ${(d.risks || []).length ? `<div class="small"><b>Risks:</b></div><ul class="bullets small">${li(d.risks)}</ul>` : ""}
      <p class="small"><b>What changes it:</b> ${esc(d.what_changes_it || "")}</p>
      ${(d.inconsistencies || []).length ? `<p class="small age-warn"><b>Looks inconsistent:</b></p><ul class="bullets small">${li(d.inconsistencies)}</ul>` : ""}
      <div class="second-opinion small"><b>AI second opinion</b> (not the call): ${d.second_opinion?.agrees ? "agrees with the card." : "disagrees."} ${esc(d.second_opinion?.note || "")}</div>
      <p class="small muted">${esc(d.model || "")} · ${d.cached ? "cached for this 15-minute bar" : isNum(d.cost_usd) ? `about $${d.cost_usd.toFixed(3)}` : "cost unknown"} · prompt ${esc((d.prompt_version || "").split(" (")[0])}</p>`;
  } catch (err) { box.innerHTML = `<p class="small age-bad">${esc(err.message)}</p>`; }
});
