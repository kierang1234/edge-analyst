# The free AI agents: setup, step by step

Edge Analyst can ask free AI models to judge each setup before it's e-mailed to you. Everything here is free: no paid APIs, no paid
hosting, no card. The app never places trades; the agents only read and score.

- **Phase 1 (built): the strategy critic.** It runs inside the 15-minute GitHub Actions job that already sends your setup e-mails.
- **Phase 2 (built): n8n notifications.** It runs on your Mac and adds headlines and a push through ntfy to every alert.
- **Phase 3 (built): the weekly report.** Goose and a local Ollama model write it on your Mac every Saturday.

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

## Phase 2: n8n notifications (on your Mac)

### What happens
1. GitHub Actions sends the e-mail and the Web Push first, exactly as before.
2. Then it POSTs the same alerts to your n8n webhook (`quantscreen/agents/n8n.py`). This is one request with a 6-second limit. If your
   Mac is asleep, nothing breaks: you already have the e-mail and the push.
3. The n8n workflow (`n8n/edge-alerts.json`) does two things:
   - it reads the last 12 hours of headlines for the market from Yahoo Finance's free RSS feed (US100 → ^NDX, GOLD → GC=F, stocks by
     ticker);
   - it sends one ntfy push per setup: the plan, the headlines, the tracking code, and the AI review if the gate is live.
4. The webhook needs a secret header (`X-Edge-Secret`). Without it, n8n refuses the request, so a stranger who finds the URL can't
   send you pushes.

### Why n8n runs on your Mac, and the trade-off
- No free host runs n8n all the time without a card. Oracle's and Google's free tiers both ask for a card. Render's free plan sleeps
  and has no disk, so n8n would forget its workflow. n8n Cloud is paid.
- So n8n runs on your Mac. GitHub Actions reaches it through a **Cloudflare quick tunnel**: free, no account, and `cloudflared` is
  already installed.
- A quick tunnel gets a new address every time it starts. `scripts/n8n_start.sh` stores the new address in the GitHub secret
  `N8N_WEBHOOK_URL` each time it starts.
- The trade-off: pushes through n8n arrive only while your Mac is on and the script is running. E-mail and Web Push don't depend on it.
- Want a fixed address? A free ngrok account gives one static domain (`ngrok http --url=<your-domain> 5678`). A named Cloudflare
  tunnel needs a domain you own.

### A note on the n8n version
n8n now ships version 3 as a Docker image only. The npm package used here (2.50) gets security fixes only. It works, and it's free, and
it avoids installing Docker Desktop (several GB). If you'd rather use Docker, the workflow JSON imports the same way.

### Why n8n doesn't send the e-mail
The e-mail already goes out from GitHub Actions, so it works with the Mac off. n8n sending it as well would give you every e-mail twice.

### Step 1: get the ntfy app (free, no account)
- iPhone: install **ntfy** from the App Store.
- Mac: open https://ntfy.sh/app in Safari, then File > Add to Dock, or use the iPhone app on an Apple-silicon Mac.

### Step 2: one-time setup (Terminal, in the `edge-analyst` folder)
```bash
scripts/n8n_start.sh setup
```

This does three things:
- it makes an unguessable ntfy topic and a webhook secret, and saves both in your `.env` (gitignored);
- it imports the workflow and the secret into n8n;
- it copies the secret into GitHub as `N8N_WEBHOOK_SECRET` (using your existing `gh` login).

To see your topic name:

```bash
grep NTFY_TOPIC .env
```

In the ntfy app, tap **+** and subscribe to that exact topic. Anyone who knows the name could read your pushes, so don't share it.

### Step 3: start it
```bash
scripts/n8n_start.sh
```

It starts n8n on http://localhost:5678 and the tunnel, and updates `N8N_WEBHOOK_URL` in GitHub. Keep the Terminal window open, or
start it at login (Step 5). The first time you open http://localhost:5678, n8n asks you to create a local owner account; that
account stays on your Mac.

### Step 4: test it
In a second Terminal window:

```bash
scripts/n8n_start.sh test
```

This sends a made-up alert, marked TEST, to your workflow. Your phone should buzz within a few seconds. In n8n (Executions) you can
see each step.

### Step 5 (optional): start it at login
```bash
cp scripts/com.edgeanalyst.n8n.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.edgeanalyst.n8n.plist
```

To stop it:

```bash
launchctl unload ~/Library/LaunchAgents/com.edgeanalyst.n8n.plist
```

Logs go to `data/n8n.log`.

### Turning it off
Delete the GitHub secret `N8N_WEBHOOK_URL`. The e-mails and Web Push carry on unchanged.

---

## Phase 3: the weekly report (on your Mac)

### What happens
1. Code calculates the week's figures (`quantscreen/agents/weekly.py`). Your Mac can't reach the online database, so it reads them from
   the website (`/api/agents/weekly`). The figures are:
   - the virtual trades logged, filled and closed, and their R;
   - the best and worst strategies of the week;
   - the AI critic's reviews and its verdict on whether the scores predict results;
   - the research tracker and the +R leaders.

   Only the system's own plans are used, never your trades.
2. Goose (free, open source) runs the recipe `recipes/weekly_report.yaml` on a local model (`edge-weekly` = qwen3:14b with a 16k
   context). It writes five short sections in plain English. No tools, nothing sent anywhere: it all runs on your Mac.
3. A **numbers check** looks for every number in the write-up among the figures. Any it can't find is listed in bold as the model's
   mistake.
4. Under the write-up, code adds the figures as tables, so the report is right even when the model isn't.
5. The report is saved as `reports/weekly/<Friday's date>.md`, with the figures next to it as `<date>_evidence.json`. Both stay on your
   Mac (gitignored).

### Step 1: install (one time; already done on this Mac on 6 Dec 2026)
```bash
brew install block-goose-cli
```
```bash
ollama pull qwen3:14b
```
The script makes the `edge-weekly` model from `recipes/ollama/edge-weekly.Modelfile` the first time it runs.

### Step 2: run it
```bash
scripts/weekly_report.sh
```
It takes about 3–4 minutes on an M4. Then open the newest file in `reports/weekly/`. For the figures only, with no AI:

```bash
scripts/weekly_report.sh --no-ai
```

### Step 3 (optional): every Saturday at 12:30
```bash
cp scripts/com.edgeanalyst.weekly-report.plist ~/Library/LaunchAgents/
```
```bash
launchctl load ~/Library/LaunchAgents/com.edgeanalyst.weekly-report.plist
```
It needs the Mac awake at that time. If it's asleep, launchd runs the job when the Mac wakes. Log: `data/weekly_report.log`.

### What I saw when testing it (6 Dec 2026)
- **Run 1** used Ollama's default 4096-token window. The model ignored the layout and turned R into percentages ("172%"). The
  numbers check flagged 16 invented figures. That's why the `edge-weekly` model has a 16k window.
- **Run 2** followed the layout, and every number was in the figures. It still made two meaning mistakes: a drawdown in R written as
  "%", and a wrong gate status. The figures now carry their units in their names and a plain gate status.
- So read the write-up as a draft. The tables under it are the record.

---

## Honest limits (all three phases)
- **Nothing here finds an edge.** Every intraday model tested in this app lost money after costs. The agents describe, filter and
  summarise; they don't change that. `VALIDATION.md` and the forward tests are still the only judges, and the answer stays "no trade".
- **Free models make mistakes.** They make reasoning mistakes (phase 1) and meaning mistakes (phase 3), and they can ignore
  instructions. The code makes every number, checks the model's numbers, and falls back to "unreviewed" or "figures only". It can't
  check what a sentence means.
- **Free tiers can change.** Groq's limits couldn't be checked automatically. OpenRouter's free tier is 50 requests a day. Yahoo's RSS
  feed and ntfy.sh are free services with no promise. When one stops, the e-mails and Web Push carry on.
- **Your Mac is part of it.** Phase 2 (pushes) and phase 3 (the report) need it awake. Phase 1 doesn't. The quick tunnel's address
  changes on every restart.
- **The gate is shadow-only until the evidence says otherwise.** It needs 30+ filled trades before it says anything, and an interval
  above zero before it's worth switching on.
- **Small samples.** Most figures in the weekly report rest on a handful of trades a strategy. The report labels them, but it's easy to
  read a good week as a signal. It isn't.

## Honest limits in detail (phases 1 and 2)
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
- **Your Mac.** Phase 1 runs in GitHub Actions, so it doesn't need your Mac on. Ollama is used only on the Mac. Phase 2's n8n pushes need
  the Mac awake with `scripts/n8n_start.sh` running. A quick tunnel's address changes on every restart (the script updates GitHub), and
  an alert sent during a restart misses n8n, though never the e-mail or the Web Push.
- **ntfy.sh** is a free public service. Your topic name is the only thing protecting it, so keep it unguessable (the setup makes a random
  one). Messages are kept on ntfy's servers for about 12 hours.
- **Yahoo's RSS feed** is free and unofficial. If it changes, the push says "headlines unavailable" and still arrives.
