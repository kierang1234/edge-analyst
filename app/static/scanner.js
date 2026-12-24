// Live scanner page (24 Dec 2026): feed status, active setups, recent alerts and results in R. Display only; it never places an order.
// Data: /api/scanner (quantscreen/scanner/status.py). With the alert code saved on this device, your own Takes and Skips show too.
"use strict";
(() => {
  const H = (s) => esc(s), VIEW = "#scannerView";
  const dub = (iso, day) => (iso ? new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Dublin", hour: "2-digit", minute: "2-digit", ...(day ? { day: "numeric", month: "short" } : {}) }).format(new Date(iso)) : "–");
  const R = (x) => (x == null ? "–" : `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 2)}R</span>`);
  const side = (a) => `<span class="${a.side > 0 ? "up" : "down"}">${a.side > 0 ? "▲ BUY" : "▼ SELL"}</span>`;
  const px = (x) => (x == null ? "–" : num(x, 2));
  let timer = null;

  function result(a) {
    if (a.outcome) return a.r == null ? `No trade <span class="muted">(${H(a.why)})</span>` : `${a.outcome === "won" ? "Won" : "Lost"} ${R(a.r)}`;
    return a.state === "ENTRY" ? "Open" : a.state === "WATCH" ? "Waiting" : `Cancelled <span class="muted">(${H(a.reason)})</span>`;
  }
  const mine = (a) => (a.choice ? H(a.choice.choice === "take" ? "Take" : "Skip") : a.link ? `<a href="${H(a.link)}">Take / Skip</a>` : "–");

  function stats(s) {
    if (!s || !s.n) return `<td class="num">0</td><td class="num">–</td><td class="num">–</td><td class="num">–</td>`;
    return `<td class="num">${s.n}</td><td class="num">${num(s.won_pct, 0)}%</td><td class="num">${R(s.avg_r)}</td><td class="num">${R(s.total_r)}</td>`;
  }

  function active(a, d) {
    return `<div class="card dc-compact"><div class="dc-head"><span class="dc-action neutral">${H(a.state)}</span>
      <div class="dc-title"><b>${H(a.name)}</b> ${side(a)} idea, ${H(a.tf)}</div></div>
      <div class="grid2 sc-lv"><div class="lvl"><div class="k">Entry</div><div class="v mono">${px(a.entry)}</div></div>
      <div class="lvl"><div class="k">Stop</div><div class="v mono">${px(a.stop)}</div></div>
      <div class="lvl"><div class="k">Target</div><div class="v mono">${px(a.target)}</div></div>
      <div class="lvl"><div class="k">Reward after spread</div><div class="v mono">${a.plan_r == null ? "–" : num(a.plan_r, 1) + "R"}</div></div></div>
      <p class="small">${a.state === "WATCH" ? `Waiting for price to reach the entry. Expires ${dub(a.expires_utc)}.` : `Reached the entry at ${dub(a.entry_utc, true)}. Result not known yet.`}
        Type ${H(a.rule)}: ${a.cats} of 6 categories agree. ${H(a.strategy)}.</p>
      <p class="small muted">Prices are the ${H(a.fund)}'s. Check Trading 212 first: its price will differ.</p>
      ${d.owner ? `<p class="small">Your choice: ${mine(a)}</p>` : ""}</div>`;
  }

  function render(d) {
    const s = d.status, tone = { live: "bull", warning: "neutral", offline: "bear", never: "neutral", closed: "" }[d.state];
    const word = { live: "LIVE", warning: "PAUSED", offline: "OFFLINE", never: "NO REPORT", closed: "MARKET CLOSED" }[d.state];
    const on = d.state === "live" || d.state === "warning";
    const t = d.tested || {};
    const rows = (d.recent || []).map((a) => `<tr><td>${dub(a.known_utc, true)}</td><td>${H(a.name)}</td><td>${side(a)}</td><td>${result(a)}</td>${d.owner ? `<td>${mine(a)}</td>` : ""}<td class="num">${px(a.entry)}</td><td>${H(a.tf)}</td></tr>`).join("");
    const group = (name, g) => Object.entries(g || {}).map(([k, x]) => `<tr><td>${H(name)}: ${H(k)}</td>${stats(x)}</tr>`).join("");
    document.querySelector("#scannerBody").innerHTML = `
      <div class="card"><div class="card-h"><h2>Feed</h2><span class="pill ${tone}">${word}</span></div>
        <p>${H(d.text)}${d.next_open_utc ? ` Next open: ${dub(d.next_open_utc, true)}.` : ""}</p>
        <p class="small muted">Last update ${s ? dub(s.at_utc, true) : "none yet"} (Dublin time).${s && on && !s.emails ? " Test run: e-mails are off." : ""}</p>
        ${s ? `<div class="table-wrap"><table><thead><tr><th>Market</th><th class="num">Price</th><th>Alerts</th><th>Last candle</th></tr></thead><tbody>${s.markets.map((m) =>
          `<tr><td>${H(m.name)} <span class="muted sc-fund">${H(m.fund)}</span></td><td class="num">${px(m.price)}</td><td>${on ? (m.ok ? "On" : `Paused: ${H(m.why)}`) : "Off"}</td><td>${dub(m.candle_utc, !on)}</td></tr>`).join("")}</tbody></table></div>
          <p class="small muted">Prices refresh about once a minute here. Candles arrive 15 minutes after they close; the time shown is when each one opened.</p>` : ""}</div>
      <div class="card"><div class="card-h"><h2>Active setups</h2></div>
        ${(d.active || []).length ? d.active.map((a) => active(a, d)).join("") : `<p><b>No valid setup.</b></p><p class="small muted">That's normal: in testing there was about one alert a week.</p>`}</div>
      <div class="card"><div class="card-h"><h2>Recent alerts</h2></div>
        ${rows ? `<div class="table-wrap"><table><thead><tr><th>Found</th><th>Market</th><th>Side</th><th>Result</th>${d.owner ? "<th>You</th>" : ""}<th class="num">Entry</th><th>Candles</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class="muted">No alerts yet.</p>`}
        ${(d.held || []).length ? `<details><summary class="small">${d.held.length} found but not sent</summary><ul class="small">${d.held.map((a) => `<li>${dub(a.known_utc, true)} ${H(a.name)} ${side(a)} ${H(a.tf)}: ${H(a.reason)}</li>`).join("")}</ul></details>` : ""}</div>
      <div class="card"><div class="card-h"><h2>Results</h2><span class="small muted">after costs, taken or not</span></div>
        <p class="small">${d.total && d.total.n ? `${d.total.n} finished, average ${R(d.total.avg_r)}, total ${R(d.total.total_r)}.` : "No finished alerts yet."}${d.waiting ? ` ${d.waiting} still open.` : ""}
          ${d.total && d.total.n >= 30 ? "" : "<b>Too few to judge</b> (under 30)."}</p>
        <div class="table-wrap"><table><thead><tr><th>Strategy</th><th>Status</th><th class="num">Results</th><th class="num">Won</th><th class="num">Average</th><th class="num">Total</th></tr></thead><tbody>
          ${d.strategies.map((x) => `<tr><td class="sc-wrap">${H(x.name)}</td><td>${x.status === "Experimental" ? `<span class="pill neutral">Experimental</span>` : H(x.status)}</td>${stats(x)}</tr>`).join("")}</tbody></table></div>
        <p class="small muted">Experimental until a strategy has 100 or more live paper results and a positive average.</p>
        ${d.total && d.total.n ? `<div class="table-wrap"><table><thead><tr><th>Group</th><th class="num">Results</th><th class="num">Won</th><th class="num">Average</th><th class="num">Total</th></tr></thead><tbody>
          ${group("Market", d.groups.market)}${group("Type", d.groups.type)}${group("Choice", d.groups.choice)}</tbody></table></div>` : ""}
        ${(d.ideas || []).length ? `<h3>Worth re-testing</h3><ul class="small">${d.ideas.map((x) => `<li>${H(x)}</li>`).join("")}</ul><p class="small muted">Suggestions only. Nothing changes until it's re-tested on unseen data and approved.</p>` : ""}</div>
      ${d.owner ? "" : `<p class="small muted">To see your own Takes and Skips here, save your alert code under Alerts on this device.</p>`}`;
    const top = document.querySelector("#scannerTested");
    if (t.n) top.innerHTML = `<b>Paper test only.</b> In testing (${H(t.period)}) these alert rules lost money: ${R(t.avg_r)} an alert over ${t.n} alerts, ${Math.round(t.win * 100)}% won. No strategy passed.`;
  }

  async function refresh() {
    try {
      let code = "";
      try { code = localStorage.getItem("qs_push_secret") || ""; } catch { /* private mode */ }
      const r = await fetch("/api/scanner", code ? { headers: { "X-Push-Secret": code } } : {});
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || `error ${r.status}`);
      render(d);
    } catch (e) {
      document.querySelector("#scannerBody").innerHTML = `<div class="card"><p class="age-bad">The scanner's data can't be loaded right now (${H(e.message)}). It tries again every 30 seconds.</p></div>`;
    }
  }

  function stop() { clearInterval(timer); timer = null; }
  function close() { document.querySelector(VIEW).hidden = true; stop(); }
  async function show() {
    hideOtherViews();
    const v = document.querySelector(VIEW);
    v.hidden = false;
    document.querySelector("#scannerBody").innerHTML = `<p class="muted small">Loading...</p>`;
    await refresh();
    stop();
    timer = setInterval(() => { if (v.hidden) stop(); else if (!document.hidden) refresh(); }, 30000);
    v.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelector("#scannerBtn")?.addEventListener("click", show);
    document.querySelector("#scannerClose")?.addEventListener("click", close);
    const watch = new MutationObserver((ms) => { if (ms.some((m) => !m.target.hidden)) close(); });   // another view opened: this one steps aside
    for (const id of ["dash", "tdash", "scanView", "journalView", "setupsView", "libraryView", "altView", "edgeView", "bookView"]) {
      const e = document.getElementById(id);
      if (e) watch.observe(e, { attributes: true, attributeFilter: ["hidden"] });
    }
    if (new URLSearchParams(location.search).get("v") === "scanner") show();
  });
})();
