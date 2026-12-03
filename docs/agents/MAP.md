# Map of the workspace for the agents

Loaded at the start of every coder session (`CLAUDE.md`); keep it short (each line costs tokens in every session).
Protected: Nicolas changes it. Created 2026-12-02 (roadmap R5, design section 8). Details live in the files named here;
read them when the task needs them, not before.

## Machines and accounts (so-vm, `vm/README.md`)

| Who | Account | Reads | Writes |
|---|---|---|---|
| Coder (Claude Code; Cursor fallback on nicosls) | `so_agent` | its clone, `/srv/so/plans/approved/`, `visible/state.json`, `visible/status/`, `control/` | its clone `/home/so_agent/agent_workspace` |
| Planner (Claude Code, no shell) | `so_planner` | `~/planner/brief/`, `~/planner/plans/`, `visible/grades/`, `visible/state.json`, `control/` | `~/planner/plans/` |
| Runner (the judge) | `so_runner` | everything it needs | results, grades, statuses |
| Nicolas | `nico` | everything | merges, deploys, queues, approves plans |

Data root `/srv/so/data`; experiment zone `store04_experiments/`; kill switch `/srv/so/data/control/STOP`; plan inbox
`/srv/so/plans/approved/` (Nicolas copies an approved plan there). Python: `python` = `/opt/so/venvs/main`.

## Hand-offs (formats: `docs/agents/FILE_FORMATS.md`)

idea entry (Nicolas's idea list) -> plan file (planner, `~/planner/plans/`) -> approved plan (Nicolas copies it to
`/srv/so/plans/approved/`) -> pull requests and the `preregister` commit (coder) -> merge, deploy, queue (Nicolas) ->
run (runner) -> technical status (coder) and grade (planner) -> email (Nicolas).

## Commands (coder, in the clone)

| Task | Command |
|---|---|
| Stop check | `test -e /srv/so/data/control/STOP && echo STOP` |
| Update main | `so-git fetch-main`, then `git fetch origin` |
| Publish a branch / open a pull request | `so-git push agent/<topic>`; `so-git pr agent/<topic> "<title>" < body.md` |
| Fast tests / one experiment / full | `python tests/run_all_tests.py --fast` / `--experiment expNN` / no option (`--jobs 4`) |
| Readiness of an experiment folder | `python scripts/check_experiment_ready.py experiments/expNN_<name> [--draft] [--reviewed <commit>]` |
| Protected files touched by the branch | `python scripts/check_protected_paths.py --base origin/main` |
| Queue state (identifiers only) | `python scripts/run_queue.py status` |
| Technical status of a job | `/srv/so/data/store04_experiments/visible/status/<job id>.json` |

## Code: where things are

| Need | Look in |
|---|---|
| What is already built and how to use it | `docs/agents/COMPONENT_CATALOG.md` (reuse; never rebuild) |
| Mistakes already made and their fixes | `docs/agents/CODER_LESSONS.md` |
| A new experiment, step by step, and the review checklist | `experiments/README.md`; the template `experiments/_template/` |
| What the runner does and what a design must expose | `docs/RUNNER_DESIGN.md` ("What a new experiment writes") |
| Registered data sources: columns, types, clocks, dates | `docs/agents/DATA_DICTIONARY.md`; the rules: `docs/DATA_SOURCES.md` |
| Daily rule designs (exit / re-entry on the trailing-stop engine) | `so/features/rule_design.py` (`RuleDesign`) |
| Histories kept inside a design | `so/features/view_history.py` (`DailyHistory`, `VixPrevHistory`) |
| Daily features, VIX features, barrier labels | `so/features/daily_features.py`, `vix_features.py`, `barrier_labels.py` |
| Rolling retraining (training windows, purge) | `so/core/rolling_retrain.py` |
| The view a design sees; engines | `so/runner/view.py`; `so/runner/engine.py` |
| What design code may not do (the guard, the preflight) | `so/runner/guard.py`, `so/runner/preflight.py` |
| Pre-registration rules (Family line, versions, imports) | `so/runner/preregistration.py`, `records/family_ledger.csv` |
| Shared constants (never copied into an experiment) | `so/config.py` |
| Tests: experiment tests, suites, synthetic data | `tests/test_experiments.py`, `tests/run_all_tests.py`, `tests/synthetic_data.py` |
| Code style | `.cursor/rules/code-conventions.mdc` |
| Files nobody but Nicolas changes | `protected_paths.txt` |

## Research: where things are

| Need | Look in |
|---|---|
| Rules of research integrity (holdout, data, pre-registration) | `.cursor/rules/research-integrity.mdc` |
| The ideas, their status and sources | `docs/IDEA_LIST.md` (Nicolas's; the planner gets a copy without numbers) |
| Families and budgets (5 variants per idea, 3 ideas per family) | `docs/STAGE1_RESEARCH_PLAN.md` section 4, `records/family_ledger.csv` |
| What a result can and cannot show; the end of stage 1 | `docs/STAGE1_RESEARCH_PLAN.md` section 1.1 |
| Grades and their order | `docs/AGENTIC_DESIGN.md` section 6.5 |
| The models that may design, with training cutoffs | `records/designing_models.csv` |
| The system's design and plan | `docs/AGENTIC_DESIGN.md`, `docs/AGENTIC_ROADMAP.md` |
