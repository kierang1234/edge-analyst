"use strict";
// Screenshot reading without any AI key:
//  1. On-device OCR (Tesseract.js, runs in the visitor's browser) reads the text in a
//     Trading 212 / TradingView screenshot; only that text goes to the server, which
//     matches it to a market and its live price.
//  2. "Analyse in Claude" hands the live data (and the user's screenshot) to the
//     Claude app on their own Claude plan.
//  3. The Chart Reader page on claude.ai reads the chart picture itself, also on the
//     viewer's own Claude plan.
// Relies on helpers and `state` from app.js / trade.js.

const CHART_READER_URL = "https://claude.ai/artifact/L816j6hxZBBvG4Y3RaDVQ6";  // Edge Chart Reader on claude.ai
const TESSERACT_SRC = "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js";
let tesseractLoading = null;

function loadTesseract() {
  if (window.Tesseract) return Promise.resolve();
  tesseractLoading = tesseractLoading || new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = TESSERACT_SRC;
    s.integrity = "sha384-GJqSu7vueQ9qN0E9yLPb3Wtpd7OrgK8KmYzC8T1IysG1bcvxvIO4qtYR/D3A991F";  // Subresource Integrity
    s.crossOrigin = "anonymous";
    s.onload = res;
    s.onerror = () => { tesseractLoading = null; rej(new Error("Couldn't load the screenshot reader. Check your connection.")); };
    document.head.appendChild(s);
  });
  return tesseractLoading;
}

// Grayscale, upscale small images, and invert dark-mode screenshots: OCR reads dark text on light best
async function prepForOcr(file) {
  const bmp = await createImageBitmap(file);
  const scale = Math.max(1, Math.min(2.5, 1800 / Math.max(bmp.width, bmp.height)));
  const c = document.createElement("canvas");
  c.width = Math.round(bmp.width * scale);
  c.height = Math.round(bmp.height * scale);
  const ctx = c.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(bmp, 0, 0, c.width, c.height);
  const img = ctx.getImageData(0, 0, c.width, c.height);
  const d = img.data;
  let sum = 0;
  for (let i = 0; i < d.length; i += 4) {
    const g = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
    d[i] = d[i + 1] = d[i + 2] = g;
    sum += g;
  }
  if (sum / (d.length / 4) < 128) for (let i = 0; i < d.length; i += 4) d[i] = d[i + 1] = d[i + 2] = 255 - d[i];
  ctx.putImageData(img, 0, 0);
  return c;
}

async function ocrText(file, onProgress) {
  await loadTesseract();
  const worker = await window.Tesseract.createWorker("eng", 1, {
    logger: (m) => { if (m.status === "recognizing text") onProgress(Math.round(m.progress * 100)); },
  });
  try {
    const { data } = await worker.recognize(await prepForOcr(file));
    return data.text || "";
  } finally {
    worker.terminate();
  }
}

// Identify the market and live price in a screenshot (on-device OCR + server matching)
async function ocrMatch(file, onProgress) {
  const text = await ocrText(file, onProgress);
  if (!text.trim()) throw new Error("Couldn't read any text in that image.");
  const r = await fetch("/api/screen-text", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, mode: state.mode }),
  });
  const m = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(m.detail || "Couldn't match a market in that screenshot.");
  return m;
}

// The no-key screenshot path: OCR -> match market -> load it aligned to the screenshot price
async function readScreenshotOnDevice(file) {
  if (state.busy) return;
  setBusy(true);
  const img = await prepImage(file);
  addMsg("user", `<img src="${URL.createObjectURL(img)}" alt="Uploaded screenshot">Read this screenshot`);
  const bubble = addMsg("ai", `<div class="status"><span class="dot"></span><span class="st">Reading the screenshot on your device...</span></div><div class="body"></div>`);
  bubble.scrollIntoView({ behavior: "smooth", block: "start" });
  const st = bubble.querySelector(".st"), body = bubble.querySelector(".body");
  try {
    const m = await ocrMatch(file, (p) => { st.textContent = p < 100 ? `Reading the screenshot on your device... ${p}%` : "Matching the market..."; });
    const priceTxt = m.price ? ` at <b class="mono">${num(m.price, m.price < 5 ? 5 : 2)}</b>` : "";
    body.innerHTML = `<p>Read from your screenshot: <b>${esc(m.symbol)}</b>${priceTxt}${m.timeframe ? ` · ${esc(m.timeframe)} chart` : ""}.` +
      (m.price ? " Levels are aligned to that price." : " I couldn't read a price, so levels use the live feed.") + `</p>` +
      `<p class="small muted">Read on your device with text recognition, which reads the numbers and names but not the chart's shapes. ` +
      `For a full read of the chart itself, turn on Gemini (free) or a local model in AI settings, or use one of these on your own Claude plan:</p>` +
      claudeButtons();
    wireClaudeButtons(body);
    bubble.querySelector(".status")?.remove();
    setBusy(false);
    if (m.mode === "trade") {
      if (state.mode !== "trade") setMode("trade", { keepThread: true });
      await loadTrade(m.symbol, { price: m.price || null, analyze: false, keepThread: true });
    } else {
      await analyzeTicker(m.symbol, { keepThread: true });
    }
    body.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (e) {
    bubble.querySelector(".status")?.remove();
    body.innerHTML = `<p>${esc(e.message)}</p>${claudeButtons()}`;
    wireClaudeButtons(body);
  } finally {
    setBusy(false);
  }
}

// ---------- hand-off to Claude (no API key; the user's own Claude plan) ----------
function claudeButtons() {
  return `<div class="claude-actions">
    <button type="button" class="btn small-btn" data-act="claude">Analyse in Claude app</button>
    ${CHART_READER_URL ? `<button type="button" class="btn small-btn ghost" data-act="reader">Open Chart Reader</button>` : ""}
  </div>`;
}

function wireClaudeButtons(root) {
  root.querySelector('[data-act="claude"]')?.addEventListener("click", openInClaude);
  root.querySelector('[data-act="reader"]')?.addEventListener("click", openChartReader);
}

function dataSummary() {
  const tp = state.mode === "trade" ? state.tpack : null;
  const ip = state.mode === "invest" ? state.pack : null;
  if (tp) {
    const tf = (tp.bias?.timeframes || []).map((f) => `${f.timeframe}: ${f.bias} (${f.score})`).join("; ");
    const lv = (tp.levels || []).slice(0, 14).map((l) => `${l.name} ${l.price}`).join("; ");
    const pl = tp.plan || {};
    const alt = tp.alt_plan ? ` Alternative: ${tp.alt_plan.side} ${tp.alt_plan.style} at ${tp.alt_plan.entry}, stop ${tp.alt_plan.stop}, TP1 ${tp.alt_plan.tp1}, TP2 ${tp.alt_plan.tp2}.` : "";
    return `LIVE DATA from Edge Analyst for ${tp.symbol} (${tp.name}), ${tp.built_at}:\n` +
      `Price ${tp.price}${tp.broker_offset ? " (aligned to my Trading 212 price)" : ` (feed ${tp.price_source}, ~${Math.round(tp.data_age_min)} min old)`}. ` +
      `VWAP ${tp.vwap}. ATR 15m ${tp.atr_15m}, daily ATR ${tp.atr_daily}, today's range ${Math.round((tp.day_range_vs_atr || 0) * 100)}% of ATR.\n` +
      `Bias: ${tf}. Higher-timeframe lean ${tp.bias?.htf_bias}, short-term ${tp.bias?.ltf_bias}.\n` +
      `Key levels: ${lv}.\n` +
      `Mechanical plan: ${tp.direction} (${tp.lean} lean): ${pl.side} ${pl.style}, entry ${pl.style === "breakout" ? pl.entry : pl.entry_zone?.join("-")}, stop ${pl.stop}, TP1 ${pl.tp1} (${pl.rr_tp1}R), TP2 ${pl.tp2} (${pl.rr_tp2}R).${alt}\n` +
      (tp.notes?.length ? `Notes: ${tp.notes.join(" ")}\n` : "") + liveSummary();
  }
  if (ip) {
    const b = ip.bias || {}, f = ip.fundamentals || {}, sn = f.safety_net || {}, og = f.oglove || {}, d = ip.technicals?.daily || {}, bm = ip.big_money || {}, lv = ip.levels || {};
    const tf = (b.timeframes || []).map((x) => `${x.timeframe}: ${x.bias} (S ${x.support} / R ${x.resistance})`).join("; ");
    return `LIVE DATA from Edge Analyst for ${ip.ticker}${ip.name && ip.name !== ip.ticker ? ` (${ip.name})` : ""}, ${ip.built_at}:\n` +
      `Price ${ip.quote?.price}. Bias overall ${b.overall_bias} (${b.overall_score}); ${b.alignment}. ${tf}.\n` +
      `Momentum: RVOL ${d.rvol50}, above 8 EMA ${d.above_ema8}, above 20 EMA ${d.above_ema20}, ${d.pct_from_52w_high}% from 52w high, CMF ${d.cmf20}.\n` +
      `Fundamentals: ROIC ${sn.roic}, PEG ${sn.peg_yahoo ?? sn.peg_forward}, FCF/NI 3y ${og.fcf_to_ni_3y}, O'Glove ${og.verdict}${(og.flags || []).length ? ` (${og.flags.map((x) => x[1]).join(" ")})` : ""}.\n` +
      `Big money: ${(bm.summary || []).join(" ")}\n` +
      `Mechanical levels: entry ${lv.entry}, stop ${lv.stop}, T1 ${lv.t1}, T2 ${lv.t2}.\n` + liveSummary();
  }
  return "";
}

function claudePrompt() {
  const data = dataSummary();
  const trade = state.mode === "trade";
  return (trade
    ? "You're my intraday trading coach. I trade CFDs on Trading 212. I'm attaching a chart screenshot: read everything visible (instrument, price, bid/ask, timeframe, drawn levels, indicators, any open position), then combine it with the live data below. Give: bias for each timeframe, the 4-6 key levels, a trade plan (Long/Short/Wait, entry, stop-loss, take-profit 1 and 2, reward:risk, invalidation), and timing/risk notes. Be specific with numbers.\n\n"
    : "You're my stock analyst. I'm attaching a chart screenshot: read the trend, levels, patterns and volume, then combine it with the live data below. Give a verdict for short, medium and long term, the key levels, what big money is doing, and a trade plan (entry, stop, two targets).\n\n")
    + (data || "(No live data loaded yet: analyse the screenshot on its own.)\n")
    + "\nI'll attach the screenshot to this message.";
}

async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch { return false; }
}

async function openInClaude() {
  const prompt = claudePrompt();
  const copied = await copyText(prompt);
  // claude.ai pre-fills the message from ?q=; the clipboard copy is the fallback if it doesn't
  window.open(`https://claude.ai/new?q=${encodeURIComponent(prompt.slice(0, 6000))}`, "_blank", "noopener");
  toast(copied ? "Opened Claude with your live data (also copied). Attach your screenshot and send." : "Opened Claude. Attach your screenshot and send.", 7000);
}

async function openChartReader() {
  if (!CHART_READER_URL) return;
  const data = dataSummary();
  const copied = data ? await copyText(data) : false;
  window.open(CHART_READER_URL, "_blank", "noopener");
  if (copied) toast("Live data copied: paste it into the Chart Reader's data box.", 7000);
}

function initClaudeHandoff() {
  document.querySelectorAll("[data-handoff]").forEach((el) => {
    el.innerHTML = claudeButtons();
    wireClaudeButtons(el);
  });
}
