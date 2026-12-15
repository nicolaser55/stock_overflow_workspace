# exp19_yield_curve_screen: Protocol

*Version 1.0 (2026-12-15). Experiment name `exp19_yield_curve_screen`. Config: `experiments/exp19_yield_curve_screen/config.py` + `so/config.py`.
Agreed with Nicolas on 2026-12-14 (plan P-20261214-01, approved by its copy to `/srv/so/plans/approved/`), before any of this experiment's data was explored. After the first development
run, any rule change is a new `PROTOCOL_VERSION` of this same experiment (same name, same folder; never a renamed copy),
with every candidate renamed (for example `v1.1|<name>`) and a change-log row labelled `bug-fix` or `data-dependent`
(section 11). The folder name must equal `EXPERIMENT_NAME`.*

Derived from: none

Family: M, idea M3, variant 1 of 5

Designed by: planner claude-opus-5-5 (trained to 2026-06), chat claude-opus-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)

Purpose: research

Plan: P-20261214-01_M3.md sha256 1df57e58e3e46e177314cc99c4f06ba794a215907c1a4e58391904e2502846a1

DRAFT: this protocol is a draft until the `preregister` commit.

This folder is a runner design (`docs/RUNNER_DESIGN.md`). Replay, selection, baselines and the report live in
`so.runner`. Development is `scripts/run_development.py <this folder>`. Holdout evaluation is
`scripts/holdout_evaluate.py` (Nicolas only). Detail and citations: `RESEARCH_BRIEF.md` (copied unchanged from
`docs/research_briefs/M3_RESEARCH_BRIEF.md`; it covers sources only and never changes the rules). The rules below are
those of plan P-20261214-01; where this file adds a reading of the plan it says so.

## 1. Background and research question

**Question.** Can a long-only, unlevered SPY overlay that is invested by default, and checked once a month, beat
buy-and-hold's total return after our costs by holding bills for the next month whenever the 10-year Treasury yield
minus the 3-month bill rate is below a fixed screen?

**Why this idea.** Resnick and Shoesmith (2002) estimated a probit of "bear market next month" on this spread (data
through December 1999) and found that switching to bills when the implied probability was above 30%, 40% or 50%
beat buy-and-hold in 1971-1999 before costs. The three screens are the spreads their Table 2 maps to those
probabilities. Nothing is fitted on our data.

**Identity.** The path beats buy-and-hold only if SPY's total return over the months spent in cash is below what cash
earns (T-bill) by more than the round-trip costs of each spell out.

**Overlap and limits of the evidence (facts from `RESEARCH_BRIEF.md`).**
- The only long-only source for the rule ends in 1999; its gain came from two episodes (1973-74 and 1980-82). A later
  study (Fama and French, 1975-2018, other spreads, a different construction) found no gain from switching to bills
  after inversions. Our development data starts in 2005.
- The paper used the composite yield of 10-year-plus Treasury bonds. We use the 10-year constant-maturity yield (FRED
  DGS10), a close substitute with a small level difference. The thresholds are the paper's, not re-estimated.
- DTB3 stays on its published discount basis, as does the registered source; no conversion.

**Prediction (written before the first run):** expected direction: none of the candidates beats buy-and-hold. The part
most likely to fail is the return part, which is expected to fail even with zero slippage: costs cannot decide it,
because there are only a handful of switches in 20 years. The question is whether the months out earned less than cash.
The mechanism needs an inverted curve to come before an equity fall. Our span holds very few inversions. In the one the
idea entry dates in public market history (2022-10 to 2024-12), no recession followed and stocks rose. The only
long-only source for the rule ends in 1999, and its gain came from two episodes in the 1970s and 1980s. A later study
over 1975-2018 found switching to bills on inversion lost against the market. The looser screen (M3_P30) is out more
often, so it is the most exposed to this. Next most likely to fail: consistency, because the few spells out fall in few
windows, and multiple testing. The mechanism predicts the opposite: the months after the spread falls below the screen
earn less than bills.

## 2. Success criteria

- **Primary (runner verdict return part):** prior-only path total return strictly above buy-and-hold's total return.
  The 90% band with better Sharpe or drawdown is reported only, never a pass.
- **Information test:** the uninformed version of the informed component is always invested (weight 1). The runner's
  random-timing baseline places this path's cash spells at random under the same gap rule.
- **Statistical support:** the runner's multiple-testing and consistency parts (`so/core/evaluation.py`).
- **Minimum detectable effect (expected):** see the power line of section 5. A fail is an informative result.

The runner's shared verdict (return / consistency / baselines / look-ahead / multiple testing) is `pass` or `fail`.
It does not replace this protocol's stopping rule. A lower tier ("candidate for a small live test", plan section 1.1
point 4) is read from the report by Nicolas only; this protocol never claims it.

## 3. Data

- **Instrument:** SPY via point-in-time `SPY_1MIN`, used only to find the sessions, the month-end sessions and the
  decision bar. The design reads no SPY price in its signal. The decision bar of a session is the runner's: the 15:58
  bar on a full day, the second-to-last regular-session bar on a half day (the session's last bar minus
  `so.config.DECISION_BAR_OFFSET_FROM_END`); the decision moment is the end of that bar.
- **Signal series:** Y10 = the 10-year Treasury constant-maturity yield (FRED DGS10, registered as `TREASURY_10Y`).
  B3 = the 3-month Treasury bill secondary-market rate (FRED DTB3, registered as `TBILL_3M`). Both in percentage points
  as published; B3 on its discount basis, not converted.
- **Period:** development view through the embargo before the registered holdout (boundary from `so.core.holdout`,
  never hard-coded here). Scored candidate periods are the validation quarters of section 5.
- **Not read:** TSSEG, TSDAY, VIX, VIX3M, directly or through a feature set. No new data source.

## 3.1 Data sources

| Source | Convention | Availability | Revision | Role |
|---|---|---|---|---|
| `SPY_1MIN` | bar start | label + 1 minute | not revised (stored IBKR bars) | feature (session dates and the decision bar's time only) |
| `TREASURY_10Y` | observation date | later of the vintage date and the next US federal business day after the observation, 16:30 New York (the DTB3 clock) | vintage, key `observation_date` | feature (Y10) |
| `TBILL_3M` | observation date | same clock | vintage, key `observation_date` | feature (B3) |

`DATA_SOURCE_LIST` on `design.py` is `["SPY_1MIN", "TREASURY_10Y", "TBILL_3M"]`. The runner's total-return layer applies
`SPY_DIVIDENDS` and `TBILL_3M` to the accounts; the design's use of `TBILL_3M` as a signal does not change the judge's
cash accounting. A 10-year or 3-month value is known at the availability time above, so at a 15:58 decision the latest
observation known is from two business days earlier or more.

## 4. Rules / target / features / model

**Engine:** `fractional`, target weight in {0, 1}, `DEAD_BAND = 0.0`, `INITIAL_WEIGHT = 1.0` (the plan's standard daily
0/1-weight engine). Long only, no leverage. No fitted model. Implemented in `Design.decide` in `design.py` (helpers
`get_counting_value_float`, `get_out_bool`; the month-end calendar in `calendar_rules.py`, copied from exp16's rules,
not imported).

**Rules (plan section 3).**
- Value known at a decision: for each series, the latest observation known at the decision moment, with the vintage
  known then (`view.get` with that moment), never a later revision.
- Freshness: an observation counts only if its observation date is at most 10 calendar days before the decision
  session's date (exactly 10 counts). If either series has no counting observation, the decision keeps the weight in
  force.
- Spread: S = Y10 - B3 in percentage points.
- Month-end session: the last regular session of a calendar month in the SPY minute data.
- Out: at the decision on a month-end session t, weight 0 for the next month if S < theta + 1e-9, else weight 1. A
  spread exactly at the screen counts as out whatever the floating-point rounding.
- Schedule: the decision on month-end session t of month m sets the weight for month m+1, from t's fill to the fill of
  the next month-end session. On every other session the weight in force is returned unchanged. No other exit, stop or
  re-entry.
- Thresholds (theta, percentage points; Resnick and Shoesmith 2002, Table 2, a probit estimated through December
  1999): see the candidate table of section 5.1.
- Warm-up: none beyond the data. Weight 1 until the first month-end decision with both series counting.

**Readings added by the coder (equal to the plan's schedule):**
- The design keeps no schedule state. At session t it finds the latest month-end decision (t itself when the calendar
  known in advance, weekdays less scheduled NYSE holidays, says it is a month-end session, never read from later
  sessions; else the last session of the month before it in the data) and recomputes it from the view at that session's
  decision moment. Where a series does not count, the decision before it is used, and so on back over at most 1000
  sessions; none gives the initial weight 1. A decision is remembered per session index in the design object (it
  depends only on what was known then). Tests (`test_exp19_*`) compare the design with an independent stateful
  implementation on a planted eighteen-month path and on random rates.
- A day on which FRED published no value (a row with no value) is not an observation: the latest observation with a
  value, if fresh, counts. The plan says "the latest observation"; this reading is stated here because the registered
  sources carry such rows.
- The earlier month-end decision moment is the label of its decision bar plus one minute (the runner's rule; a half day
  is 12:59).

## 5. Walk-forward and selection

Candidate periods are the development validation quarters (`PERIOD_RULE` → `get_development_fold_pdf`), extended through
the holdout by the runner. Embargo = `so.config.LABEL_HORIZON_SESSIONS` (20 sessions). There is no rolling model and no
training-window candidate. `FOLD_TRAIN_WINDOW_YEARS = 1`, the smallest value the warm-up allows (no warm-up binds).
Selection pools the last 4 completed quarters; ties by candidate name ascending; the first period (no completed quarter)
takes the first listed candidate (`M3_P50`). Period score = period return − buy-and-hold (continuous slice).
Prior-only path as usual.

Scored span: from 2006 Q2 (validation starts on or about 2006-04-18), the earliest quarter the runner's fold builder gives with FOLD_TRAIN_WINDOW_YEARS = 1 and its 20-session embargo

Power: at a true annual edge of 0.5 over random timing, the random-timing condition alone passes with probability about 71% over this span (`docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 10; an estimate)

## 5.1 Complete candidate list (trial budget for this version)

| # | Candidate | Screen (bear-market probability) | theta (out if S < theta + 1e-9), percentage points |
|---|---|---|---|
| 1 | `M3_P50` | 50% | -0.83 |
| 2 | `M3_P40` | 40% | -0.17 |
| 3 | `M3_P30` | 30% | 0.55 |

Nothing else is tried.

## 6. Baselines

Runner shared baselines, same engine, same costs: buy-and-hold; daily-rebalanced constant exposure at the path's mean
weight; 100-seed random timing. **Uninformed version of the informed component:** always invested (weight 1).

## 7. Stopping rules

- No signal exploration on market series before preregister. The brief used papers only.
- Walk-forward: apply the prior-only path against buy-and-hold and the runner baselines. Apply this protocol as written;
  the runner verdict is reported beside it.
- A fail after costs is a result. Do not change thresholds, convert the bill rate, use monthly averages instead of the
  latest values, refit the probit on our data, change the spread (10-year minus 2-year or minus the federal funds
  rate), use partial weights, add a trend or unemployment filter, an exit rule inside the month or another candidate
  after seeing outcomes: that would be a new data-dependent version with renamed candidates, and Nicolas's decision.

## 7.1 Trial budget

See section 5.1. This is variant 1 of 5 for idea M3 and version 1 of at most 3 of this experiment. Family M: after
this idea, 2 idea slots are left. N rises by 3 if this grid runs.

## 8. Reporting

After-the-fact candidates, prior-only path with baselines, time in the market and switch counts, success criteria,
`report.json` / `report.md` / `manifest.json`. Candidate-period trial rows go to the shared trial log as scored. Agents
read statuses only under `store04_experiments/visible/`.

## 9. Discipline, implementation, limitations

- `design.py` must pass the runner preflight: no `so.runner`, `so.core.point_in_time`, `so.core.holdout`, file I/O, or
  `.base`; no import from another experiment's folder. A value whose `available_ts` is after the decision moment is
  not in the view. The design reads the rate sources only through `view.get` and the bars only through the decision
  bar; earlier sessions' decision moments come from the session start indexes (the last bar of session k is the bar
  before session k+1 starts).
- Limitations: the evidence is a probit estimated on 1960-1999 with a different 10-year-plus yield series; DGS10 is a
  substitute; a 10-year minus 3-month spread has few inversions in our span; the scored span starts in 2006 Q2; the
  spells out are few, so the result rests on a small number of quarters.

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
| 1.0 | 2026-12-15 | Initial protocol from plan P-20261214-01: M3, three candidates (M3_P50, M3_P40, M3_P30), fractional 0/1 engine. Draft until the `preregister` commit. |

An amended version adds a row whose first cell is its `PROTOCOL_VERSION` and whose text holds exactly one label:
`bug-fix` (the code did not do what this protocol says; found without looking at results) or `data-dependent`
(anything results prompted; when in doubt). A crash before the first trial row is not a version: write "pre-run fix:
<what>" in the 1.0 row and commit again with `preregister`.
