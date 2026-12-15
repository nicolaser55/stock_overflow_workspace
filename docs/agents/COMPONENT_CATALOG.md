# Component catalog

What is already built for designs, and how to use it: read it before writing code, reuse what is here, never rebuild
it (design section 8, decided 2026-12-02). The coder adds an entry for each component it builds or learns to use, in
its pull request's "Lessons" section; Nicolas merges. Format: `docs/agents/FILE_FORMATS.md` section 4. Not protected.

Status: entries for the existing helpers written 2026-12-03 (roadmap R5, "Ready-made components and short
documentation"). An entry that is wrong is corrected in a pull request, never left.

## Frozen files

A design's **helper hash** is the content of every unprotected `so/` file it imports, followed transitively
(`so/runner/preregistration.py`, `get_design_helper_dict`). A version whose runs carry helper hashes may rerun only
with one of them. So once a design has run, every unprotected `so/` file it imports is **frozen byte for byte**: a
new function, a reworded docstring or a changed comment in it is a change, and the design's next run is refused
("already ran with different shared helper code").

Files in a registered helper hash (`records/legacy/registered_versions.csv`, checked 2026-12-03):

| File | Helper hash of | Designs |
|---|---|---|
| `so/features/rule_design.py` | `5a503394…` (with view_history.py) | exp03, exp04, exp06, exp07, exp12, exp13 |
| `so/features/view_history.py` | `5a503394…` (with rule_design.py); `9fccce78…` (alone) | the six above; exp05 |
| `so/features/barrier_labels.py` | `a533627f…` | exp01 |

**Extend means a new module.** New behaviour goes in a new file (for example `so/features/<name>_history.py`) that
imports the frozen one if it needs it; the frozen file is never edited. `tests/test_tools.py::test_frozen_helpers`
recomputes every registered design's helper hash and fails when a frozen file changed; it also requires every file in
a registered helper hash to be listed in this table.

**Protected helpers** (`protected_paths.txt`, for example `so/core/rolling_retrain.py`) are not in the helper hash:
they are part of the judge hash. A design may import them; changing them is a judge pull request (Nicolas), never
the coder's.

## Design helpers

### RuleDesign (`from so.features.rule_design import RuleDesign`)
- Purpose: the decide of an exit / re-entry rule on the trailing-stop engine; a subclass writes only the two rules.
- Contract: the design module sets `ENGINE_NAME = "trailing_stop"` and `MAX_CASH_SESSIONS`; the subclass sets
  `COLUMN_LIST` (TSDAY columns, kept in `self.history`, a `DailyHistory`) and implements `get_exit_bool(row, view)` and
  `get_reentry_dict(row, view, state)` -> `{"reentry_bool", optional "exit_block_sessions", "require_fresh_exit",
  "reentry_reason"}`; optional `update_extra(view)` keeps another history (for example a `VixPrevHistory`).
  `decide(view)` returns `target_weight` (1.0 when the re-entry fires, else NaN), `flatten_bool` (today's exit signal;
  the engine sells only while invested), `trail_multiple` and `volatility` None (no stop). The re-entry rule is asked
  only in cash after a sale (`last_exit_session` set). Without today's TSDAY row: `{"target_weight": NaN,
  "flatten_bool": False}`. `get_since_exit_arr(column, state)` gives a column from the exit session through today.
  Engine snapshot (`view.get_engine_state_dict()`): `in_position`, `share_count`, `last_exit_session`,
  `last_exit_reason`, `last_exit_fill_price`, `cash_session_count` (this decision included). Sees only the view.
- Use when: a daily rule that is invested by default, sells on a signal and buys back on another. Not when: a
  fractional weight (use the `fractional` engine with your own `decide`, as exp05) or a minute signal (exp01, exp14).
- Protected: no; **frozen** (`5a503394…`). Extend with a new module, never change.
- Tests: no direct unit test; exercised by `tests/test_experiments.py::test_every_candidate_runs`, `test_mechanics`
  (exp03, exp04, exp06 rules by hand) and `test_lookahead` (exp12).
- Used by: exp03, exp04, exp06, exp07, exp12 (exp13 through exp12).
- Added: before the catalog (catalogued 2026-12-03).

### get_value_float, get_light_count_int (`from so.features.rule_design import get_value_float, get_light_count_int`)
- Purpose: read a feature with a neutral value when it is missing; count "warning lights" that are on.
- Contract: `get_value_float(row, column, nan_value)` -> float (the neutral value when the cell is NaN or absent).
  `get_light_count_int(row, light_dict)` with `light_dict = {name: (feature, "<" | ">", threshold)}` -> int; a
  missing feature is an off light. Today's row only.
- Use when: rule thresholds on today's TSDAY row. Not when: a rule over past rows (use `self.history.value_arr`).
- Protected: no; **frozen** (`5a503394…`).
- Tests: as RuleDesign (exp04, exp07, exp12 candidates).
- Used by: exp03, exp04, exp06, exp07, exp12.
- Added: before the catalog (catalogued 2026-12-03).

### DailyHistory, get_day (`from so.features.view_history import DailyHistory, get_day`)
- Purpose: keep the TSDAY rows a design has received, copying only what is new at each call.
- Contract: `DailyHistory(column_list, source_str="TSDAY")`; `update(view)` appends the rows from
  `view.get_new(source)` and returns today's row as `{column: float}`, or None when today's row is missing (call it
  once per decision, first: within one decision `get_new` returns the same rows again, so a second call appends them
  twice). `value_arr(column)` -> every received value in date order (a copy, ending with today);
  `date_list` -> the dates (`datetime.date`). `get_day(value)` -> `datetime.date` from a str, date or Timestamp.
  Never reads a file; sees only the view. The source must be in the design's `DATA_SOURCE_LIST`.
- Use when: any daily design that needs today's TSDAY row or a trailing window of a TSDAY column. Not when: the
  values are already a TSDAY column for today (read the row) or a minute design.
- Protected: no; **frozen** (`5a503394…` with rule_design.py, `9fccce78…` alone).
- Tests: no direct unit test; exercised through RuleDesign and exp05 in `tests/test_experiments.py`
  (`test_every_candidate_runs`, `test_mechanics`: exp05 weights inside [floor, 1]).
- Used by: exp05 directly; every RuleDesign design through `self.history`.
- Added: before the catalog (catalogued 2026-12-03).

### VixPrevHistory (`from so.features.view_history import VixPrevHistory`)
- Purpose: today's `vix_level_prev`, `vix_term_prev` and `vix_pct250_prev`, the same definitions as
  `so.features.vix_features`, built inside the design from the view.
- Contract: `VixPrevHistory()` (defaults `vix_config.STALE_MAX_SESSIONS`, `vix_config.PCT_WINDOW_SESSIONS`);
  `update(view)` -> the three values (NaN when unknown; the previous date's close, at most STALE_MAX_SESSIONS
  sessions old); `level_since_arr(session)`, `term_since_arr(session)` -> values from that session through today.
  Needs `VIX_DAILY` and `VIX3M_DAILY` in the design's `DATA_SOURCE_LIST`. The first call computes every earlier
  session of the view, later calls one session each.
- Use when: a VIX level, term-structure or percentile rule. Not when: another VIX quantity (a new module; see the
  data dictionary for the sources).
- Protected: no; **frozen** (`5a503394…`, through view_history.py).
- Tests: `tests/test_experiments.py::test_vix_history` (equal to `so.features.vix_features` on every session; design
  `tests/runner_vix_history_design.py`).
- Used by: exp12 (exp13 through exp12).
- Added: before the catalog (catalogued 2026-12-03).

### get_train_window_start_ts, TRAIN_WINDOW_MONTH_DICT (`from so.core.rolling_retrain import get_train_window_start_ts, TRAIN_WINDOW_MONTH_DICT`)
- Purpose: the first day of a pre-registered training window for a model refit, and each window's length in months.
- Contract: `get_train_window_start_ts(retrain_decision_ts, window)` with window in `TRAIN_WINDOW_ALLOWED_LIST`
  (`6M`, `2Y`, `3Y`, `5Y`, `10Y`, `ALL`) -> midnight New York of (retrain day - window), or None for `ALL`; an unknown
  window raises. `TRAIN_WINDOW_MONTH_DICT` gives months (`ALL` = 10**9, the longest in a tie break). The module's
  docstring holds the retraining rules (weekly default, labels known strictly before the decision bar, no fill of an
  unfinished label); `get_retrain_session_list` gives the refit sessions.
- Use when: a model design with a rolling window (the template `experiments/_template/` shows the whole pattern,
  with labels through `view.get_labels`). Not when: a rule design.
- Protected: **yes** (judge hash, not helper hash); a change is a judge pull request.
- Tests: `tests/test_rolling_retrain.py::test_retrain_sessions`, `test_template_refit_log`; the runner's
  `tests/test_runner_minute.py::test_model_windows_and_label_door`.
- Used by: exp02; the template.
- Added: before the catalog (catalogued 2026-12-03).

### parse_TSBAR_cell_pdf, get_delta_col_str (`from so.features.barrier_labels import parse_TSBAR_cell_pdf, get_delta_col_str`)
- Purpose: read the barrier label source TSBAR: a delta's column name, and its cells split into parts.
- Contract: `get_delta_col_str(delta)` -> the column name with 4 decimals (0.001 -> "0.0010").
  `parse_TSBAR_cell_pdf(cell_series)` -> DataFrame `exit_bar_count` (int), `exit_price` (float), `exit_reason` (str),
  same index. Pure functions on rows the design already received through `view.get_labels`. The rest of the module
  builds the label files in the pipeline (it reads files): not for designs.
- Use when: a minute model trained on TSBAR labels. Not when: daily designs.
- Protected: no; **frozen** (`a533627f…`).
- Tests: `tests/test_pipeline_shared.py::test_label_simulator_consistency`; `tests/test_experiments.py::test_exp01_model`.
- Used by: exp01.
- Added: before the catalog (catalogued 2026-12-03).

### get_expected_net_return_arr (`from so.core.trade_execution import get_expected_net_return_arr`)
- Purpose: the expected net return of a barrier trade from its take-profit probability, after slippage and fees.
- Contract: `(tp_proba_arr, price_arr, delta, rr_ratio=config.RR_RATIO, slippage and fee defaults from so.config)`
  -> array. Pass a price known at the decision bar (its close), never the next open. Time-limit exits count as stop
  losses.
- Use when: ranking barrier entries by expected value. Not when: a design whose costs the engine already applies.
- Protected: **yes** (judge hash).
- Tests: `tests/test_pipeline_shared.py::test_costs`.
- Used by: exp01.
- Added: before the catalog (catalogued 2026-12-03).

### so.config (`from so import config`)
- Purpose: the shared constants (costs, label horizon, session times, folds).
- Contract: read them; never copy a value into an experiment (the experiment's `config.py` reads `so.config`); a
  design that rewrites one stops the run (`so/runner/guard.py`, module guard).
- Protected: **yes** (judge hash).
- Used by: every experiment's `config.py`.
- Added: before the catalog (catalogued 2026-12-03).

### get_session_price_dict, stateless trigger window (`experiments/exp17_index_reversal/design.py`; kept in the experiment, not shared)
- Purpose: official closes and decision-bar prices of the last sessions before the decision session, so a rule can judge
  each earlier session by its own decision-bar price and apply "out for H sessions after a trigger" without state.
- Contract: `get_session_price_dict(bar_dict, session_idx, first_session_idx)` -> `{"close_arr", "decision_price_arr"}`
  for sessions first .. session_idx - 1, from `session_start_idx_arr` (last bar of session k = start of k+1 minus 1;
  decision bar = last bar minus `so.config.DECISION_BAR_OFFSET_FROM_END`, never before the session start), so it works
  on a view built at one session and on a half day. The decision session's own P is `close_arr[view.decision_bar_idx]`.
  "Out while t < out_until" equals "a trigger fell in t-H+1 .. t": recompute the trigger of those sessions each call.
- Use when: a daily 0/1 rule over the last few sessions' prices. Not when: a long look-back (cost grows with the
  window) or a rule needing a different bar than the decision bar.
- Protected: no (an experiment file); not an `so/` helper, so not in any helper hash.
- Tests: `tests/test_experiments.py::test_exp17_decision_bar`, `test_exp17_holding_equals_counter`
- Used by: exp17
- Added: 2026-12-10, pull request of branch agent/exp17-index-reversal

### Stateless month-end schedule (`experiments/exp18_season_opener_exit/design.py`; kept in the experiment, not shared)
- Purpose: a weight set at each month-end decision and kept until the next one, without state in the design object, so a
  view built at any one session gives the weight in force there.
- Contract: at session t, the latest month-end decision falls in month d = this month when `is_month_end_session_bool`
  (`calendar_rules.py`: weekdays less scheduled NYSE holidays, known in advance, never read from later sessions), else
  the month before. `get_session_price_dict(bar_dict, session_idx, first_session_idx)` gives the official closes and
  decision-bar prices of earlier sessions (as in exp17); the month-end session of an earlier month is the last session of
  the month in `bar_dict["session_date_list"]`. The month being decided uses P_t, and a weight kept after that month-end
  keeps the P of that session (not the finished month's close). `get_opener_return_list` / `get_signal_float` /
  `get_weak_bool` (threshold with a 1e-9 tolerance) are pure functions.
- Use when: a rule decided once a month (or quarter) on closes and held in between. Not when: a long look-back beyond
  `LOOKBACK_SESSION_COUNT_INT` sessions (1000; a month at the window's start is not counted) or a rule needing another bar.
- Protected: no (an experiment file); not an `so/` helper, so not in any helper hash.
- Tests: `tests/test_experiments.py::test_exp18_reference_on_random_paths` (against an independent stateful
  implementation of the plan's schedule), `test_exp18_mechanics`, `test_exp18_no_lookahead`
- Used by: exp18
- Added: 2026-12-10, pull request of branch agent/exp18-season-opener-exit

### Month-end decision on a vintage source, recomputed as of its own moment (`experiments/exp19_yield_curve_screen/design.py`; kept in the experiment, not shared)
- Purpose: a weight set at each month-end decision from a vintage feature source (here `TREASURY_10Y` and `TBILL_3M`) and kept
  until the next one, without a schedule in the design object, so a view built at any one session gives the weight in force.
- Contract: the latest month-end decision is this session when `is_month_end_session_bool` (`calendar_rules.py`) says so, else
  the last session of the month before in `bar_dict["session_date_list"]`. For an earlier session k the moment is the label of
  its decision bar plus one minute (`session_start_idx_arr[k + 1] - 1` minus the shared offset, never before the session's first
  bar; `Design.get_decision_moment_ts`), and `view.get(source, moment, columns)` returns each observation's release known then,
  so a later release or revision never enters a kept weight. `get_counting_value_float(pdf, session_date)` is the latest
  observation with a value and an age of at most 10 calendar days (exactly 10 counts); `get_out_bool(spread, theta)` is
  `spread < theta + 1e-9`. A decision with a series that does not count returns None and the decision before it is used.
  A decision is remembered per session index in the object (a pure function of what was known then).
- Use when: a monthly rule on registered vintage series held in between. Not when: a long look-back beyond
  `LOOKBACK_SESSION_COUNT_INT` sessions (1000), or one object reused across streams of different data (the memory is per object).
- Protected: no (an experiment file); not an `so/` helper, so not in any helper hash.
- Tests: `tests/test_experiments.py::test_exp19_no_lookahead`, `test_exp19_freshness_and_values`, `test_exp19_mechanics`,
  `test_exp19_reference_on_random_paths` (against an independent stateful implementation)
- Used by: exp19
- Added: 2026-12-15, pull request of branch agent/exp19-yield-curve-screen

### Synthetic rate frames and a view with fed sources (`tests/test_experiments.py`: `get_exp19_frame_dict`, `get_exp19_view`)
- Purpose: tests of a design that reads `TREASURY_10Y` or `TBILL_3M` on synthetic data.
- Contract: `get_exp19_frame_dict(first, last, spread_func, b3_func, ...)` -> frames in the FRED layout (`TBILL_3M_COLUMN_STR_LIST`)
  with the DTB3 clock (the next weekday 16:30 New York), optional skipped days, days with no value, revisions and release
  overrides; `get_exp19_view(ohlcv_array_dict, session_idx, frame_dict)` -> a `DecisionView` at the runner's decision bar with each
  source fed through `SourceFeed` and advanced to that moment. `get_context` adds `get_exp19_rate_frame_dict` for any design that
  declares one of the two sources, so `test_every_candidate_runs` and `test_lookahead` work for it.
- Protected: no.
- Used by: exp19 tests.
- Added: 2026-12-15, pull request of branch agent/exp19-yield-curve-screen

## Runner interfaces a design uses

### The design module (`docs/RUNNER_DESIGN.md`, "What a new experiment writes"; template `experiments/_template/design.py`)
- Purpose: what the runner reads from `design.py`; everything else (replay, selection, baselines, look-ahead, verdict,
  report) is the runner's and is never copied.
- Contract: module constants `EXPERIMENT_NAME`, `PROTOCOL_VERSION` (from the experiment's `config.py`),
  `CANDIDATE_LIST`, `PERIOD_RULE`, `SELECTION_RULE`, `CANDIDATE_TIE_VALUE_DICT`, `DATA_SOURCE_LIST` (registered names,
  `docs/agents/DATA_DICTIONARY.md`), `ENGINE_NAME` (`trailing_stop` | `fractional` | ...) with its parameters
  (`INITIAL_WEIGHT`; `MAX_CASH_SESSIONS` or `DEAD_BAND`; optional `INTRADAY_DECISION_TIME_LIST`), and
  `get_candidate_design(candidate)` -> a fresh object with `DATA_SOURCE_LIST`, `ENGINE_NAME` and `decide(view)`
  (daily) or the minute signal; a model adds `fit`. Design code runs behind the guard: no files, no subprocess, no
  network, no change to `so.*`.
- Tests: `scripts/check_experiment_ready.py`; the preflight in `tests/test_experiments.py::test_every_candidate_runs`.
- Added: before the catalog (catalogued 2026-12-03).

### DecisionView (`so/runner/view.py`; the runner passes it, a design never builds one)
- Purpose: everything knowable at the decision moment, and nothing after it.
- Contract: `decision_ts`, `session_date`, `session_idx`, `intraday_time_str` (None at the 15:58 call);
  `get(source, as_of_ts=None, columns=None)` -> feature rows with `available_ts <= as_of` (a vintage source: the
  release known then); `get_labels(source, known_before_ts=None, columns=None)` -> label rows with `label_known_ts`
  strictly before the cutoff; `get_new(source, columns=None)` -> rows added since the previous decide call (the first
  call: all visible rows); `get_bar_array_dict()` -> SPY bars through the decision bar (read-only);
  `get_engine_state_dict()` -> a copy of the engine snapshot. An undeclared source, the wrong door (`get` on a label
  source) or a cutoff after the moment raises.
- Tests: `tests/test_runner*.py` (protected).
- Added: before the catalog (catalogued 2026-12-03).

## Test helpers

### Synthetic data (`from synthetic_data import get_synthetic_ohlcv_pdf, get_synthetic_index_daily_pdf, get_synthetic_index_minute_pdf`)
- Purpose: market-like data for tests; real data never enters a test.
- Contract: `get_synthetic_ohlcv_pdf(date1, date2, start_price=100.0, minute_vol=0.0008, seed=0)` -> SPY-like minute
  bars on the market schedule (New York time, cents); `get_synthetic_index_daily_pdf(date1, date2, start, seed)` and
  `get_synthetic_index_minute_pdf(...)` -> VIX-like series in the loaders' formats. Deterministic per seed.
- Protected: **yes** (`tests/synthetic_data.py`); not judge.
- Used by: `tests/test_experiments.py` and the runner suites.
- Added: before the catalog (catalogued 2026-12-03).

### The experiment test harness (`tests/test_experiments.py`)
- Purpose: run a new design on synthetic data the way the runner does, without writing a runner loop.
- Contract: register the design module in `DESIGN_LIST`; `test_every_candidate_runs(..., design_list_in=[module])`
  runs the preflight and a full stream per candidate (finite result); `test_lookahead(..., design_list_in=[module])`
  runs the runner's look-ahead check; the experiment's own tests are named `test_expNN_*` and end with `passed(...)`.
  `python tests/run_all_tests.py --experiment expNN` runs only these. The module docstring lists what is verified.
- Protected: no.
- Used by: every experiment.
- Added: before the catalog (catalogued 2026-12-03).

## Not design components

Pipeline code in `so/features/` (`snapshot_features.py`, `context_features.py`, `daily_features.py`,
`vix_features.py`, `ohlcv_data_utils.py`, `tf_ohlcv_tools.py`, `buy_eval_utils.py`, `plot_ohlcv_utils.py`, and the
file-building part of `barrier_labels.py`) builds the registered sources that Nicolas's view refresh writes. A design
reads their outputs through the view (TSDAY, TSCTX, ...; `docs/agents/DATA_DICTIONARY.md`), never recomputes them from
files (the guard refuses file access). Importing an unprotected one would also freeze it in the design's helper hash:
ask in the plan first.
