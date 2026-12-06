# exp16_near_52w_high: Protocol

*DRAFT. Version 1.0 (2026-12-06). Experiment name `exp16_near_52w_high`. Config: `experiments/exp16_near_52w_high/config.py` + `so/config.py`.
Agreed with Nicolas on 2026-12-06 (plan P-20261206-01, approved by its copy to `/srv/so/plans/approved/`), before any of this experiment's data was explored. After the first development
run, any rule change is a new `PROTOCOL_VERSION` of this same experiment (same name, same folder; never a renamed copy),
with every candidate renamed (for example `v1.1|<name>`) and a change-log row labelled `bug-fix` or `data-dependent`
(section 11). The folder name must equal `EXPERIMENT_NAME`.*

Derived from: none.

Family: X, idea X1, variant 1 of 5

Designed by: planner claude-opus-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)

This folder is a runner design (`docs/RUNNER_DESIGN.md`). Replay, selection, baselines and the report live in
`so.runner`. Development is `scripts/run_development.py <this folder>`. Holdout evaluation is
`scripts/holdout_evaluate.py` (Nicolas only). Detail and citations: `RESEARCH_BRIEF.md` (copied unchanged from
`docs/research_briefs/X1_RESEARCH_BRIEF.md`). The rules below are those of plan P-20261206-01; where this file adds
a reading of the plan it says so.

## 1. Background and research question

**Question.** Can a long-only, unlevered SPY overlay that stays invested by default, is checked once a month, and
steps aside only when SPY is far below its 52-week high while that 52-week high is also (close to) the highest close
in our data, beat buy-and-hold's total return after our costs?

**Why this idea.** Li and Yu (*JFE* 2012) report that nearness to the 52-week high predicts higher future market
returns (underreaction) and nearness to the historical high predicts lower ones (overreaction). exp03_ath_exit (family X,
graded "Failed: not better than buy-and-hold") sold near the all-time high; this design tests the other half: stay in
near the 52-week high, step aside only when far below it. It is checked once a month and is out only in deep declines,
so it is invested most of the time and trades rarely (Nicolas's criteria of 2026-11-17).

**Identity.** The path beats buy-and-hold only if the sessions spent in cash lose more, in total-return terms, than
cash earns (T-bill), by more than round-trip costs.

**Overlap (must state; facts from `RESEARCH_BRIEF.md`).**
- Li and Yu's working-paper sample is the Dow Jones Industrial Average price index, 1963-2008; our development span
  begins 2005, so 2005-2008 overlaps it. The later years are outside the paper's sample; only the holdout and a live
  test are fully out of sample.
- The paper's measure is the Dow price index; ours is SPY's price level (not dividend-adjusted).
- The paper tests predictive regressions, not a threshold exit with re-entry and costs. No independent replication of
  the market-level effect after 2008 was found.
- Earlier designs exited on drawdowns from a high: exp07_warning_lights_exit (family T) and exp02_stop_reentry
  (family L), both failed. The difference here is the joint condition on the all-time high and the month-end check.
  Nicolas weighed this overlap when he approved the plan.

**Prediction (written before the first run):** expected direction: none of the candidates beats buy-and-hold. The part
of the verdict most likely to fail is the return part: month-end exits fall in deep declines that were followed by fast
rebounds in our span (2009, 2020), so re-entry a month or more later misses part of the rebound. Consistency is the
next most likely to fail, since the design is out in very few years. Li and Yu's mechanism would predict the opposite.
Multiple testing remains an expected fail even for a modest real edge (plan section 1.1 point 2).

## 2. Success criteria

- **Primary (runner verdict return part):** prior-only path total return strictly above buy-and-hold's total return.
  The 90% band with better Sharpe or drawdown is reported only, never a pass.
- **Information test:** the uninformed version of the informed component is always invested (weight 1). The runner's
  random-timing baseline places this path's cash spells at random under the same gap rule.
- **Statistical support:** the runner's multiple-testing and consistency parts (`so/core/evaluation.py`).
- **Minimum detectable effect (expected):** the design is out of the market in few sessions; any gain is small and
  costs and missed rebounds can remove it. A fail is an informative result.

The runner's shared verdict (return / consistency / baselines / look-ahead / multiple testing) is `pass` or `fail`.
It does not replace this protocol's stopping rule. A lower tier ("candidate for a small live test", plan section 1.1
point 4) is read from the report by Nicolas only; this protocol never claims it.

## 3. Data

- **Instrument:** SPY via point-in-time `SPY_1MIN` only. Prices are SPY price levels as stored, not adjusted for
  dividends (Li and Yu use index levels). Official daily close = the close of the last minute bar of a regular session.
  P = the close of the 15:58 decision bar, known at the decision moment.
- **Period:** development view through the embargo before the registered holdout (boundary from `so.core.holdout`,
  never hard-coded here). Scored candidate periods are the validation quarters of section 5.
- **No new data source.** The month-end calendar is rule-coded inside the design (`calendar_rules.py`, scheduled NYSE
  holidays published in advance), copied and adapted from the approach of exp15's `calendar_rules.py`, not imported.
  No VIX. TSDAY is not read: its 252-session highs are not needed because the closes come from the same bars.

## 3.1 Data sources

| Source | Convention | Availability | Revision | Role |
|---|---|---|---|---|
| `SPY_1MIN` | bar start | label + 1 minute | not revised (stored IBKR bars) | feature (P at the 15:58 bar; earlier sessions' last-bar closes; the decision date) |

`DATA_SOURCE_LIST` on `design.py` is `["SPY_1MIN"]`. `SPY_DIVIDENDS` and `TBILL_3M` are applied by the runner's
total-return layer; `decide` does not read them.

## 4. Rules / target / features / model

**Engine:** `fractional`, target weight in {0, 1}, `DEAD_BAND = 0.0`, `INITIAL_WEIGHT = 1.0`. Long only, no leverage.
No fitted model. Implemented in `Design.decide` in `design.py` (helpers `get_previous_close_arr`,
`get_nearness_tuple`, `get_out_bool`).

**Decision time:** the runner's 15:58 call (fill at the 15:59 open, as the runner defines). The weight is decided on
the last design-calendar session of each calendar month only (`calendar_rules.is_month_end_session_bool`: the next
design-calendar session lies in another month). On every other session `decide` returns NaN, which the runner reads as
"keep the weight". The decision reads the decision session's date, P, and earlier sessions' official closes.

**At a month-end decision**, with P the close of the decision bar:
- `H52 = max(P, official closes of the previous 251 sessions)`
- `HMAX = max(P, every official close from the first session of the view through the previous session)`
- `N52 = P / H52` (nearness to the 52-week high); `A = H52 / HMAX` (how close the 52-week high is to the highest
  close in our data)
- **Out (weight 0)** when `N52 < y` and `A >= 0.98`; otherwise invested (weight 1). The conditions are strict as
  written (`<` for N52, `>=` for A). The candidate-specific `y` and A condition are in section 5.1. Back in at the
  first month-end decision where the out condition no longer holds. Between month-ends the weight is not touched.
- **Warm-up:** weight 1 while fewer than 252 earlier sessions exist (session positions 0 to 251 of the view); the
  first rule decision is the first month-end after that. (Reading added by the coder: "252 sessions of closes exist"
  is taken as 252 sessions before the decision session, so the 251-close window is full.)
- **HMAX limitation:** the data start in 2005, so until SPY first exceeds its pre-2005 high HMAX is the running
  maximum of our data, not the true all-time high. Accepted for this variant; supplying the pre-2005 high would be a
  new data source (Nicolas's decision).
- **Calendar:** scheduled NYSE holidays only; unscheduled closures count as design sessions. A month whose last design
  session had no market produces no decision that month (the weight is unchanged until the next month-end).

## 5. Walk-forward and selection

Candidate periods are the development validation quarters (`PERIOD_RULE` → `get_development_fold_pdf`), extended through
the holdout by the runner. Embargo = `so.config.LABEL_HORIZON_SESSIONS`. There is no rolling model and no
training-window candidate. `FOLD_TRAIN_WINDOW_YEARS = 10`, as in every other daily design. Selection pools the last 4
completed quarters; ties by candidate name ascending; the first period (no completed quarter) takes the first listed
candidate (`X52_90_ATH`). Period score = period return − buy-and-hold (continuous slice). Prior-only path as usual.

## 5.1 Complete candidate list (trial budget for this version)

| # | Candidate | Out condition at a month-end decision |
|---|---|---|
| 1 | `X52_90_ATH` | N52 < 0.90 and A >= 0.98 |
| 2 | `X52_85_ATH` | N52 < 0.85 and A >= 0.98 |
| 3 | `X52_80_ATH` | N52 < 0.80 and A >= 0.98 |
| 4 | `X52_90_ANY` | N52 < 0.90 (no condition on A): the single-signal control |

Nothing else is tried.

**Trial budget:** 4 candidates (= 4 designs in N) in this version. At most two further versions of this experiment.
Idea X1 has variants 2-5 still available (this is variant 1 of 5). Family X: after this idea, one idea slot is left
(exp03 and X1 used).

## 6. Baselines

Runner shared baselines, same engine, same costs: buy-and-hold; daily-rebalanced constant exposure at the path's mean
weight; 100-seed random timing. **Uninformed version of the informed component:** always invested (weight 1).

## 7. Stopping rules

- No signal exploration on market series before preregister. The brief used papers only.
- Walk-forward: apply the prior-only path against buy-and-hold and the runner baselines. Apply this protocol as written;
  the runner verdict is reported beside it.
- A fail after costs is a result. Do not widen the grid, retune thresholds, add the pre-2005 high, check daily instead
  of monthly, use a partial weight or add a candidate after seeing outcomes: that would be a new data-dependent version
  with renamed candidates, and Nicolas's decision.

## 7.1 Trial budget

See section 5.1. Variants of idea X1 already spent: 0 (this is variant 1 of 5). Versions of this experiment that may
still be used after 1.0: 2 (family cap of three versions). N rises by 4 if this grid runs.

## 8. Reporting

After-the-fact candidates, prior-only path with baselines, time in the market and switch counts, success criteria,
`report.json` / `report.md` / `manifest.json`. Candidate-period trial rows go to the shared trial log as scored. Agents
read grades and status only under `store04_experiments/visible/`.

## 9. Discipline, implementation, limitations

- `design.py` must pass the runner preflight: no `so.runner`, `so.core.point_in_time`, `so.core.holdout`, file I/O, or
  `.base`; no import from another experiment's folder. A value whose `available_ts` is after the decision is not in
  the view. The design reads bars only through the decision bar; earlier sessions' closes are taken from the session
  start indices (the last bar of session k is the bar before session k+1 starts).
- Limitations: HMAX is the running maximum of our data (section 4); the paper's measure is the Dow price index and its
  test a regression, not a threshold rule; the rule is out of the market in few sessions, so the sample of exits is
  small; overlap with earlier drawdown-exit designs (section 1).

## 10. Holdout evaluation

The holdout result is the design's frozen prior-only path from its development start, continued without interruption
through the holdout window: same code, same decision bar (15:58) and fill (15:59), same costs, dead band and cash
rules, same candidate periods and selection rule, selection history and position carried over from development. Only
the holdout sessions are reported. Every decision uses only information available at its decision bar.

The development boundary is not a hard-coded date. It is `so.core.holdout.get_development_end_date(embargo)`: the session
an embargo before the active holdout start. Validation folds come from `so.core.schedule.get_development_fold_pdf`
(validation windows only). Do not read the holdout for exploration, validation or any decision.

A holdout evaluation confirms the design when the run is valid (look-ahead check passed, no undeclared source),
its total return after costs is strictly above buy-and-hold's, and strictly above the constant-exposure baseline's.
Random timing, consistency and multiple testing are reported, not decisive. A design that fails is dropped
(decided 2026-11-17, `docs/STAGE1_RESEARCH_PLAN.md` section 1.1).

Only Nicolas runs the evaluation (`scripts/holdout_evaluate.py`), once per frozen design per window. Agents never run
that script or `scripts/holdout_window.py`, and never set `SO_HOLDOUT_PATH` or `SO_HOLDOUT_EVALUATION_TOKEN`.

`design.py` exposes `PERIOD_RULE`, `CANDIDATE_LIST`, `get_candidate_design`, `SELECTION_RULE`, `DATA_SOURCE_LIST`,
`ENGINE_NAME` and `decide(view)` (see `experiments/README.md`). The runner scores every candidate on every period
(continuous-slice return minus buy-and-hold), selects for period f from periods before f only, and builds one
continuous path from the recorded decisions. Look-ahead is truncation and perturbation at three sampled cuts. A
failure fails the verdict.

## 11. Change log
| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-06 | Initial protocol from plan P-20261206-01: X1, four candidates (X52_90_ATH, X52_85_ATH, X52_80_ATH, X52_90_ANY), month-end check, fractional 0/1 engine. Draft until the `preregister` commit. |

An amended version adds a row whose first cell is its `PROTOCOL_VERSION` and whose text holds exactly one label:
`bug-fix` (the code did not do what this protocol says; found without looking at results) or `data-dependent`
(anything results prompted; when in doubt). A crash before the first trial row is not a version: write "pre-run fix:
<what>" in the 1.0 row and commit again with `preregister`.
