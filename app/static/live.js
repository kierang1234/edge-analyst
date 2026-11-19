"use strict";
// Live mode: polls /api/live (every 10 s in Trade, 20 s in Invest) while the page is visible.
// Each tick moves the price, extends the open candle on the chart, updates the live buy/sell
// flow, and re-checks the plan: is it a buy, sell, wait, take-profit or stop right now, and how
// confident. Changes in the call are logged with the time and flagged with a toast.
// Relies on helpers and `state` from app.js / trade.js / smc.js / orderflow.js.

const live = { mode: null, symbol: null, timer: null, busy: false, data: null, call: null, log: [], ticks: 0, vwapSide: null, entered: null };
const LIVE_MS = { trade: 10000, invest: 20000 };
const TF_SEC = { "5m": 300, "15m": 900, "1H": 3600 };

function liveCard() { return document.querySelector(`[data-live="${live.mode}"]`); }

function startLive(mode, symbol) {
  if (live.mode === mode && live.symbol === symbol && live.timer) return;
  stopLive();
  Object.assign(live, { mode, symbol, data: null, call: null, log: [], ticks: 0, vwapSide: null, entered: null });
  const card = liveCard();
  if (card) {
    card.querySelector(".live-log ol").innerHTML = "";
    card.querySelector(".live-call").innerHTML = `<span class="call WAIT">…</span><div class="live-head small muted">Connecting to the live feed...</div>`;
  }
  liveTick();
  live.timer = setInterval(liveTick, LIVE_MS[mode]);
}

function stopLive() {
  clearInterval(live.timer);
  live.timer = null;
}

async function liveTick() {
  if (live.busy || document.visibilityState !== "visible") return;
  const pack = live.mode === "trade" ? state.tpack : state.pack;
  if (!pack || state.mode !== live.mode) return;
  live.busy = true;
  try {
    const q = new URLSearchParams({ symbol: live.symbol, mode: live.mode });
    if (live.mode === "trade" && state.offset) q.set("offset", state.offset);
    const r = await fetch(`/api/live?${q}`);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || "Live feed unavailable");
    if ((live.mode === "trade" ? state.tpack?.symbol : state.pack?.ticker) !== live.symbol) return;
    live.data = d;
    live.ticks++;
    renderLive(d);
    if (live.ticks % 3 === 0 && oflow[live.mode]?.range === "today") {  // order flow every ~30-60 s
      loadOrderFlow(live.mode, live.symbol, live.mode === "trade" ? d.price : null);
    }
  } catch (e) {
    const card = liveCard();
    if (card) card.querySelector(".live-age").textContent = `Live feed paused: ${friendlyErr(e)}`;
  } finally {
    live.busy = false;
  }
}

// ---------- chart: extend the open candle with the newest 1-minute bars ----------
function etOffsetSec(t) {  // invest charts store New York wall-clock time as if it were UTC
  const d = new Date(t * 1000);
  const ny = new Date(d.toLocaleString("en-US", { timeZone: "America/New_York" }));
  const utc = new Date(d.toLocaleString("en-US", { timeZone: "UTC" }));
  return Math.round((ny - utc) / 1000);
}

function liveChartUpdate(chart, tf, bars, { naiveEt = false } = {}) {
  const s = chart?._candles, last = chart?._last;
  if (!s || !last || !bars?.length) return;
  const px = bars[bars.length - 1].c;
  if (tf === "1D" || tf === "1W" || tf === "1M" || tf === "4H") {  // longer bars: move the last one's close
    const b = { ...last, c: px, h: Math.max(last.h, px), l: Math.min(last.l, px) };
    s.update({ time: b.t, open: b.o, high: b.h, low: b.l, close: b.c });
    chart._last = b;
    return;
  }
  const sec = TF_SEC[tf];
  if (!sec) return;
  const off = naiveEt ? etOffsetSec(bars[bars.length - 1].t) : 0;
  let cur = { ...last };
  for (const b of bars) {
    const t = b.t + off;
    if (t < last.t) continue;
    const bucket = last.t + Math.floor((t - last.t) / sec) * sec;
    if (bucket === cur.t) cur = { ...cur, h: Math.max(cur.h, b.h), l: Math.min(cur.l, b.l), c: b.c };
    else if (bucket > cur.t) {
      s.update({ time: cur.t, open: cur.o, high: cur.h, low: cur.l, close: cur.c });
      cur = { t: bucket, o: b.o, h: b.h, l: b.l, c: b.c };
    }
  }
  s.update({ time: cur.t, open: cur.o, high: cur.h, low: cur.l, close: cur.c });
  chart._last = cur;
}

// ---------- the live call ----------
function liveStatusTrade(p, d) {
  const pl = p.plan, px = d.price, sgn = pl.side === "long" ? 1 : -1, buy = sgn > 0;
  const f5 = d.flow?.["5m"]?.delta_pct, f15 = d.flow?.["15m"]?.delta_pct;
  const vwap = isNum(d.vwap) ? d.vwap : p.vwap;
  const atr = p.atr_15m || 1;
  const fp = (x) => fmtPx(x, px);
  const why = [];
  let call, tone, head;
  const beyond = (x) => (px - x) * sgn > 0;
  const lastClosed = d.bars?.[d.bars.length - 2];
  // Stop / target states only mean something once the entry has actually triggered this session
  const key = `${p.symbol}|${pl.side}|${pl.entry}`;
  const entered = live.entered === key;
  const triggerPassed = pl.style === "breakout" ? beyond(pl.entry) : true;
  if ((px - pl.stop) * sgn <= 0 && (entered || pl.style !== "breakout")) {
    call = entered ? "STOP HIT" : "SETUP FAILED"; tone = "bad";
    head = entered ? `Through the stop at ${fp(pl.stop)}: the ${pl.side} trade is stopped out.`
      : `Price went through ${fp(pl.stop)} before an entry: this ${pl.side} setup is off. Wait for a new plan.`;
  } else if (triggerPassed && (beyond(pl.tp1) || px === pl.tp1)) {
    if (entered) {
      call = "TAKE PROFIT"; tone = "good";
      head = beyond(pl.tp2) ? `TP2 ${fp(pl.tp2)} reached: close the runner or trail it tight.`
        : `TP1 ${fp(pl.tp1)} hit: bank part and move the stop to breakeven (${fp(pl.entry)}).`;
    } else {
      call = "MISSED"; tone = "ok"; head = `Price already reached TP1 ${fp(pl.tp1)} without a proper entry: don't chase it. Wait for the next setup.`;
    }
  } else if (pl.style === "breakout") {
    const confirmed = lastClosed && (lastClosed.c - pl.entry) * sgn > 0;
    const flowOk = !isNum(f5) || f5 * sgn > -5;
    if (beyond(pl.entry) && confirmed && flowOk) {
      call = buy ? "BUY NOW" : "SELL NOW"; tone = buy ? "good" : "bad";
      head = `Triggered: a 1-minute close ${buy ? "above" : "below"} ${fp(pl.entry)}${isNum(f5) ? ` with ${f5 * sgn > 0 ? "flow behind it" : "neutral flow"} (${pct(f5, 0)} 5m delta)` : ""}. Stop ${fp(pl.stop)}.`;
    } else if (beyond(pl.entry)) {
      call = "WAIT"; tone = "ok";
      head = !confirmed ? `Poking ${buy ? "above" : "below"} ${fp(pl.entry)}: wait for a 1-minute close through it.`
        : `Through ${fp(pl.entry)} but flow is against it (${pct(f5, 0)} 5m delta): wait for a retest that holds.`;
    } else {
      call = "WAIT"; tone = "ok";
      head = `Waiting for a break ${buy ? "above" : "below"} ${fp(pl.entry)} (${distLabel(p, Math.abs(pl.entry - px))} away).`;
    }
  } else {
    const [lo, hi] = pl.entry_zone;
    const inZone = px >= lo - 0.1 * atr && px <= hi + 0.1 * atr;
    const flowOk = !isNum(f5) || f5 * sgn > -10;
    if (inZone && flowOk) {
      call = buy ? "BUY NOW" : "SELL NOW"; tone = buy ? "good" : "bad";
      head = `In the ${buy ? "buy" : "sell"} zone ${fp(lo)}–${fp(hi)}${isNum(f5) ? ` and flow agrees (${pct(f5, 0)} 5m delta)` : ""}. Stop ${fp(pl.stop)}, TP1 ${fp(pl.tp1)}.`;
    } else if (inZone) {
      call = "WAIT"; tone = "ok"; head = `In the zone, but ${buy ? "sellers" : "buyers"} are pushing (${pct(f5, 0)} 5m delta): wait for flow to turn.`;
    } else if (buy ? px > hi : px < lo) {
      call = "WAIT"; tone = "ok";
      head = `Price ${fp(px)} is ${distLabel(p, buy ? px - hi : lo - px)} ${buy ? "above" : "below"} the zone ${fp(lo)}–${fp(hi)}: don't chase, let it come back.`;
    } else {
      call = "WAIT"; tone = "bad"; head = `Price slipped ${buy ? "below" : "above"} the zone toward the stop: only re-engage if it reclaims ${fp(buy ? lo : hi)}.`;
    }
  }
  if (p.direction === "WAIT" && (call === "BUY NOW" || call === "SELL NOW")) why.push({ level: "ok", text: "Higher timeframes aren't fully aligned: this is the trigger plan, use smaller size" });
  // Context that raises or lowers confidence
  let conf = isNum(p.odds?.p_profit) && p.odds.n >= 30 ? 20 + (p.odds.p_profit - 30) : 40;
  if (isNum(f5)) {
    if (f5 * sgn > 10) { conf += 12; why.push({ level: "good", text: `Live flow agrees: ${pct(f5, 0)} net ${f5 > 0 ? "buying" : "selling"} over 5 minutes, ${pct(f15, 0)} over 15` }); }
    else if (f5 * sgn < -10) { conf -= 12; why.push({ level: "bad", text: `Live flow is against it: ${pct(f5, 0)} over 5 minutes, ${pct(f15, 0)} over 15` }); }
    else why.push({ level: "ok", text: `Live flow is mixed (${pct(f5, 0)} over 5 minutes)` });
  } else why.push({ level: "ok", text: "No live volume on this feed: flow can't confirm" });
  if (isNum(vwap)) {
    const right = (px - vwap) * sgn >= 0;
    conf += right ? 8 : -8;
    why.push({ level: right ? "good" : "bad", text: `${right ? "On the right side of" : "Wrong side of"} VWAP ${fp(vwap)} for a ${pl.side}` });
  }
  if (Math.abs(p.bias?.htf_score || 0) >= 4 && (p.bias.htf_score > 0) === buy) { conf += 6; }
  // The weekly trend was the one bias reading that held up in testing
  const wk = (p.bias?.timeframes || []).find((f) => f.timeframe === "Weekly")?.score;
  if (isNum(wk)) {
    if (wk * sgn >= 2) { conf += 8; why.push({ level: "good", text: `With the weekly trend (${wk > 0 ? "+" : ""}${wk}): the bias reading that held up in testing` }); }
    else if (wk * sgn <= -2) {
      conf -= 15;
      why.push({ level: "bad", text: `Against the weekly trend (${wk > 0 ? "+" : ""}${wk}): setups like this lost on average in testing` });
      if (call === "BUY NOW" || call === "SELL NOW") { call = "WAIT"; tone = "ok"; head = `Trigger hit, but it's against the weekly trend: skip, or small size only. ${head}`; }
    }
  }
  const z = state.tchart?._zones;
  for (const x of smcContext(z, px).slice(0, 3)) {
    if (x.level === (buy ? "good" : "bad") && /order block|fair value gap/.test(x.text)) conf += 8;
    if (x.level === (buy ? "bad" : "good") && /Price is (at|filling)/.test(x.text)) conf -= 8;
    why.push(x);
  }
  if ((call === "BUY NOW" || call === "SELL NOW") && p.data?.stale) {
    call = "WAIT"; tone = "ok"; head = `${p.data.badge}: no new entries on stale data. ${head}`;
  }
  if (call === "BUY NOW" || call === "SELL NOW") live.entered = key;
  if (isNum(p.odds?.p_profit) && p.odds.n >= 30) why.push({ level: p.odds.exp_r > 0 ? "good" : "bad", text: `History of this plan here (in-sample, overlapping, before costs: untested): ${Math.round(p.odds.p_profit)}% profitable, ${p.odds.p_tp1}% reached TP1, average ${p.odds.exp_r > 0 ? "+" : ""}${p.odds.exp_r}R (${p.odds.n} past setups)` });
  return { call, tone, head, why, conf: Math.max(0, Math.min(100, Math.round(conf))) };
}

function liveStatusInvest(p, d) {
  const lv = p.levels || {}, px = d.price, dly = p.technicals?.daily || {};
  const f15 = d.flow?.["15m"]?.delta_pct, f60 = d.flow?.["60m"]?.delta_pct;
  const fp = (x) => (isNum(x) ? `$${num(x)}` : "n/a");
  const atr = dly.atr14 || px * 0.02;
  const why = [];
  let call, tone, head;
  const above8 = isNum(dly.ema8) ? px > dly.ema8 : null, above20 = isNum(dly.ema20) ? px > dly.ema20 : null;
  const bias = p.bias?.overall_score ?? 0;
  if (isNum(lv.stop) && px < lv.stop) {
    call = "SELL / EXIT"; tone = "bad"; head = `Below the stop ${fp(lv.stop)}: the swing setup has failed.`;
  } else if (isNum(lv.t2) && px >= lv.t2) {
    call = "TAKE PROFIT"; tone = "good"; head = `Target 2 ${fp(lv.t2)} reached.`;
  } else if (isNum(lv.t1) && px >= lv.t1) {
    call = "TAKE PROFIT"; tone = "good"; head = `Target 1 ${fp(lv.t1)} reached: take part, raise the stop to entry.`;
  } else if (above8 === false || above20 === false) {
    call = bias <= -2 ? "AVOID" : "WAIT"; tone = bias <= -2 ? "bad" : "ok";
    head = `Below the ${above20 === false ? "20" : "8"}-day EMA (${fp(above20 === false ? dly.ema20 : dly.ema8)}): your framework says don't buy until it reclaims it.`;
  } else if (bias >= 2 && isNum(lv.entry) && px - lv.entry <= atr) {
    const flowOk = !isNum(f15) || f15 > -10;
    call = flowOk ? "BUY" : "WAIT"; tone = flowOk ? "good" : "ok";
    head = flowOk ? `Above the 8/20 EMAs near the entry ${fp(lv.entry)}${isNum(f15) ? `, flow ${pct(f15, 0)} over 15 min` : ""}. Stop ${fp(lv.stop)}, T1 ${fp(lv.t1)}.`
      : `Setup is valid, but sellers lead today (${pct(f15, 0)} over 15 min): wait for flow to turn.`;
  } else if (bias >= 2) {
    call = "HOLD"; tone = "ok"; head = `Uptrend intact but ${((px - lv.entry) / atr).toFixed(1)} ATR above the entry: hold if in, don't chase.`;
  } else {
    call = "WAIT"; tone = "ok"; head = "No clear trend across timeframes: wait for alignment.";
  }
  let conf = isNum(p.odds?.p_profit) && p.odds.n >= 30 ? 20 + (p.odds.p_profit - 30) : 40;
  if (isNum(f15)) {
    const lvl = f15 > 10 ? "good" : f15 < -10 ? "bad" : "ok";
    conf += lvl === "good" ? 10 : lvl === "bad" ? -10 : 0;
    why.push({ level: lvl, text: `Live flow: ${pct(f15, 0)} net over 15 minutes, ${pct(f60, 0)} over the hour` });
  }
  if (isNum(d.vwap)) {
    const up = px >= d.vwap;
    conf += up ? 6 : -6;
    why.push({ level: up ? "good" : "bad", text: `${up ? "Above" : "Below"} today's VWAP ${fp(d.vwap)}: ${up ? "buyers" : "sellers"} in control intraday` });
  }
  if (isNum(d.rvol_projected)) {
    const r = d.rvol_projected;
    if (r >= 2) conf += 6;
    why.push({ level: r >= 2 ? "good" : r >= 1 ? "ok" : "bad", text: `Volume so far is ${num(r, 1)}x normal for this time of day (vs the last 20 sessions)${r >= 2 ? " (institutional surge)" : r < 1 ? " (light)" : ""}` });
  }
  for (const x of smcContext(state.chart?._zones, px).slice(0, 3)) why.push(x);
  if (isNum(p.odds?.p_profit) && p.odds.n >= 30) why.push({ level: p.odds.exp_r > 0 ? "good" : "bad", text: `History of these levels (in-sample, before costs: untested): ${Math.round(p.odds.p_profit)}% profitable over 8 weeks, ${p.odds.p_tp1}% reached T1, average ${p.odds.exp_r > 0 ? "+" : ""}${p.odds.exp_r}R (${p.odds.n} past setups)` });
  return { call, tone, head, why, conf: Math.max(0, Math.min(100, Math.round(conf))) };
}

function renderLive(d) {
  const card = liveCard();
  const trade = live.mode === "trade";
  const p = trade ? state.tpack : state.pack;
  if (!card || !p) return;
  // header price
  if (trade) $("#tPrice").textContent = fmtPx(d.price);
  else {
    $("#qPrice").textContent = `$${num(d.price)}`;
    const prev = p.quote?.prev_close;
    if (isNum(prev)) {
      const ch = (d.price / prev - 1) * 100;
      $("#qChg").innerHTML = `<span class="${ch >= 0 ? "up" : "down"}">${ch >= 0 ? "+" : ""}${num(d.price - prev)} (${pct(ch, 2)})</span>`;
    }
  }
  const age = d.age_s;
  card.querySelector(".live-age").innerHTML = age <= 90 ? `<span class="up">● Live</span> · updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`
    : `<span class="age-warn">● Delayed ${Math.round(age / 60)} min</span> · ${esc(d.feed)}${/=F$/.test(d.feed) ? " (exchange delay on futures)" : ""}`;
  // chart
  if (trade && state.ttf !== "TV") liveChartUpdate(state.tchart, state.ttf, d.bars);
  if (!trade) liveChartUpdate(state.chart, state.tf, d.bars, { naiveEt: true });
  // status
  const st = trade ? liveStatusTrade(p, d) : liveStatusInvest(p, d);
  const cls = st.call.replace(/[^A-Z]/g, "");
  const action = /BUY|SELL/.test(st.call) && !/HOLD/.test(st.call);
  card.querySelector(".live-call").innerHTML = `<span class="call ${cls}">${esc(st.call)}</span>${action ? " " + nvTag() : ""}<div class="live-head">${esc(st.head)}</div>`;
  card.querySelector(".live-conf").innerHTML = `<span class="small muted">Confidence</span><div class="of-bar conf"><i style="width:${st.conf}%;background:${st.conf >= 60 ? "var(--bull)" : st.conf >= 45 ? "var(--neutral)" : "var(--bear)"}"></i></div><b class="mono">${st.conf}</b>`;
  card.querySelector(".live-why").innerHTML = st.why.map((x) => `<li><i class="dot-${x.level}" aria-hidden="true"></i>${esc(x.text)}</li>`).join("");
  // flow strip
  const f = d.flow || {};
  card.querySelector(".live-flow").innerHTML = d.has_volume ? ["1m", "5m", "15m", "60m"].map((k) => {
    const x = f[k] || {}, v = x.delta_pct;
    const w = isNum(v) ? Math.min(50, Math.abs(v) / 2) : 0;
    return `<div class="lf"><span class="small muted">${k}</span><div class="lf-bar"><i class="${v >= 0 ? "b" : "s"}" style="width:${w}%;${v >= 0 ? "left:50%" : `right:50%`}"></i></div>` +
      `<b class="mono ${v > 0 ? "up" : v < 0 ? "down" : ""}">${isNum(v) ? pct(v, 0) : "n/a"}</b><span class="small muted">${x.volume ? compactVol(x.volume) : ""}</span></div>`;
  }).join("") : `<p class="small muted">No volume on this feed, so no live flow.</p>`;
  // log changes
  const vside = isNum(d.vwap) ? (d.price >= d.vwap ? "above" : "below") : null;
  const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (live.call && live.call !== st.call) {
    live.log.unshift({ t: now, text: `${live.call} → ${st.call}: ${st.head}`, tone: st.tone });
    toast(`${live.symbol}: ${st.call}. ${st.head}`, 8000);
  } else if (!live.call) live.log.unshift({ t: now, text: `${st.call}: ${st.head}`, tone: st.tone });
  if (live.vwapSide && vside && vside !== live.vwapSide) live.log.unshift({ t: now, text: `Price crossed ${vside} VWAP (${trade ? fmtPx(d.vwap) : `$${num(d.vwap)}`})`, tone: vside === "above" ? "good" : "bad" });
  live.call = st.call;
  live.vwapSide = vside;
  live.log = live.log.slice(0, 30);
  card.querySelector(".live-log ol").innerHTML = live.log.map((x) => `<li><span class="mono small muted">${x.t}</span> <i class="dot-${x.tone}" aria-hidden="true"></i>${esc(x.text)}</li>`).join("");
  card.querySelector(".live-log summary").textContent = `Status changes (${live.log.length})`;
  live.status = st;
}

function initLive() {
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && live.timer) liveTick(); });
}

// One paragraph of what's happening right now, for the AI (live price, flow, status, smart-money zones)
function liveSummary() {
  const d = live.data, st = live.status;
  if (!d || !st || live.mode !== state.mode) return "";
  const f = d.flow || {};
  const flow = d.has_volume ? ` Live flow (estimated delta): 5m ${f["5m"]?.delta_pct ?? "n/a"}%, 15m ${f["15m"]?.delta_pct ?? "n/a"}%, 60m ${f["60m"]?.delta_pct ?? "n/a"}%.` : "";
  const z = (live.mode === "trade" ? state.tchart : state.chart)?._zones;
  const smc = smcContext(z, d.price).map((x) => x.text).join("; ");
  return `\nLIVE NOW (${new Date().toLocaleTimeString()}, feed ${d.age_s <= 90 ? "live" : `delayed ${Math.round(d.age_s / 60)} min`}): price ${d.price}, session VWAP ${d.vwap}, ` +
    `session high ${d.session_high} / low ${d.session_low}.${flow} App status: ${st.call} (rule-based signal, NOT validated: no setup passed out-of-sample validation; confidence score is hand-weighted, untested) (confidence ${st.conf}/100): ${st.head}` +
    (smc ? ` Smart-money zones on the chart: ${smc}.` : "") + "\n";
}
