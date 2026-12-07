// Command-centre panels (DESIGN.md, 7 Dec 2026): setup book, watchlist, risk monitor, catalysts. Read-only views of data the site
// already has (/api/setuplist, /api/tape, the device's risk ledger from risk.js, /api/eventrisk). Nothing here changes a card or a gate.
"use strict";
(() => {
  const H = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const C = { setups: null, tape: null, prev: {}, events: null, evSym: null };
  const px = (v) => (v == null ? "–" : Math.abs(v) < 10 ? (+v).toFixed(4) : (+v).toLocaleString("en-GB", { maximumFractionDigits: Math.abs(v) < 1000 ? 2 : 1, minimumFractionDigits: Math.abs(v) < 1000 ? 2 : 1 }));

  function panel(id, cmd, extra = "") {
    const p = document.createElement("section");
    p.className = "t-panel";
    p.id = id;
    let collapsed = false;
    try { collapsed = JSON.parse(localStorage.getItem("qs_panels") || "{}")[id] === 1; } catch { /* private mode */ }
    p.innerHTML = `<div class="t-ph"><span class="t-p">&gt;</span><span class="t-cmd">${cmd}</span><span class="t-r">${extra}<span class="t-tags"></span>
      <button type="button" class="t-col" aria-expanded="${!collapsed}" aria-label="Collapse ${cmd}">${collapsed ? "[+]" : "[−]"}</button></span></div><div class="t-pb"></div>`;
    if (collapsed) p.classList.add("collapsed");
    p.querySelector(".t-col").onclick = (e) => {
      const c = p.classList.toggle("collapsed");
      e.currentTarget.textContent = c ? "[+]" : "[−]";
      e.currentTarget.setAttribute("aria-expanded", !c);
      try { const s = JSON.parse(localStorage.getItem("qs_panels") || "{}"); s[id] = c ? 1 : 0; localStorage.setItem("qs_panels", JSON.stringify(s)); } catch { /* */ }
    };
    return p;
  }
  const body = (id) => document.querySelector(`#${id} .t-pb`);
  const tags = (id, html) => { const t = document.querySelector(`#${id} .t-tags`); if (t) t.innerHTML = html; };

  // ASCII bar, coloured by how much is used, always with the number
  function bar(frac, label) {
    const f = Math.max(0, Math.min(1, frac || 0)), n = Math.round(f * 10);
    const cls = f >= 0.8 ? "down" : f >= 0.5 ? "t-amb" : "up";
    return `<span class="t-bar"><span class="${cls}">[${"█".repeat(n)}${"░".repeat(10 - n)}]</span> ${Math.round(f * 100)}% <span class="muted">${label}</span></span>`;
  }

  // ---------- setup book ----------
  function stateTag(s) {
    const st = String(s.status || "").toLowerCase();
    const word = s.stale ? "STALE" : /late|missed/.test(st) ? "LATE" : /armed/.test(st) ? "ARMED" : /next close/.test(st) ? "NEXT CLOSE" : /now/.test(st) ? "NOW" : st.toUpperCase().slice(0, 12) || "WATCH";
    return `<span class="pill">${H(word)}</span>`;
  }
  function recordTag(s) {
    if (s.family === "daily_held_up") return `<span class="pill bull" title="${H(s.verdict)}">HELD UP</span>`;
    if (s.family === "intraday_lost") return `<span class="pill bear" title="${H(s.verdict)}">LOST</span>`;
    return `<span class="pill neutral" title="${H(s.verdict)}">UNPROVEN</span>`;
  }
  const side = (s) => (s === "LONG" ? `<span class="up">▲ LONG</span>` : s === "SHORT" ? `<span class="down">▼ SHORT</span>` : H(s));
  function renderSetups() {
    const el = body("tpBook");
    const d = C.setups;
    if (!el) return;
    if (!d) { el.innerHTML = `<p class="muted small">loading…</p>`; return; }
    const rows = d.setups || [];
    if (!rows.length) { el.innerHTML = `<p class="muted small">No setups right now. "No trade" is a valid answer.</p>`; tags("tpBook", ""); return; }
    tags("tpBook", `<span class="pill">${rows.length}</span>`);
    el.innerHTML = `<div class="table-wrap"><table class="t-tbl"><thead><tr><th>Mkt</th><th>Side</th><th class="num">Entry</th><th class="num">Stop</th><th class="num">T1</th><th class="num">R:R</th><th>State · record</th></tr></thead><tbody>
      ${rows.map((s) => `<tr data-mkt="${H(s.market)}" title="${H(s.name)} · ${H(s.timeframe || "")}">
        <td><b>${H(s.market)}</b></td><td>${side(s.side)}</td><td class="num">${px(s.entry)}</td><td class="num down">${px(s.stop)}</td>
        <td class="num up">${px(s.t1)}</td><td class="num">${s.r_t1 == null ? "–" : (+s.r_t1).toFixed(2)}</td><td class="t-st">${stateTag(s)} ${recordTag(s)}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="small muted">${H(d.saved_age_min != null ? `built ${d.saved_age_min} min ago` : "")} · the setup list's own order · R:R to T1 after costs ·
        ${rows.some((s) => s.alert) ? `<span class="up">${rows.filter((s) => s.alert).length} passed every quality check</span>` : "none passed every quality check"} · paper only</p>`;
    el.querySelectorAll("tr[data-mkt]").forEach((tr) => tr.addEventListener("click", () => openMarket(tr.dataset.mkt)));
  }
  function openMarket(m) {
    const i = document.getElementById("tickerInput");
    i.value = m;
    document.getElementById("searchForm").requestSubmit();
  }
  async function loadSetups() {
    if (document.hidden && C.setups) return;
    try { const r = await fetch("/api/setuplist"); if (r.ok) C.setups = await r.json(); } catch { /* keep last */ }
    renderSetups(); renderWatch();
    document.dispatchEvent(new CustomEvent("t:setups", { detail: C.setups }));
  }

  // ---------- watchlist ----------
  function renderWatch() {
    const el = body("tpWatch");
    const d = C.tape;
    if (!el) return;
    if (!d) { el.innerHTML = `<p class="muted small">loading quotes…</p>`; return; }
    const by = Object.fromEntries((d.rows || []).map((r) => [r.market, r]));
    const sets = {};
    for (const s of C.setups?.setups || []) (sets[s.market] ||= []).push(s);
    const flash = (m, v) => { const p = C.prev[m]; return p == null || v == null || p === v ? "" : v > p ? "t-flash-up" : "t-flash-dn"; };
    el.innerHTML = `<div class="table-wrap"><table class="t-tbl"><thead><tr><th>Ticker</th><th class="num">Last</th><th class="num">Chg%</th><th class="num" title="Last completed session's volume over the 20 before it">Vol/avg</th><th>Setup</th></tr></thead><tbody>
      ${(d.watch || []).map((m) => { const q = by[m]; const ss = sets[m] || [];
        return `<tr data-mkt="${H(m)}"><td><b>${H(m)}</b>${q && !q.running ? ` <span class="muted small">close</span>` : ""}</td>
          <td class="num ${flash(m, q?.last)}">${q ? px(q.last) : "–"}</td><td class="num">${q ? TERM.chgHtml(q.chg_pct) : "–"}</td>
          <td class="num">${q?.vol_ratio == null ? `<span class="muted">n/a</span>` : q.vol_ratio.toFixed(2) + "x"}</td>
          <td>${ss.length ? `${side(ss[0].side).replace(/LONG|SHORT/, (w) => w[0])} ${stateTag(ss[0])}${ss.length > 1 ? ` <span class="muted">+${ss.length - 1}</span>` : ""}` : `<span class="muted">—</span>`}</td></tr>`; }).join("")}
      </tbody></table></div><p class="small muted">${H(d.delay)} · ${H(d.source)}</p>`;
    for (const r of d.rows || []) C.prev[r.market] = r.last;
    el.querySelectorAll("tr[data-mkt]").forEach((tr) => tr.addEventListener("click", () => openMarket(tr.dataset.mkt)));
  }

  // ---------- risk monitor (the device's ledger, risk.js) ----------
  const GROUP = (m) => (/^(US|DE|UK|JP|EU|FR|HK|AU)\d|^US\d|NDX|GSPC|DJI|RUT|GDAXI|FTSE/i.test(m) ? "indices" : /GOLD|SILVER|OIL|GAS|COPPER|NATGAS|XAU|XAG|CL=|GC=/i.test(m) ? "commodities" : /^[A-Z]{6}$|=X$/.test(m) ? "FX" : "stocks");
  function renderRisk() {
    const el = body("tpRisk");
    if (!el || typeof riskSettings !== "function") return;
    const s = riskSettings(), d = dayLedger(), w = weekLedger();
    const usedDay = Math.max(0, -d.r) / s.max_daily_loss_r, usedWeek = Math.max(0, -w.r) / s.max_weekly_loss_r, usedTr = d.trades / s.max_trades;
    const locked = d.r <= -s.max_daily_loss_r || d.trades >= s.max_trades || w.r <= -s.max_weekly_loss_r;
    tags("tpRisk", locked ? `<span class="pill bear">LOCKED</span>` : `<span class="pill bull">WITHIN LIMITS</span>`);
    const perR = s.account ? (+s.account * (+s.risk_pct || 0.5)) / 100 : null;
    const money = (r) => (perR == null ? "" : ` · ${r >= 0 ? "+" : "−"}${H(s.currency === "EUR" ? "€" : s.currency + " ")}${Math.abs(r * perR).toFixed(0)}`);
    const sr = (r) => `<b class="${r > 0 ? "up" : r < 0 ? "down" : ""}">${r > 0 ? "▲ +" : r < 0 ? "▼ −" : ""}${Math.abs(r).toFixed(2)}R</b>`;
    const groups = {};
    for (const o of d.open) groups[GROUP(o.symbol)] = (groups[GROUP(o.symbol)] || 0) + 1;
    el.innerHTML = `<div class="t-kv">
        <span class="muted">TODAY</span><span>${sr(d.r)}${money(d.r)}</span>
        <span class="muted">WEEK</span><span>${sr(w.r)}${money(w.r)}</span></div>
      <div class="t-lbl">loss used today, limit −${s.max_daily_loss_r}R</div>${bar(usedDay, `${(-Math.min(0, d.r)).toFixed(1)} of ${s.max_daily_loss_r}R`)}
      <div class="t-lbl">loss used this week, limit −${s.max_weekly_loss_r}R</div>${bar(usedWeek, `${(-Math.min(0, w.r)).toFixed(1)} of ${s.max_weekly_loss_r}R`)}
      <div class="t-lbl">trades today</div>${bar(usedTr, `${d.trades} of ${s.max_trades}`)}
      <div class="t-lbl">open (${d.open.length} of ${s.max_open})</div>
      ${d.open.length ? `<table class="t-tbl"><tbody>${d.open.map((o) => `<tr><td><b>${H(o.symbol)}</b></td><td>${/buy|long/i.test(o.side) ? `<span class="up">▲ LONG</span>` : `<span class="down">▼ SHORT</span>`}</td><td class="muted small">${GROUP(o.symbol)}</td></tr>`).join("")}</tbody></table>
        <p class="small muted">Unrealised R isn't shown: the ledger keeps market and side only. Exposure: ${Object.entries(groups).map(([g, n]) => `${g} ${n}`).join(" · ")}</p>`
        : `<p class="small muted">No open positions recorded on this device.</p>`}
      <p class="small muted">Kept on this device (Risk button). ${perR == null ? "Add your account size in Risk to see €." : `1R = ${H(s.currency)} ${perR.toFixed(0)} at ${s.risk_pct}%.`}</p>`;
  }

  // ---------- catalysts ----------
  const IMPACT = (e) => (/fomc|cpi|payroll|nonfarm|nfp|pce|rate decision/i.test(`${e.kind} ${e.event}`) ? ["!! HIGH", "down"] : e.kind === "earnings" ? ["○ LOW", "muted"] : ["● MED", "t-amb"]);
  function cd(ms) {
    if (ms < 0) return "now";
    const m = Math.floor(ms / 60000), d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60);
    return d ? `in ${d}d ${String(h).padStart(2, "0")}h` : `in ${h}h ${String(m % 60).padStart(2, "0")}m`;
  }
  function renderEvents() {
    const el = body("tpNews");
    if (!el) return;
    const d = C.events;
    if (!d) { el.innerHTML = `<p class="muted small">loading…</p>`; return; }
    const now = Date.now();
    const ev = (d.events || []).filter((e) => Date.parse(e.when_utc) > now - 30 * 60000).slice(0, 8);
    tags("tpNews", `<span class="pill">${H(d.symbol)}</span>${d.stale ? ` <span class="pill bear">STALE ${d.age_days}d</span>` : ""}`);
    if (!ev.length) { el.innerHTML = `<p class="small muted">No scheduled events for ${H(d.symbol)} in the next 3 days (calendar as of ${H(String(d.as_of).slice(0, 10))}).</p>`; return; }
    const soon = ev.some((e) => { const t = Date.parse(e.when_utc) - now; return t >= 0 && t < 3600000 && IMPACT(e)[0].includes("HIGH"); });
    el.innerHTML = `<table class="t-tbl"><tbody>${ev.map((e) => { const t = Date.parse(e.when_utc) - now, [lab, cls] = IMPACT(e);
      return `<tr><td class="${cls}">${lab}</td><td class="t-wrap">${H(e.event)}</td><td class="num ${t < 3600000 ? "down" : t < 86400000 ? "t-amb" : ""}" title="${H(e.when_et)}">${cd(t)}</td></tr>`; }).join("")}</tbody></table>
      ${soon ? `<p class="small down">⚠ High-impact release within the hour.</p>` : ""}
      <p class="small muted">Impact grouping is this site's (FOMC / CPI / payrolls high, earnings low). Source: ${H(d.source)}.</p>`;
  }
  async function loadEvents() {
    const sym = (state?.tpack?.symbol || state?.tpack?.ticker || document.getElementById("tickerInput").value || "US100").toUpperCase().split(" ")[0] || "US100";
    if (document.hidden && C.events && sym === C.evSym) return;
    try { const r = await fetch(`/api/eventrisk?symbol=${encodeURIComponent(sym)}&days=3`); if (r.ok) { C.events = await r.json(); C.evSym = sym; } } catch { /* keep */ }
    renderEvents();
  }

  // ---------- journal equity curve (journal.data from journal.js; drawn after it renders, nothing recomputed but the running sum) ----------
  function equitySvg(series, label) {
    // series: [[exit_utc, R], ...] in exit order, every settled plan (server: /api/journal "equity")
    const pts = (series || []).map((p) => ({ realised_r: p[1] }));
    if (pts.length < 2) return `<p class="small muted">${H(label)}: the equity curve appears after 2 settled trades.</p>`;
    const eq = [0];
    for (const p of pts) eq.push(eq[eq.length - 1] + p.realised_r);
    const W = 600, Hh = 150, lo = Math.min(...eq), hi = Math.max(...eq), span = hi - lo || 1;
    const x = (i) => 8 + (i * (W - 16)) / (eq.length - 1), y = (v) => 10 + ((hi - v) / span) * (Hh - 30);
    const path = eq.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const marks = pts.length <= 60 ? pts.map((p, i) => `<text x="${(x(i + 1) - 4).toFixed(1)}" y="${(y(eq[i + 1]) + (p.realised_r >= 0 ? -5 : 12)).toFixed(1)}" class="${p.realised_r >= 0 ? "up" : "down"}">${p.realised_r >= 0 ? "▲" : "▼"}</text>`).join("") : "";
    const tot = eq[eq.length - 1];
    return `<figure class="t-equity" aria-label="${H(label)} equity curve in R">
      <svg viewBox="0 0 ${W} ${Hh}" role="img"><line x1="8" x2="${W - 8}" y1="${y(0)}" y2="${y(0)}" class="t-eq-zero"/>
      <polyline points="${path}" class="t-eq-line"/>${marks}</svg>
      <figcaption class="small muted">${H(label)}: ${pts.length} settled trades · total <b class="${tot >= 0 ? "up" : "down"}">${tot >= 0 ? "▲ +" : "▼ −"}${Math.abs(tot).toFixed(2)}R</b> after costs, in exit order${pts.length < 30 ? " · under 30: too few to judge" : ""}</figcaption></figure>`;
  }
  function drawEquity() {
    if (typeof journal === "undefined" || !journal.data?.equity) return;
    const put = (anchor, id, rows, label) => {
      const a = document.getElementById(anchor);
      if (!a) return;
      let box = document.getElementById(id);
      if (!box) { box = document.createElement("div"); box.id = id; box.dataset.jpane = a.dataset.jpane || ""; a.after(box); }
      box.hidden = a.hidden;
      box.innerHTML = equitySvg(rows, label);
    };
    const eqd = journal.data.equity || {};
    put("journalStatsMine", "tEquityMine", eqd.mine, "Your trades");
    put("journalStats", "tEquitySys", eqd.system, "System plans (triggered, paper)");
  }

  function init() {
    const main = document.getElementById("main") || document.querySelector("main");
    const rail = document.createElement("aside");
    rail.id = "tRail";
    rail.className = "t-rail";
    rail.setAttribute("aria-label", "Command centre");
    rail.append(panel("tpBook", "setups --live"), panel("tpWatch", "watchlist --quotes"), panel("tpRisk", "risk --monitor"), panel("tpNews", "catalysts --next 72h"));
    main.appendChild(rail);
    document.body.classList.add("t-has-rail");
    renderSetups(); renderWatch(); renderRisk(); renderEvents();
    document.addEventListener("t:tape", (e) => { C.tape = e.detail; renderWatch(); });
    if (window.TERM?.TAPE?.data) { C.tape = TERM.TAPE.data; renderWatch(); }
    loadSetups(); loadEvents();
    setInterval(loadSetups, 5 * 60000);
    setInterval(loadEvents, 10 * 60000);
    setInterval(() => { renderRisk(); renderEvents(); }, 30000);
    window.addEventListener("storage", renderRisk);
    document.getElementById("riskForm")?.addEventListener("submit", () => setTimeout(renderRisk, 50));
    document.addEventListener("click", (e) => { if (e.target.closest("[data-record]")) setTimeout(renderRisk, 50); });
    let eqT = null;
    const eqObs = new MutationObserver(() => { clearTimeout(eqT); eqT = setTimeout(drawEquity, 60); });
    for (const id of ["journalStatsMine", "journalStats"]) { const el = document.getElementById(id); if (el) eqObs.observe(el, { childList: true }); }
    // follow the market on screen for its events
    new MutationObserver(() => { const s = (state?.tpack?.symbol || "").toUpperCase(); if (s && s !== C.evSym) loadEvents(); })
      .observe(document.getElementById("tdash"), { attributes: true, attributeFilter: ["hidden"] });
  }
  window.COCKPIT = { C, loadSetups, renderRisk, bar };
  document.addEventListener("DOMContentLoaded", init);
})();
