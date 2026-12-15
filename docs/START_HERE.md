# Start here

The front page of the project: what the system is, where each kind of fact lives, and where things stand.
**Something broke?** Open `docs/RUNBOOKS.md`.

## What this is

A research system that looks for a long-only, unlevered SPY strategy with more total return than buy-and-hold after
costs, out of sample. A planner (an AI) proposes a design, a coder (an AI) builds it, and a fixed judge runs and scores
it. Nicolas approves every step. The agents never see results: the planner gets grades in words, the coder only learns
whether a job ran. This repository is public and the coder reads it, so **no result of an agent-era run and no secret
is ever written here**.

## Who does what

| Who | Account | Machine | Does |
|---|---|---|---|
| Nicolas | `nico` | nicodesktop (Windows), so-vm (Linux) | approves plans, merges, deploys, queues, reads results |
| The judge | `so_runner` | so-vm | runs every job, alone writes results |
| Planner | `so_planner` | so-vm | writes plans from a brief without numbers |
| Coder | `so_agent` | so-vm | builds an approved plan, opens pull requests |
| Claude chat | none | claude.ai project | plans and reviews the environment work with Nicolas |
| Cursor | `nico` | nicodesktop | environment code only, on `cursor/*` branches |

One cycle: plan, approval, coder's pull request, merge, deploy, queue, run, e-mail, refreshed brief. The rules are in
`AGENTS.md`, the hand-offs in `docs/agents/MAP.md`, the commands in `vm/README.md`.

## Where each kind of fact lives

| Fact | Where |
|---|---|
| What is deployed, what is running, what is wrong | `python3 -I vm/so_status.py` on so-vm. Never copied into a document |
| What broke and how to fix it; which judge scored what | `docs/RUNBOOKS.md` |
| What is done and what comes next | the state block below, then `docs/AGENTIC_ROADMAP.md` |
| The research rules: pass, lower tier, holdout, end of stage 1 | `docs/STAGE1_RESEARCH_PLAN.md` section 1.1 |
| How the judge works | `docs/RUNNER_DESIGN.md` |
| Data sources; refreshing the data | `docs/DATA_SOURCES.md`; `pipeline/README.md` |
| so-vm: files, accounts, operations | `vm/README.md` |
| Records: holdout windows, family budget, models | `records/README.md` |
| Trial log, reports, run index | so-vm only, `/srv/so/data/store04_experiments` (saved nightly to the NAS) |
| Plans for the work, decisions, hand-offs (`claude/...`) | the claude.ai project "Stock Overflow". The newest `HANDOFF_` is the state of the work |
| The machines themselves: VirtualBox, Tailscale, SSH keys | Nicolas's lab documents 42 (so-vm) and 23 (nicodesktop), outside this repository |
| "Gotcha #N" | lab document 90 |
| The ingest and the Windows-side scripts | the repository `stock_overflow_infra` |

## State

*Updated by hand at the end of every cycle and every audit. The deployed commit is not repeated here: it would be wrong
after the next merge.*

| | |
|---|---|
| As of | 2026-12-16 |
| Phase | **closed**: stage 1 ended on 2026-12-16 (`docs/STAGE1_RESEARCH_PLAN.md` section 9); the repository is archived read-only on GitHub after the closing pull request |
| Cycles closed | 4 (exp16, exp17, exp18, exp19); no cycle 5 |
| Next review point | none |
| Work in hand | none. Left undone on purpose: the closing note at the top of `docs/AGENTIC_ROADMAP.md` lists it |
| Next | none here: the work continues in a new repository (v2); so-vm and its accounts are reused there |
| Open decisions | none. The judge on so-vm is stopped (STOP set, `so-queue-runner.service` disabled); the holdout window stays sealed for v2 |

## Which documents are current

| Kind | Documents |
|---|---|
| Current: describe how it works now | this page, `docs/RUNBOOKS.md`, `AGENTS.md`, `docs/agents/*`, `vm/README.md`, `pipeline/README.md`, `records/README.md`, `experiments/README.md`, `docs/DATA_SOURCES.md` |
| Decision logs: in date order, the latest date wins | `docs/AGENTIC_ROADMAP.md`, `docs/AGENTIC_DESIGN.md`, `docs/RUNNER_DESIGN.md`, `docs/STAGE1_RESEARCH_PLAN.md` |
| Partly out of date, to be corrected | `README.md` (Setup, Commands and Status describe Windows in November), the queue part of `docs/RUNNER_DESIGN.md` |
| History | `docs/VIX_DATA_INVENTORY_2026-10-08.md` |
