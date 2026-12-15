# Experiments

One folder per experiment, all on the point-in-time runner (`so.runner`, `docs/RUNNER_DESIGN.md`):

```
experiments/expNN_<name>/
├── PROTOCOL.md     question, rules, candidates, selection, stopping rule; committed before the first run
├── config.py       EXPERIMENT_NAME, PROTOCOL_VERSION and every experiment constant
├── design.py       the design: candidates, declared sources, engine, decide(view) (daily) or signal(rows, model) (minute)
└── <helpers>.py    experiment-only code the design imports (e.g. a model)
```

A design does not copy replay, selection, baseline, look-ahead or report code; the runner does all of that.
Shared design helpers: `so.features.view_history` (`DailyHistory`, `VixPrevHistory`) and `so.features.rule_design`
(`RuleDesign`, exit / re-entry rules on the trailing-stop engine); every component with its contract, tests and users,
and the frozen files: `docs/agents/COMPONENT_CATALOG.md`.

## Registry

Results: `docs/RESULTS_LOG.md` (one row per run). All rows below are protocol 1.0 of the fresh log (2026-10-22).

| Experiment | Question | Mode, engine |
|---|---|---|
| `exp01_minute_entry` | Minute entries with a model-chosen take-profit distance (LightGBM per distance, expected-return policy, weekly refit, 3-10 year windows) | minute, barrier |
| `exp02_stop_reentry` | Invested by default; volatility trailing stop; re-entry when a weekly logistic model says so | daily, trailing-stop engine |
| `exp03_ath_exit` | Sell near the all-time high; buy back after a delay or a dip | daily, trailing-stop engine |
| `exp04_trend_exit` | Exit below the 200-session average with a buffer or confirmation | daily, trailing-stop engine |
| `exp05_vol_scaled_exposure` | Hold a volatility-scaled fraction of the account in SPY | daily, fractional |
| `exp06_capped_regret_reentry` | Trend or near-ATH exit, buy-stop or recovery re-entry with a cooling-off | daily, trailing-stop engine |
| `exp07_warning_lights_exit` | Exit when at least k of 5 warning lights are on | daily, trailing-stop engine |
| `exp12_vix_fear_reentry` | Exits and re-entries modified by VIX fear and term structure (previous-session values) | daily, trailing-stop engine |
| `exp13_e1m1_robustness` | exp12's E1M1 rule alone. Derived from: exp12 candidate E1M1, chosen after exp12's results on the same development data were seen (audit B5); not an independent test | daily, trailing-stop engine |
| `exp14_last_half_hour_exit` | Sell before the last half-hour when the first half-hour or the rest of the day is below −x; buy back at 15:59. Run 2026-11-16: fail (gain disappears after costs) | daily, fractional, one intraday call at 15:30 |
| `exp15_pre_tom_exit` | Out of SPY on the pre-turn-of-month selling days (T-8..T-4 or T-5..T-4, fixed or shifted per settlement era), invested otherwise. Run 2026-11-18: fail (behind buy-and-hold even at zero slippage; random timing at the median) | daily, fractional, 0/1 weights |
| `exp16_near_52w_high` | Invested by default; checked once a month, out of SPY only when the close is far below its 52-week high (10, 15 or 20 percent) while that high is also near the highest close in the data (control: no condition on the latter) | daily, fractional, 0/1 weights |
| `exp17_index_reversal` | Invested by default; out of SPY for one or three sessions after an up streak of four sessions or a sharp four-session rise (R1, short-term index reversal) | daily, fractional, 0/1 weights |
| `exp18_season_opener_exit` | Invested by default; out for the two non-opener months of a quarter (Feb-Mar, May-Jun, Aug-Sep, Nov-Dec) when the sum of the last four season-opener months' (Jan, Apr, Jul, Oct) price returns, or the last one alone, is below a fixed threshold | daily, fractional, 0/1 weights |
| `exp19_yield_curve_screen` | Invested by default; checked once a month, out of SPY for the next month when the 10-year Treasury yield minus the 3-month bill rate is below a fixed screen (-0.83, -0.17 or 0.55 percentage points; Resnick and Shoesmith 2002) | daily, fractional, 0/1 weights |

## Adding an experiment

1. Copy `_template/` to `expNN_<name>/` (next free number). The folder name must equal `EXPERIMENT_NAME`.
2. Write `PROTOCOL.md` from the template before looking at any result: question, success criteria, data and sources,
   rules, the complete candidate list, selection rule, baselines, stopping rule, limitations, trial budget, the
   "Derived from:" line, the "Family:" line (`Family: C, idea C1, variant 1 of 5`; a variant is a protocol version,
   at most 5 per idea), the "Designed by:" line (every model that shaped the rules with its training cutoff, from
   `records/designing_models.csv`; roadmap R5 decision 5, 2026-12-02) and the "Plan:" line (`Plan: <file> sha256 <64 hex>`
   or `Plan: none`; M11-01, 2026-12-10), about 3-5 candidates, the prediction line
   of section 1 (expected direction, the part of the verdict most likely to fail), the plan's `Purpose:` line, and the
   `Scored span:` and `Power:` lines of section 5 (`docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 10: a rule design
   sets `FOLD_TRAIN_WINDOW_YEARS` to the smallest value its warm-up allows, the template's 1). A required section may be a heading at any level
   (`## 3.1 Data sources` or `### 3.1 Data sources`; since B9 part 2a, 2026-12-01). The first run of a new version is
   refused unless these sections and lines exist, the last commit of the folder is a `preregister` commit, the design
   imports nothing from another experiment's folder, and `records/family_ledger.csv` holds the version's row, equal to
   the "Family:" line (the idea's next variant, at most 5; at most 3 ideas per family); a changed folder may not rerun an
   already-run version; at most three versions per family, whatever the experiment name
   (`so/runner/preregistration.py`).
3. Fill `config.py` (`EXPERIMENT_NAME`, `PROTOCOL_VERSION = "1.0"`, every constant; shared constants are read from
   `so.config`, never copied).
4. Write `design.py`. Declare every source in `DATA_SOURCE_LIST` (registered in `so.core.point_in_time`).
5. Tests and the registry line first, in their own pull request: tests (synthetic data: rule mechanics, no look-ahead
   of new features, the design on a short runner loop) in `tests/test_experiments.py` or a new suite listed in
   `tests/run_all_tests.py` (named `test_expNN_*`, the design added to `DESIGN_LIST`). The family-ledger row
   (`records/family_ledger.csv`, which the runner checks, and the table of `docs/STAGE1_RESEARCH_PLAN.md` section 4) and
   the idea's status come earlier, in Nicolas's selection pull request,
   before the agent starts (protected files never go in the agent's pull requests). The agent opens the pull request
   as `nicolaser55-agent` (`so-git push agent/<name>`, then `so-git pr agent/<name> "<title>" < body.md`); Nicolas runs
   `tests/run_all_tests.py --experiment expNN` **as so_agent, in the coder's clone, never as nico** (code an agent wrote
   must not run with nico's rights; audit M10-03, 2026-12-08; the commands are in `vm/README.md`), approves and merges it (`scripts\nico_merge.ps1 -Pr <n>` on Windows)
   and deploys (on so-vm, STOP set:
   `python3 -I vm/so_deploy.py --expect-commit <merge commit>`): a queued
   job may change nothing outside `experiments/`, and a job based on `main` commits that are not deployed is rejected.
   The design folder may sit in the same pull request, or follow in step 6.
6. One commit that touches only `experiments/` (the experiment folder, and its row in the registry above), with a
   subject starting `preregister expNN` (merge commits keep it; a squash merge would rename it, so main allows merge
   commits only). After that commit, `python scripts/check_experiment_ready.py experiments/expNN_<name>` must end with
   no FAIL (the checklist below). Push it. Nicolas merges it (`scripts\nico_merge.ps1 -Pr <n>`), deploys
   (`vm/so_deploy.py --expect-commit <merge commit>` on so-vm), and queues with the wrapper, which refuses unless his clone,
   `origin/main` and the deployed commit agree and the readiness check passes with the trial log:
   `python3 -I vm/so_queue.py --experiment expNN_<name> --note "<why>"` (on so-vm).
7. Read the result: the email (verdict `pass` or `fail`, failed parts, grade), `store04_experiments/runs/<run id>/report.md`
   (Nicolas and so_runner). Agent-era runs get no row in `docs/RESULTS_LOG.md` (decided 2026-12-06): do not run
   `scripts/append_results_log.py` for them. The
   coder reads only the technical status (`visible/status/<job id>.json`), the planner only the grade.
   What a result can and cannot show, the lower tier and the holdout rule: `docs/STAGE1_RESEARCH_PLAN.md` section 1.1.

An amendment after a run is a new `PROTOCOL_VERSION` of the same experiment in the same folder: raise the version, rename
every candidate (for example `v1.1|<name>`; a reused name would add nothing to N and is refused), add a change-log row
labelled `bug-fix` or `data-dependent`, update the variant number of the "Family:" line, then steps 5-7 again. A crash
before the first trial row is not a version: fix, note "pre-run fix: <what>" in the change log, commit with
`preregister` again and requeue.

## The checklist before each review (the agent, as so_agent; review 2026-11-17, B5 and B6)

Paste the output of each item into the review request. Run `so-git fetch-main` and then `git fetch origin` first (on
so-vm, as so_agent; Cursor on nicosls works in the same clone).

1. `python scripts/check_experiment_ready.py experiments/expNN_<name>` (add `--draft` while the protocol is still a draft:
   the DRAFT marker, the `preregister` commit and files outside `experiments/` are then PENDING or INFO). It calls the
   runner's own checks (preflight, protocol lint, folder name, versions, candidate names, the `preregister` subject,
   only `experiments/` changed since `origin/main`, `check_preregistration_dict`) and the "Designed by:" line. Lines
   marked SKIPPED need the trial log, which so_agent cannot read: they are not passed, and Nicolas's queue wrapper runs
   them. No FAIL line may remain.
2. The candidate table of `PROTOCOL.md` against the HAND line `candidates`: the same names, in the same order, about 3-5.
3. The "Family:" line against the HAND line of section 4: the idea is eligible in that family, and the variant is the
   next free one for the idea (versions already used, across experiments).
4. No DRAFT left in `PROTOCOL.md` (for the `preregister` commit).
5. `python tests/run_all_tests.py --experiment expNN` (the fast set plus the experiment's own tests, its candidates on the
   runner and the look-ahead check; add `--jobs 4` to run suites in parallel).
6. The pull request's "Lessons" section: the entries it adds to `docs/agents/COMPONENT_CATALOG.md` and
   `docs/agents/CODER_LESSONS.md` (format: `docs/agents/FILE_FORMATS.md`), or "none" (design section 8). The
   `preregister` commit touches only `experiments/`, so lessons learned there go in the next pull request.

Reviews (decided 2026-11-17): two Claude reviews per experiment, (1) the brief and the draft protocol, (2) the design,
the config and the tests. The third is not a review: after the `preregister` commit, the agent pastes
`python scripts/check_experiment_ready.py experiments/expNN_<name> --reviewed <commit of review 2>`, which adds
`git diff --stat <reviewed>..HEAD` and the folder's diff since that commit; it must show only the DRAFT marker removed
(and the change-log row's status).
