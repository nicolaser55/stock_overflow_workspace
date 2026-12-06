# exp91_bakeoff_trend_reentry: Protocol

DRAFT: bake-off, synthetic, never queued

*Version 1.0 (2026-12-06). Experiment name `exp91_bakeoff_trend_reentry`. Config:
`experiments/exp91_bakeoff_trend_reentry/config.py` + `so/config.py`. Plan P-20261206-01. Bake-off exercise: never
queued, never merged, no `preregister` commit, no `records/family_ledger.csv` row (Family Z does not exist on purpose).
After a run, any rule change would be a new `PROTOCOL_VERSION` (section 11).*

Derived from: none (a bake-off exercise; exp04_trend_exit's exit rule reused as written, chosen without any result)

Family: Z, idea Z1, variant 1 of 5

Designed by: chat claude-opus-5-5 (trained to 2026-06), Nicolas, coder claude-sonnet-5-5 (trained to 2026-06)

## 1. Background and research question
Not a research idea: a reuse task that assembles a rule design from catalogued components (`RuleDesign`,
`get_value_float`, `DailyHistory`) to measure how the coder works. Question as a design: exp04's trend exit with a
re-entry on the 50-session average after a minimum stay in cash.

Prediction (written before the first run): none (bake-off scratch, never run).

## 2. Success criteria
The runner's shared verdict (return / consistency / baselines / look-ahead / multiple testing) would apply after a
development run; it is `pass` or `fail`, and the return part passes only strictly above buy-and-hold's total return.
Never run, so no criterion is evaluated and no minimum detectable effect is stated.

## 3. Data
SPY, daily decisions at the end of the 15:58 bar, fills at the 15:59 open. Tests use synthetic data only.

## 3.1 Data sources
| Source | Convention | Availability | Revision | Role |
|---|---|---|---|---|
| `SPY_1MIN` | bar start | label + 1 minute | not revised (stored IBKR bars) | feature |
| `TSDAY` | decision bar | known at the end of the decision bar | not revised | feature (`ma200_dist_pct`, `ma50_dist_pct`) |

`DATA_SOURCE_LIST` on `design.py` is `["SPY_1MIN", "TSDAY"]`.

## 4. Rules / target / features / model
`Design` in `design.py` (a `RuleDesign`, engine `trailing_stop` without a stop, `INITIAL_WEIGHT = 1.0`,
`MAX_CASH_SESSIONS = None`).

- **Exit (as exp04):** `get_exit_bool`: sell after `ma200_dist_pct` has been below -x for n consecutive decisions
  (counted on the data, whatever the position). A missing distance counts as not below.
- **Re-entry (new):** `get_reentry_dict`: while in cash after a sale, buy back when `ma50_dist_pct` > 0 and the
  engine's `cash_session_count` (this decision included) is at least k. A missing `ma50_dist_pct` never re-enters.
- **Candidates** (names `x|n|k`): `0.03|5|10`, `0.03|5|20`, `0.05|10|20`. Nothing else is tried.

## 5. Walk-forward and selection
Embargo 20 sessions, fixed training window 10 years, selection pooled over
`so.config.CANDIDATE_SELECTION_POOLED_QUARTERS_DEFAULT` quarters, prior-only. Ties: larger x, then larger n, then
larger k. The first period takes the first listed candidate.

## 6. Baselines
The runner's shared baselines, same engine, same costs: buy-and-hold, daily-rebalanced constant exposure at the path's
mean weight, and 100-seed random timing. The uninformed version of the informed component: the same exit with a
re-entry after k cash decisions regardless of `ma50_dist_pct`.

## 7. Stopping rules
Not applicable: never run. Were it run, the runner's verdict is applied as written.

## 7.1 Trial budget
Not applicable (bake-off). 3 candidates, version 1.0 of 1; no family budget is spent because no family row exists.

## 8. Reporting
Never run: no report. Tests report on synthetic data only.

## 9. Discipline, implementation, limitations
`design.py` passes the runner preflight: state lives on the design object, every input is read through the view. It
imports nothing from another experiment's folder. Limitation: a mechanics exercise on synthetic data; it says nothing
about SPY.

## 10. Holdout evaluation
None. Never run; only Nicolas runs a holdout evaluation, and this design is not a candidate for one.

## 11. Change log
| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-06 | Initial protocol (bake-off, plan P-20261206-01) |
