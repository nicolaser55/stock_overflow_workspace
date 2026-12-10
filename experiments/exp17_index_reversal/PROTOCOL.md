# exp17_index_reversal: Protocol

*Version 1.0 (2026-12-10). Experiment name `exp17_index_reversal`. Config: `experiments/exp17_index_reversal/config.py` + `so/config.py`.
Agreed with Nicolas on 2026-12-10 (plan P-20261210-02, approved by its copy to `/srv/so/plans/approved/`), before any of this experiment's data was explored. After the first development
run, any rule change is a new `PROTOCOL_VERSION` of this same experiment (same name, same folder; never a renamed copy),
with every candidate renamed (for example `v1.1|<name>`) and a change-log row labelled `bug-fix` or `data-dependent`
(section 11). The folder name must equal `EXPERIMENT_NAME`.*

Derived from: none

Family: R, idea R1, variant 1 of 5

Designed by: planner claude-opus-5-5 (trained to 2026-06), coder claude-sonnet-5-5 (trained to 2026-06)

Purpose: pipeline learning

This folder is a runner design (`docs/RUNNER_DESIGN.md`). Replay, selection, baselines and the report live in
`so.runner`. Development is `scripts/run_development.py <this folder>`. Holdout evaluation is
`scripts/holdout_evaluate.py` (Nicolas only). Detail and citations: `RESEARCH_BRIEF.md` (copied unchanged from
`docs/research_briefs/R1_RESEARCH_BRIEF.md`). The rules below are those of plan P-20261210-02; where this file adds a
reading of the plan it says so. DRAFT: this protocol is a draft until the `preregister` commit.

## 1. Background and research question

**Question.** Can a long-only, unlevered SPY overlay that is invested by default, and steps aside for one or three
sessions after an up streak of four sessions or a sharp four-session rise, beat buy-and-hold's total return after our
costs?

**Why this idea.** Since about 1999 daily index returns show negative serial dependence, which the literature links to
index products (Baltussen, van Bekkum and Da, *JFE* 2019). A long-only rule can gain only if SPY's total return over the sessions it skips is below the interest cash earns, after trading costs. The candidates are invested by default and out for one or three sessions after a trigger; how often they trade is not known before the run.

**Identity.** The path beats buy-and-hold only if SPY's total return over the sessions spent in cash is below what cash earns (T-bill) by more than the round-trip costs of each step-aside.

**Overlap and limits of the evidence (facts from `RESEARCH_BRIEF.md`).**
- Our development data runs from 2005. The Baltussen et al. sample (to 2016) and the CXO Advisory sample (to mid-2016)
  overlap 2005-2016; Portnaya (2026) covers all of it. This test is largely a replication on years the authors saw.
  The clean part is about mid-2016 on, for the first and third sources only.
- The published measure is a weighted sum of the last four daily returns (weights 4, 3, 2, 1), traded both ways and
  without costs. Ours is long-only, after costs, on SPY price levels without dividends added back, with equal weight
  on the four sessions (the authors' weights are not used).
- The published evidence for the direction after up moves is weak: one preprint (Portnaya) finds no direction effect
  at lag 1. No source tests a long-only exit after up moves, and no independent out-of-sample test was found.

**Prediction (written before the first run):** expected direction: none of the candidates beats buy-and-hold. The part
most likely to fail is the return part. All three sources find the reversal small next to costs, none tests a
long-only exit after up moves, and Portnaya finds no direction effect at lag 1. So the skipped sessions will probably
earn about the market's drift, not less than cash, most clearly for the one-session candidates. Each trigger also
costs a sale and a buy-back, so the standard slippage may remove any small gross gain. The next most likely to fail is
the multiple-testing part, since the effect per trigger is small. The mechanism (negative index autocorrelation from
index products) predicts the opposite: the sessions after an up streak or a sharp rise earn less than cash.

## 2. Success criteria

- **Primary (runner verdict return part):** prior-only path total return strictly above buy-and-hold's total return.
  The 90% band with better Sharpe or drawdown is reported only, never a pass.
- **Information test:** the uninformed version of the informed component is always invested (weight 1). The runner's
  random-timing baseline places this path's cash spells at random under the same gap rule.
- **Statistical support:** the runner's multiple-testing and consistency parts (`so/core/evaluation.py`).
- **Minimum detectable effect (expected):** see the power line of section 5. Any gain per trigger is small and costs
  can remove it. A fail is an informative result.

The runner's shared verdict (return / consistency / baselines / look-ahead / multiple testing) is `pass` or `fail`.
It does not replace this protocol's stopping rule. A lower tier ("candidate for a small live test", plan section 1.1
point 4) is read from the report by Nicolas only; this protocol never claims it.

## 3. Data

- **Instrument:** SPY via point-in-time `SPY_1MIN` only. Prices are SPY price levels as stored, not adjusted for
  dividends. The official close C of a session is the close of the last regular-session minute bar. The decision bar
  of a session is the runner's: the 15:58 bar on a full day, the second-to-last regular-session bar on a half day
  (the session's last bar minus `so.config.DECISION_BAR_OFFSET_FROM_END`). P_t is the close of that bar, known at the
  decision moment.
- **Period:** development view through the embargo before the registered holdout (boundary from `so.core.holdout`,
  never hard-coded here). Scored candidate periods are the validation quarters of section 5.
- **No new data source.** TSSEG, TSDAY, VIX and VIX3M are not read, directly or through a feature set.

## 3.1 Data sources

| Source | Convention | Availability | Revision | Role |
|---|---|---|---|---|
| `SPY_1MIN` | bar start | label + 1 minute | not revised (stored IBKR bars) | feature (P_t at the decision bar; earlier sessions' last-bar closes and decision-bar closes) |

`DATA_SOURCE_LIST` on `design.py` is `["SPY_1MIN"]`. `SPY_DIVIDENDS` and `TBILL_3M` are applied by the runner's
total-return layer; `decide` does not read them.

## 4. Rules / target / features / model

**Engine:** `fractional`, target weight in {0, 1}, `DEAD_BAND = 0.0`, `INITIAL_WEIGHT = 1.0`. Long only, no leverage.
No fitted model. Implemented in `Design.decide` in `design.py` (helpers `get_session_price_dict`,
`get_streak_trigger_bool`, `get_rise_trigger_bool`).

**Decision time:** the runner's daily call at the decision bar of every session; the fill is the one the runner
defines for that call. `decide` returns 0.0 or 1.0 at every session.

**Rules (plan section 3).**
- Up move: session t is up if P_t > C_{t-1}. An earlier session s is up if C_s > C_{s-1}. An unchanged price is not up.
- Streak S_t = the number of consecutive up sessions ending at t (t judged by P_t, earlier sessions by official
  closes, counted back through all available closes). The streak trigger is S_t >= 4.
- Four-session rise R4_t = P_t / C_{t-4} - 1 (equal weight on the four sessions). The rise trigger is
  R4_t >= 0.03 - 1e-9, so a rise of exactly 3% triggers whatever the floating-point rounding.
- Out and back in: a trigger at session s with holding period H puts the design out from s's fill to the fill of
  session s + H. The plan states this with a counter `out_until` (set to s + H at each trigger, the weight at t is 0
  while t < out_until, else 1; a new trigger while out restarts the count from that session).
- Warm-up: weight 1 until at least 4 official closes exist before session t (C_{t-1} to C_{t-4}), so the first
  trigger is possible at the session with position 4 of the view.

**Reading added by the coder (allowed by the task's instruction, equal to the plan's counter):** the design keeps no
counter. At session t it recomputes the trigger of each of the sessions t-H+1 .. t and returns 0 when any of them
fired. `out_until` is s + H of the latest trigger s <= t, and t < s + H exactly when s is in t-H+1 .. t, so the two
are the same rule. Each earlier session s is judged by its own decision-bar price P_s (what the counter saw at the
time), never by its official close. A test (`test_exp17_holding_equals_counter`) compares the design with an
independent implementation of the counter on planted and random paths. Cash earns interest as the judge credits it.

## 5. Walk-forward and selection

Candidate periods are the development validation quarters (`PERIOD_RULE` → `get_development_fold_pdf`), extended through
the holdout by the runner. Embargo = `so.config.LABEL_HORIZON_SESSIONS` (20 sessions). There is no rolling model and no
training-window candidate. `FOLD_TRAIN_WINDOW_YEARS = 1`, the smallest value the warm-up allows. Selection pools the
last 4 completed quarters; ties by candidate name ascending; the first period (no completed quarter) takes the first
listed candidate (`R1_K4_H1`). Period score = period return − buy-and-hold (continuous slice). Prior-only path as usual.

Scored span: from 2006 Q2 (validation starts on or about 2006-04-18), the earliest quarter the runner's fold builder gives with FOLD_TRAIN_WINDOW_YEARS = 1 and its 20-session embargo

Power: at a true annual edge of 0.5 over random timing, the random-timing condition alone passes with probability about 71% over this span (`docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 10; an estimate)

## 5.1 Complete candidate list (trial budget for this version)

| # | Candidate | Trigger at the decision bar | H (sessions out) |
|---|---|---|---|
| 1 | `R1_K4_H1` | S_t >= 4 | 1 |
| 2 | `R1_K4_H3` | S_t >= 4 | 3 |
| 3 | `R1_RISE4_H1` | R4_t >= 0.03 (tolerance 1e-9) | 1 |

Nothing else is tried.

## 6. Baselines

Runner shared baselines, same engine, same costs: buy-and-hold; daily-rebalanced constant exposure at the path's mean
weight; 100-seed random timing. **Uninformed version of the informed component:** always invested (weight 1).

## 7. Stopping rules

- No signal exploration on market series before preregister. The brief used papers only.
- Walk-forward: apply the prior-only path against buy-and-hold and the runner baselines. Apply this protocol as written;
  the runner verdict is reported beside it.
- A fail after costs is a result. Do not change thresholds, holding periods or weights, add a trend filter or a
  candidate, or use a partial weight after seeing outcomes: that would be a new data-dependent version with renamed
  candidates, and Nicolas's decision.

## 7.1 Trial budget

See section 5.1. This is variant 1 of 5 for idea R1 and version 1 of at most 3 of this experiment. Family R: after
this idea, 2 idea slots are left. N rises by 3 if this grid runs.

## 8. Reporting

After-the-fact candidates, prior-only path with baselines, time in the market and switch counts, success criteria,
`report.json` / `report.md` / `manifest.json`. Candidate-period trial rows go to the shared trial log as scored. Agents
read statuses only under `store04_experiments/visible/`.

## 9. Discipline, implementation, limitations

- `design.py` must pass the runner preflight: no `so.runner`, `so.core.point_in_time`, `so.core.holdout`, file I/O, or
  `.base`; no import from another experiment's folder. A value whose `available_ts` is after the decision is not in
  the view. The design reads bars only through the decision bar; the closes and decision-bar prices of earlier
  sessions are taken from the session start indexes (the last bar of session k is the bar before session k+1 starts).
- Limitations: the evidence overlaps our development years (section 1); prices carry no dividends; the published
  measure differs from ours (equal weights, long-only, after costs); the scored span starts in 2006 Q2.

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
| 1.0 | 2026-12-10 | Initial protocol from plan P-20261210-02: R1, three candidates (R1_K4_H1, R1_K4_H3, R1_RISE4_H1), fractional 0/1 engine. Draft until the `preregister` commit. |

An amended version adds a row whose first cell is its `PROTOCOL_VERSION` and whose text holds exactly one label:
`bug-fix` (the code did not do what this protocol says; found without looking at results) or `data-dependent`
(anything results prompted; when in doubt). A crash before the first trial row is not a version: write "pre-run fix:
<what>" in the 1.0 row and commit again with `preregister`.
