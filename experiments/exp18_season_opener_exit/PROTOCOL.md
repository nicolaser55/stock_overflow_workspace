# exp18_season_opener_exit: Protocol

*Version 1.0 (2026-12-10). Experiment name `exp18_season_opener_exit`. Config: `experiments/exp18_season_opener_exit/config.py` + `so/config.py`.
Agreed with Nicolas on 2026-12-10 (plan P-20261210-03, approved by its copy to `/srv/so/plans/approved/`), before any of this experiment's data was explored. After the first development
run, any rule change is a new `PROTOCOL_VERSION` of this same experiment (same name, same folder; never a renamed copy),
with every candidate renamed (for example `v1.1|<name>`) and a change-log row labelled `bug-fix` or `data-dependent`
(section 11). The folder name must equal `EXPERIMENT_NAME`.*

Derived from: none

Family: C, idea C6, variant 1 of 5

Designed by: planner claude-opus-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)

Purpose: pipeline learning

Plan: P-20261210-03_C6.md sha256 2203b85598149f8d4df7b312fdc4b5969b93b118a3f480ec90c65a4444b85ecc

This folder is a runner design (`docs/RUNNER_DESIGN.md`). Replay, selection, baselines and the report live in
`so.runner`. Development is `scripts/run_development.py <this folder>`. Holdout evaluation is
`scripts/holdout_evaluate.py` (Nicolas only). Detail and citations: `RESEARCH_BRIEF.md` (copied unchanged from
`docs/research_briefs/C6_RESEARCH_BRIEF.md`). The rules below are those of plan P-20261210-03; where this file adds a
reading of the plan it says so. DRAFT: this protocol is a draft until the `preregister` commit.

## 1. Background and research question

**Question.** Can a long-only, unlevered SPY overlay that is invested by default, and is out of SPY for the two
non-opener months of a quarter when the recent season openers (January, April, July, October) were weak, beat
buy-and-hold's total return after our costs?

**Why this idea.** Guo (2025) finds that the market's return in the months after a season opener continues the
direction of the sum of the last four openers' returns, while season openers themselves reverse it. A long-only rule
can gain only if SPY's total return over the months it skips is below the interest cash earns, after trading costs.
The candidates are invested by default and out for at most two months a quarter; how often they trade is not known
before the run (at most two trades a quarter).

**Identity.** The path beats buy-and-hold only if SPY's total return over the months spent in cash is below what cash
earns (T-bill) by more than the round-trip costs of each spell out.

**Overlap and limits of the evidence (facts from `RESEARCH_BRIEF.md`).**
- Our development data runs from 2005. Guo's sample overlaps it to about 2021 and Guo and Wachter's nearly all of it.
  This test is largely a replication on years the authors saw.
- The published evidence is a slope of the market's return on the signal, on total market returns in CRSP, with a
  long-short strategy. The continuation slope alone, the part this idea uses, is the weaker half of the effect. No
  source shows that the skipped months earned less than cash, and none tests a long-only rule after costs.
- Our signal uses SPY price levels without dividends added back (returns of the openers are price returns).

**Prediction (written before the first run):** expected direction: none of the candidates beats buy-and-hold. The
part most likely to fail is the return part, which is expected to fail even with zero slippage: no source shows that
the skipped non-opener months earn less than cash in a long-only form, and the continuation the rule relies on is the
weaker half of the published effect. Costs should not decide it (at most two trades a quarter). The next parts most
likely to fail are consistency (few spells out, concentrated in a few bear years) and multiple testing. The mechanism
predicts the opposite: after weak openers, the following non-opener months earn less than cash.

## 2. Success criteria

- **Primary (runner verdict return part):** prior-only path total return strictly above buy-and-hold's total return.
  The 90% band with better Sharpe or drawdown is reported only, never a pass.
- **Information test:** the uninformed version of the informed component is always invested (weight 1). The runner's
  random-timing baseline places this path's cash spells at random under the same gap rule.
- **Statistical support:** the runner's multiple-testing and consistency parts (`so/core/evaluation.py`).
- **Minimum detectable effect (expected):** see the power line of section 5. Any gain per spell is small. A fail is an
  informative result.

The runner's shared verdict (return / consistency / baselines / look-ahead / multiple testing) is `pass` or `fail`.
It does not replace this protocol's stopping rule. A lower tier ("candidate for a small live test", plan section 1.1
point 4) is read from the report by Nicolas only; this protocol never claims it.

## 3. Data

- **Instrument:** SPY via point-in-time `SPY_1MIN` only. Prices are SPY price levels as stored, not adjusted for
  dividends; the signal uses price returns only. The official close C of a session is the close of the last
  regular-session minute bar. The decision bar of a session is the runner's: the 15:58 bar on a full day, the
  second-to-last regular-session bar on a half day (the session's last bar minus
  `so.config.DECISION_BAR_OFFSET_FROM_END`). P_t is the close of that bar, known at the decision moment.
- **Period:** development view through the embargo before the registered holdout (boundary from `so.core.holdout`,
  never hard-coded here). Scored candidate periods are the validation quarters of section 5.
- **No new data source.** TSSEG, TSDAY, VIX, VIX3M are not read, directly or through a feature set. The calendar months
  are known in advance.

## 3.1 Data sources

| Source | Convention | Availability | Revision | Role |
|---|---|---|---|---|
| `SPY_1MIN` | bar start | label + 1 minute | not revised (stored IBKR bars) | feature (P_t at the decision bar; earlier sessions' last-bar closes) |

`DATA_SOURCE_LIST` on `design.py` is `["SPY_1MIN"]`. `SPY_DIVIDENDS` and `TBILL_3M` are applied by the runner's
total-return layer; `decide` does not read them.

## 4. Rules / target / features / model

**Engine:** `fractional`, target weight in {0, 1}, `DEAD_BAND = 0.0`, `INITIAL_WEIGHT = 1.0` (the plan's standard daily
0/1-weight engine). Long only, no leverage. No fitted model. Implemented in `Design.decide` in `design.py` (helpers
`get_session_price_dict`, `get_opener_return_list`, `get_signal_float`, `get_weak_bool`; the month-end calendar in
`calendar_rules.py`, copied from exp16's rules, not imported).

**Rules (plan section 3).**
- Season openers: January, April, July, October. All other months are non-openers.
- Month-end session: the last regular session of a calendar month in the data. M_m = the official close of month m's
  month-end session. Whether the current session is a month-end session is decided from the calendar known in advance
  (weekdays less scheduled NYSE holidays), never from later sessions in the data.
- Opener return: r_m = M_m / M_{m-1} - 1 for an opener month m, counted only if the data holds both months'
  month-end sessions (January 2005 does not count). At the month-end decision of an opener month, P_t replaces M_m;
  at every later decision r_m uses M_m.
- Signals at session t: S4 = the sum (not compounded) of r over the four most recent counted openers up to and
  including the current month; S1 = r of the most recent counted opener.
- Weak: signal X < theta - 1e-9 (exactly theta is not weak).
- Schedule: the decision on a month-end session of month m sets the weight for month m+1. m an opener: 0 if the
  signal is weak, else 1. m the first non-opener of a quarter (Feb, May, Aug, Nov): keep the weight set a month
  earlier. m the last month of a quarter (Mar, Jun, Sep, Dec): 1. On every other session the weight in force is
  returned unchanged. Each spell out is exactly the two non-opener months of a quarter.
- Warm-up: weight 1 until the candidate's signal exists (four counted openers for S4, one for S1). With data from
  2005-01-03, the first S4 is at the end of January 2006 and the first S1 at the end of April 2005.
- Why fixed thresholds: thresholds from the papers' estimates are forbidden (they cover our development years) and an
  estimated threshold would have too few signals before 2006. The thresholds are fixed design numbers that read no data.

**Reading added by the coder (equal to the plan's schedule):** the design keeps no state between calls. At session t it
finds the month d of the latest month-end decision (this month when t is a month-end session by the calendar, else
the month before) and recomputes that decision from the bars: d an opener, the signal with P of the month-end
session of d for that opener (P_t when t is that session, else the decision-bar close of that earlier session; the weight
set there is kept, so P stays in it after the month is finished) and M for the openers before it; d a first non-opener, the signal of the opener before it; d a
last month of a quarter, weight 1. This equals the plan's "keep the weight in force" because no opener ends between
those month ends. Month-end sessions of earlier months are the last session of the month in the data. The design reads
the last 1000 sessions (about four years), far more than four openers need; a month at the start of that window has no
earlier month-end in it and is not counted. Tests (`test_exp18_*`) compare the design with an independent
month-by-month implementation of the plan's schedule on planted and random paths.

## 5. Walk-forward and selection

Candidate periods are the development validation quarters (`PERIOD_RULE` → `get_development_fold_pdf`), extended through
the holdout by the runner. Embargo = `so.config.LABEL_HORIZON_SESSIONS` (20 sessions). There is no rolling model and no
training-window candidate. `FOLD_TRAIN_WINDOW_YEARS = 1`, the smallest value the warm-up allows. Selection pools the
last 4 completed quarters; ties by candidate name ascending; the first period (no completed quarter) takes the first
listed candidate (`C6_S4_0`). Period score = period return − buy-and-hold (continuous slice). Prior-only path as usual.

Scored span: from 2006 Q2 (validation starts on or about 2006-04-18), the earliest quarter the runner's fold builder gives with FOLD_TRAIN_WINDOW_YEARS = 1 and its 20-session embargo

Power: at a true annual edge of 0.5 over random timing, the random-timing condition alone passes with probability about 71% over this span (`docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 10; an estimate)

## 5.1 Complete candidate list (trial budget for this version)

| # | Candidate | Signal | theta (weak if signal < theta) |
|---|---|---|---|
| 1 | `C6_S4_0` | S4 (sum of the last four openers) | 0 |
| 2 | `C6_S4_M5` | S4 | -0.05 |
| 3 | `C6_S1_0` | S1 (the last opener alone) | 0 |

Nothing else is tried.

## 6. Baselines

Runner shared baselines, same engine, same costs: buy-and-hold; daily-rebalanced constant exposure at the path's mean
weight; 100-seed random timing. **Uninformed version of the informed component:** always invested (weight 1).

## 7. Stopping rules

- No signal exploration on market series before preregister. The brief used papers only.
- Walk-forward: apply the prior-only path against buy-and-hold and the runner baselines. Apply this protocol as written;
  the runner verdict is reported beside it.
- A fail after costs is a result. Do not change thresholds, signals, weights or the opposite rule, add a trend filter
  or a candidate, use dividend-adjusted prices, a compounded sum or a data-estimated threshold, or use a partial
  weight after seeing outcomes: that would be a new data-dependent version with renamed candidates, and Nicolas's
  decision.

## 7.1 Trial budget

See section 5.1. This is variant 1 of 5 for idea C6 and version 1 of at most 3 of this experiment. Family C: after
this idea, 1 idea slot is left. N rises by 3 if this grid runs.

## 8. Reporting

After-the-fact candidates, prior-only path with baselines, time in the market and switch counts, success criteria,
`report.json` / `report.md` / `manifest.json`. Candidate-period trial rows go to the shared trial log as scored. Agents
read statuses only under `store04_experiments/visible/`.

## 9. Discipline, implementation, limitations

- `design.py` must pass the runner preflight: no `so.runner`, `so.core.point_in_time`, `so.core.holdout`, file I/O, or
  `.base`; no import from another experiment's folder. A value whose `available_ts` is after the decision is not in
  the view. The design reads bars only through the decision bar; the closes of earlier sessions are taken from the
  session start indexes (the last bar of session k is the bar before session k+1 starts).
- Limitations: the evidence overlaps our development years (section 1); prices carry no dividends; the published
  signal is a regression slope on total returns and the strategy long-short; the scored span starts in 2006 Q2; the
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
| 1.0 | 2026-12-10 | Initial protocol from plan P-20261210-03: C6, three candidates (C6_S4_0, C6_S4_M5, C6_S1_0), fractional 0/1 engine. Draft until the `preregister` commit. |

An amended version adds a row whose first cell is its `PROTOCOL_VERSION` and whose text holds exactly one label:
`bug-fix` (the code did not do what this protocol says; found without looking at results) or `data-dependent`
(anything results prompted; when in doubt). A crash before the first trial row is not a version: write "pre-run fix:
<what>" in the 1.0 row and commit again with `preregister`.
