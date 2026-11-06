"use strict";
// AI providers the visitor can choose in AI settings:
//   claude - their Anthropic key (or the server's), via this site's /api/chat with live-data tools
//   gemini - Google Gemini free tier, called straight from the browser with their own key
//   local  - a vision model on their own computer through Ollama (e.g. Qwen2.5-VL), called from the browser
// Gemini and local models get the screenshot plus the live data the dashboard already loaded
// (no tool calls), so for screenshots the market is identified first with on-device text reading.
// Keys and settings stay in this browser. Relies on app.js / trade.js / ocr.js globals.

const PROVIDER_LABEL = { claude: "Claude", gemini: "Gemini", local: "Local", off: "off" };
const GEMINI_API = "https://generativelanguage.googleapis.com/v1beta";
const OLLAMA_DEFAULT_URL = "http://localhost:11434";
const OLLAMA_DEFAULT_MODEL = "qwen2.5vl:7b";

const pstore = {
  get(k, d = null) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { v == null || v === "" ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private mode */ } },
};

function loadProviderSettings() {
  state.provider = pstore.get("qs_provider", null);
  state.geminiKey = pstore.get("qs_gk");
  state.geminiModel = pstore.get("qs_gm");
  state.ollamaUrl = pstore.get("qs_ol", OLLAMA_DEFAULT_URL);
  state.ollamaModel = pstore.get("qs_om", OLLAMA_DEFAULT_MODEL);
  if (!state.provider) state.provider = state.userKey || state.serverAI ? "claude" : "off";
  state.cturns = [];  // Gemini / local conversation, kept per market
  state.cKey = null;
}

function providerReady(p = state.provider) {
  if (p === "claude") return !!(state.serverAI || state.userKey);
  if (p === "gemini") return !!state.geminiKey;
  if (p === "local") return !!(state.ollamaUrl && state.ollamaModel);
  return false;
}

// ---------- prompts ----------
const CLIENT_FRAME = {
  trade: `You are an expert intraday trader and coach inside the Edge Analyst app. The user trades CFDs and ETFs on Trading 212 and charts on TradingView.
When a chart screenshot is attached, answer in this structure (Markdown, written for a phone screen):
1. **Chart read**: bullet list of every visible data point (instrument, timeframe, price, bid/ask, OHLC, indicators and values, drawn lines, any open position). Say "not visible" where something isn't shown.
2. **Bias**: the trend on each timeframe you can judge, using the live data below for the others.
3. **Key levels**: the 4-6 that matter today and what you expect at each.
4. **Trade plan**: Long / Short / Wait, entry zone or trigger, **stop-loss**, **take-profit 1** and **take-profit 2**, reward:risk, invalidation; the opposite scenario in one line.
5. **Timing & risk**: session timing and whether the move is stretched. Don't suggest a position size or lot size unless the user gives their account size and risk.
For follow-up questions, answer directly and briefly. The LIVE DATA below is authoritative for prices and levels; quote it, never invent numbers, and say where the chart and the data disagree. Stops go beyond structure and outside normal noise; take partials at TP1 and move the stop to breakeven.
Close a full plan with this sentence, exactly: _General information, not financial advice. CFDs are leveraged and most retail CFD accounts lose money._`,
  invest: `You are a stock analyst inside the Edge Analyst app, blending value investing (Graham, Greenblatt, Buffett, Lynch, O'Glove earnings quality) with volume-momentum timing.
For a full analysis answer in this structure (Markdown, written for a phone screen):
1. **Verdict**: Buy / Conditional Buy / Hold / Avoid, one line each for short term (1-8 weeks), medium term (3-6 months), long term (1+ years).
2. **Bias & trend** across timeframes; when a chart screenshot is attached, start with a **Chart read** bullet list of everything visible on it.
3. **Fundamentals & earnings quality** from the live data.
4. **Big money**: accumulation or distribution, volume footprints.
5. **Trade plan**: entry zone or trigger, stop-loss, target 1 and 2, holding window, what would change the view.
For follow-up questions, answer directly and briefly. The LIVE DATA below is authoritative; quote it, never invent numbers. Never recommend buying into a steep downtrend or below the 8-day EMA unless a volume washout has tested hard support.
Close a full analysis with this sentence, exactly: _General information, not financial advice._`,
};

// Same evidence rules as the server's Claude prompt (app/ai.py EVIDENCE)
const CLIENT_EVIDENCE = `EVIDENCE RULES (override everything above): No setup passed the app's out-of-sample validation (5 Nov 2026), so nothing is approved and every LONG / SHORT / BUY NOW the app shows is a rule-based signal, not a tested edge. For "should I take this trade" the default answer is "No approved setup: no trade", then what would need to happen. Never give a win rate, probability or odds unless it's in the data below from a results file, with sample size and whether it's in-sample; the app's odds and confidence numbers are in-sample or hand-weighted: call them "in-sample, untested". Never give odds of your own; write "untested". Say what you can't read on a screenshot, and when data is missing or delayed. If the user still wants a trade idea, label it "paper / practice only" and give: setup ID (or "none: discretionary, untested"), market, timeframe, entry trigger, stop, target 1, target 2, cost-adjusted reward-to-risk, measured win rate and expectancy with sample size (or "untested"), what invalidates it, and upcoming event risk.`;

function clientSystem() {
  const data = typeof dataSummary === "function" ? dataSummary() : "";
  return CLIENT_FRAME[state.mode] + "\n\n" + CLIENT_EVIDENCE + "\n\n" + (data ? data : "No live market data is loaded right now; work from the screenshot and the user's message.");
}

const blobToB64 = (blob) => new Promise((res, rej) => {
  const r = new FileReader();
  r.onload = () => res(String(r.result).split(",")[1]);
  r.onerror = () => rej(new Error("Couldn't read the image"));
  r.readAsDataURL(blob);
});

// ---------- Gemini (free tier) ----------
async function pickGeminiModel(key) {
  const r = await fetch(`${GEMINI_API}/models?pageSize=200`, { headers: { "x-goog-api-key": key } });
  if (r.status === 400 || r.status === 401 || r.status === 403) throw new Error("Google rejected that key. Copy it again from aistudio.google.com/apikey.");
  if (!r.ok) throw new Error(`Couldn't reach Gemini (${r.status}).`);
  const { models = [] } = await r.json();
  const usable = models.filter((m) => (m.supportedGenerationMethods || []).includes("generateContent"));
  const ver = (n) => parseFloat((n.match(/gemini-(\d+(?:\.\d+)?)/) || [])[1] || "0");
  const plain = (n) => !/(preview|exp|lite|tts|image|live|audio|embedding|thinking|learnlm|gemma)/.test(n);
  const flash = usable.filter((m) => /gemini-[\d.]+-flash/.test(m.name));
  const pick = flash.filter((m) => plain(m.name)).sort((a, b) => ver(b.name) - ver(a.name))[0]
    || flash.sort((a, b) => ver(b.name) - ver(a.name))[0] || usable.find((m) => /gemini/.test(m.name));
  if (!pick) throw new Error("No Gemini model that reads images is available for this key.");
  return pick.name.replace(/^models\//, "");
}

// Gemini's free tier often answers 503 ("model overloaded") at busy times. Retry briefly, then fall
// back to the other Flash models on the key (each has its own capacity and quota).
const GEMINI_RETRY = new Set([500, 502, 503, 504]);
let geminiFallbacks = null;  // other usable model ids, best first

async function geminiModelOrder() {
  if (!state.geminiModel) {
    state.geminiModel = await pickGeminiModel(state.geminiKey);
    pstore.set("qs_gm", state.geminiModel);
  }
  if (!geminiFallbacks) {
    try {
      const r = await fetch(`${GEMINI_API}/models?pageSize=200`, { headers: { "x-goog-api-key": state.geminiKey } });
      const { models = [] } = r.ok ? await r.json() : {};
      const ver = (n) => parseFloat((n.match(/gemini-(\d+(?:\.\d+)?)/) || [])[1] || "0");
      geminiFallbacks = models
        .filter((m) => (m.supportedGenerationMethods || []).includes("generateContent") && /gemini-[\d.]+-flash/.test(m.name)
          && !/(tts|image|live|audio|embedding|exp)/.test(m.name))
        .map((m) => m.name.replace(/^models\//, ""))
        .sort((a, b) => (/lite/.test(a) - /lite/.test(b)) || (/preview/.test(a) - /preview/.test(b)) || ver(b) - ver(a));
    } catch { geminiFallbacks = []; }
  }
  return [state.geminiModel, ...geminiFallbacks.filter((m) => m !== state.geminiModel)].slice(0, 4);
}

const GEMINI_ATTEMPT_MS = 40000;  // a stuck attempt moves on instead of hanging

// body: the request, or (model, plain) => request when it depends on the model; plain=true asks for the
// version without optional settings (used when a model rejects them).
async function geminiFetch(method, body, signal) {
  let last = 0;
  const models = await geminiModelOrder();
  for (const [mi, model] of models.entries()) {
    let plain = false;
    for (const [ai, wait] of [0, 1500, 4000].entries()) {
      if (wait) await new Promise((res) => setTimeout(res, wait));
      if (mi || ai) window.shotProgress?.(`Gemini is busy: trying ${mi ? `another model (${model})` : "again"}`);
      const ctl = new AbortController();
      const stop = setTimeout(() => ctl.abort(), GEMINI_ATTEMPT_MS);
      signal?.addEventListener("abort", () => ctl.abort(), { once: true });
      let r;
      try {
        r = await fetch(`${GEMINI_API}/models/${model}:${method}`, {
          method: "POST", signal: ctl.signal, headers: { "Content-Type": "application/json", "x-goog-api-key": state.geminiKey }, body: JSON.stringify(typeof body === "function" ? body(model, plain) : body),
        });
      } catch (e) {
        clearTimeout(stop);
        if (signal?.aborted) throw e;  // the user stopped it
        // a timed-out attempt, or Safari reporting an overloaded answer without CORS headers as "Load failed"
        last = "network";
        continue;
      }
      clearTimeout(stop);  // the limit is on getting an answer started; a chat stream may then run longer
      if (r.ok) return r;
      last = r.status;
      if (r.status === 400 && typeof body === "function" && !plain) {
        const why = await r.clone().text().catch(() => "");
        if (/thinking/i.test(why)) { plain = true; continue; }  // this model doesn't take the setting: send without it
      }
      if (r.status === 400 || r.status === 401 || r.status === 403) throw new Error("Google rejected the Gemini key. Check it in AI settings.");
      if (!GEMINI_RETRY.has(r.status)) break;  // 429 quota or 404 model: try the next model, not the same one again
    }
  }
  if (last === 429) throw new Error("Gemini's free limit is used up for now. Try again later, or switch to Claude or Local in AI settings.");
  if (last === "network") throw new Error("Couldn't get through to Gemini (a network error, usually Google being overloaded). Try again in a minute, or switch to Claude or Local in AI settings.");
  throw new Error("Gemini is overloaded right now (that's on Google's side). Try again in a minute, or switch to Claude or Local in AI settings.");
}

async function streamGemini(turns, onText, signal) {
  if (!state.geminiModel) {
    state.geminiModel = await pickGeminiModel(state.geminiKey);
    pstore.set("qs_gm", state.geminiModel);
  }
  const contents = turns.map((t) => ({
    role: t.role === "assistant" ? "model" : "user",
    parts: [{ text: t.text }, ...(t.image ? [{ inline_data: { mime_type: t.image.type, data: t.image.b64 } }] : [])],
  }));
  const r = await geminiFetch("streamGenerateContent?alt=sse",
    { systemInstruction: { parts: [{ text: clientSystem() }] }, contents, generationConfig: { temperature: 0.3 } }, signal);
  if (!r.body) throw new Error("Gemini returned no answer. Try again.");
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = "", acc = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line.startsWith("data:")) continue;
      try {
        const j = JSON.parse(line.slice(5));
        const parts = j.candidates?.[0]?.content?.parts || [];
        const add = parts.map((p) => p.text || "").join("");
        if (add) { acc += add; onText(acc); }
        if (j.promptFeedback?.blockReason) throw new Error(`Gemini declined this request (${j.promptFeedback.blockReason}).`);
      } catch (e) {
        if (e instanceof SyntaxError) continue;
        throw e;
      }
    }
  }
  if (!acc.trim()) throw new Error("Gemini returned an empty answer. Try again.");
  return acc;
}

// ---------- Local model (Ollama) ----------
const ollamaBase = () => (state.ollamaUrl || OLLAMA_DEFAULT_URL).replace(/\/+$/, "");

function ollamaReachError() {
  const here = location.origin;
  const local = /^http:\/\/(localhost|127\.0\.0\.1)/.test(here);
  return `Couldn't reach Ollama at ${ollamaBase()}. Make sure the Ollama app is running on this computer` +
    (local ? "." : `, and that it allows this site: run  OLLAMA_ORIGINS="${here}" ollama serve  (see AI settings for the full steps). Local models only work in a browser on the same computer.`);
}

async function streamOllama(turns, onText, signal) {
  let r;
  try {
    r = await fetch(`${ollamaBase()}/api/chat`, {
      method: "POST", signal, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: state.ollamaModel, stream: true, options: { temperature: 0.3 },
        messages: [{ role: "system", content: clientSystem() },
          ...turns.map((t) => ({ role: t.role, content: t.text, ...(t.image ? { images: [t.image.b64] } : {}) }))],
      }),
    });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new Error(ollamaReachError());
  }
  if (r.status === 404) throw new Error(`The model "${state.ollamaModel}" isn't installed. In Terminal run:  ollama pull ${state.ollamaModel}`);
  if (!r.ok || !r.body) throw new Error(`Ollama error ${r.status}.`);
  const reader = r.body.getReader(), dec = new TextDecoder();
  let buf = "", acc = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line) continue;
      let j;
      try { j = JSON.parse(line); } catch { continue; }
      if (j.error) throw new Error(`Ollama: ${j.error}`);
      if (j.message?.content) { acc += j.message.content; onText(acc); }
    }
  }
  if (!acc.trim()) throw new Error("The local model returned an empty answer.");
  return acc;
}

// ---------- chat for Gemini / Local ----------

async function clientChat(text, file) {
  if (state.busy) return;
  // With a screenshot and no market loaded yet, identify it on-device first so the model gets live data
  const loaded = state.mode === "trade" ? state.tpack : state.pack;
  if (file && !loaded) {
    try {
      const m = await ocrMatch(file, () => {});
      if (m.mode === "trade") {
        if (state.mode !== "trade") setMode("trade", { keepThread: true });
        await loadTrade(m.symbol, { price: m.price || null, analyze: false, keepThread: true });
      } else {
        await analyzeTicker(m.symbol, { keepThread: true });
      }
    } catch { /* no match: the model reads the screenshot on its own */ }
  }
  const cur = state.mode === "trade" ? state.tpack : state.pack;
  const key = `${state.mode}:${cur?.symbol || cur?.ticker || ""}`;
  if (key !== state.cKey) { state.cturns = []; state.cKey = key; }

  setBusy(true);
  const ctl = new AbortController();
  try {
    const img = file ? await prepImage(file) : null;
    addMsg("user", (img ? `<img src="${URL.createObjectURL(img)}" alt="Uploaded chart">` : "") + esc(text));
    const label = PROVIDER_LABEL[state.provider];
    const bubble = addMsg("ai", `<div class="status"><span class="dot"></span><span class="st">${label} is reading${img ? " the chart" : ""}...</span></div><div class="body"></div><div class="small muted via">Answered by ${label === "Local" ? `your local model (${esc(state.ollamaModel)})` : `Gemini${state.geminiModel ? ` (${esc(state.geminiModel)})` : ""}`}</div>`);
    bubble.scrollIntoView({ behavior: "smooth", block: "start" });
    const body = bubble.querySelector(".body");
    const turn = { role: "user", text: img ? `${text}\n\n(A chart screenshot is attached.)` : text };
    if (img) turn.image = { type: img.type || "image/jpeg", b64: await blobToB64(img) };
    const turns = [...state.cturns, turn];
    let pending = false, latest = "";
    const onText = (t) => {
      latest = t;
      bubble.querySelector(".status")?.remove();
      if (!pending) { pending = true; requestAnimationFrame(() => { body.innerHTML = renderMd(latest); pending = false; }); }
    };
    const answer = state.provider === "gemini" ? await streamGemini(turns, onText, ctl.signal) : await streamOllama(turns, onText, ctl.signal);
    body.innerHTML = renderMd(answer);
    bubble.querySelector(".via").textContent = `Answered by ${state.provider === "local" ? `your local model (${state.ollamaModel})` : `Gemini (${state.geminiModel})`}`;
    // Keep the image only on the turn it came with; trim old turns to bound the request size
    state.cturns = [...turns, { role: "assistant", text: answer }].slice(-10);
    if (state.cturns[0]?.role !== "user") state.cturns.shift();
  } catch (e) {
    document.querySelectorAll("#thread .msg.ai .status").forEach((s) => s.remove());
    addMsg("err", esc(e.message || String(e)));
  } finally {
    setBusy(false);
  }
}

// ---------- settings sheet ----------
function showProviderPanel(p) {
  document.querySelectorAll("#provSeg button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.p === p));
  document.querySelectorAll("[data-panel]").forEach((el) => (el.hidden = el.dataset.panel !== p));
  $("#aiDialog").dataset.choice = p;
}

function openProviderSettings() {
  $("#aiKey").value = state.userKey || "";
  $("#gemKey").value = state.geminiKey || "";
  $("#olUrl").value = state.ollamaUrl || OLLAMA_DEFAULT_URL;
  $("#olModel").value = state.ollamaModel || OLLAMA_DEFAULT_MODEL;
  $("#aiServerNote").hidden = !state.serverAI;
  $("#olOrigins").textContent = `OLLAMA_ORIGINS="${location.origin}" ollama serve`;
  $("#olPull").textContent = `ollama pull ${state.ollamaModel || OLLAMA_DEFAULT_MODEL}`;
  $("#provTest").textContent = "";
  showProviderPanel(state.provider || "off");
  $("#aiDialog").showModal();
}

async function testProvider() {
  const p = $("#aiDialog").dataset.choice, out = $("#provTest");
  out.textContent = "Testing...";
  try {
    if (p === "gemini") {
      const m = await pickGeminiModel($("#gemKey").value.trim());
      out.textContent = `Works. Using ${m}.`;
    } else if (p === "local") {
      const base = ($("#olUrl").value.trim() || OLLAMA_DEFAULT_URL).replace(/\/+$/, "");
      let r;
      try { r = await fetch(`${base}/api/tags`); } catch { state.ollamaUrl = base; throw new Error(ollamaReachError()); }
      const { models = [] } = await r.json();
      const want = $("#olModel").value.trim();
      const have = models.some((m) => m.name === want || m.name === `${want}:latest` || m.model === want);
      out.textContent = have ? `Works. Ollama is running and ${want} is installed.` : `Ollama is running, but ${want} isn't installed. Run: ollama pull ${want}`;
    } else {
      out.textContent = "";
    }
  } catch (e) {
    out.textContent = e.message;
  }
}

function initProviderSettings() {
  loadProviderSettings();
  $("#aiStatus").addEventListener("click", openProviderSettings);
  $("#aiCancel").addEventListener("click", () => $("#aiDialog").close());
  document.querySelectorAll("#provSeg button").forEach((b) => b.addEventListener("click", () => showProviderPanel(b.dataset.p)));
  $("#provTestBtn").addEventListener("click", testProvider);
  $("#olModel").addEventListener("input", () => { $("#olPull").textContent = `ollama pull ${$("#olModel").value.trim() || OLLAMA_DEFAULT_MODEL}`; });
  $("#aiForm").addEventListener("submit", (e) => {
    const p = $("#aiDialog").dataset.choice;
    if (p === "claude") {
      const k = $("#aiKey").value.trim();
      if (k && !k.startsWith("sk-ant-")) { e.preventDefault(); toast("Anthropic keys start with sk-ant-"); return; }
      if (!k && !state.serverAI) { e.preventDefault(); toast("Paste your Anthropic key"); return; }
      state.userKey = k || null;
      pstore.set("qs_ak", k || null);
    } else if (p === "gemini") {
      const k = $("#gemKey").value.trim();
      if (!k) { e.preventDefault(); toast("Paste your Gemini key"); return; }
      if (k !== state.geminiKey) { state.geminiModel = null; geminiFallbacks = null; pstore.set("qs_gm", null); }
      state.geminiKey = k;
      pstore.set("qs_gk", k);
    } else if (p === "local") {
      state.ollamaUrl = ($("#olUrl").value.trim() || OLLAMA_DEFAULT_URL).replace(/\/+$/, "");
      state.ollamaModel = $("#olModel").value.trim() || OLLAMA_DEFAULT_MODEL;
      pstore.set("qs_ol", state.ollamaUrl);
      pstore.set("qs_om", state.ollamaModel);
    }
    state.provider = p;
    pstore.set("qs_provider", p);
    refreshAi();
    toast(p === "off" ? "AI is off" : `AI is on: ${PROVIDER_LABEL[p]}`);
  });
  $("#aiForget").addEventListener("click", () => {
    ["qs_ak", "qs_gk", "qs_gm"].forEach((k) => pstore.set(k, null));
    state.userKey = state.geminiKey = state.geminiModel = null;
    state.provider = state.serverAI ? "claude" : "off";
    pstore.set("qs_provider", state.provider);
    $("#aiDialog").close();
    refreshAi();
    toast("Keys removed from this browser");
  });
}
