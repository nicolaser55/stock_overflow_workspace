# Stock Overflow: research workspace

**New here, or back after a while? `docs/START_HERE.md`. Something broke? `docs/RUNBOOKS.md`.**

Can a long-only, unlevered strategy on **SPY** (1-minute IBKR bars, 2005 onward) beat **buy-and-hold's return**
after realistic costs, out of sample? Returns are total returns on both sides (roadmap R4b, 2026-11-09): SPY dividends
are credited at the ex-date open and cash earns the 3-month T-bill rate, for the strategy, buy-and-hold and every
baseline. The verdict passes only a strategy whose total return is strictly above buy-and-hold's (2026-11-14); whether it
reaches 90% of buy-and-hold with a better Sharpe ratio or drawdown is reported beside it, never as a pass. Every
experiment is a design on one shared point-in-time runner: the runner shows
a design only what was knowable at each decision, scores its candidates, selects with prior data only, compares with
baselines, checks for look-ahead, and writes a report. Failed experiments are results. What a result can and cannot
show, the lower tier "candidate for a small live test", the holdout rule and the end of stage 1 are decided in
`docs/STAGE1_RESEARCH_PLAN.md` section 1.1 (2026-11-17).

## Layout

```
so/                  shared library
  runner/            the point-in-time runner: views, engines, minute mode, candidates, selection, baselines,
                     look-ahead check, verdict, report, holdout evaluation (docs/RUNNER_DESIGN.md)
  core/              data loading and guards (holdout, point-in-time registry), execution and costs, trial log
  features/          indicators, snapshots, barrier labels, daily and VIX features, design helpers
pipeline/            shared data notebooks, steps 00-07 (pipeline/README.md)
experiments/         one folder per experiment: PROTOCOL.md, config.py, design.py (experiments/README.md)
scripts/             command-line tools (below)
tests/               plain-assert suites on synthetic data
docs/                RESULTS_LOG.md (one row per run), RUNNER_DESIGN.md, DATA_SOURCES.md, VIX_DATA_INVENTORY
records/             versioned CSV records: holdout window registry, bad-tick corrections (the ledger is under SO_HOLDOUT_PATH)
protected_paths.txt  files only Nicolas changes (scripts/check_protected_paths.py)
AGENTS.md            instructions for agents (CLAUDE.md imports it for Claude Code; docs/agents/ holds their map, file
                     formats, component catalog and lessons); .cursor/rules/ holds the research-integrity and code rules
```

## Setup (once per machine)

Python 3.12, one venv `venv-main` from both requirements files, the workspace installed in editable mode:

```
python setup_venv.py --name venv-main --requirements venv_main_requirements.txt venv_market_requirements.txt --kernel
```

`requirements/venv_main_lock.txt` is `pip freeze` of that venv. A development run refuses to start when an installed
version differs from the lock (`scripts/check_environment.py`). Only Nicolas changes packages, then writes a new lock.
On Linux (so-vm) the lock is `requirements/venv_main_lock_linux.txt`, installed with the hashes in
`requirements/venv_main_hashes_linux.txt` (`vm/setup_vm.sh`); all three files are part of the judge hash.

Environment variables: `SO_DATA_PATH` (the data root, required). Nicolas only: `SO_QUARANTINE_PATH`,
`SO_HOLDOUT_PATH`, `SO_HOLDOUT_EVALUATION_TOKEN` (holdout). Optional, for queue emails: `SO_SMTP_HOST`,
`SO_SMTP_PORT`, `SO_SMTP_USER`, `SO_SMTP_PASSWORD`, `SO_EMAIL_TO`.

## Commands (from the workspace root, with `venv-main\Scripts\python.exe`)

| Task | Command |
|---|---|
| Fast tests (after an edit, a few minutes) | `tests\run_all_tests.py --fast` |
| Full tests (before a merge) | `tests\run_all_tests.py` |
| Readiness of an experiment folder before a review or a queue (so_agent, nico) | `scripts\check_experiment_ready.py experiments\<exp> [--draft] [--reviewed <commit>]` |
| Merge a pull request and bring the clone to its merge commit (nico) | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\nico_merge.ps1 -Pr <n>` |
| Deploy main to the judge on so-vm (nico on so-vm; STOP set, no job running) | `python3 -I vm/so_deploy.py --expect-commit <merge commit>`, then `rm /srv/so/data/control/STOP` |
| Queue a run at the deployed commit (nico on so-vm) | `python3 -I vm/so_queue.py --experiment <exp> --note "<why>"` |
| Queue a run at the current (pushed, clean) commit (low level; the wrapper above checks the commit) | `scripts\run_queue.py add experiments\<exp> --note "<why>"` |
| Queue state / retry a failed job | `scripts\run_queue.py status`, `scripts\run_queue.py retry <job id>` |
| Run the queue (so_runner on so-vm; the service `so-queue-runner.service`) | `scripts/run_queue.py watch` (or `run` for one pass) |
| Reset the development records, keeping the count of designs tried (Nicolas, development phase only) | `scripts\reset_records.py --backup-folder <folder> [--confirm]` |
| One development run by hand (so_runner, or Nicolas) | `scripts\run_development.py experiments\<exp> --note "<why>"` |
| Set up so-vm: accounts, folders, egress, runner service (Nicolas, on so-vm) | `sudo bash vm/setup_vm.sh …` (STOP set and the runner stopped first on a rerun; `vm/README.md`); the VM's NAS backup: `vm/backup/install_backup.sh` |
| Protected files changed by a branch | `scripts\check_protected_paths.py --base main` |
| Modules protected code imports but the list misses | `scripts\check_protected_paths.py --closure` |
| Refresh the development view after a download (Nicolas; runbook in `pipeline/README.md`) | `scripts\refresh_development_view.py` |
| Register the holdout window (Nicolas; sliding is in `pipeline/README.md`) | `scripts\holdout_window.py` |
| Evaluate a frozen design on the holdout (Nicolas) | `scripts\holdout_evaluate.py --design experiments\<exp> --token-file <file>` |

Nicolas adds jobs (`vm/so_queue.py`; the coder `so_agent` cannot reach `queue/pending/`, decided 2026-11-18); the runner
account (`so_runner`) runs each job at its commit in a temporary worktree and alone writes results. A run writes `store04_experiments/runs/<run id>/` (report.md, report.json, lookahead.json,
manifest.json, and per candidate the decisions and scores; the large pickles are deleted once the manifest exists),
appends its rows to the trial log (`store04_experiments/trial_log.csv`), and the queue appends one row per attempt to
`store04_experiments/run_index.csv`. Since 2026-12-06 agent-era runs get no row in `docs/RESULTS_LOG.md` (do not run
`scripts/append_results_log.py` for them; audit M6-04).
Agents see only `store04_experiments/visible/`: a grade per run (`grades/`, no numbers), a technical status per job
(`status/`, numbers scrubbed) and `state.json` (identifiers only); roadmap R4.
A run refuses uncommitted changes in `so/` or its experiment folder, and a version that breaks pre-registration.

## Data folders (under `SO_DATA_PATH`)

| Folder | Content | Written by |
|---|---|---|
| `store01_rawzone/` | raw IBKR SPY minute bars (bad ticks corrected once, `records/bad_tick_corrections.csv`) and the VIX family | downloads; never edited |
| `store02_workzone/`, `store03_goldzone/` | pipeline caches: TSIND, TSSEG, TSCTX, TSBAR (barrier labels), TSDAY | pipeline notebooks |
| `store04_experiments/` | `runs/`, `trial_log.csv` (append-only), `run_index.csv` (append-only), `queue/`, `checks/`, `visible/` (`state.json`, `grades/`, `status/`) | so_runner (agents only read `visible/`; Nicolas adds jobs to `queue/pending/`) |

The development view stops before the registered holdout window (embargo included). A design reads data only through
the point-in-time layer (`so.core.point_in_time`, `docs/DATA_SOURCES.md`).

## Status

The nine experiments (exp01-exp07, exp12, exp13) were rerun as the final stage-1 baseline on 2026-11-13/14 (judge
`12142ab`, frozen V reference over 80 designs, N = 260 with the pilot): all nine fail the verdict (`docs/RESULTS_LOG.md`,
`docs/STAGE1_RESEARCH_PLAN.md` section 2), and were rerun unchanged under R4e/R4f on 2026-11-15 as the reference
baseline. The first hand-designed experiment, exp14 (idea I1), ran on 2026-11-16 and failed. Next: the fixes the
2026-11-17 review listed before the second experiment and the lower-tier rule (roadmap), then the remaining
hand-designed experiments, then the agents. Stage 1's stop rule: `docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 7 (amended
2026-12-08). The verdict's label is `pass` or `fail` since 2026-11-14 (earlier rows say "email-worthy" /
"not email-worthy"). The holdout window is registered and has not been evaluated; the development view stays frozen
while new data are downloaded.
