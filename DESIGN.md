# Edge Analyst: terminal design system (proposal, 7 Dec 2026)

A trading-desk terminal crossed with a hacker console: dense, data-first, monospace, original. This is a proposal: mockups in
`design/mockups.html`. Nothing in `app/static/` is restyled until the user approves.

## What exists today (inventory)

One page (`app/static/index.html`, ~600 lines) with 25 scripts; every view is a `<section>` shown or hidden in place:

| View / component | Element | Script(s) |
|---|---|---|
| Top bar: brand, Invest / Trade switch, Risk, Alerts, AI buttons | `header.topbar` | app.js, risk.js, alerts.js, aiproviders.js |
| Search row: market box, Analyze, Scan, Setups, Journal, Filings, Strategies, Edge, Library, chart upload | `section.search` | app.js, ocr.js |
| Start screen: quick picks, scan button, screenshot drop zone | `#empty` | app.js |
| Invest dashboard: quote, timeframe tabs, chart, SMC context, events, clock, context, bias grid, levels, momentum, big money, fundamentals | `#dash` | app.js, smc.js, orderflow.js, report.js |
| Trade dashboard: Decision Card first, broker price alignment, chart (5m-1D, TradingView), news, big money, risk board, predictions, valuation, plan, size, bias, levels | `#tdash` | trade.js, decision.js, live.js, riskboard.js, smc.js, report.js |
| Scan: setup list, live setups, strategy-book signals, engine scan, legacy scan cards | `#scanView` | scan.js, setuplist.js, live.js, book.js |
| Strategies page (book, scoreboards, ladder, +R, ETF trend, breakout hold, AI desk, lab notes ...) | `#bookView` | book.js, aidesk.js, rulebook.js |
| Edge Report, Factor Lab | `#edgeView` | edge.js, factorlab.js |
| Library (backtest trades with charts) | `#libraryView` | library.js |
| Filings and event calendar | `#altView` | filings.js |
| Validated setups | `#setupsView` | setups.js |
| Journal: your trades / system plans, stats, add, import, review | `#journalView` | journal.js, insights.js |
| AI chat thread and composer, Research desk switch | `#thread`, composer form | app.js, desk.js |
| Dialogs: AI settings, Alerts, Risk | `dialog` | aiproviders.js, alerts.js, risk.js |

Charts: TradingView Lightweight Charts 4.1.3 (self-hosted, SRI). Fonts: Inter + JetBrains Mono 500 from Google Fonts (already allowed by
the CSP). Colours: CSS variables in `styles.css` (`--bg --surface --text --muted --bull --bear --neutral` ...), light and dark themes.
Seen today on iPhone width: the search row's 8 buttons overflow sideways, so the market box is squeezed off screen.

## Principles

1. **Visual only.** Same elements, ids, routes, API calls and logic. The restyle is CSS variables + `styles.css` + small markup
   wrappers. JS changes only where a script writes inline colours or class names (listed per commit).
2. **The terminal tells the truth.** Every log line, tag, count and number shown comes from data the page already has. Nothing is
   decorative-fake: no invented "scanning NVDA..." lines, no `[APPROVED]` tag (nothing is approved; see below).
3. **Never colour alone.** Green/red always travels with `+`/`−`, `▲`/`▼` or the words LONG / SHORT / WIN / LOSS.
4. **Effects are optional.** Scanlines, glow, boot sequence and typing animations: one "Effects" switch (stored on the device),
   off automatically under `prefers-reduced-motion`.
5. **Fast.** No new libraries. CSS animations only (`transform` / `opacity`), no canvas effects, no webfont beyond JetBrains Mono.

## Colour tokens

Contrast computed (WCAG formula) against `--bg` / `--surface` / `--surface-2`; AA needs 4.5:1 for small text.

| Token | Value | Use | Contrast bg / panel / input |
|---|---|---|---|
| `--bg` | `#050805` | page | n/a |
| `--surface` | `#0f1410` | panels | n/a |
| `--surface-2` | `#141b15` | table header, inputs, hover | n/a |
| `--border` | `#1f3d26` | 1px panel and grid lines | n/a |
| `--text` | `#e6ffe9` | main text and numbers | 19.0 / 17.6 / 16.6 |
| `--muted` | `#6b8f71` | labels, units | 5.6 / 5.1 / 4.8 |
| `--bull` | `#00ff66` | profit, LONG, active, passed | 14.9 / 13.7 / 12.9 |
| `--bear` | `#ff3b3b` | loss, SHORT, stop, failed | 5.7 / 5.3 / 5.0 |
| `--neutral` | `#ffb000` | caution only: WAIT, delayed data, event soon | 11.0 / 10.2 / 9.6 |
| `--info` | `#5cc8ff` | links, focus ring, the user's own trades | 10.7 / 9.9 / 9.3 |
| zone fills | bull / bear / amber at 10-14% alpha | order blocks, FVGs, liquidity bands on charts | n/a |

All pass AA. Red is the weakest (5.0 on inputs), so red text is never smaller than 12px.

Glow (effects on only): `text-shadow: 0 0 6px currentColor` at 35% on key numbers (price, R, P&L), never on body text.

## Type

- JetBrains Mono everywhere (400 / 500 / 700 from Google Fonts), fallback `ui-monospace, SFMono-Regular, Menlo, monospace`.
- `font-variant-numeric: tabular-nums slashed-zero` on all numbers; numbers right-aligned in tables.
- Sizes: 11px labels (uppercase, letter-spacing .08em), 13px body, 15px panel figures, 28-32px headline price. iPhone body 14px
  (minimum 16px in inputs so iOS doesn't zoom).

## Components

- **Panel**: `--surface`, 1px `--border`, radius 2px, title bar `> setups --live` (prompt in `--bull`, command in `--text`), right side
  holds status tags and a collapse `[−]` button. Collapsed state remembered per panel.
- **Status tag**: `[LONG ▲]` `[SHORT ▼]` `[WAIT]` `[WATCH]` `[AVOID]` `[ARMED]` `[TRIGGERED]` `[EXPIRED]` `[LATE]` `[PAPER ONLY]`
  `[TRIAL]` `[UNTESTED]` `[STALE]` `[INVALIDATED]`. Brackets are real text (copyable, read by screen readers). The words come from the
  data the cards already carry. There is no `[APPROVED]`: VALIDATION.md says nothing is approved, so a proven setup would show
  `[PROVEN]`, which today never appears.
- **ASCII bar**: `[██████░░░░] 60%`: text characters, width fixed in ch, colour by state (green under 50%, amber 50-80%, red over),
  always with the number.
- **Quote row**: `TICKER  LAST  ▲+0.42%  VOL 1.3x  [WAIT]`; a tick changes the cell's background for 400 ms (green up / red down,
  arrow included), skipped with effects off.
- **Level row**: `ENTRY 26,718.36  STOP 26,656.08 (−62.3 pts)  T1 26,842.9 (+1.0R)`, stop in red with `−`, targets in green with `+`.
- **Buttons**: square 1px outline, `[ Analyze ]` style label, 44px tall on touch; primary = green outline + green text; focus ring
  `--info` 2px.
- **Command bar** (Ctrl/Cmd+K, or tapping the prompt on iPhone): `> _` input, commands map to the EXISTING buttons and search:
  `US100 15m` (analyze + timeframe), `scan`, `setups`, `journal`, `risk`, `alerts`, `strategies`, `edge`, `library`, `filings`,
  `invest` / `trade`, `effects on|off`, `help`. It only clicks what is already on the page.
- **Help overlay** `[?]`: keyboard shortcuts: `/` search, `Ctrl/Cmd+K` commands, `g s` scan, `g j` journal, `g r` risk, `1-5`
  timeframe tabs, `Esc` close view, `?` help.
- **System log panel**: timestamped lines from data the page already loads (see "Truth" below), newest at the bottom, max 200 lines.
- **Boot sequence**: once per session, ~1 s, any key or tap skips, off with effects off. Each line reports a real check:
  `data feed .... OK (delayed 13 min)` from `/api/status`, `setups ..... 3 found` from `/api/setuplist`; a failed call prints `FAIL`.
- **Scanlines**: one fixed `::after` overlay, `repeating-linear-gradient` 2px lines at 3% opacity, `pointer-events: none`.

## Charts (Lightweight Charts options only)

Background `--bg`; grid `--border` at 50%; candles up `#00ff66` / down `#ff3b3b` (hollow-up option for colour-blind users);
volume histogram underneath at 40% alpha; price lines for entry / stop / T1 / T2 with mono titles `ENTRY` `STOP −1R` `T1 +1R`;
order blocks / FVGs / liquidity drawn by the existing SMC overlay code as shaded zones in the zone fills, each with a text label.

## Layout

- **Desktop (≥1200px)**: full-width command centre, CSS grid with no outer max-width. Top: ticker tape, then status bar (sessions,
  clocks, market countdown), then command bar. Trade dashboard grid: chart (2 columns) | setup book; watchlist | risk monitor |
  catalysts; system log along the bottom. Panels collapse; resizing by drag is left out (JS weight, small gain).
- **Tablet / small Mac (768-1199px)**: two columns, chart full width.
- **iPhone (<768px)**: one column with a sticky bottom tab bar `Setups / Chart / Risk / Journal / Log` (swipe between them with CSS
  scroll-snap, no library); the AI composer moves into a tab-bar button so it no longer covers content. Search row becomes the
  command prompt plus a horizontally scrolling chip row.

## Motion

- New alert: 150 ms fade + 4px rise, then one 1.2 s border pulse (`box-shadow`), no loop.
- Typing effect: headline prompt only (characters revealed with `steps()`), and the blinking block cursor `▌` (1 s step blink).
- Ticker tape: one CSS `transform` marquee (60 s loop), paused on hover and when the tab is hidden; static strip with effects off.
- `prefers-reduced-motion: reduce` ⇒ all of the above off, same as the Effects switch.

## What needs data the page doesn't load yet (needs your call; not "visual only")

| Element in the brief | Today | Proposal |
|---|---|---|
| Ticker tape (NDX, NQ, watchlist, VIX, DXY, crude) | No multi-quote endpoint. `context.py` already has VIX / DXY / QQQ / SPY (cached 5 min) inside packs | A small cached `/api/tape` reading the same cache; refreshed every 60 s; shows "delayed" honestly. Render's 512 MB rule: quotes only, no history |
| Watchlist "volume vs avg", "setup status" | Not loaded together | Reuse `/api/setuplist` (status per market) + the tape endpoint |
| Session high/low levels in the status bar | Asia/London levels exist in `agents/evidence.py` | Show for the open market only, from its pack |
| Exposure by sector | `riskboard` has CFD markets' correlation, not sectors | Show exposure by market group from tracked trades; no sector data invented |
| Equity curve | Journal stats exist; no curve series | Draw from the journal's settled R list (client side) |
| Live system log | No event stream | Lines built from real timestamps the page already fetches: last scan time and count, setups new since last poll, news items, data freshness, alerts sent. No fake scanning lines |
| Price flash on tick | Prices update by polling (live.js) | Flash on poll changes only |

These are the only non-visual pieces. Everything else is CSS and markup.

## Commit plan (after your OK)

1. Tokens + type + base components (`styles.css`), no layout change; effects switch.
2. Top bar → status bar + command bar + help overlay (JS: command map, shortcuts).
3. Trade dashboard grid + panels; chart options; Decision Card as terminal block.
4. Scan / setup list / setup book; Strategies, Edge, Library, Filings, Setups views.
5. Journal (tables, stats, equity curve).
6. iPhone tab bar + composer move.
7. Boot sequence + system log; ticker tape + `/api/tape` (only if approved).
Each commit: tests, then a browser check of every view at 1440px and 390px, screenshots attached.
