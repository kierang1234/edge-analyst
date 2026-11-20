"use strict";
// Plain-English explanations for every metric on the dashboard, rated
// green (supportive for buyers) / yellow (mixed) / red (a warning for buyers)
// using the same thresholds as the screener. Each insight returns:
//   { level: "good" | "ok" | "bad", value, here, long, short }

const fmtP = (x, d = 1) => (Number.isFinite(x) ? `${x.toFixed(d)}%` : "n/a");
const fmtN = (x, d = 2) => (Number.isFinite(x) ? x.toFixed(d) : "n/a");
const VERDICT = { good: "Supportive", ok: "Mixed / watch", bad: "Warning" };

const pick = (p) => ({
  sn: p.fundamentals?.safety_net || {}, og: p.fundamentals?.oglove || {}, mf: p.fundamentals?.magic_formula || {},
  d: p.technicals?.daily || {}, o: p.technicals?.options_positioning || {}, e: p.technicals?.earnings_volume || {},
  m: p.technicals?.estimate_momentum || {}, lv: p.levels || {}, bm: p.big_money || {}, bias: p.bias || {}, q: p.quote || {},
});
const dayChange = (q) => (Number.isFinite(q.price) && Number.isFinite(q.prev_close) ? (q.price / q.prev_close - 1) * 100 : null);

// Standard long/short read for a level, when a metric has no more specific one
const sides = (level, goodLong, badLong) => ({
  good: { long: goodLong, short: "Works against a short: you'd be betting against a strength." },
  ok: { long: "Neutral on its own. Let other signals decide.", short: "Neutral on its own. Not a reason to short by itself." },
  bad: { long: badLong, short: "Supports a short thesis, but needs a downtrend and a catalyst too." },
}[level]);

const NA = { level: "ok", value: "n/a", here: "No data for this stock (common for funds, very new listings, or banks).", long: "", short: "" };

const METRICS = {
  // ---------------- Fundamentals ----------------
  roic: {
    title: "Return on Invested Capital (ROIC)",
    what: "How much after-tax operating profit the company earns on every dollar of debt and equity invested in it. The core measure of business quality (Greenblatt, Buffett).",
    rate(p) {
      const v = pick(p).sn.roic; if (!Number.isFinite(v)) return NA;
      const x = v * 100, level = x >= 15 ? "good" : x >= 8 ? "ok" : "bad";
      return { level, value: fmtP(x), here: level === "good" ? `${fmtP(x)} is above the 15% bar: the business turns capital into profit efficiently, a sign of a moat.` : level === "ok" ? `${fmtP(x)} is average. Check whether it's rising (an inflection) or falling.` : `${fmtP(x)} is below 8%: the company barely earns its cost of capital.`,
        ...sides(level, "Quality compounder trait: supports holding long-term.", "Weak returns: growth may destroy value. Be cautious buying.") };
    },
  },
  peg: {
    title: "PEG ratio",
    what: "Price/earnings divided by the expected earnings growth rate. Peter Lynch's test of whether you're overpaying for growth. Around 1 is fair; below 1 is cheap for the growth.",
    rate(p) {
      const s = pick(p).sn, v = s.peg_yahoo ?? s.peg_forward; if (!Number.isFinite(v)) return NA;
      const level = v > 0 && v < 1.5 ? "good" : v > 0 && v < 2.5 ? "ok" : "bad";
      return { level, value: fmtN(v), here: v <= 0 ? "Negative PEG means earnings are expected to shrink, or the company isn't profitable." : level === "good" ? `${fmtN(v)} is under 1.5: you're paying a reasonable price for the expected growth.` : level === "ok" ? `${fmtN(v)} is getting rich: growth has to be delivered for the price to hold.` : `${fmtN(v)} is expensive relative to growth: little margin of safety.`,
        ...sides(level, "Growth at a reasonable price: supports buying.", "Overpaying for growth: a miss could hit the stock hard.") };
    },
  },
  fpe: {
    title: "Forward P/E",
    what: "Share price divided by next year's expected earnings per share. How many years of profit you're paying for. Always compare it with the growth rate (see PEG).",
    rate(p) {
      const v = pick(p).sn.forward_pe; if (!Number.isFinite(v)) return NA;
      const level = v > 0 && v < 15 ? "good" : v > 0 && v <= 30 ? "ok" : "bad";
      return { level, value: fmtN(v, 1), here: v <= 0 ? "Negative: analysts expect a loss next year." : level === "good" ? `${fmtN(v, 1)}x is cheap in absolute terms (Graham's ceiling is 15x). Make sure it isn't cheap for a reason.` : level === "ok" ? `${fmtN(v, 1)}x is a market-like multiple: fine if growth is solid.` : `${fmtN(v, 1)}x is a premium multiple: the market expects a lot of growth.`,
        ...sides(level, "Cheap earnings: supports a value buy if quality checks pass.", "Expensive: needs strong growth. Vulnerable to any disappointment.") };
    },
  },
  fcfy: {
    title: "Free-cash-flow yield",
    what: "Free cash flow over the last 12 months divided by market value. The cash return you'd earn if you owned the whole company. Harder to fake than earnings.",
    rate(p) {
      const v = pick(p).sn.fcf_yield; if (!Number.isFinite(v)) return NA;
      const x = v * 100, level = x >= 5 ? "good" : x >= 2 ? "ok" : "bad";
      return { level, value: fmtP(x, 2), here: x < 0 ? "Negative: the company is burning cash." : level === "good" ? `${fmtP(x, 2)} is a strong cash return: a real valuation floor.` : level === "ok" ? `${fmtP(x, 2)} is moderate: typical of quality growth stocks.` : `${fmtP(x, 2)} is thin: the price relies on future growth, not today's cash.`,
        ...sides(level, "Cash-backed valuation: supports buying and holding.", "Little cash support under the price.") };
    },
  },
  fcfni: {
    title: "Free cash flow ÷ net income (3 years)",
    what: "Thornton O'Glove's earnings-quality test: do reported profits actually turn into cash? 1.0 or more is clean. Well below 1 can mean aggressive accounting, or heavy investment.",
    rate(p) {
      const v = pick(p).og.fcf_to_ni_3y; if (!Number.isFinite(v)) return NA;
      const level = v >= 1 ? "good" : v >= 0.8 ? "ok" : "bad";
      return { level, value: fmtN(v), here: level === "good" ? `${fmtN(v)}: cash generation matches or beats reported profit. High-quality earnings.` : level === "ok" ? `${fmtN(v)}: slightly less cash than profit. Usually investment spending; check capex.` : `${fmtN(v)}: profits aren't converting to cash. Check the flags below for why.`,
        ...sides(level, "Earnings are real: trust the P/E.", "Earnings may be overstated: a value-trap risk.") };
    },
  },
  accruals: {
    title: "Accruals ratio (Sloan)",
    what: "(Net income − operating cash flow) ÷ total assets. How much of profit is accounting estimates rather than cash. Low or negative is good. High accruals historically predict weaker future returns.",
    rate(p) {
      const v = pick(p).og.accruals_ratio; if (!Number.isFinite(v)) return NA;
      const x = v * 100, level = x <= 0 ? "good" : x <= 5 ? "ok" : "bad";
      return { level, value: fmtP(x), here: level === "good" ? "Cash exceeds reported profit: conservative accounting." : level === "ok" ? "Some accruals: normal for a growing company." : `${fmtP(x)} is high: earnings are running ahead of cash (O'Glove red flag above 10%).`,
        ...sides(level, "Clean earnings support a long.", "Earnings quality is weak: be careful buying. This is a classic short-seller screen.") };
    },
  },
  curr: {
    title: "Current ratio",
    what: "Current assets ÷ current liabilities. Can the company pay its bills over the next year? Graham wanted 1.5 or more for defensive stocks.",
    rate(p) {
      const v = pick(p).sn.current_ratio; if (!Number.isFinite(v)) return NA;
      const level = v >= 1.5 ? "good" : v >= 1 ? "ok" : "bad";
      return { level, value: fmtN(v), here: level === "good" ? `${fmtN(v)}: comfortable short-term liquidity.` : level === "ok" ? `${fmtN(v)}: adequate. Fine for companies with steady cash flow.` : `${fmtN(v)}: short-term liabilities exceed short-term assets. Watch refinancing risk.`,
        ...sides(level, "Balance sheet can ride out a downturn.", "Liquidity squeeze risk in a credit crunch.") };
    },
  },
  ndfcf: {
    title: "Net debt ÷ free cash flow",
    what: "Years of free cash flow needed to pay off all debt net of cash. Under 3 is manageable. A negative number means the company has more cash than debt.",
    rate(p) {
      const s = pick(p).sn, v = s.net_debt_to_fcf;
      if (Number.isFinite(s.net_debt) && s.net_debt <= 0) return { level: "good", value: "Net cash", here: "More cash than debt: a fortress balance sheet.", ...sides("good", "No credit risk: supports holding through volatility.", "") };
      if (!Number.isFinite(v)) return { level: "bad", value: "n/a", here: "Net debt with no positive free cash flow to service it: the riskiest combination.", ...sides("bad", "", "Over-levered with negative cash flow: vulnerable.") };
      const level = v < 3 ? "good" : v <= 6 ? "ok" : "bad";
      return { level, value: `${fmtN(v, 1)}x`, here: level === "good" ? `${fmtN(v, 1)} years of FCF clears the debt: manageable.` : level === "ok" ? `${fmtN(v, 1)} years: meaningful leverage. Watch interest rates.` : `${fmtN(v, 1)} years: heavily leveraged.`,
        ...sides(level, "Debt is not a threat.", "Leverage amplifies any downturn.") };
    },
  },
  ey: {
    title: "Earnings yield (EBIT ÷ enterprise value)",
    what: "Greenblatt's 'cheapness' half of the Magic Formula: operating profit relative to the whole company's price, including debt. Higher is cheaper. Compare it with bond yields.",
    rate(p) {
      const v = pick(p).mf.earnings_yield; if (!Number.isFinite(v)) return NA;
      const x = v * 100, level = x >= 8 ? "good" : x >= 4 ? "ok" : "bad";
      return { level, value: fmtP(x), here: level === "good" ? `${fmtP(x)}: cheap on operating earnings. Magic Formula territory.` : level === "ok" ? `${fmtP(x)}: fairly valued.` : `${fmtP(x)}: expensive. You earn less than a Treasury bond on today's profits.`,
        ...sides(level, "Cheap for its profits: value support.", "Priced for perfection on current earnings.") };
    },
  },
  roc: {
    title: "Return on capital (Greenblatt)",
    what: "EBIT ÷ (working capital + net fixed assets). The 'quality' half of the Magic Formula. Asset-light businesses (software, chip design) score very high.",
    rate(p) {
      const v = pick(p).mf.return_on_capital; if (!Number.isFinite(v)) return NA;
      const x = v * 100, level = x >= 25 ? "good" : x >= 10 ? "ok" : "bad";
      return { level, value: fmtP(x, 0), here: level === "good" ? `${fmtP(x, 0)}: needs very little capital to grow. A hallmark of a moat.` : level === "ok" ? `${fmtP(x, 0)}: average capital intensity.` : `${fmtP(x, 0)}: capital-hungry business.`,
        ...sides(level, "Quality business trait.", "Low-return business: growth costs a lot.") };
    },
  },
  oglove: {
    title: "O'Glove earnings-quality verdict",
    what: "Combines the cash-flow, accruals, receivables, inventory and tax-rate checks from Thornton O'Glove's Quality of Earnings. FAIL means at least one severe red flag.",
    rate(p) {
      const v = pick(p).og.verdict; if (!v) return NA;
      const level = v === "PASS" ? "good" : v === "FAIL" ? "bad" : "ok";
      return { level, value: v, here: v === "PASS" ? "No earnings-quality red flags." : v === "FAIL" ? "At least one severe flag: read the list below. Sometimes it's explained by hypergrowth or a one-off, but verify before buying." : v === "N/A" ? "Not meaningful for banks and insurers: their cash flows include loans and deposits." : "Some warnings: read the list below.",
        ...sides(level, "Reported earnings can be trusted.", "Fundamental red flags: the starting point for a short thesis (Einhorn).") };
    },
  },

  // ---------------- Momentum / technicals ----------------
  rvol: {
    title: "Relative volume (RVOL)",
    what: "Today's volume ÷ the 50-day average. Above 2x means institutions are active. Direction matters: heavy volume on an up day is accumulation; on a down day it's distribution. Projected intraday from the time-of-day volume curve.",
    rate(p) {
      const s = pick(p), v = s.d.rvol50, chg = dayChange(s.q); if (!Number.isFinite(v)) return NA;
      let level = "ok", here = `${fmtN(v)}x: normal or light volume. No institutional footprint today.`;
      if (v >= 2 && chg > 0) { level = "good"; here = `${fmtN(v)}x on an up day: institutional buying. Your backtest found this works best with a new 50-day closing high plus a recent earnings beat.`; }
      else if (v >= 2 && chg < 0) { level = "bad"; here = `${fmtN(v)}x on a down day: institutional selling (distribution).`; }
      else if (v >= 1.2) here = `${fmtN(v)}x: above-average interest, but not a surge.`;
      return { level, value: `${fmtN(v)}x`, here, ...sides(level, "Volume confirms the move: breakout entries need this.", "Heavy selling volume: confirms weakness.") };
    },
  },
  rvol10: {
    title: "Highest RVOL, last 10 sessions",
    what: "The biggest volume surge in the past two weeks. It shows whether institutions have stepped in recently, even if today is quiet.",
    rate(p) {
      const v = pick(p).d.max_rvol_last10; if (!Number.isFinite(v)) return NA;
      const level = v >= 2 ? "good" : "ok";
      return { level, value: `${fmtN(v)}x`, here: level === "good" ? `${fmtN(v)}x recently: institutions were active. Check the Big Money table for whether it was buying or selling.` : "No surge above 2x recently: no institutional catalyst yet.",
        long: level === "good" ? "A recent footprint: look for a low-volume pullback entry." : "Wait for volume to confirm before a momentum entry.", short: "Neutral on its own." };
    },
  },
  ema8: {
    title: "Price above the 8-day EMA",
    what: "The 8-day exponential moving average tracks short-term momentum. Your framework says never buy below the 8-EMA unless a volume washout has tested hard support.",
    rate(p) {
      const v = pick(p).d.above_ema8; if (typeof v !== "boolean") return NA;
      const level = v ? "good" : "bad";
      return { level, value: v ? "Yes" : "No", here: v ? "Short-term momentum is up." : "Price is below short-term momentum. Wait for a reclaim before buying.",
        ...sides(level, "Momentum entry allowed.", "Short-term trend is down. Shorts prefer this, ideally with the 20-EMA falling too.") };
    },
  },
  ema20: {
    title: "Price above the 20-day EMA",
    what: "The 20-day EMA is the swing-trend line. Your backtested stop sits just below the lower of the 20-EMA and the 10-day swing low.",
    rate(p) {
      const v = pick(p).d.above_ema20; if (typeof v !== "boolean") return NA;
      const level = v ? "good" : "bad";
      return { level, value: v ? "Yes" : "No", here: v ? "The swing trend is intact." : "Below the swing trend: the stock is in a pullback or downtrend.",
        ...sides(level, "Swing trend supports a long.", "Swing trend favours shorts or waiting.") };
    },
  },
  hi52: {
    title: "Distance from the 52-week high",
    what: "How far the price sits below its 1-year high. Breakout strategies want 0-10% below (near highs). Value and contrarian strategies (Graham, Lynch) look 20%+ below.",
    rate(p) {
      const v = pick(p).d.pct_from_52w_high; if (!Number.isFinite(v)) return NA;
      const level = v >= -10 ? "good" : v >= -25 ? "ok" : "bad";
      return { level, value: fmtP(v), here: level === "good" ? `${fmtP(v)}: near highs, where breakouts happen. Leadership behaviour.` : level === "ok" ? `${fmtP(v)}: a correction. Could be a buyable pullback if the long-term trend holds.` : `${fmtP(v)}: a deep drawdown. Either a downtrend or a contrarian value setup. The fundamentals decide which.`,
        long: level === "good" ? "Momentum buyers' zone." : level === "bad" ? "Only for contrarian value buys with strong fundamentals. Not a momentum buy." : "Wait for the trend to resume.",
        short: level === "bad" ? "Downtrend favours shorts, but deeply oversold stocks can squeeze." : "Shorting near highs is fighting the trend." };
    },
  },
  cmf: {
    title: "Chaikin Money Flow (20-day)",
    what: "Weighs each day's volume by where the price closed in its range. Positive means buyers are closing it near the highs (accumulation); negative means sellers are pushing it to the lows.",
    rate(p) {
      const v = pick(p).d.cmf20; if (!Number.isFinite(v)) return NA;
      const level = v > 0.05 ? "good" : v >= -0.05 ? "ok" : "bad";
      return { level, value: fmtN(v), here: level === "good" ? `${fmtN(v)}: money flowing in.` : level === "ok" ? `${fmtN(v)}: balanced flow.` : `${fmtN(v)}: money flowing out. Sellers are in control.`,
        ...sides(level, "Buying pressure supports a long.", "Persistent selling pressure.") };
    },
  },
  updown: {
    title: "Up/down volume ratio (20-day)",
    what: "Total volume on up days ÷ total volume on down days over the past 20 sessions. Above 1 means more shares change hands when the stock rises: accumulation.",
    rate(p) {
      const v = pick(p).d.updown_vol20; if (!Number.isFinite(v)) return NA;
      const level = v > 1.2 ? "good" : v >= 0.8 ? "ok" : "bad";
      return { level, value: fmtN(v), here: level === "good" ? `${fmtN(v)}: buyers dominate volume.` : level === "ok" ? `${fmtN(v)}: balanced.` : `${fmtN(v)}: more volume on down days. Distribution.`,
        ...sides(level, "Accumulation pattern.", "Distribution pattern.") };
    },
  },
  pcr: {
    title: "Put/call volume ratio",
    what: "Put contracts traded ÷ call contracts traded today, across expiries within 45 days. Below 0.7 is bullish positioning; above 1.2 is bearish or hedging. Extreme readings can be contrarian.",
    rate(p) {
      const v = pick(p).o.put_call_volume; if (!Number.isFinite(v)) return NA;
      const level = v < 0.7 ? "good" : v <= 1.2 ? "ok" : "bad";
      return { level, value: fmtN(v), here: level === "good" ? `${fmtN(v)}: traders are buying calls. Bullish positioning.` : level === "ok" ? `${fmtN(v)}: balanced options flow.` : `${fmtN(v)}: heavy put buying. Bearish bets or hedging. At extremes (above 2) this can mark a bottom.`,
        ...sides(level, "Options money is leaning bullish.", "Options money is leaning bearish.") };
    },
  },
  revisions: {
    title: "Analyst revisions (30 days)",
    what: "Upgrades plus price-target raises, minus downgrades and cuts, over the past 30 days. Note: your backtest found analyst upgrades added no edge; earnings beats did better.",
    rate(p) {
      const v = pick(p).m.analyst_score_30d; if (!Number.isFinite(v)) return NA;
      const level = v > 0 ? "good" : v === 0 ? "ok" : "bad";
      return { level, value: v > 0 ? `+${v}` : `${v}`, here: level === "good" ? "Analysts are getting more positive. Often after the move has happened." : level === "ok" ? "No net analyst changes." : "Analysts are cutting targets or ratings.",
        ...sides(level, "Sentiment tailwind, but weak as a timing signal.", "Sentiment is turning negative.") };
    },
  },
  earnings: {
    title: "Next earnings date",
    what: "Earnings reports cause the biggest single-day moves. Holding through one is a gamble on the result. Many traders avoid opening new positions in the two weeks before.",
    rate(p) {
      const v = pick(p).e.next_earnings; if (!v) return NA;
      const days = Math.round((new Date(v) - new Date()) / 864e5);
      const level = days >= 0 && days <= 14 ? "ok" : "good";
      return { level, value: v.slice(0, 10), here: days >= 0 && days <= 14 ? `In ${days} days: event risk. Expect a big move either way.` : `${days > 0 ? `In ${days} days` : "Recently reported"}: no near-term earnings risk.`,
        long: days >= 0 && days <= 14 ? "Consider waiting for the report, or size smaller." : "A clear runway for the trade.", short: days >= 0 && days <= 14 ? "Shorting into earnings is a binary bet." : "" };
    },
  },

  // ---------------- Trade levels ----------------
  entry: {
    title: "Entry (last close)",
    what: "The mechanical reference price: the last close. Your framework's entries trigger on a volume breakout (RVOL 2-3x above the 8 and 20 EMAs), not just today's price.",
    rate(p) {
      const s = pick(p), v = s.lv.entry; if (!Number.isFinite(v)) return NA;
      const ok = s.d.above_ema8 && s.d.above_ema20, level = ok ? "good" : "bad";
      return { level, value: `$${fmtN(v)}`, here: ok ? "Price is above both EMAs: an entry is technically allowed if Phase 1 passes." : "Price is below the 8 or 20 EMA: your rules say wait for a reclaim, or a washout test of support.", long: "", short: "" };
    },
  },
  stop: {
    title: "Stop-loss",
    what: "Placed below the lower of the 20-day EMA and the 10-day swing low, capped at 12% risk. Your backtest found this fixed stop the best trade-off; trailing it hurt returns.",
    rate(p) {
      const v = pick(p).lv.risk_pct; if (!Number.isFinite(v)) return NA;
      const level = v <= 5 ? "good" : v <= 8 ? "ok" : "bad";
      return { level, value: `${fmtN(v, 1)}% risk`, here: level === "good" ? `${fmtN(v, 1)}% from entry: tight risk, so you can size normally.` : level === "ok" ? `${fmtN(v, 1)}%: moderate risk. Consider a smaller position.` : `${fmtN(v, 1)}%: wide. The stock is far from support, so size down or wait for a pullback.`, long: "Size the position so a stop-out costs you a set % of your account.", short: "" };
    },
  },
  t1: {
    title: "Target 1 (2R)",
    what: "Entry plus twice the distance to the stop. Hitting it means you've made twice what you risked. A common place to take partial profits.",
    rate(p) { const v = pick(p).lv.t1; if (!Number.isFinite(v)) return NA; return { level: "good", value: `$${fmtN(v)}`, here: "A 2:1 reward-to-risk level. It's mechanical: check it against the resistance levels in the bias tiles.", long: "", short: "" }; },
  },
  t2: {
    title: "Target 2",
    what: "The larger of 3.5x the risk and the 52-week high. A stretch target for the rest of the position.",
    rate(p) { const v = pick(p).lv.t2; if (!Number.isFinite(v)) return NA; return { level: "good", value: `$${fmtN(v)}`, here: "If this is the 52-week high, expect sellers there.", long: "", short: "" }; },
  },

  // ---------------- Bias & big money ----------------
  bias: {
    title: "Market bias",
    what: "Scores the trend from −7 to +7 using price vs the 21-EMA, the EMA stack, EMA slope, MACD momentum, the RSI regime, and swing structure (higher highs and lows vs lower).",
    rate(p, el) {
      const b = pick(p).bias, tf = el?.dataset.tf;
      const f = tf ? (b.timeframes || []).find((x) => x.timeframe === tf) : null;
      const label = f ? f.bias : (b.overall_bias || b.htf_bias), score = f ? f.score : (b.overall_score ?? b.htf_score);
      if (!label) return NA;
      const level = /bull/i.test(label) ? "good" : /bear/i.test(label) ? "bad" : "ok";
      const horizon = { "5m": "entry timing and scalps", "15m": "intraday entries and stops", "1H": "the intraday trend", "4H": "the multi-day swing",
        Daily: p.mode === "trade" ? "the day's direction" : "1-8 week swing trades", Weekly: "3-6 month positions", Monthly: "the long-term backdrop" }[tf]
        || (p.mode === "trade" ? "the 1H / 4H / daily trend combined" : "all horizons combined");
      return { level, value: `${label} (${score > 0 ? "+" : ""}${score})`, here: `${tf ? `${tf} chart, which matters most for ${horizon}.` : "Weighted across timeframes."} ${f && f.reasons ? f.reasons.slice(0, 3).join("; ") + "." : b.alignment || ""}`,
        ...sides(level, "Trend is on a buyer's side for this horizon.", "Trend is down on this horizon. Buying means fighting it.") };
    },
  },
  accdist: {
    title: "Accumulation vs distribution days",
    what: "Over the last 25 sessions: an accumulation day closes up 0.2% or more on higher volume than the day before; a distribution day closes down 0.2% or more on higher volume. Institutions can't hide their size, so this tracks the big money.",
    rate(p) {
      const a = pick(p).bm.acc_dist; if (!a || !a.verdict) return NA;
      const level = a.verdict === "Accumulation" ? "good" : a.verdict === "Distribution" ? "bad" : "ok";
      return { level, value: `${a.accumulation_days} acc / ${a.distribution_days} dist`, here: level === "good" ? "Institutions have been net buyers." : level === "bad" ? "Institutions have been net sellers. Rallies may get sold." : "No clear institutional direction.",
        ...sides(level, "The big money is on your side.", "The big money is leaving.") };
    },
  },

  // ---------------- Day trading ----------------
  tdir: {
    title: "Trade direction",
    what: "The Decision Card's action: LONG or SHORT only when a named setup triggers (or is in play) with a measured edge and every hard rule passes. Otherwise WAIT, with the armed if/then plans.",
    rate(p) {
      const d = p.direction; if (!d) return NA;
      const level = d === "WAIT" ? "ok" : "good";
      return { level, value: d === "WAIT" ? `WAIT${p.lean ? ` (${p.lean} lean)` : ""}` : d, here: p.why,
        long: d === "LONG" ? "The trend and intraday structure line up for buying pullbacks." : d === "SHORT" ? "Buying here means fighting the trend: counter-trend only, small size." : "Only on a break above the long trigger.",
        short: d === "SHORT" ? "The trend and intraday structure line up for selling rallies." : d === "LONG" ? "Shorting fights the trend: counter-trend only." : "Only on a break below the short trigger." };
    },
  },
  tentry: {
    title: "Entry",
    what: "Pullback plans give a zone between VWAP and the 15-minute 21-EMA: wait for price to come to you. Breakout plans give a trigger: enter only after a 5 or 15-minute candle closes through it, not on the first touch.",
    rate(p) {
      const pl = p.plan; if (!pl) return NA;
      const stretched = Math.abs(p.price - p.vwap) / p.atr_15m > 2;
      const level = p.direction === "WAIT" ? "ok" : stretched ? "bad" : "good";
      return { level, value: pl.style === "breakout" ? `Trigger ${pl.entry}` : `Zone ${pl.entry_zone.join(" – ")}`,
        here: stretched ? "Price is stretched more than 2 ATRs from VWAP: chasing here gives a poor fill. Wait for the pullback." : pl.style === "breakout" ? "Not in play yet: set an alert at the trigger." : "Use a limit order in the zone rather than chasing.", long: "", short: "" };
    },
  },
  tstop: {
    title: "Stop-loss",
    what: "Placed beyond the recent 15-minute swing and at least 0.75x the 15-minute ATR away, so normal noise doesn't stop you out. Capped at 3 ATRs. Never move it further away once you're in.",
    rate(p) {
      const pl = p.plan; if (!pl) return NA;
      const r = pl.risk_points / p.atr_15m, level = r <= 1.5 ? "good" : r <= 2.5 ? "ok" : "bad";
      return { level, value: `${pl.stop} (${typeof distLabel === "function" ? distLabel(p, pl.risk_points) : pl.risk_points})`, here: `${r.toFixed(1)}x the 15-minute ATR. ${level === "good" ? "Tight but outside normal noise." : level === "ok" ? "Wider than ideal: reduce size so the money at risk stays the same." : "Very wide: the setup is far from structure. Size down hard or skip."}`,
        long: "Size from the stop: the position size box does the maths.", short: "" };
    },
  },
  ttp1: {
    title: "Take-profit 1",
    what: "The first key level at least 1.5x your risk away (or 1.5R if none). Take partial profits here, then move the stop to breakeven.",
    rate(p) { const pl = p.plan; if (!pl) return NA; const level = pl.rr_tp1 >= 1.5 ? "good" : "ok";
      return { level, value: `${pl.tp1} (${pl.rr_tp1}R)`, here: `${pl.rr_tp1}x reward for the risk taken. ${level === "good" ? "Worth taking." : "Thin reward: probably skip."}`, long: "", short: "" }; },
  },
  ttp2: {
    title: "Take-profit 2",
    what: "The next level at least 2.5R away (or 3R if none). For the runner after TP1, with the stop at breakeven.",
    rate(p) { const pl = p.plan; if (!pl) return NA; return { level: "good", value: `${pl.tp2} (${pl.rr_tp2}R)`, here: "Trail the runner behind 15-minute swing points, or exit at this level.", long: "", short: "" }; },
  },
  podds: {
    title: "Chance of profit (in-sample, not validated)",
    what: "How often this exact plan made money on this market before. Every past time the trend was set up the same way (price, 8-EMA and rising/falling 21-EMA lined up on the same side), the same stop and targets, in ATR terms, were tested from the next bar's open over your holding time. Profit = TP1 hit before the stop, or in profit when the time ran out.",
    rate(c) { const o = c.odds;
      if (o && "edge_r" in c) {  // trade scan: the tested plan after spreads
        const e = c.edge_r, pool = o.pooled || {};
        return { level: o.has_edge ? (e >= 0.1 ? "good" : "ok") : "bad", value: `${e > 0 ? "+" : ""}${e}R expected per trade after spreads`,
          here: `${o.n ? `On ${c.symbol}: ${o.n} past trades with this plan, ${o.p_profit}% profitable, ${o.p_tp1}% hit the target, ${o.p_stop}% stopped, ${o.own_r > 0 ? "+" : ""}${o.own_r}R average after spreads. ` : ""}` +
            `On all 16 markets, on the part of history the plan wasn't tuned on: ${pool.os > 0 ? "+" : ""}${pool.os}R per trade. The expected figure blends the two, leaning on the all-markets result while this market's sample is small.`,
          long: "R = multiples of what you risk. +0.10R means risking £100 a trade made about £10 per trade on average over many trades, with long losing runs along the way.",
          short: "Negative means the plan lost money after spreads: skip it or treat it as practice." };
      }
      if (!o || !(o.n >= 30)) return NA;
      const level = o.p_profit >= 55 && o.exp_r > 0 ? "good" : o.p_profit >= 45 && o.exp_r >= 0 ? "ok" : "bad";
      return { level, value: `${Math.round(o.p_profit)}% profitable · average ${o.exp_r > 0 ? "+" : ""}${o.exp_r}R`,
        here: `From ${o.n.toLocaleString()} similar past setups: ${o.p_tp1}% hit TP1, ${o.p_tp2}% reached TP2, ${o.p_stop}% were stopped out. The average result matters as much as the hit rate: a 40% chance with 2R wins can still pay, and a 60% chance with a negative average can't.`,
        long: "History, not a promise: news, gaps, spreads and slippage aren't in it, and a pullback entry may not fill.", short: "" }; },
  },
  tsize: {
    title: "Position size",
    what: "Money at risk ÷ stop distance = the quantity to trade. On a Trading 212 CFD, quantity × price move ≈ your profit or loss, so this keeps a stop-out to exactly the amount you chose to risk. FX is shown per pip (0.0001; 0.01 for JPY pairs).",
    rate() { return { level: "ok", value: "Risk-based sizing", here: "Most professional day traders risk 0.5-1% of the account per trade, so a losing streak can't wipe them out.", long: "", short: "" }; },
  },
  vwap: {
    title: "VWAP (volume-weighted average price)",
    what: "The average price paid today, weighted by volume. Institutions benchmark against it. Above VWAP, buyers are in control intraday; below it, sellers are. For indices without volume data it's approximated from the session's typical price.",
    rate(p) { if (!isFinite(p.vwap)) return NA; const above = p.price >= p.vwap, d = (p.price - p.vwap) / p.atr_15m;
      const level = Math.abs(d) > 2 ? "ok" : above ? "good" : "bad";
      return { level, value: `${above ? "Above" : "Below"} ${p.vwap}`, here: `${Math.abs(d).toFixed(1)} ATRs ${above ? "above" : "below"} VWAP. ${Math.abs(d) > 2 ? "Stretched: expect a pull back toward it." : above ? "Intraday buyers in control." : "Intraday sellers in control."}`,
        long: above ? "Longs have the intraday edge." : "Longs need a VWAP reclaim first.", short: above ? "Shorts need a break back below VWAP." : "Shorts have the intraday edge." }; },
  },
  atr15: {
    title: "ATR (15-minute)",
    what: "Average True Range: the typical size of one 15-minute candle. Used to size stops (so they sit outside noise) and to measure how stretched price is.",
    rate(p) { return { level: "ok", value: String(p.atr_15m), here: `A normal 15-minute candle moves about ${p.atr_15m} points. Stops tighter than ~${(0.75 * p.atr_15m).toFixed(2)} get hit by noise.`, long: "", short: "" }; },
  },
  atrd: {
    title: "ATR (daily)",
    what: "The typical full-day range. Compare it with today's range to see how much move is likely left.",
    rate(p) { return { level: "ok", value: String(p.atr_daily), here: `An average day covers about ${p.atr_daily} points high to low.`, long: "", short: "" }; },
  },
  rng: {
    title: "Today's range vs average",
    what: "Today's high-to-low as a % of the average daily range. Above ~90%, most of the day's move has usually happened: breakouts fail more often and mean-reversion works better.",
    rate(p) { const v = p.day_range_vs_atr; if (!isFinite(v)) return NA; const level = v < 0.6 ? "good" : v <= 0.9 ? "ok" : "bad";
      return { level, value: `${Math.round(v * 100)}%`, here: level === "good" ? "Plenty of room left for a move today." : level === "ok" ? "A good part of the range is used: be selective." : "The range is mostly used up: avoid chasing breakouts.", long: "", short: "" }; },
  },
};

// ---------------- tooltip UI ----------------
const Tip = (() => {
  let el, current, pressTimer;
  function ensure() {
    if (el) return el;
    el = document.createElement("div");
    el.className = "tip";
    el.setAttribute("role", "tooltip");
    el.id = "metricTip";
    el.hidden = true;
    document.body.appendChild(el);
    return el;
  }
  function show(target) {
    const id = target.dataset.m, m = METRICS[id];
    // Scan cards rate their own result; elsewhere the loaded pack (`state` is app.js's global)
    const pack = target.dataset.i !== undefined && typeof scan !== "undefined" ? scan.cards[+target.dataset.i]
      : state.mode === "trade" ? state.tpack : state.pack;
    if (!m || !pack) return;
    const r = m.rate(pack, target);
    const t = ensure();
    const row = (label, text) => (text ? `<div class="tip-row"><b>${label}</b>${esc(text)}</div>` : "");
    t.innerHTML = `<div class="tip-h"><span class="tip-title">${esc(m.title)}</span><span class="tip-badge ${r.level}">${VERDICT[r.level]}</span></div>
      <div class="tip-value mono">${esc(r.value)}</div>
      <p class="tip-what">${esc(m.what)}</p>
      ${row("Here:", r.here)}${row("If buying:", r.long)}${row("If shorting:", r.short)}
      <div class="tip-foot">One data point, not a verdict.</div>`;
    t.hidden = false;
    current = target;
    target.setAttribute("aria-describedby", "metricTip");
    place(target);
  }
  function place(target) {
    const r = target.getBoundingClientRect(), t = el, vw = window.innerWidth, vh = window.innerHeight;
    t.style.maxWidth = `${Math.min(340, vw - 24)}px`;
    const tw = t.offsetWidth, th = t.offsetHeight;
    let left = Math.min(Math.max(12, r.left + r.width / 2 - tw / 2), vw - tw - 12);
    let top = r.bottom + 8;
    if (top + th > vh - 90) top = Math.max(12, r.top - th - 8);  // flip above if it would hit the composer
    t.style.left = `${left}px`;
    t.style.top = `${top}px`;
  }
  function hide() {
    if (el) el.hidden = true;
    current?.removeAttribute("aria-describedby");
    current = null;
  }
  function bind(root) {
    root.addEventListener("pointerover", (e) => {
      const t = e.target.closest("[data-m]");
      if (t && e.pointerType === "mouse") show(t);
    });
    root.addEventListener("pointerout", (e) => {
      const t = e.target.closest("[data-m]");
      if (t && e.pointerType === "mouse" && !t.contains(e.relatedTarget)) hide();
    });
    root.addEventListener("pointerdown", (e) => {
      const t = e.target.closest("[data-m]");
      if (!t || e.pointerType === "mouse") return;
      clearTimeout(pressTimer);
      pressTimer = setTimeout(() => show(t), 400);  // hold to reveal on touch
    });
    ["pointerup", "pointercancel", "pointermove"].forEach((ev) => root.addEventListener(ev, (e) => {
      if (ev === "pointermove" && Math.abs(e.movementY) < 4) return;
      clearTimeout(pressTimer);
    }));
    root.addEventListener("contextmenu", (e) => { if (e.target.closest("[data-m]")) e.preventDefault(); });
    root.addEventListener("click", (e) => {  // a tap on the same metric toggles; elsewhere closes
      const t = e.target.closest("[data-m]");
      if (!t) hide();
    });
    root.addEventListener("focusin", (e) => { const t = e.target.closest("[data-m]"); if (t) show(t); });
    root.addEventListener("focusout", (e) => { if (e.target.closest("[data-m]")) hide(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
    window.addEventListener("scroll", () => current && hide(), { passive: true });
  }
  return { bind, hide };
})();

// Level for colouring a metric's dot without opening the tooltip
function metricLevel(id, pack, el) {
  try { return METRICS[id]?.rate(pack, el).level || "ok"; } catch { return "ok"; }
}
