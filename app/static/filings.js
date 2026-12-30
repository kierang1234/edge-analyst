"use strict";
// Public filings and scheduled events (python -m quantscreen.altdata). Information only: nothing here is a
// trading signal. Filings are listed by the date they became PUBLIC. Relies on app.js helpers ($, esc, num).

const ALT_VIEWS = ["#empty", "#dash", "#tdash", "#scanView", "#journalView", "#setupsView", "#libraryView", "#edgeView"];
const ALT_TABS = { events: "Event calendar", congress: "Congress trades", insider: "Insider trades", contracts: "Gov contracts", studies: "Tested?" };
const STUDY_NAME = { insider_buy_follow: "Follow insider buys", congress_buy_follow: "Follow congress buys",
  pelosi_follow: "Follow Pelosi's buys", gov_contract_follow: "Follow government contracts" };
const alt = { data: null, tab: "events", q: "" };

function showFilings() {
  if (typeof stopScanLive === "function") stopScanLive();
  for (const id of ALT_VIEWS) $(id).hidden = true;
  $("#altView").hidden = false;
  loadFilings();
  $("#altView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeFilings() {
  $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

async function loadFilings() {
  if (alt.data) return renderFilings();
  $("#altBody").innerHTML = `<p class="muted">Loading...</p>`;
  try {
    const r = await fetch("/api/altdata");
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.detail || `Unavailable (${r.status})`);
    alt.data = b;
    renderFilings();
  } catch (e) {
    $("#altBody").innerHTML = `<p>${esc(friendlyErr(e))}</p>`;
  }
}

const altDate = (s) => (s ? String(s).slice(0, 10) : "–");
const usd = (x) => (isNum(x) ? `$${x >= 1e6 ? num(x / 1e6, 1) + "M" : x >= 1e3 ? num(x / 1e3, 0) + "k" : num(x, 0)}` : "–");
const amtRange = (lo, hi) => (isNum(lo) ? (isNum(hi) ? `${usd(lo)} – ${usd(hi)}` : `${usd(lo)}+`) : "–");
const daysLate = (pub, trade) => {
  if (!pub || !trade) return "";
  const d = Math.round((new Date(altDate(pub)) - new Date(altDate(trade))) / 86400000);
  return isNum(d) ? `${d}d` : "";
};

function altRows(tab) {
  const d = alt.data, q = alt.q.trim().toUpperCase();
  const hit = (...xs) => !q || xs.some((x) => String(x || "").toUpperCase().includes(q));
  if (tab === "events") {
    const rows = (d.events || []).filter((e) => hit(e.name, e.symbol, e.kind));
    return `<table class="jtable"><tr><th>When (New York)</th><th>Event</th><th>Type</th><th>Source</th></tr>` + rows.map((e) =>
      `<tr><td class="small mono">${esc(new Date(e.ts_utc).toLocaleString("en-US", { timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }))}</td>
       <td><b>${esc(e.name)}</b></td><td class="small">${esc(e.kind)}</td><td class="small muted">${esc(e.source)}</td></tr>`).join("") + `</table>`;
  }
  if (tab === "congress") {
    const rows = (d.congress || []).filter((r) => hit(r.member, r.ticker));
    return `<table class="jtable"><tr><th>Public</th><th>Member</th><th>Stock</th><th>Filed</th><th>Type</th><th>Amount</th><th>Traded</th><th>Late by</th></tr>` + rows.map((r) =>
      `<tr><td class="small mono">${esc(altDate(r.filing_date))}</td><td>${esc(r.member)} <span class="small muted">${esc(r.state_dst || "")}</span></td>
       <td><b>${esc(r.ticker)}</b>${r.asset_type === "OP" ? ' <span class="pill">options</span>' : ""}</td>
       <td class="small">${esc(r.owner === "SP" ? "spouse" : r.owner === "JT" ? "joint" : r.owner === "DC" ? "child" : "self")}</td>
       <td class="small ${String(r.type).startsWith("purchase") ? "up" : "down"}">${esc(r.type)}</td><td class="small mono">${esc(amtRange(r.amount_low, r.amount_high))}</td>
       <td class="small mono muted">${esc(altDate(r.trans_date))}</td><td class="small muted">${esc(daysLate(r.filing_date, r.trans_date))}</td></tr>`).join("") + `</table>`;
  }
  if (tab === "insider") {
    const rows = (d.insider || []).filter((r) => hit(r.symbol, r.owner, r.title));
    return `<table class="jtable"><tr><th>Public</th><th>Stock</th><th>Insider</th><th>Role</th><th>Type</th><th>Value</th><th>Price</th><th>Traded</th></tr>` + rows.map((r) =>
      `<tr><td class="small mono">${esc(altDate(r.filing_date))}</td><td><b>${esc(r.symbol)}</b></td><td class="small">${esc(r.owner)}</td>
       <td class="small muted">${esc(r.title || r.relationship || "")}</td>
       <td class="small ${r.code === "P" ? "up" : "down"}">${r.code === "P" ? "open-market buy" : "open-market sale"}</td>
       <td class="small mono">${esc(usd(r.value))}</td><td class="small mono">${isNum(r.price) ? num(r.price) : "–"}</td>
       <td class="small mono muted">${esc(altDate(r.trans_date))}</td></tr>`).join("") + `</table>`;
  }
  if (tab === "contracts") {
    const rows = (d.contracts || []).filter((r) => hit(r.symbol, r.agency, r.recipient));
    return `<table class="jtable"><tr><th>Public (assumed)</th><th>Stock</th><th>Agency</th><th>Amount</th><th>Signed</th><th>Description</th></tr>` + rows.map((r) =>
      `<tr><td class="small mono">${esc(altDate(r.public_date))}</td><td><b>${esc(r.symbol)}</b></td><td class="small">${esc(r.agency)}</td>
       <td class="small mono">${esc(usd(r.amount))}</td><td class="small mono muted">${esc(altDate(r.action_date))}</td>
       <td class="small muted">${esc(r.description || "")}</td></tr>`).join("") + `</table>`;
  }
  return `<div class="no-trade"><b>No trade.</b> ${esc(d.notes?.not_validated || "")}</div>
    <table class="jtable"><tr><th>Idea</th><th>Trades</th><th>Win rate</th><th>Net per trade</th><th>Random entries, same years</th><th>Beat random</th></tr>` +
    (d.studies || []).map((s) => `<tr><td title="${esc(s.hypothesis || "")}"><b>${esc(STUDY_NAME[s.setup] || s.setup)}</b></td>
      <td>${s.trades}${s.trades < 30 ? ' <span class="pill">too few</span>' : ""}</td><td>${isNum(s.win_rate) ? num(s.win_rate, 1) + "%" : "–"}</td>
      <td class="mono">${isNum(s.expectancy) ? `${s.expectancy > 0 ? "+" : ""}${num(s.expectancy, 2)}R` : "–"}</td>
      <td class="mono">${isNum(s.random_mean) ? `${s.random_mean > 0 ? "+" : ""}${num(s.random_mean, 2)}R` : "–"}</td>
      <td>${isNum(s.pctl_vs_random) ? `${num(s.pctl_vs_random, 0)}% of runs` : "–"}</td></tr>`).join("") +
    `</table><p class="small muted">In-sample: development data only (to July 2018), today's Nasdaq-100 stocks, estimated costs.
     Under 100 trades fails the sample rule. Each idea is now being forward-tested on new filings (FORWARD.md).</p>`;
}

function newestFiling(tab) {  // each feed's own newest item: the snapshot's date alone once hid a three-month gap (29 Dec 2026)
  const key = { insider: "filing_date", congress: "filing_date", contracts: "public_date" }[tab];
  const days = key ? (alt.data[tab] || []).map((r) => altDate(r[key])).filter((x) => x !== "–").sort() : [];
  if (!days.length) return "";
  const top = days[days.length - 1], old = (Date.now() - new Date(top)) / 86400000;
  return ` Newest on this tab: <b>${esc(top)}</b>${old > (tab === "insider" ? 7 : 21) ? ` <b class="down">(${Math.round(old)} days ago: may be out of date)</b>` : ""}.`;
}

function renderFilings() {
  const d = alt.data;
  $("#altTabs").innerHTML = Object.entries(ALT_TABS).map(([k, v]) => `<button type="button" data-tab="${k}" class="${alt.tab === k ? "on" : ""}">${v}</button>`).join("");
  const age = (Date.now() - new Date(d.generated_at)) / 86400000;
  $("#altIntro").innerHTML = `<span class="pill">NOT VALIDATED</span> Public filings and scheduled events, listed by the date they became public.
    None of it is a trading signal. Data as of ${esc(altDate(d.generated_at))} (${esc(d.source || "")})${age > 7 ? ` <b class="down">: ${Math.round(age)} days old, stale</b>` : ""}.${newestFiling(alt.tab)}`;
  $("#altBody").innerHTML = `<div class="table-wrap">${altRows(alt.tab)}</div>`;
  const n = d.notes || {};
  $("#altFoot").textContent = [n.public_date, n.gaps, n.survivorship].filter(Boolean).join(" ") + " Not financial advice.";
}

// ---------------------------------------------------------------- upcoming event risk on the dashboards
async function loadEventRisk(box, symbol) {
  if (!box) return;
  box.innerHTML = `<span class="small muted">Checking the calendar...</span>`;
  try {
    const r = await fetch(`/api/eventrisk?symbol=${encodeURIComponent(symbol)}&days=14`);
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.detail || `Unavailable (${r.status})`);
    const ev = b.events || [];
    const stale = b.stale ? ` <b class="down">Calendar ${Math.round(b.age_days)} days old: may be missing events.</b>` : "";
    box.innerHTML = ev.length
      ? `<ul class="of-reads">${ev.map((e) => `<li><b>${esc(e.when_et)}</b> · ${esc(e.event)} <span class="small muted">${esc(e.source)}</span></li>`).join("")}</ul>
         <p class="small muted">Scheduled releases can gap price through stops. Size down or stand aside around them.${stale}</p>`
      : `<p class="small">No scheduled releases or earnings stored for ${esc(b.symbol)} in the next ${b.days} days.${stale}</p>`;
  } catch (e) {
    box.innerHTML = `<p class="small muted">Event calendar unavailable: ${esc(friendlyErr(e))}</p>`;
  }
}

function initFilings() {
  $("#filingsBtn").addEventListener("click", showFilings);
  $("#altClose").addEventListener("click", closeFilings);
  $("#altTabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-tab]");
    if (!b) return;
    alt.tab = b.dataset.tab;
    renderFilings();
  });
  $("#altSearch").addEventListener("input", (e) => { alt.q = e.target.value; if (alt.data) $("#altBody").innerHTML = `<div class="table-wrap">${altRows(alt.tab)}</div>`; });
}
