"use strict";
// Journal: every plan logged by the scan / dashboards / by hand, settled from later bars.
// Local only (the public site has no persistent disk). Relies on helpers from app.js.

const journal = { data: null };

// The journal password (set as QS_JOURNAL_PASSWORD on the server) is kept in this browser and sent
// with every journal request. On the Mac with no password set, none is needed.
function jKey() { try { return localStorage.getItem("qs_jkey") || ""; } catch { return ""; } }
async function jfetch(url, opts = {}) {
  const r = await fetch(url, { ...opts, headers: { ...(opts.headers || {}), "X-Journal-Key": jKey() } });
  if (r.status === 401) {
    journalAskPassword();
    throw new Error("Journal password needed");
  }
  return r;
}
function journalAskPassword() {
  setJTab("mine");
  $("#journalStatsMine").innerHTML = `<form id="jkeyForm" class="jform"><label>Journal password<input type="password" name="k" autocomplete="current-password" required></label>
    <button class="btn primary" type="submit">Open journal</button></form>
    <p class="small muted">Your trades are private: the site needs the journal password you set (QS_JOURNAL_PASSWORD). It's remembered on this device.</p>`;
  $("#jkeyForm").addEventListener("submit", (e) => {
    e.preventDefault();
    try { localStorage.setItem("qs_jkey", e.target.k.value); } catch { /* private mode */ }
    loadJournal(false);
  });
}

// Shrink a screenshot in the browser: JPEG with its LONGEST side capped (phone screenshots are tall).
// Stored copies keep 1800 px; for the AI to read, 1400 px reads the numbers just as well and is about
// 10x faster (a 1179x2556 phone screenshot: 36 s -> 3.5 s on the local model, same answer).
const READ_SIDE = 1400;
function shrinkImage(file, maxSide = 1800) {
  return new Promise((res, rej) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(1, maxSide / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * s);
      c.height = Math.round(img.height * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      res({ data: c.toDataURL("image/jpeg", 0.82), w: c.width, h: c.height });
    };
    img.onerror = () => rej(new Error("That file isn't an image"));
    img.src = URL.createObjectURL(file);
  });
}

async function showShot(id) {
  const r = await jfetch(`/api/journal/screenshot/${id}`);
  if (!r.ok) { toast("Couldn't load the screenshot"); return; }
  const url = URL.createObjectURL(await r.blob());
  const box = document.createElement("div");
  box.className = "shot-view";
  box.innerHTML = `<img src="${url}" alt="Trade screenshot"><button type="button" class="btn small-btn">Close</button>`;
  box.addEventListener("click", () => { URL.revokeObjectURL(url); box.remove(); });
  document.body.appendChild(box);
}

async function attachShot(pid) {
  const inp = document.createElement("input");
  inp.type = "file";
  inp.accept = "image/*";
  inp.onchange = async () => {
    if (!inp.files[0]) return;
    try {
      const s = await shrinkImage(inp.files[0]);
      const r = await jfetch(`/api/journal/${pid}/screenshot`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image: s.data, w: s.w, h: s.h }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(b.detail || "Upload failed");
      toast("Screenshot saved");
      loadJournal(false);
    } catch (e) { toast(friendlyErr(e)); }
  };
  inp.click();
}

function showJournal() {
  if (typeof stopScanLive === "function") stopScanLive();
  for (const id of ["#empty", "#dash", "#tdash", "#scanView", "#setupsView", "#libraryView", "#altView", "#edgeView"]) $(id).hidden = true;
  $("#journalView").hidden = false;
  loadJournal(true);
  $("#journalView").scrollIntoView({ behavior: "smooth", block: "start" });
}

function closeJournal() {
  $("#journalView").hidden = true; $("#setupsView").hidden = true; $("#libraryView").hidden = true; $("#altView").hidden = true; if ($("#edgeView")) $("#edgeView").hidden = true;
  if (state.mode === "trade" && state.tpack) $("#tdash").hidden = false;
  else if (state.mode === "invest" && state.pack) $("#dash").hidden = false;
  else $("#empty").hidden = false;
}

async function loadJournal(settle = false) {
  $("#journalStats").innerHTML = `<p class="muted">${settle ? "Settling open plans from the latest bars..." : "Loading..."}</p>`;
  try {
    const r = await jfetch(`/api/journal?settle=${settle ? 1 : 0}`);
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.detail || `Journal unavailable (${r.status})`);
    journal.data = b;
    renderJournal();
  } catch (e) {
    if (/password needed/i.test(e.message)) return;  // the password form is showing
    $("#journalStatsMine").innerHTML = $("#journalStats").innerHTML = `<p>${esc(friendlyErr(e))}</p>`;
    for (const id of ["#journalGroups", "#journalGroupsMine", "#journalTrades"]) $(id).innerHTML = "";
    $("#journalPlans").innerHTML = $("#journalMine").innerHTML = "";
  }
}

const jR = (x) => (isNum(x) ? `<span class="${x > 0 ? "up" : x < 0 ? "down" : ""}">${x > 0 ? "+" : ""}${num(x, 2)}R</span>` : "–");
const jTime = (t) => (t ? new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "");

function statCells(s) {
  if (!s || !s.n) return `<p class="muted">No settled trades yet.</p>`;
  const cell = (k, v) => `<div class="lvl"><div class="k">${k}</div><div class="v mono">${v}</div></div>`;
  return `<div class="plan-grid jstats">${cell("Trades", s.n)}${cell("Win rate", `${num(s.win_rate, 0)}%`)}${cell("Expectancy", jR(s.expectancy))}
    ${cell("Avg win / loss", `${jR(s.avg_win)} / ${jR(s.avg_loss)}`)}${cell("Max drawdown", `${num(s.max_drawdown, 1)}R`)}
    ${cell("Longest losing run", s.longest_losing_streak)}${cell("Total", jR(s.total_r))}${cell("Profit factor", s.profit_factor ?? "–")}</div>`;
}

const tooFew = (o) => (o?.n && !o.enough ? `<p class="small warn-line">Only ${o.n} settled trade${o.n === 1 ? "" : "s"}: too few to judge. Under 30 trades, a few lucky or unlucky ones swing every number here.</p>` : "");

function groupTables(groups, empty) {
  const names = { setup_id: "Setup", settle_tf: "Timeframe", session: "Session at entry", taken: "Taken vs skipped",
    confluence: "By confluence (trades where it was ticked)", confluence_count: "By number of confluences" };
  return Object.entries(groups || {}).map(([k, rows]) => `<h3 class="sub-h">${names[k] || k}</h3>
    <div class="table-wrap"><table class="jtable"><tr><th></th><th>Trades</th><th>Win %</th><th>Expectancy</th><th>Avg win</th><th>Avg loss</th><th>Max DD</th><th>Losing run</th></tr>
    ${rows.map((g) => `<tr${g.enough ? "" : ` class="thin"`}><td>${esc(g.key)}</td><td>${g.n}</td><td>${num(g.win_rate, 0)}%</td><td>${jR(g.expectancy)}</td>
      <td>${jR(g.avg_win)}</td><td>${jR(g.avg_loss)}</td><td>${num(g.max_drawdown, 1)}R</td><td>${g.longest_losing_streak}</td></tr>`).join("")}</table></div>`).join("") ||
    `<p class="muted">${empty}</p>`;
}

function setJTab(tab) {
  journal.tab = tab;
  document.querySelectorAll("#journalView [data-jtab]").forEach((b) => { const on = b.dataset.jtab === tab; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
  document.querySelectorAll("#journalView [data-jpane]").forEach((el) => { el.hidden = el.dataset.jpane !== tab; });
}

const OUTCOME = { win: "up", loss: "down", breakeven: "", open: "muted", "not triggered": "muted", "no data": "muted", unknown: "muted" };
const outcomeCell = (p) => p.outcome === "win" || p.outcome === "loss" || p.outcome === "breakeven"
  ? `<span class="${OUTCOME[p.outcome]}">${esc(p.outcome)}</span> ${jR(p.realised_r)}` : `<span class="muted">${esc(p.outcome || p.status)}</span>`;

function renderMine() {
  loadReview();
  loadIctReview();
  const rows = journal.data.plans.filter((p) => p.mine);
  $("#journalMine").innerHTML = `<tr><th>Opened</th><th>Market</th><th>Setup</th><th>Plan</th><th>Result</th><th>Confluences</th><th></th></tr>` +
    (rows.map((p) => `<tr data-id="${p.id}" class="jrow"><td>${jTime(p.created_utc)}</td><td>${esc(p.market)}</td><td class="small">${esc(p.setup_id)}</td>
      <td class="small mono">${p.direction === "long" ? "▲" : "▼"} ${num(p.entry)} · S ${num(p.stop)} · T ${num(p.tp1)}${isNum(p.exit_price) ? ` · exit ${num(p.exit_price)}` : ""}</td>
      <td>${outcomeCell(p)}</td>
      <td class="small">${p.confluences ? esc(p.confluences.split(",").join(" · ")) : `<span class="muted">none ticked</span>`}</td>
      <td class="small">${(p.screenshots || []).length ? "📷 " : ""}<button type="button" class="btn small-btn" data-view="${p.id}">View</button></td></tr>`).join("") ||
      `<tr><td colspan="7" class="muted">No trades of yours yet. Log one below (a screenshot is quickest), or mark a system plan "Took it".</td></tr>`);
  $("#journalMine").querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => showDetail(b.dataset.view)));
}

function renderJournal() {
  const { report: rep, report_mine: mine, trades_report: tr, settled_now: sn, storage: st } = journal.data;
  const c = rep.counts || {};
  const mc = mine?.counts || {};
  $("#journalStatsMine").innerHTML = statCells(mine?.overall) + tooFew(mine?.overall) +
    `<p class="small muted">${mc.logged || 0} logged · ${mc.open || 0} still open. Results are after costs.</p>` +
    (st ? `<p class="small muted">Saved in: ${esc(st.where)} · ${st.screenshots} screenshots (${num(st.bytes / 1e6, 1)} MB).</p>` : "");
  $("#journalGroupsMine").innerHTML = groupTables(mine?.groups, "Groups appear once your trades settle. Tick confluences when you log trades to see which ones work for you.");
  renderMine();
  $("#journalStats").innerHTML = statCells(rep.overall) + tooFew(rep.overall) +
    `<p class="small muted">${c.logged || 0} plans logged · ${c.open || 0} still open · ${c.triggered || 0} triggered · ${c.not_triggered || 0} never triggered` +
    `${c.no_data ? ` · ${c.no_data} too old to settle` : ""}${sn ? ` · just settled ${sn.settled}` : ""}. Expectancy is after costs` +
    `${isNum(rep.overall?.gross_expectancy) ? ` (before costs: ${num(rep.overall.gross_expectancy, 3)}R)` : ""}.</p>` +
    (st ? `<p class="small muted">Saved in: ${esc(st.where)} · ${st.screenshots} screenshots (${num(st.bytes / 1e6, 1)} MB).</p>` : "");
  $("#journalGroups").innerHTML = groupTables(rep.groups, "Groups appear once plans settle.");
  renderJournalPlans();
  $("#journalTrades").innerHTML = tr?.n ? `<p class="small">${tr.n} trades · P&L ${num(tr.pnl, 2)} · ${num(tr.win_rate_pnl, 0)}% profitable.
      ${tr.with_stop?.n ? "With a recorded stop:" : "Record a stop to measure them in R."}</p>${tr.with_stop?.n ? statCells(tr.with_stop) : ""}
    <div class="table-wrap"><table class="jtable"><tr><th>Opened</th><th>Market</th><th>Side</th><th>Entry</th><th>Exit</th><th>R</th><th>P&L</th><th>Setup</th></tr>
    ${journal.data.trades.slice(0, 50).map((t) => `<tr><td>${jTime(t.open_utc)}</td><td>${esc(t.symbol)}</td><td>${esc(t.side)}</td><td>${num(t.open_price)}</td>
      <td>${num(t.close_price)}</td><td>${jR(t.r)}</td><td>${num(t.pnl, 2)}</td><td>${esc(t.setup_id || "")}</td></tr>`).join("")}</table></div>`
    : `<p class="muted">No imported or hand-entered trades yet.</p>`;
}

function renderJournalPlans() {
  const f = $("#journalFilter").value;
  const keep = (p) => f === "all" || (f === "open" && p.status === "open") || (f === "triggered" && p.triggered === 1) ||
    (f === "not_triggered" && p.exit_reason === "not_triggered");
  const rows = journal.data.plans.filter((p) => !p.mine && keep(p)).slice(0, 150);
  $("#journalPlans").innerHTML = `<tr><th>Made</th><th>Market</th><th>Setup</th><th>Said</th><th>Plan</th><th>Outcome</th><th>MFE / MAE</th><th>Screenshots</th><th>You</th><th></th></tr>` +
    (rows.map((p) => `<tr data-id="${p.id}"><td>${jTime(p.created_utc)}</td><td>${esc(p.market)}</td><td class="small">${esc(p.setup_id)}</td>
      <td class="small">${esc(p.verdict || "")}</td>
      <td class="small mono">${p.direction === "long" ? "▲" : "▼"} ${esc(p.entry_type)} ${num(p.entry)} · S ${num(p.stop)} · T ${num(p.tp1)}</td>
      <td>${outcomeCell(p)}</td><td class="small">${isNum(p.mfe_r) ? `${num(p.mfe_r, 1)} / ${num(p.mae_r, 1)}R` : ""}</td>
      <td class="small">${(p.screenshots || []).map((s) => `<button type="button" class="linkish" data-shot="${s.id}">📷</button>`).join(" ")}
        <button type="button" class="linkish" data-attach="${p.id}" title="Add a screenshot">+📷</button>
</td>
      <td><select data-taken aria-label="Did you take it"><option value="skipped"${!p.taken ? " selected" : ""}>Skipped</option>
        <option value="taken"${p.taken && !p.off_system ? " selected" : ""}>Took it</option><option value="off_system"${p.off_system ? " selected" : ""}>Off-system</option></select></td>
      <td><button type="button" class="btn small-btn" data-view="${p.id}">View</button></td></tr>`).join("") ||
      `<tr><td colspan="10" class="muted">Nothing here yet. Run a scan or open a dashboard: their plans are recorded automatically.</td></tr>`);
  $("#journalPlans").querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => showDetail(b.dataset.view)));
  $("#journalPlans").querySelectorAll("[data-shot]").forEach((b) => b.addEventListener("click", () => showShot(b.dataset.shot)));
  $("#journalPlans").querySelectorAll("[data-attach]").forEach((b) => b.addEventListener("click", () => attachShot(b.dataset.attach)));
  $("#journalPlans").querySelectorAll("[data-taken]").forEach((s) => s.addEventListener("change", async () => {
    const id = s.closest("tr").dataset.id;
    const r = await jfetch(`/api/journal/${id}/taken`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ state: s.value }) });
    if (r.ok) { toast("Saved"); loadJournal(false); } else toast("Couldn't save that");
  }));
}

// ---------- log a trade from a screenshot ----------
const TF_MAP = { "1m": "15m", "5m": "15m", "15m": "15m", "30m": "1h", "1h": "1h", "4h": "1h", "1d": "1d", "d": "1d", "1w": "1w", "w": "1w" };

function toLocalInput(s) {
  if (!s) return "";
  const d = new Date(s);
  if (isNaN(d)) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

// The reading instructions are kept in the browser, so a sleeping server doesn't hold up the AI.
const SPEC_KEY = "qs_extract_spec_v3";  // bump when the schema changes, so old saved copies are ignored
let extractSpec = null;
async function getExtractSpec() {
  if (extractSpec) return extractSpec;
  try { extractSpec = JSON.parse(localStorage.getItem(SPEC_KEY) || "null"); } catch { /* private mode */ }
  const fresh = siteFetch("/api/journal/extract-spec").then((r) => r.json()).then((j) => {
    if (j && j.prompt && j.schema) { extractSpec = j; try { localStorage.setItem(SPEC_KEY, JSON.stringify(j)); } catch { /* private mode */ } }
    return j;
  });
  if (extractSpec) { fresh.catch(() => {}); return extractSpec; }  // use the saved copy now; refresh it quietly
  return fresh;
}

// Reading numbers off a screenshot needs no "thinking": turning it off saves Gemini 2.5/3 several seconds.
function geminiNoThinking(model) {
  if (/gemini-2\.5-flash/.test(model)) return { thinkingConfig: { thinkingBudget: 0 } };
  if (/gemini-3/.test(model)) return { thinkingConfig: { thinkingLevel: "low" } };
  return {};
}

// Load the local model into memory ahead of time (it takes a few seconds the first time).
function warmLocalModel() {
  if (state.provider !== "local" || !state.ollamaModel) return;
  fetch(`${ollamaBase()}/api/chat`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model: state.ollamaModel, messages: [], keep_alive: "30m" }) }).catch(() => {});
}

async function extractInBrowser(dataUrl) {
  const spec = await getExtractSpec();
  const b64 = dataUrl.split(",")[1];
  let text;
  if (state.provider === "gemini") {
    const ask = `${spec.prompt}\n\nReply with JSON only, matching this JSON schema exactly:\n${JSON.stringify(spec.schema)}`;
    const r = await geminiFetch("generateContent", (model, plain) => ({
      contents: [{ role: "user", parts: [{ text: ask }, { inline_data: { mime_type: "image/jpeg", data: b64 } }] }],
      generationConfig: { temperature: 0, responseMimeType: "application/json", ...(plain ? {} : geminiNoThinking(model)) } }));
    const j = await r.json();
    text = (j.candidates?.[0]?.content?.parts || []).map((p) => p.text || "").join("");
  } else {
    let r;
    try {
      r = await fetch(`${ollamaBase()}/api/chat`, { method: "POST", headers: { "Content-Type": "application/json" },
        // the schema goes in `format` (Ollama keeps the answer to it), so the prompt stays short
        body: JSON.stringify({ model: state.ollamaModel, stream: false, format: spec.schema, keep_alive: "30m", options: { temperature: 0, num_predict: 900 },  // a full answer is ~300 tokens
          messages: [{ role: "user", content: spec.prompt, images: [b64] }] }) });
    } catch { throw new Error(ollamaReachError()); }
    if (!r.ok) throw new Error(`Ollama error ${r.status}`);
    text = (await r.json()).message?.content || "";
  }
  let result;
  try { result = JSON.parse(text.replace(/^```(json)?|```$/g, "").trim()); } catch { throw new Error("The AI's answer wasn't readable. Try again, or a clearer screenshot."); }
  return result;
}

// Same-origin requests can fail at the network level while the free server wakes up or restarts after a
// deploy ("Load failed" in Safari, "Failed to fetch" in Chrome): retry a few times before giving up.
async function siteFetch(url, opts, tries = 3) {
  for (let i = 0; ; i++) {
    try {
      return await jfetch(url, opts);
    } catch (e) {
      if (!(e instanceof TypeError) || i >= tries - 1) {
        if (e instanceof TypeError) throw new Error("couldn't reach the site (it may be waking up or restarting). Try again in a minute");
        throw e;
      }
      await new Promise((res) => setTimeout(res, 4000));
    }
  }
}

// Read a trade, and what's marked on the chart, off a screenshot with the AI picked in AI settings.
// Errors carry .step (what was being done) for the message.
async function readScreenshot(file) {
  let step = "prepare the image";
  fetch("/api/status").catch(() => {});  // wake the server (free plan sleeps) while the AI reads
  try {
    const s = await shrinkImage(file, READ_SIDE);
    let r;
    if (state.provider === "claude") {
      step = "read it with Claude";
      r = await siteFetch("/api/journal/extract", { method: "POST", body: JSON.stringify({ image: s.data }),
        headers: { "Content-Type": "application/json", ...(state.userKey ? { "X-Anthropic-Key": state.userKey } : {}) } });
    } else {
      step = `read it with ${PROVIDER_LABEL[state.provider]}`;
      const result = await extractInBrowser(s.data);
      step = "check the result on the site";
      window.shotProgress?.("Checking what was read");
      r = await siteFetch("/api/journal/extract", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ result }) });
    }
    const t = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(t.detail || `the site answered ${r.status}`);
    return t;
  } catch (e) {
    e.step = e.step || step;
    throw e;
  }
}

// A seconds counter in a box while the AI reads; returns stop().
function readProgress(box) {
  const t0 = Date.now();
  let note = `Reading the screenshot with ${PROVIDER_LABEL[state.provider]}`;
  const tick = () => { box.innerHTML = `<p class="small muted">${esc(note)}... ${Math.round((Date.now() - t0) / 1000)}s</p>`; };
  window.shotProgress = (msg) => { note = msg; tick(); };
  tick();
  const timer = setInterval(tick, 1000);
  return () => { clearInterval(timer); window.shotProgress = null; };
}

const readError = (e) => `Couldn't ${esc(e.step || "read it")}: ${esc(e instanceof TypeError ? `network error (${e.message})` : e.message)}`;

async function logFromScreenshot(file) {
  const box = $("#shotLogResult");
  if (!providerReady()) { box.innerHTML = `<p class="small">Pick an AI first (AI button at the top): Claude with your key, Gemini (free) or Local.</p>`; openAiSettings(); return; }
  const stop = readProgress(box);
  try {
    const t = await readScreenshot(file);
    stop();
    fillFromExtract(t, file);
  } catch (e) {
    stop();
    if (/password needed/i.test(e.message)) return;
    box.innerHTML = `<p class="small down">${readError(e)}</p>`;
  }
}

function fillFromExtract(t, file) {
  const f = $("#journalForm");
  const set = (name, v) => { if (v !== null && v !== undefined && v !== "") f[name].value = v; };
  f.reset();
  set("market", t.market);
  set("direction", t.direction);
  const tf = TF_MAP[(t.timeframe || "").toLowerCase().replace(/\s/g, "")];
  if (tf) f.timeframe.value = tf;
  set("entry", t.entry_price);
  set("stop", t.stop_loss);
  set("tp1", t.take_profit_1);
  set("tp2", t.take_profit_2);
  set("exit_price", t.exit_price);
  set("created", toLocalInput(t.opened_at));
  set("closed", toLocalInput(t.closed_at));
  f.taken.checked = true;
  const bits = [t.platform, t.quantity != null ? `qty ${t.quantity}` : null,
    t.profit_loss != null ? `P&L ${t.profit_loss}${t.currency ? " " + t.currency : ""}` : null, t.notes].filter(Boolean);
  set("notes", `From screenshot: ${bits.join(" · ")}`.slice(0, 480));
  const dt = new DataTransfer();
  dt.items.add(file);
  f.shot.files = dt.files;
  const seen = t.confluences_seen || [];
  f.querySelectorAll('input[name="conf"]').forEach((c) => { c.checked = seen.includes(c.value); });
  journal.pendingAnalysis = { confluences_seen: seen, indicators: t.indicators || [], chart_analysis: t.chart_analysis || null };
  const need = { market: "market", direction: "direction", entry_price: "entry", stop_loss: "stop" };
  f.querySelectorAll(".need").forEach((el) => el.classList.remove("need"));
  for (const k of t.missing_required || []) f[need[k]]?.classList.add("need");
  if (!t.take_profit_1 && t.exit_price == null) f.tp1.classList.add("need");
  const missing = (t.missing_required || []).map((k) => need[k]);
  if (!t.take_profit_1 && t.exit_price == null) missing.push("target 1 (or the exit price if it's closed)");
  $("#shotLogResult").innerHTML = `<div class="shot-read small">
    <b>Read:</b> ${esc(t.instrument || "?")} → ${esc(t.market || "?")} · ${esc(t.direction || "?")} · entry ${t.entry_price ?? "?"} · stop ${t.stop_loss ?? "?"}
    · TP ${t.take_profit_1 ?? "–"}${t.take_profit_2 ? ` / ${t.take_profit_2}` : ""} · exit ${t.exit_price ?? "–"} (${esc(t.status || "?")})
    ${missing.length ? `<div class="down">Fill in: ${esc(missing.join(", "))} (highlighted below).</div>` : `<div class="up">Everything needed was read. Check it, tick your confluences, then tap Add to journal.</div>`}
    ${(t.warnings || []).map((w) => `<div class="down">${esc(w)}</div>`).join("")}
    ${(t.not_visible || []).length ? `<div class="muted">Not visible: ${esc(t.not_visible.join(", "))}</div>` : ""}
    ${seen.length ? `<div>Seen on the chart: ${seen.map((c) => `<span class="ctag ai">${esc(c)}</span>`).join(" ")} <span class="muted">(ticked below: untick any that weren't part of your reason)</span></div>` : ""}
    ${(t.indicators || []).length ? `<div class="muted">Indicators / drawings: ${esc(t.indicators.join(", "))}</div>` : ""}
    ${t.chart_analysis ? `<div class="muted">Chart: ${esc(t.chart_analysis)}</div>` : ""}</div>`;
  f.scrollIntoView({ behavior: "smooth", block: "start" });
  const auto = (() => { try { return localStorage.getItem("qs_shotauto") === "1"; } catch { return false; } })();
  if (auto && !missing.length && !(t.warnings || []).length) f.requestSubmit();
}

// ---------- one trade in detail: chart, your screenshot + confluences, what the system saw, why it ended so ----------
async function showDetail(pid) {
  const box = $("#journalDetail");
  box.hidden = false;
  box.innerHTML = `<p class="muted">Loading the trade and its chart...</p>`;
  box.scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    const r = await jfetch(`/api/journal/${pid}/detail`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Couldn't load it (${r.status})`);
    renderDetail(d);
  } catch (e) {
    if (/password needed/i.test(e.message)) return;
    box.innerHTML = `<p>${esc(friendlyErr(e))}</p><button type="button" class="btn small-btn" id="jdClose">Close</button>`;
    $("#jdClose").addEventListener("click", closeDetail);
  }
}

function closeDetail() {
  const box = $("#journalDetail");
  journal.detailChart?.remove?.();
  journal.detailChart = null;
  box.querySelectorAll("img[data-url]").forEach((i) => URL.revokeObjectURL(i.dataset.url));
  box.hidden = true;
  box.innerHTML = "";
}

const tagList = (xs, cls) => xs.map((x) => `<span class="ctag ${cls}">${esc(x)}</span>`).join(" ");

function renderDetail(d) {
  journal.detail = d;
  const p = d.plan, c = d.context || {}, ch = d.chart || {}, an = c.analysis || null;
  const box = $("#journalDetail");
  journal.detailChart?.remove?.();
  const sys = [];
  if (c.verdict) sys.push(`<p><b>Verdict then:</b> ${esc(c.verdict)}</p>`);
  if (c.trend) sys.push(`<p><b>Trend:</b> ${esc(c.trend)}</p>`);
  if (c.rule) sys.push(`<p><b>Strategy rule:</b> ${esc(c.rule)}</p>`);
  if (c.entry_note) sys.push(`<p><b>Entry:</b> ${esc(c.entry_note)}</p>`);
  if (c.pros?.length) sys.push(`<p><b>For it:</b></p><ul class="jlist pro">${c.pros.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`);
  if (c.cons?.length) sys.push(`<p><b>Against it:</b></p><ul class="jlist con">${c.cons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`);
  if (c.checks?.length) sys.push(`<ul class="jlist">${c.checks.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`);
  if (c.timeframes?.length) sys.push(`<div class="table-wrap"><table class="jtable"><tr><th>Timeframe</th><th>Bias</th><th>RSI</th><th>Structure</th><th>Indicators said</th></tr>
    ${c.timeframes.map((t) => `<tr><td>${esc(t.tf)}</td><td>${esc(t.bias || "")}</td><td>${isNum(t.rsi) ? num(t.rsi, 0) : ""}</td><td class="small">${esc(t.structure || "")}</td>
      <td class="small wrap">${esc((t.reasons || []).join(" · "))}</td></tr>`).join("")}</table></div>`);
  if (isNum(c.vwap)) sys.push(`<p class="small muted">VWAP then: ${num(c.vwap)}${isNum(c.atr_15m) ? ` · 15m ATR ${num(c.atr_15m)}` : ""}${isNum(c.atr_daily) ? ` · daily ATR ${num(c.atr_daily)}` : ""}</p>`);
  if (c.truncated) sys.push(`<p class="small muted">Only part of what the system saw was saved for this plan.</p>`);
  const shots = d.screenshots || [];
  const yourConf = c.confluences || [];
  box.innerHTML = `<div class="card-h"><h2>${esc(p.market)} · ${p.direction === "long" ? "▲ Long" : "▼ Short"} · ${esc(p.setup_id)}</h2>
      <button type="button" class="btn small-btn ghost" id="jdClose">Close</button></div>
    <p class="jd-result">${outcomeCell(p)} <span class="small muted">· ${p.mine ? "your trade" : "system plan (paper)"} · made ${jTime(p.created_utc)}
      · entry ${num(p.entry)} · stop ${num(p.stop)} · target ${num(p.tp1)}${isNum(p.tp2) ? ` / ${num(p.tp2)}` : ""}${isNum(p.exit_price) ? ` · exit ${num(p.exit_price)}` : ""}</span></p>
    ${ch.error ? `<p class="small muted">${esc(ch.error)}</p>` : `<div class="jd-chart" id="jdChart"></div>
      <p class="small muted">${esc(ch.note || "")} Lines: entry (blue), stop (red), targets (green). EMAs 8 / 21 / 50.</p>`}
    <h3 class="sub-h">Why it ended this way</h3>
    <ul class="jlist">${(d.explain || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    ${p.mine || shots.length || yourConf.length || an ? `<h3 class="sub-h">Your screenshot and confluences</h3>
      <div class="jd-shots">${shots.map((sh) => `<figure class="jshot" data-sid="${sh.id}"><div class="jshot-img muted small">Loading screenshot...</div>
        <figcaption class="jshot-tags">${tagList(yourConf, "you")} ${tagList((an?.confluences_seen || []).filter((x) => !yourConf.includes(x)), "ai")}</figcaption></figure>`).join("")
        || `<p class="small muted">No screenshot on this trade. <button type="button" class="linkish" id="jdAttach">Add one</button></p>`}</div>
      <p><b>You ticked:</b> ${yourConf.length ? tagList(yourConf, "you") : `<span class="muted">nothing</span>`}</p>
      ${an ? `<p><b>Seen on the chart by the AI:</b> ${an.confluences_seen?.length ? tagList(an.confluences_seen, "ai") : `<span class="muted">none of the checklist</span>`}</p>
        ${an.indicators?.length ? `<p class="small"><b>Indicators / drawings:</b> ${esc(an.indicators.join(", "))}</p>` : ""}
        ${an.chart_analysis ? `<p class="small"><b>Chart read:</b> ${esc(an.chart_analysis)}</p>` : ""}` : ""}
      ${shots.length ? `<button type="button" class="btn small-btn" id="jdAnalyse">${an ? "Analyse the screenshot again" : "Analyse the screenshot"}</button>
        <span class="small muted">The AI lists the confluences and indicators drawn on it.</span><div id="jdAnalyseOut"></div>` : ""}` : ""}
    ${p.mine ? `<div id="jdIct" class="jd-ict"></div>` : ""}
    ${sys.length ? `<h3 class="sub-h">What the system saw when it made the plan</h3>${sys.join("")}` : ""}
    ${p.notes ? `<p class="small"><b>Notes:</b> ${esc(p.notes)}</p>` : ""}
    <p class="small muted">Explanations come from the recorded levels and the bars it was settled on. One trade can't show whether a setup works: judge it over 30+ trades.</p>`;
  $("#jdClose").addEventListener("click", closeDetail);
  $("#jdAttach")?.addEventListener("click", () => attachShot(p.id));
  $("#jdAnalyse")?.addEventListener("click", () => analyseShot(p.id, shots[0].id));
  if (p.mine) {
    if (/^ict/i.test(p.setup_id || "")) loadIctCheck(p.id);
    else $("#jdIct").innerHTML = `<button type="button" class="btn small-btn" id="jdIctBtn">Check it against my ICT model</button>
      <span class="small muted">Each step as you ticked it and as the code reads it from the bars before your entry.</span>`;
    $("#jdIctBtn")?.addEventListener("click", () => loadIctCheck(p.id));
  }
  if (!ch.error && ch.bars?.length) {
    const levels = (ch.lines || []).map((l) => l.price).filter(isNum);
    journal.detailChart = candleChart($("#jdChart"), ch.bars, { intraday: ch.intraday, visible: ch.bars.length + 2, fit: levels,
      lines: (ch.lines || []).map((l) => ({ price: l.price, color: l.color, title: l.title, style: 0 })) });
    journal.detailChart?._candles?.setMarkers(ch.markers || []);
  }
  box.querySelectorAll(".jshot").forEach(async (fig) => {
    try {
      const r = await jfetch(`/api/journal/screenshot/${fig.dataset.sid}`);
      if (!r.ok) throw new Error();
      const url = URL.createObjectURL(await r.blob());
      fig.querySelector(".jshot-img").outerHTML = `<img src="${url}" data-url="${url}" alt="Your trade screenshot" class="jshot-img">` +
        `<button type="button" class="btn small-btn ghost" data-annotate>Draw the levels on it</button>`;
      fig.querySelector("img").addEventListener("click", () => showShot(fig.dataset.sid));
    } catch { fig.querySelector(".jshot-img").textContent = "Couldn't load the screenshot."; }
  });
}

// Screenshot checklist: your ICT model's steps as you ticked them and as the code reads them at the entry (quantscreen/journal/ict_check.py)
async function loadIctCheck(pid) {
  const el = $("#jdIct");
  if (!el) return;
  el.innerHTML = `<h3 class="sub-h">Your ICT checklist: you vs the code</h3><p class="small muted">Reading the bars before your entry...</p>`;
  try {
    const r = await jfetch(`/api/journal/${pid}/ict`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || `Couldn't check it (${r.status})`);
    const mark = (v) => v === true ? `<span class="pos">✓ yes</span>` : v === false ? `<span class="neg">✗ no</span>` : `<span class="muted">? can't tell</span>`;
    const rows = (d.steps || []).map((s) => `<tr${s.agree === false ? ` class="jd-ict-diff"` : ""}><td>${esc(s.step)}${s.core ? "" : ` <span class="muted small">(extra)</span>`}</td>
      <td>${s.you ? "✓ ticked" : `<span class="muted">not ticked</span>`}</td><td>${mark(s.code)}</td>
      <td class="small wrap">${esc(s.detail || "")}${s.agree === false ? ` <b>· differs</b>` : ""}</td></tr>`).join("");
    const model = (d.model || []).map((m) => `${esc(m.version)}: ${m.set_up ? `<b>set up</b> (signal ${esc(m.at_uk)} UK)` : "no setup"}`).join(" · ");
    el.innerHTML = `<h3 class="sub-h">Your ICT checklist: you vs the code</h3>
      ${d.available ? `<p class="small">${esc(d.market)} ${esc(d.side)} · read on ${esc(d.proxy)} · core steps the code found: <b>${d.core_code} of ${d.core_total}</b>
        ${d.core_known < d.core_total ? ` (${d.core_total - d.core_known} couldn't be read)` : ""}${d.disagree?.length ? ` · <b>${d.disagree.length} differ from your ticks</b>` : " · matches your ticks"}</p>`
        : `<p class="small"><b>The code can't read this trade:</b> ${esc(d.why || "")}</p>`}
      <div class="table-wrap"><table class="jtable"><tr><th>Step</th><th>You</th><th>Code</th><th>What the code saw</th></tr>${rows}</table></div>
      ${d.available ? `<p class="small"><b>Your model as coded, that day before your entry:</b> ${model}${d.skip_day ? ` · the model skips this day (${esc(d.skip_day)})` : ""}</p>` : ""}
      <p class="small muted">${esc(d.note || "")}</p>`;
  } catch (e) {
    if (/password needed/i.test(e.message)) return;
    el.innerHTML = `<p class="small">${esc(friendlyErr(e))}</p>`;
  }
}

async function analyseShot(pid, sid) {
  const out = $("#jdAnalyseOut");
  if (!providerReady()) { out.innerHTML = `<p class="small">Pick an AI first (AI button at the top).</p>`; openAiSettings(); return; }
  const stop = readProgress(out);
  try {
    const r = await jfetch(`/api/journal/screenshot/${sid}`);
    if (!r.ok) throw Object.assign(new Error("couldn't load the screenshot"), { step: "load the screenshot" });
    const blob = await r.blob();
    const t = await readScreenshot(new File([blob], "shot.jpg", { type: blob.type || "image/jpeg" }));
    const s2 = await jfetch(`/api/journal/${pid}/analysis`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ analysis: { confluences_seen: t.confluences_seen, indicators: t.indicators, chart_analysis: t.chart_analysis } }) });
    if (!s2.ok) throw Object.assign(new Error((await s2.json().catch(() => ({}))).detail || "couldn't save it"), { step: "save the analysis" });
    stop();
    showDetail(pid);
  } catch (e) {
    stop();
    if (/password needed/i.test(e.message)) return;
    out.innerHTML = `<p class="small down">${readError(e)}</p>`;
  }
}

async function submitJournalForm(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const body = Object.fromEntries(fd.entries());
  body.taken = fd.get("taken") === "on";
  body.off_system = fd.get("off_system") === "on";
  const ictSel = ["ict_entry", "ict_zone", "ict_swept"].map((k) => fd.get(k)).filter(Boolean);
  body.confluences = [...fd.getAll("conf"), ...ictSel, ...(fd.get("conf_other") ? [fd.get("conf_other")] : [])];
  for (const k of ["ict_entry", "ict_zone", "ict_swept"]) delete body[k];
  body.mistakes = fd.getAll("mistakes");
  for (const k of ["card_id", "planned_entry", "planned_stop", "planned_tp1"]) if (!body[k]) delete body[k];
  delete body.conf;
  delete body.conf_other;
  delete body.shot;
  if (journal.pendingAnalysis) body.analysis = journal.pendingAnalysis;
  const file = fd.get("shot");
  if (file && file.size) {
    try {
      const s = await shrinkImage(file);
      Object.assign(body, { screenshot: s.data, shot_w: s.w, shot_h: s.h });
    } catch (err) { toast(friendlyErr(err)); return; }
  }
  const r = await jfetch("/api/journal/plan", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const b = await r.json().catch(() => ({}));
  if (!r.ok) { toast(b.detail || "Couldn't add it"); return; }
  toast("Added to the journal");
  journal.pendingAnalysis = null;
  e.target.reset();
  $("#shotLogResult").innerHTML = "";
  loadJournal(true);
}

async function submitJournalImport(e) {
  e.preventDefault();
  const r = await jfetch("/api/journal/import", { method: "POST", body: new FormData(e.target) });
  const b = await r.json().catch(() => ({}));
  if (!r.ok) { toast(b.detail || "Import failed"); return; }
  toast(`Imported ${b.added} trades${b.duplicates ? ` (${b.duplicates} already there)` : ""}`, 5000);
  loadJournal(false);
}

function initJournal() {
  $("#journalBtn").addEventListener("click", () => { showJournal(); warmLocalModel(); getExtractSpec().catch(() => {}); });
  $("#journalClose").addEventListener("click", closeJournal);
  $("#journalSettle").addEventListener("click", () => loadJournal(true));
  $("#journalFilter").addEventListener("change", renderJournalPlans);
  $("#journalForm").addEventListener("submit", submitJournalForm);
  $("#journalImport").addEventListener("submit", submitJournalImport);
  $("#shotLogFile").addEventListener("change", (e) => { if (e.target.files[0]) logFromScreenshot(e.target.files[0]); e.target.value = ""; });
  try { $("#shotLogAuto").checked = localStorage.getItem("qs_shotauto") === "1"; } catch { /* private mode */ }
  $("#shotLogAuto").addEventListener("change", (e) => { try { localStorage.setItem("qs_shotauto", e.target.checked ? "1" : "0"); } catch { /* private mode */ } });
  $("#journalForm").addEventListener("input", (e) => e.target.classList?.remove("need"));
  document.querySelectorAll("#journalView [data-jtab]").forEach((b) => b.addEventListener("click", () => setJTab(b.dataset.jtab)));
}


// ---------- Phase 7: execution review, logging from a Decision Card, screenshot annotation ----------
async function loadReview() {
  const el = $("#jReviewBody");
  if (!el) return;
  try {
    const r = await jfetch("/api/journal/review");
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Review unavailable");
    const x = d.execution || {}, w = d.weekly || {};
    const R = (v) => (isNum(v) ? `${v > 0 ? "+" : ""}${num(v, 2)}R` : "–");
    el.classList.remove("muted");
    el.innerHTML = `<p>Trades linked to a Decision Card: <b>${x.linked_trades ?? 0}</b>. You made <b>${R(x.your_avg_r)}</b> a trade; the same cards made <b>${R(x.cards_avg_r)}</b> on their own
      (gap ${R(x.avg_gap_r)}: that's execution). Your own ideas: ${x.own_ideas ?? 0} trades, ${R(x.own_avg_r)} a trade.</p>
      ${(d.mistakes || []).length ? `<div class="sub-h">What your mistakes cost (all time)</div><ul class="bullets">${d.mistakes.map((m) => `<li>${esc(m.mistake)}: ${m.n} trades, ${R(m.total_r)} in all</li>`).join("")}</ul>` : ""}
      <div class="sub-h">This week</div><p>${w.trades ?? 0} settled trades, ${R(w.total_r)} in all.
      ${(w.best || []).length ? ` Best: ${w.best.map((b) => `${esc(b.setup)} ${R(b.total_r)}`).join(", ")}.` : ""}
      ${(w.worst || []).length ? ` Worst: ${w.worst.map((b) => `${esc(b.setup)} ${R(b.total_r)}`).join(", ")}.` : ""}
      ${(w.rule_breaks || []).length ? ` Rule breaks: ${w.rule_breaks.map((b) => `${esc(b.mistake)} ×${b.n}`).join(", ")}.` : ""}</p>
      <p><b>One thing to fix next week:</b> ${esc(w.one_thing_to_fix || "")}</p><p class="muted">${esc(d.note || "")}</p>`;
  } catch (e) { el.textContent = e.message; }
}

async function loadIctReview() {
  const el = $("#jIctBody");
  if (!el) return;
  try {
    const r = await jfetch("/api/journal/ict");
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Unavailable");
    const R = (v) => (isNum(v) ? `${v > 0 ? "+" : ""}${num(v, 2)}R` : "–");
    const g = (x) => (x && x.trades ? `${x.trades} trades, won ${x.won}, ${R(x.avg_r)} a trade` : "none");
    el.classList.remove("muted");
    if (!d.all?.trades) { el.innerHTML = `<p>No settled ICT trades yet. Log each one with Setup <b>ict</b> and tick the ICT checklist in the form below.</p><p class="muted">${esc(d.note)}</p>`; return; }
    const w = d.rules_as_written || {};
    el.innerHTML = `<p>All your ICT trades: <b>${g(d.all)}</b> (${esc(d.all.label)}).</p>
      <p>Every core step ticked (the rules as written): ${g(w.all_core_steps)}. A core step skipped: ${g(w.a_core_step_skipped)}.</p>
      <div class="table-wrap"><table class="jtable"><thead><tr><th>Step</th><th>Ticked</th><th>Not ticked</th></tr></thead><tbody>
      ${(d.by_step || []).map((s) => `<tr><td>${esc(s.step)}${s.core ? "" : " <span class=\"muted\">(supporting)</span>"}</td><td>${g(s.ticked)}</td><td>${g(s.not_ticked)}</td></tr>`).join("")}
      </tbody></table></div>
      ${Object.entries(d.by_choice || {}).map(([k, rows]) => `<p><b>${esc({ entry: "Entry", zone: "Killzone", swept: "Liquidity swept" }[k] || k)}:</b> ${rows.filter((x) => x.trades).map((x) => `${esc(x.choice)} ${g(x)}`).join("; ") || "not recorded"}</p>`).join("")}
      <p class="muted">${esc(d.note)}</p>`;
  } catch (e) { el.textContent = e.message; }
}

function logFromCard(c) {
  if (typeof showJournal === "function") showJournal();
  const f = $("#journalForm");
  if (!f || !c?.entry) return;
  const set = (k, v) => { if (f.elements[k] && v !== undefined && v !== null) f.elements[k].value = v; };
  set("market", c.ticker); set("direction", c.side); set("timeframe", "15m"); set("setup_id", c.setup_id);
  set("entry", c.entry.price); set("stop", c.stop?.price); set("tp1", c.targets?.[0]?.price); set("tp2", c.targets?.[1]?.price);
  set("idea", "card"); set("card_id", c.card_id); set("planned_entry", c.entry.price); set("planned_stop", c.stop?.price); set("planned_tp1", c.targets?.[0]?.price);
  $("#jCardLink").textContent = `Linked to the ${c.action} card for ${c.ticker} (${c.setup || "no setup"}) at ${c.as_of_utc}. Change entry / exit to what you actually got.`;
  f.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Annotate a screenshot: click two points on the price axis and type their prices; levels are then drawn at the right height.
function annotateShot(img, plan, tags) {
  const wrap = document.createElement("div");
  wrap.className = "annot";
  const cv = document.createElement("canvas");
  cv.width = img.naturalWidth; cv.height = img.naturalHeight;
  const g = cv.getContext("2d");
  g.drawImage(img, 0, 0);
  const help = document.createElement("p");
  help.className = "small";
  help.textContent = "Click a point on the chart's price axis and type its price; then a second one. Levels are drawn from those two.";
  const save = document.createElement("button");
  save.className = "btn small-btn"; save.textContent = "Save annotated image"; save.disabled = true;
  wrap.append(help, cv, save);
  img.closest("figure").append(wrap);
  const cal = [];
  cv.addEventListener("click", (e) => {
    if (cal.length >= 2) return;
    const r = cv.getBoundingClientRect();
    const y = (e.clientY - r.top) * (cv.height / r.height);
    const px = parseFloat(prompt("Price at that point on the axis?") || "");
    if (!Number.isFinite(px)) return;
    cal.push({ y, px });
    if (cal.length < 2) { help.textContent = "Now a second point on the price axis, as far from the first as you can."; return; }
    const k = (cal[1].y - cal[0].y) / (cal[1].px - cal[0].px);
    const yOf = (p) => cal[0].y + (p - cal[0].px) * k;
    const lines = [[plan.entry, "#2563eb", "Entry"], [plan.stop, "#dc2626", "Stop"], [plan.tp1, "#16a34a", "Target 1"], [plan.tp2, "#16a34a", "Target 2"]];
    g.lineWidth = Math.max(2, cv.width / 600);
    g.font = `${Math.round(cv.width / 60)}px sans-serif`;
    for (const [p, col, name] of lines) {
      if (!isNum(p)) continue;
      const y = yOf(p);
      g.strokeStyle = col; g.fillStyle = col; g.setLineDash([12, 6]);
      g.beginPath(); g.moveTo(0, y); g.lineTo(cv.width, y); g.stroke();
      g.setLineDash([]); g.fillText(`${name} ${p}`, 10, y - 6);
    }
    if (tags.length) { g.fillStyle = "#111"; g.fillText(`Confluences: ${tags.join(", ")}`, 10, cv.height - 14); }
    help.textContent = "Levels drawn from your two price points.";
    save.disabled = false;
  });
  save.addEventListener("click", () => {
    const a = document.createElement("a");
    a.href = cv.toDataURL("image/png"); a.download = `${plan.market || "trade"}_annotated.png`; a.click();
  });
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-annotate]");
  if (!b) return;
  const fig = b.closest("figure");
  const img = fig?.querySelector("img");
  const p = journal.detail?.plan;
  if (!img || !p) { toast("Open the screenshot first"); return; }
  annotateShot(img, p, (journal.detail?.context?.confluences) || []);
  b.remove();
});
