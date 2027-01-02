// Research desk (app/desk.py): TradingAgents' way of working on Edge Analyst's data. A lead agent briefs specialist agents
// (quant, macro, risk, strategy evidence, news), each in its own context, and answers with every figure cited to a numbered
// source. Uses the visitor's own Anthropic key, like the chat. The engine's card stays the call.
(function () {
  const AGENT_NAMES = { quant: "Quant Research", macro: "Macro and Context", risk: "Risk Analysis", strategy: "Strategy Evidence", news: "News and Filings" };

  function setDesk(on) {
    state.desk = on;
    const b = document.getElementById("deskBtn");
    if (b) { b.setAttribute("aria-pressed", on ? "true" : "false"); b.classList.toggle("on", on); }
    const ta = document.getElementById("msgInput");
    const pick = document.getElementById("deskEngine");
    if (pick) pick.hidden = !on;
    if (ta) ta.placeholder = on ? "Ask the research desk" : state.ai ? "Ask about this stock or chart..." : "AI is off: tap AI at the top to pick one";
    try { localStorage.setItem("qs_desk", on ? "1" : "0"); } catch (e) { /* private mode */ }
  }

  function agentsHtml(prog) {
    const rows = Object.entries(prog).map(([a, p]) =>
      `<li class="${p.done ? "done" : ""}"><b>${esc(AGENT_NAMES[a] || a)}</b> <span class="muted">${esc(p.done ? "done" : p.last || "working")}</span></li>`);
    return rows.length ? `<ul class="desk-agents">${rows.join("")}</ul>` : "";
  }

  // ---- the free option: the question waits online, the user's Mac answers it with its free model (app/deskfree.py)
  const ownerCode = () => (typeof AL !== "undefined" && localStorage.getItem(AL.key)) || "";
  const keep = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { /* private mode */ } };
  const kept = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const engine = () => kept("qs_desk_engine") === "claude" ? "claude" : "free";
  const pause = (ms) => new Promise((ok) => setTimeout(ok, ms));

  async function freeCall(path, body) {
    const r = await fetch(`/api/desk/free${path}`, { method: body ? "POST" : "GET", body: body ? JSON.stringify(body) : undefined,
      headers: { "Content-Type": "application/json", "X-Push-Secret": ownerCode() } });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(d.detail || `Request failed (${r.status})`); e.status = r.status; throw e; }
    return d;
  }

  function freeStep(d) {
    if (!d.online) return d.status === "queued" ? "Your Mac is offline. Your question is saved: it's answered once the Mac is awake (within 12 hours)."
      : "Your Mac has gone quiet. It carries on when it's awake.";
    if (d.status === "queued") return d.ahead ? `Waiting: ${d.ahead} question${d.ahead > 1 ? "s" : ""} ahead of this one...` : "Your Mac is picking this up...";
    return d.step || "Working...";
  }

  function showFree(ai, d) {
    ai.querySelector(".status")?.remove();
    ai.querySelector(".stop")?.remove();
    ai.querySelector(".hint")?.remove();
    const body = ai.querySelector(".body");
    if (d.status !== "done") {
      const why = d.status === "cancelled" ? "Stopped." : d.status === "expired" ? "Your Mac wasn't awake in time, so this question has lapsed. Ask it again." : d.error || "It couldn't answer.";
      body.innerHTML = `<p>${esc(why)}</p>`;
      return;
    }
    const src = d.sources || [];
    const warn = [];
    if (d.uncited) warn.push("This answer cites no data: treat it as the model talking, not research.");
    if ((d.not_found || []).length) warn.push(`Not found in the sources: ${d.not_found.join(", ")}. Don't rely on these figures.`);
    body.innerHTML = renderMd(d.text || "") + warn.map((w) => `<p class="small"><b>! ${esc(w)}</b></p>`).join("") + (d.events ? `<p class="small"><b>${esc(d.events)}</b></p>` : "") + (src.length
      ? `<details class="desk-sources"><summary>Sources (${src.length})</summary><ol>${src.map((s) => `<li value="${Number(s.n)}">${esc(s.text)}</li>`).join("")}</ol></details>` : "");
    if (typeof markSecondOpinion === "function") markSecondOpinion(body);
    const mins = d.seconds >= 90 ? `${Math.round(d.seconds / 60)} min` : `${d.seconds || 0} s`;
    ai.insertAdjacentHTML("beforeend", `<div class="small muted">free, on your Mac · ${mins} · ${d.used_agents || 0} agents, ${d.data_calls || 0} data calls · a small model can misread figures: check the sources · paper trading only</div>`);
  }

  async function followFree(id, first) {
    if (document.querySelector(`[data-job="${id}"]`)) return;
    let d = first || await freeCall(`/${id}`);
    addMsg("user", esc(d.question));
    const ai = addMsg("ai desk", `<div class="desk-tag small muted">Research desk · free</div><div class="status"><span class="dot"></span><span class="st"></span></div><div class="agents"></div>
      <div class="body"></div><p class="small muted hint">A full trade check takes about 5 to 7 minutes. You can close the app: the answer is kept, and devices with alerts on get a notification.</p>
      <button type="button" class="btn small-btn stop">Stop</button>`);
    ai.dataset.job = id;
    ai.querySelector(".stop").addEventListener("click", async (e) => {
      e.target.disabled = true;
      try { await freeCall(`/${id}/stop`, {}); } catch (x) { toast(x.message); e.target.disabled = false; }
    });
    ai.scrollIntoView({ behavior: "smooth", block: "start" });
    let misses = 0;
    while (!d.finished) {
      ai.querySelector(".st").textContent = freeStep(d);
      ai.querySelector(".agents").innerHTML = agentsHtml(d.agents || {});
      await pause(d.status === "queued" && !d.online ? 20000 : 4000);
      if (document.hidden) continue;
      try { d = await freeCall(`/${id}`); misses = 0; } catch (e) {
        if (e.status === 403 || e.status === 404 || ++misses > 30) { ai.querySelector(".status")?.remove(); ai.querySelector(".body").innerHTML = `<p>${esc(e.message)}</p>`; return; }
      }
    }
    ai.querySelector(".agents").innerHTML = agentsHtml(d.agents || {});
    if (d.session) state.freeSession = d.session;
    if (kept("qs_desk_job") === id) keep("qs_desk_job", null);
    showFree(ai, d);
  }

  function needCode() {
    addMsg("err", `The free desk runs on your Mac, so it needs your alert code on this device. <button type="button" class="btn small-btn" data-desk-code>Enter the code</button>`);
  }

  async function sendFree(text) {
    if (!ownerCode()) { needCode(); return; }
    try {
      const d = await freeCall("", { question: text, session: state.freeSession || null, market: (state.mode === "trade" ? state.tpack?.symbol : state.pack?.ticker) || null });
      keep("qs_desk_job", d.id);
      await followFree(d.id, d);
    } catch (e) {
      if (e.status === 403) needCode(); else addMsg("err", esc(e.message));
    }
  }

  async function resumeFree() {
    const link = new URLSearchParams(location.search).get("desk");
    const id = /^[0-9a-f]{32}$/.test(link || "") ? link : kept("qs_desk_job");
    if (!id || !ownerCode()) return;
    try { await followFree(id); } catch (e) { if (e.status === 404) keep("qs_desk_job", null); }
  }

  async function sendDesk(text) {
    if (engine() === "free") return sendFree(text);
    if (!state.ai) { toast("AI is off: pick one in AI settings"); openAiSettings(); return; }
    if (state.provider && state.provider !== "claude") { toast("The research desk needs Claude: switch the AI to Claude in AI settings"); return; }
    if (state.busy) return;
    setBusy(true);
    addMsg("user", esc(text));
    const ai = addMsg("ai desk", `<div class="desk-tag small muted">Research desk</div><div class="status"><span class="dot"></span><span class="st">Planning the research...</span></div><div class="agents"></div><div class="body"></div>`);
    ai.scrollIntoView({ behavior: "smooth", block: "start" });
    const prog = {};
    try {
      const fd = new FormData();
      fd.append("message", text + (typeof liveSummary === "function" ? liveSummary() : ""));
      if (state.deskSession) fd.append("session_id", state.deskSession);
      const headers = state.userKey ? { "X-Anthropic-Key": state.userKey } : {};
      const owner = (typeof AL !== "undefined" && localStorage.getItem(AL.key)) || "";
      if (owner) headers["X-Push-Secret"] = owner;  // your alert code: lets the desk record its views to your record (visitors' never are)
      const r = await fetch("/api/desk", { method: "POST", body: fd, headers });
      if (!r.ok) {
        const b = await r.json().catch(() => ({}));
        throw new Error(b.detail || `Request failed (${r.status})`);
      }
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "", answer = "", sources = [], cost = null;
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf("\n\n")) >= 0) {
          const line = buf.slice(0, i).replace(/^data: /, "");
          buf = buf.slice(i + 2);
          let ev;
          try { ev = JSON.parse(line); } catch { continue; }
          if (ev.type === "session") state.deskSession = ev.session_id;
          else if (ev.type === "status") {
            if (ev.agent) {
              const p = prog[ev.agent] || (prog[ev.agent] = {});
              if (ev.done) p.done = true; else p.last = ev.text.split(": ").slice(1).join(": ");
              ai.querySelector(".agents").innerHTML = agentsHtml(prog);
            } else {
              const st = ai.querySelector(".st");
              if (st) st.textContent = ev.text;
            }
          } else if (ev.type === "text") answer += ev.text;
          else if (ev.type === "sources") sources = ev.sources || [];
          else if (ev.type === "cost") cost = ev;
          else if (ev.type === "error") addMsg("err", esc(ev.text));
        }
      }
      ai.querySelector(".status")?.remove();
      if (!answer.trim()) { ai.remove(); return; }
      ai.querySelector(".body").innerHTML = renderMd(answer) + (sources.length
        ? `<details class="desk-sources"><summary>Sources (${sources.length})</summary><ol>${sources.map((s) => `<li value="${s.n}">${esc(s.text)}</li>`).join("")}</ol></details>` : "");
      if (typeof markSecondOpinion === "function") markSecondOpinion(ai.querySelector(".body"));
      const c = cost && typeof cost.usd === "number" ? `about $${cost.usd.toFixed(3)}${cost.partial ? "+" : ""}` : "cost unknown";
      ai.insertAdjacentHTML("beforeend", `<div class="small muted">${esc(c)} · ${cost ? cost.agents : 0} agents, ${cost ? cost.data_calls : 0} data calls · explains and tests the engine's card; it doesn't make the call</div>`);
    } catch (e) {
      ai.querySelector(".status")?.remove();
      addMsg("err", esc(e.message));
    } finally {
      setBusy(false);
    }
  }

  function init() {
    const form = document.getElementById("composer");
    if (!form || document.getElementById("deskBtn")) return;
    form.insertAdjacentHTML("afterbegin", `<button type="button" id="deskBtn" class="btn icon desk-btn" aria-pressed="false"
      title="Research desk: specialist agents research the question together and every figure is sourced">Desk</button>
      <select id="deskEngine" class="desk-engine" aria-label="Which AI the desk uses" hidden><option value="free">Free</option><option value="claude">Claude (paid)</option></select>`);
    const pick = document.getElementById("deskEngine");
    pick.value = engine();
    const mark = () => pick.classList.toggle("free", pick.value === "free");
    mark();
    pick.addEventListener("change", () => { keep("qs_desk_engine", pick.value); mark(); });
    document.addEventListener("click", (e) => { if (e.target.closest("[data-desk-code]") && typeof openAlerts === "function") openAlerts(); });
    document.getElementById("deskBtn").addEventListener("click", () => setDesk(!state.desk));
    let on = false;
    try { on = localStorage.getItem("qs_desk") === "1"; } catch (e) { /* private mode */ }
    setDesk(on);
    setTimeout(resumeFree, 1200);  // an answer still on its way, or opened from its notification
    // runs before app.js's own submit handler (capture on the document), only when the desk is on and nothing is attached
    document.addEventListener("submit", (e) => {
      if (e.target.id !== "composer" || !state.desk || state.attach) return;  // a picture goes to the normal chat
      const ta = document.getElementById("msgInput");
      const text = ta.value.trim();
      if (!text) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      ta.value = "";
      ta.style.height = "auto";
      sendDesk(text);
    }, true);
  }

  // The desk's record (owner only): its past views and how each went 5 sessions later
  async function loadDeskRecord(where) {
    const el = document.querySelector(where);
    if (!el) return;
    const code = (typeof AL !== "undefined" && localStorage.getItem(AL.key)) || "";
    if (!code) { el.innerHTML = ""; return; }
    try {
      const r = await fetch("/api/desk/memory", { headers: { "X-Push-Secret": code } });
      if (!r.ok) { el.innerHTML = ""; return; }
      const d = await r.json();
      const s = d.summary || {};
      const rec = s.settled_directional ? `${s.settled_directional} settled long/short views: ${s.right_pct}% went its way, average ${s.avg_signed_return_pct >= 0 ? "+" : ""}${s.avg_signed_return_pct}% over 5 sessions` : "no settled views yet";
      el.innerHTML = `<div class="card"><div class="card-h"><h2>Research desk: its views and how they went</h2>
        <span class="small muted">${s.recorded || 0} recorded · ${s.open || 0} waiting · ${s.neutral || 0} neutral</span></div>
        <p class="small"><b>${esc(rec)}</b> <span class="muted">(${esc(s.label || "")})</span></p>
        <p class="small muted">${esc(d.note || "")}</p>
        ${(d.views || []).length ? `<ul class="small">${d.views.map((v) => `<li>${esc(v.lesson)}</li>`).join("")}</ul>` : `<p class="small muted">Ask the research desk about a market (Desk switch by the chat box) and its view is recorded here.</p>`}</div>`;
    } catch (e) { el.innerHTML = ""; }
  }

  // "Ask the desk" on a Decision Card: a full trade check of that market
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-desk]");
    if (!b) return;
    e.preventDefault();
    sendDesk(`Trade check for ${b.dataset.desk}: should I take it now? Follow the trade-check playbook.`);
  });

  window.loadDeskRecord = loadDeskRecord;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
  window.sendDesk = sendDesk;
})();
