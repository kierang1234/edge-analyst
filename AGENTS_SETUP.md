# The free AI agents: setup, step by step

Edge Analyst can ask free AI models to judge each setup before it's e-mailed to you. Everything here is free: no paid APIs, no paid
hosting, no card. The app never places trades; the agents only read and score.

- **Phase 1 (built): the strategy critic.** It runs inside the 15-minute GitHub Actions job that already sends your setup e-mails.
- Phase 2 (next): n8n notifications.
- Phase 3 (after that): a weekly Goose + Ollama report on your Mac.

It starts in **shadow mode**: every new setup is reviewed and logged, and your e-mails stay exactly as they are. The gate only goes live
when you switch shadow mode off, and you should do that only once the report shows the scores actually predict results.

---

## Phase 1: the critic

### What happens
1. Code builds an "evidence pack" for each new setup (`quantscreen/agents/evidence.py`):
   - entry, stop, targets and R after costs;
   - trend, structure, Stoch RSI and volume against its 20-bar average on the daily, 1h and 15m;
   - Asia and London highs and lows;
   - headlines, filings, events and the setup's record;
   - data freshness.

   The models never calculate a price or a level.
2. Three model requests (`quantscreen/agents/graph.py`, LangGraph):
   - the **critic** scores the setup 0–10 against `strategy_rules.md`;
   - the **devil's advocate** argues the case against it;
   - the **judge** gives the final score and verdict (TAKE / WAIT / SKIP).
3. Models are tried in this order: Groq's free tier, then OpenRouter's free models, then Ollama (only on your Mac). A bad answer gets
   one retry. At most 4 requests are made per setup. If nothing answers, the setup is marked "unreviewed".
4. The gate (in code): the final score must be at least 7 AND the R:R after costs at least 2.
5. Every review is saved to the `agent_reviews` table of your online journal (the free Neon database). After 21:00 UTC each review is
   settled from later 15-minute bars, using the same rules as the journal. `report` then shows whether high scores went with winners.

### Step 1: get a free Groq key (5 minutes)
1. Go to https://console.groq.com and sign up (Google sign-in is fine; no card).
2. In the left menu, click **API Keys**, then **Create API Key**. Name it `edge-analyst`.
3. Copy the key. It starts with `gsk_`. Keep the page open; you'll paste it in Step 3.

### Step 2 (optional backup): get a free OpenRouter key
1. Go to https://openrouter.ai, sign up, open **Keys**, and click **Create Key**.
2. Without credits, free models allow 50 requests a day. That's enough as a backup, not as the main model.

### Step 3: add the keys to GitHub (that's where the reviews run)
1. Open https://github.com/kierang1234/edge-analyst/settings/secrets/actions.
2. Click **New repository secret**:
   - Name `GROQ_API_KEY`, and paste the Groq key as the value. Click **Add secret**.
   - (Optional) Do the same with Name `OPENROUTER_API_KEY`.
3. Open the **Variables** tab on the same page, click **New repository variable**, and add:
   - `AGENTS_ENABLED` = `1`
   - `AGENTS_SHADOW` = `1`

That's all. The next 15-minute scan (weekdays) reviews up to 6 new setups a run.

Render needs nothing: the reviews run in GitHub Actions, not on the website.

### Step 4: try it on your Mac first (optional)
In Terminal, in the `edge-analyst` folder:

```bash
.venv/bin/python -m quantscreen.agents test --fake
```

This runs the whole pipeline on a made-up setup with a fake model. Nothing is sent or saved.

To use real models on your Mac, add `GROQ_API_KEY=...` to your `.env` file (it's gitignored), then:

```bash
.venv/bin/python -m quantscreen.agents models
```

That lists the order the models will be tried in, and Groq's model ids. Then run:

```bash
.venv/bin/python -m quantscreen.agents test
```

That's a real review of the made-up setup. Nothing is sent or saved.

Ollama (local, free) is used automatically when it's running. For a 24 GB M4 Mac:

```bash
ollama pull qwen3:14b
```

### Step 5: read the results
```bash
.venv/bin/python -m quantscreen.agents report
```

It shows trades by verdict and by score band, what the gate would have passed or held back, and the rank correlation between score and
result. Under 30 filled trades it says **too few to judge**. If the 95% interval includes zero, it says plainly that the scores
**do not predict results**.

The Mac can't reach the online database (port 5432 is blocked on your network), so run `report` in GitHub Actions or ask me to.

Recording your own real result on a setup you took:

```bash
.venv/bin/python -m quantscreen.agents outcome "<setup key>" 1.4
```

### Step 6: turn the gate on (only when the report earns it)
Set the GitHub variable `AGENTS_SHADOW` to `0`. From then on:
- setups that fail the gate are held back;
- cards show the AI line (score, verdict, summary, red flags);
- setups no model could review still go out, marked "unreviewed".

The gate never adds an alert. It only removes some from what the setup list already sends.

To change the thresholds, set the GitHub variables `AGENTS_MIN_SCORE` and `AGENTS_MIN_RR`.

To turn the agents off, set `AGENTS_ENABLED` to `0`. Your e-mails then work exactly as before.

### Editing your rules
Edit `strategy_rules.md` in any text editor and commit it. The critic reads the new version on the next run. Keep it short: free
models have small context windows.

---

## Honest limits (phase 1)
- **Rate limits.**
  - Each setup takes 3 requests (4 at most), up to 6 setups every 15 minutes.
  - On a busy day that's roughly 100–200 requests, which should fit Groq's free daily allowance. Check the current numbers at
    console.groq.com/settings/limits (Groq's docs block automated reading, so I couldn't confirm them).
  - OpenRouter's free tier is 50 requests a day without credits, so it's a backup only.
- **Model quality.**
  - Free models make reasoning mistakes. In testing, a local 7B model flagged "data is fresh" as a red flag.
  - A 70B model on Groq is better, but still an opinion.
  - Scores are not probabilities, and they're untested until `report` says otherwise.
- **What the scores can't do.** Every intraday ICT model tested in this app lost money after costs. A critic can filter setups; it
  can't make a losing rule profitable. The report is the only judge.
- **Your Mac.** Phase 1 runs in GitHub Actions, so it doesn't need your Mac on. Ollama is used only on the Mac.
