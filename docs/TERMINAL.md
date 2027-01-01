# `edge`: the research desk in your terminal

Set up the way TradingAgents 1.0.1's terminal works (Tauric Research, Apache-2.0), on Edge Analyst's own agents and free data.
Research and paper trading only: it has no tool that places, changes or cancels an order.

Type `edge` in Terminal, then ask a question. It answers with the free model on this Mac (the Ollama app must be open).

| Key | Does |
|---|---|
| Enter | send (a question sent while one runs waits its turn) |
| Alt+Enter, Ctrl+J, or `\` then Enter | a new line |
| Up, Down, Ctrl+R | earlier questions |
| Shift+Tab | auto mode or plan mode (plan: it shows what it will research and waits for your yes) |
| Esc, Ctrl+C | stop the running question |

Commands: `/help` `/status` `/new` `/resume` `/model` `/login` `/agents` `/skills` `/export` `/copy` `/changelog` `/exit`.

From the shell: `edge "question"`, `edge -p "question" [--json]` (one answer, then leaves), `edge --continue`, `edge --resume ID`,
`edge sessions`, `edge sessions delete ID`, `edge --plan`, `edge --model NAME`.

## What keeps the answers honest (in code, not only in the prompt)
- Every figure carries a source number. An answer that cites no data is sent back once; if it still cites none, it is marked.
- A figure no recorded result shows is listed under the answer. An agent's own report doesn't count as a source.
- In plan mode no data tool can be called.

The check finds numbers that appear nowhere in the results. It can't tell when a right number is given the wrong meaning: read the sources.

## Your own agents and skills
`~/.edge-analyst/agents/<name>.md` and `~/.edge-analyst/skills/<name>/SKILL.md`: settings between `---` lines (name, description, tools for
an agent), then the instructions, as in `app/desk_specs/`. One with a built-in's name replaces it.

## Different from TradingAgents
No Tauric account, data or sync; no web search on the free model; the answer appears when it is finished, not word by word; agents take turns
on the free model (one model in memory). Claude is offered by `/model` after `/login` with your own paid Anthropic key.

Sessions, history and a saved key stay in `~/.edge-analyst` on this Mac (readable only by you), outside this public repository.

## The same desk in the app

On the website or the installed app, press **Desk** and ask. It is free: your Mac answers with the same engine, so the Mac must be on and awake with Ollama open.
If it is asleep, the question is kept for 12 hours. The device needs your alert code (Alerts button). Conversations asked in the app also appear under `/resume` here.
