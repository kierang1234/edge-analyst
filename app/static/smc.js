"use strict";
// Smart-money concepts on any candle series: order blocks, fair value gaps, liquidity pools
// (equal highs/lows and untaken swing points), sweeps, and structure breaks (BOS / CHoCH).
// Detection runs on the bars already on screen; drawing uses a lightweight-charts series
// primitive (boxes and line segments that extend to the right edge) plus series markers.
// Mechanical definitions: these are the common rule-based versions, not a discretionary read.

const SMC_DEFAULT = { ob: true, fvg: true, liq: true, bos: true, rb: false };  // rb: draw with the user's rulebook definitions (server)
const smcPrefs = (() => {
  try { return { ...SMC_DEFAULT, ...JSON.parse(localStorage.getItem("qs_smc") || "{}") }; } catch { return { ...SMC_DEFAULT }; }
})();

function smcAtr(b, n = 14) {
  const tr = b.map((x, i) => (i ? Math.max(x.h - x.l, Math.abs(x.h - b[i - 1].c), Math.abs(x.l - b[i - 1].c)) : x.h - x.l));
  const out = [];
  let s = 0;
  for (let i = 0; i < tr.length; i++) {
    s += tr[i];
    if (i >= n) s -= tr[i - n];
    out.push(s / Math.min(i + 1, n));
  }
  return out;
}

// bars: [{t,o,h,l,c}] oldest first. Returns zones still relevant at the last bar.
function detectSmc(bars, { maxFvg = 2, maxOb = 2, k = 3 } = {}) {
  const n = bars.length;
  if (n < 30) return { fvg: [], ob: [], liq: [], marks: [], atr: 0 };
  const atr = smcAtr(bars);
  const A = atr[n - 1];
  const fvg = [], ob = [], marks = [];

  // ---- fair value gaps: candle 1's high below candle 3's low (bullish), or the reverse
  for (let i = 2; i < n; i++) {
    const a = bars[i - 2], c = bars[i];
    if (c.l > a.h && c.l - a.h >= 0.15 * atr[i]) fvg.push({ side: "bull", top: c.l, bot: a.h, t: bars[i - 1].t, i });
    if (c.h < a.l && a.l - c.h >= 0.15 * atr[i]) fvg.push({ side: "bear", top: a.l, bot: c.h, t: bars[i - 1].t, i });
  }
  // Fill: shrink a gap as price trades into it; drop it once fully filled
  const openFvg = fvg.filter((g) => {
    for (let j = g.i + 1; j < n; j++) {
      const b = bars[j];
      if (g.side === "bull") { if (b.l <= g.bot) return false; g.top = Math.min(g.top, b.l); }
      else { if (b.h >= g.top) return false; g.bot = Math.max(g.bot, b.h); }
    }
    return g.top - g.bot > 0.05 * A;
  });

  // ---- swings (confirmed pivots, k bars each side)
  const highs = [], lows = [];
  for (let i = k; i < n - k; i++) {
    let hi = true, lo = true;
    for (let j = i - k; j <= i + k; j++) {
      if (bars[j].h > bars[i].h) hi = false;
      if (bars[j].l < bars[i].l) lo = false;
    }
    if (hi) highs.push({ i, p: bars[i].h, t: bars[i].t });
    if (lo) lows.push({ i, p: bars[i].l, t: bars[i].t });
  }

  // ---- structure: a close through the last swing = BOS (with trend) or CHoCH (against it).
  // The order block is the last opposite candle before the move that broke structure.
  let trend = 0, hiIdx = -1, loIdx = -1;
  const lastHigh = (i) => { while (hiIdx + 1 < highs.length && highs[hiIdx + 1].i + k <= i) hiIdx++; return highs[hiIdx]; };
  const lastLow = (i) => { while (loIdx + 1 < lows.length && lows[loIdx + 1].i + k <= i) loIdx++; return lows[loIdx]; };
  const brokenH = new Set(), brokenL = new Set();
  for (let i = k + 1; i < n; i++) {
    const sh = lastHigh(i), sl = lastLow(i), b = bars[i];
    if (sh && !brokenH.has(sh.i) && b.c > sh.p) {
      brokenH.add(sh.i);
      marks.push({ t: b.t, side: "bull", kind: trend >= 0 ? "BOS" : "CHoCH", p: sh.p });
      trend = 1;
      for (let j = i; j >= Math.max(sh.i - 2, i - 12); j--) {  // last bearish candle before the up-move
        if (bars[j].c < bars[j].o) { ob.push({ side: "bull", top: bars[j].h, bot: bars[j].l, t: bars[j].t, i: j }); break; }
      }
    }
    if (sl && !brokenL.has(sl.i) && b.c < sl.p) {
      brokenL.add(sl.i);
      marks.push({ t: b.t, side: "bear", kind: trend <= 0 ? "BOS" : "CHoCH", p: sl.p });
      trend = -1;
      for (let j = i; j >= Math.max(sl.i - 2, i - 12); j--) {
        if (bars[j].c > bars[j].o) { ob.push({ side: "bear", top: bars[j].h, bot: bars[j].l, t: bars[j].t, i: j }); break; }
      }
    }
  }
  // An order block stays valid until price closes through its far side; note if it's been retested
  const liveOb = ob.filter((z) => {
    z.tested = false;
    for (let j = z.i + 2; j < n; j++) {
      const b = bars[j];
      if (z.side === "bull") { if (b.c < z.bot) return false; if (b.l <= z.top) z.tested = true; }
      else { if (b.c > z.top) return false; if (b.h >= z.bot) z.tested = true; }
    }
    return true;
  });

  // ---- liquidity: equal highs / lows (within 0.15 ATR) and untaken swing points; sweeps
  const liq = [];
  const untaken = (sw, isHigh) => {
    for (let j = sw.i + 1; j < n; j++) if (isHigh ? bars[j].h > sw.p : bars[j].l < sw.p) return false;
    return true;
  };
  const pools = (sw, isHigh) => {
    const recent = sw.slice(-12);
    for (let a = recent.length - 1; a >= 0; a--) {
      for (let b = a - 1; b >= 0; b--) {
        if (Math.abs(recent[a].p - recent[b].p) <= 0.15 * A) {
          const lvl = isHigh ? Math.max(recent[a].p, recent[b].p) : Math.min(recent[a].p, recent[b].p);
          const s = { i: recent[a].i, p: lvl };
          if (untaken(s, isHigh) && !liq.some((x) => Math.abs(x.p - lvl) < 0.1 * A)) {
            liq.push({ side: isHigh ? "buy" : "sell", p: lvl, t: recent[b].t, equal: true });
          }
        }
      }
    }
    const last = [...sw].reverse().find((s) => untaken(s, isHigh));
    if (last && !liq.some((x) => Math.abs(x.p - last.p) < 0.1 * A)) liq.push({ side: isHigh ? "buy" : "sell", p: last.p, t: last.t, equal: false });
  };
  pools(highs, true);
  pools(lows, false);
  // Sweeps: a wick through a swing that closes back inside (stop run), in the last 40 bars
  for (const s of highs.slice(-8)) {
    for (let j = Math.max(s.i + 1, n - 40); j < n; j++) {
      const b = bars[j];
      if (b.h > s.p && b.c < s.p) { marks.push({ t: b.t, side: "bear", kind: "Sweep", p: s.p }); break; }
    }
  }
  for (const s of lows.slice(-8)) {
    for (let j = Math.max(s.i + 1, n - 40); j < n; j++) {
      const b = bars[j];
      if (b.l < s.p && b.c > s.p) { marks.push({ t: b.t, side: "bull", kind: "Sweep", p: s.p }); break; }
    }
  }
  // Keep what matters now: the zones nearest the price (within 6 ATR), a few per side
  const px = bars[n - 1].c;
  const dist = (z) => (px > z.top ? px - z.top : px < z.bot ? z.bot - px : 0);
  const pick = (arr, side, m) => arr.filter((z) => z.side === side && dist(z) <= 6 * A).sort((a, b) => dist(a) - dist(b)).slice(0, m);
  const near = (l) => Math.abs(l.p - px) <= 8 * A;
  const sorted = marks.sort((a, b) => a.t - b.t);
  const structure = sorted.filter((m) => m.kind !== "Sweep").slice(-4), sweeps = sorted.filter((m) => m.kind === "Sweep").slice(-2);
  return {
    fvg: [...pick(openFvg, "bull", maxFvg), ...pick(openFvg, "bear", maxFvg)],
    ob: [...pick(liveOb, "bull", maxOb), ...pick(liveOb, "bear", maxOb)],
    liq: [...liq.filter((l) => l.side === "buy" && near(l)).sort((a, b) => a.p - b.p).slice(0, 2),
          ...liq.filter((l) => l.side === "sell" && near(l)).sort((a, b) => b.p - a.p).slice(0, 2)],
    marks: [...structure, ...sweeps].sort((a, b) => a.t - b.t),
    trend, atr: A,
  };
}

// ---------- drawing: a series primitive that paints zones from their start to the right edge
class SmcPrimitive {
  constructor(z) { this.z = z; }
  attached({ chart, series, requestUpdate }) { this.chart = chart; this.series = series; this.req = requestUpdate; }
  detached() { this.chart = this.series = null; }
  updateAllViews() {}
  set(z) { this.z = z; this.req?.(); }
  paneViews() {
    return [{ zOrder: () => "bottom", renderer: () => ({ draw: (target) => this.draw(target) }) }];
  }
  draw(target) {
    if (!this.chart || !this.series || !this.z) return;
    const ts = this.chart.timeScale(), s = this.series;
    const css = (n) => cssVar(n);
    const bull = css("--bull"), bear = css("--bear"), acc = css("--accent"), neu = css("--neutral");
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      const W = mediaSize.width;
      const x0 = (t) => { const x = ts.timeToCoordinate(t); return x === null ? 0 : x; };
      const box = (z, fill, stroke, label) => {
        const y1 = s.priceToCoordinate(z.top), y2 = s.priceToCoordinate(z.bot);
        if (y1 === null || y2 === null) return;
        const x = Math.max(0, x0(z.t)), y = Math.min(y1, y2), h = Math.max(2, Math.abs(y2 - y1));
        ctx.fillStyle = fill;
        ctx.fillRect(x, y, W - x, h);
        ctx.strokeStyle = stroke;
        ctx.lineWidth = 1;
        ctx.strokeRect(x + 0.5, y + 0.5, W - x - 1, h - 1);
        ctx.fillStyle = stroke;
        ctx.font = "500 10px JetBrains Mono, ui-monospace, Menlo, monospace";
        ctx.fillText(label, x + 4, y + Math.min(h - 3, 11));
      };
      const alpha = (c, a) => {  // canvas needs a plain colour: "#rrggbb" -> rgba()
        const m = /^#?([0-9a-f]{6})$/i.exec(c.trim());
        if (!m) return c;
        const v = parseInt(m[1], 16);
        return `rgba(${v >> 16},${(v >> 8) & 255},${v & 255},${a / 100})`;
      };
      if (smcPrefs.fvg) for (const g of this.z.fvg) box(g, alpha(g.side === "bull" ? bull : bear, 12), alpha(g.side === "bull" ? bull : bear, 55), g.side === "bull" ? "FVG ↑" : "FVG ↓");
      if (smcPrefs.ob) for (const o of this.z.ob) box(o, alpha(o.side === "bull" ? bull : bear, o.tested ? 14 : 24), o.side === "bull" ? bull : bear, `${o.side === "bull" ? "Bull" : "Bear"} OB${o.tested ? " (tested)" : ""}`);
      if (this.z.rb) {  // the rulebook's extra blocks (docs/strategy-rulebook.md Part B)
        for (const g of this.z.ifvg || []) box(g, alpha(g.side === "bull" ? bull : bear, 10), alpha(g.side === "bull" ? bull : bear, 70), g.side === "bull" ? "IFVG ↑" : "IFVG ↓");
        for (const g of this.z.bb || []) box(g, alpha(g.side === "bull" ? bull : bear, 16), g.side === "bull" ? bull : bear, g.side === "bull" ? "Breaker ↑" : "Breaker ↓");
        for (const g of this.z.bpr || []) box(g, alpha(acc, 14), acc, "BPR");
        for (const v of this.z.levels || []) {
          const y = s.priceToCoordinate(v.p);
          if (y === null) continue;
          const x = Math.max(0, x0(v.t));
          ctx.strokeStyle = v.kind === "EQ" ? acc : v.kind === "Golden zone" ? "#d4a017" : neu;
          ctx.setLineDash(v.kind === "Session" ? [6, 4] : [2, 3]);
          ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(W, y); ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = ctx.strokeStyle;
          ctx.font = "500 10px JetBrains Mono, ui-monospace, Menlo, monospace";
          ctx.fillText(v.label, W - 70, y - 3);
        }
      }
      if (smcPrefs.liq) {
        for (const l of this.z.liq) {
          const y = s.priceToCoordinate(l.p);
          if (y === null) continue;
          const x = Math.max(0, x0(l.t));
          ctx.strokeStyle = l.side === "buy" ? acc : neu;
          ctx.setLineDash([2, 3]);
          ctx.lineWidth = 1.5;
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(W, y); ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = ctx.strokeStyle;
          ctx.font = "700 10px Inter, system-ui, sans-serif";
          ctx.fillText(`${l.equal ? "= " : ""}${l.side === "buy" ? "BSL" : "SSL"}`, x + 4, l.side === "buy" ? y - 3 : y + 11);
        }
      }
    });
  }
}

// Attach to a chart made by candleChart(); safe to call again after a redraw
function applySmc(chart, bars) {
  const series = chart?._candles;
  if (!series || !bars?.length || typeof series.attachPrimitive !== "function") return null;
  const plain = bars.map((b) => ({ t: b.t, o: b.o, h: b.h, l: b.l, c: b.c }));
  const z = detectSmc(plain);
  const prim = new SmcPrimitive(z);
  series.attachPrimitive(prim);
  chart._smc = prim;
  const marks = (ms) => {
    if (!smcPrefs.bos) return;
    series.setMarkers(ms.map((m) => ({
      time: m.t, position: m.side === "bull" ? "belowBar" : "aboveBar", shape: m.kind === "Sweep" ? "circle" : m.side === "bull" ? "arrowUp" : "arrowDown",
      color: m.side === "bull" ? cssVar("--bull") : cssVar("--bear"), text: m.kind,
    })));
  };
  marks(z.marks);
  if (smcPrefs.rb && typeof plain[0]?.t === "number") rulebookOverlay(plain, prim, marks);
  else document.querySelectorAll("[data-smc-legend]").forEach((el) => (el.innerHTML = ""));
  return z;
}

// Plain-English context for the price now: inside / near which zones, nearest liquidity
function smcContext(z, price) {
  if (!z || !z.atr) return [];
  const A = z.atr, out = [];
  const fp = (x) => (typeof fmtPx === "function" && state.mode === "trade" ? fmtPx(x) : num(x, price < 5 ? 5 : 2));
  for (const o of z.ob) {
    if (price >= o.bot - 0.1 * A && price <= o.top + 0.1 * A) {
      out.push({ level: o.side === "bull" ? "good" : "bad", text: `Price is at a ${o.side === "bull" ? "bullish" : "bearish"} order block (${fp(o.bot)}–${fp(o.top)})${o.tested ? ", already tested once" : ": first test, usually the strongest reaction"}` });
    }
  }
  for (const g of z.fvg) {
    if (price >= g.bot && price <= g.top) out.push({ level: g.side === "bull" ? "good" : "bad", text: `Price is filling a ${g.side === "bull" ? "bullish" : "bearish"} fair value gap (${fp(g.bot)}–${fp(g.top)})` });
  }
  const above = z.liq.filter((l) => l.p > price).sort((a, b) => a.p - b.p)[0];
  const below = z.liq.filter((l) => l.p < price).sort((a, b) => b.p - a.p)[0];
  if (above) out.push({ level: "ok", text: `Buy-side liquidity${above.equal ? " (equal highs)" : ""} at ${fp(above.p)}, ${((above.p - price) / A).toFixed(1)} ATR above: a likely magnet / stop-run target` });
  if (below) out.push({ level: "ok", text: `Sell-side liquidity${below.equal ? " (equal lows)" : ""} at ${fp(below.p)}, ${((price - below.p) / A).toFixed(1)} ATR below` });
  const ob = (side, dir) => z.ob.filter((o) => o.side === side && (dir > 0 ? o.bot > price : o.top < price))
    .sort((a, b) => (dir > 0 ? a.bot - b.bot : b.top - a.top))[0];
  const res = ob("bear", 1), sup = ob("bull", -1);
  if (res) out.push({ level: "bad", text: `Next bearish order block above: ${fp(res.bot)}–${fp(res.top)} (supply)` });
  if (sup) out.push({ level: "good", text: `Next bullish order block below: ${fp(sup.bot)}–${fp(sup.top)} (demand)` });
  const m = z.marks.filter((x) => x.kind !== "Sweep").slice(-1)[0];
  if (m) out.push({ level: m.side === "bull" ? "good" : "bad", text: `Last structure break: ${m.kind} ${m.side === "bull" ? "up" : "down"} through ${fp(m.p)}${m.kind === "CHoCH" ? " (change of character: trend may be turning)" : ""}` });
  const sw = z.marks.filter((x) => x.kind === "Sweep").slice(-1)[0];
  if (sw) out.push({ level: sw.side === "bull" ? "good" : "bad", text: `Recent liquidity sweep ${sw.side === "bull" ? "below lows (stops taken, bullish if it holds)" : "above highs (stops taken, bearish if it holds)"} at ${fp(sw.p)}` });
  return out;
}

function smcTogglesHtml() {
  const c = (k, label) => `<label class="smc-t"><input type="checkbox" data-smc="${k}"${smcPrefs[k] ? " checked" : ""}> ${label}</label>`;
  return c("ob", "Order blocks") + c("fvg", "Fair value gaps") + c("liq", "Liquidity") + c("bos", "BOS / CHoCH / sweeps") +
    c("rb", "<b>Show building blocks (your rulebook)</b>");
}

function initSmc() {
  document.querySelectorAll("[data-smc-toggles]").forEach((el) => {
    el.innerHTML = smcTogglesHtml();
    el.addEventListener("change", (e) => {
      const k = e.target.dataset.smc;
      if (!k) return;
      smcPrefs[k] = e.target.checked;
      document.querySelectorAll(`[data-smc="${k}"]`).forEach((x) => (x.checked = e.target.checked));
      try { localStorage.setItem("qs_smc", JSON.stringify(smcPrefs)); } catch { /* private mode */ }
      if (state.pack && !$("#dash").hidden) drawChart();
      if (state.tpack && !$("#tdash").hidden && state.ttf !== "TV") drawTradeChart();
    });
  });
}

// "Show building blocks": the user's rulebook definitions (server: quantscreen/engine/smc/overlay.py, the backtests' own code)
async function rulebookOverlay(bars, prim, marks) {
  try {
    const r = await fetch("/api/smc/rulebook", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ bars }) });
    const z = await r.json();
    if (!r.ok || !z.ok) return;
    prim.set({ ...z, liq: [], rb: true });
    marks(z.marks || []);
    const has = new Set(["BOS", "Sweep", ...(z.fvg.length ? ["FVG"] : []), ...(z.ob.length ? ["OB"] : []), ...(z.ifvg.length ? ["IFVG"] : []),
      ...(z.bb.length ? ["BB"] : []), ...(z.bpr.length ? ["BPR"] : []), ...(z.levels || []).map((v) => v.kind)]);
    if ((z.marks || []).some((m) => m.kind === "CHoCH")) has.add("CHoCH");
    const legend = [...has].filter((k) => z.defs[k]).map((k) =>
      `<li title="${esc(z.defs[k])}"><b>${esc(k)}</b>: ${esc(z.defs[k])}${z.measured?.[k] ? `<br><span class="muted">Measured (your core sweep → BOS model, after costs): ${esc(z.measured[k])}</span>` : ""}</li>`).join("");
    document.querySelectorAll("[data-smc-legend]").forEach((el) => (el.innerHTML =
      `<div class="sub-h">Your rulebook's building blocks on this chart</div><ul class="bullets small">${legend}</ul>` +
      `<p class="small muted">Definitions: docs/strategy-rulebook.md Part B. 'Measured' is from the ablation in MY_STRATEGIES.md: context, not a signal.</p>`));
  } catch (e) { /* the default drawing stays */ }
}
