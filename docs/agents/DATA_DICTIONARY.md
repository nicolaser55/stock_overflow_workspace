# Data dictionary for the coder

Every registered source (`SOURCE_SPEC_DICT` in `so/core/point_in_time.py`): what a design gets, column by column, with
types and the clock that says when a row may be used. No values: the coder cannot read the data folder, and tests use
`tests/synthetic_data.py`, which builds frames of the same shape. Protected: Nicolas changes it. Written 2026-12-03 by hand
from the code (roadmap R5 decision 10) and checked against the column headers of the files on so-vm the same day. When
this file and the code disagree, the code wins: report it in the pull request.

## How a design reads data

- Declare the sources: `DATA_SOURCE_LIST = ["SPY_1MIN", "VIX_DAILY", ...]` in the design (`get_declared_source_name_list`).
  An undeclared source is refused.
- In the runner the design sees the view (`so/runner/view.py`): `get` (feature rows with `available_ts` at or before the
  moment), `get_new` (rows that became available since the design's previous call), `get_labels` (label rows with
  `label_known_ts` strictly before the moment; feature sources refuse it, label sources refuse `get`).
- The default decision moment is the end of the 15:58 bar (15:59:00 New York); the fill is the open of the 15:59 bar. On
  a half day both move one bar earlier (`so.features.daily_features`).
- Every row served carries `available_ts` (feature sources) or `label_known_ts` (label sources), added by the registry.
  `timestamp`, `available_ts`, `label_known_ts`, `date` and `decision_ts` are protected names: a design never writes them.
- All times are New York (`America/New_York`), timezone-aware. `date` is a `datetime.date` (the New York session date).

## Dates

| | Coverage start (first session in the data) |
|---|---|
| SPY minute bars, and every derived cache (TSIND, TSSEG, TSCTX, TSDAY, TSDAY_FWD, TSBAR) | 2005-01-03 |
| VIX minute and daily | 2005-10-03 |
| VIX3M minute and daily | 2009-08-12 (not 2007 as in Cboe's own history: no term structure before this) |
| SPY dividends (`date` of the first row) | 2005-03-18 |
| 3-month T-bill (`date` of the first row) | 1954-01-05 |

**Development span.** The development view holds every session before the active holdout window
(`records/holdout_windows.csv`: `w20250814_20260813`, 2025-08-14 to 2026-08-13), so its last session is 2025-08-13.
A run's development data ends `embargo_sessions` sessions before the window start (`so/core/development_span.py`,
`so/runner/periods.py`); the folds it evaluates are set there and in `docs/RUNNER_DESIGN.md`. The window and later dates are
not readable in development. A column that needs n previous sessions is empty (NaN) for the first n sessions of a
source.

## Raw sources

### SPY_1MIN (feature): SPY one-minute bars, regular hours
Loader `so.core.raw_data.get_complete_ohlcv_pdf`. One row per minute, 09:30 to 15:59 (to 12:59 on a half day; 390 bars on
a full day). `timestamp` is the bar start; `available_ts` = timestamp + 1 minute. Not revised.

| Column | Type | Meaning |
|---|---|---|
| `timestamp` | datetime (NY) | bar start |
| `open`, `high`, `low`, `close` | float | price, USD (IBKR, corrected once for bad ticks: `records/bad_tick_corrections.csv`) |
| `volume` | int | shares traded in the bar |
| `date` | date | session date |

In the runner the design gets SPY as arrays through the view rather than as this frame (`docs/RUNNER_DESIGN.md`).

### VIX_1MIN, VIX3M_1MIN (feature): index one-minute bars
Loader `so.features.vix_features.read_vix_1min_pdf` (series `vix` or `vix3m`). `timestamp` is the bar label, treated as
the start (not proven, `docs/DATA_SOURCES.md`); `available_ts` = timestamp + 1 minute. The session window changes by era
(VIX from 03:15 since 2016, last bar 15:59 to 16:29; VIX3M 09:31 to 15:59 until about 2011, then to 16:14). Not revised.

| Column | Type | Meaning |
|---|---|---|
| `timestamp` | datetime (NY) | bar label |
| `open`, `high`, `low`, `close` | float | index level |
| `created_ts` | str | when the bar was downloaded (provenance, not a market time) |
| `date` | date | session date |

The raw files also hold `volume`; the loader drops it (an index has no volume).

### VIX_DAILY, VIX3M_DAILY (feature): index daily bars
Loader `so.features.vix_features.read_vix_daily_pdf`. One row per date; `timestamp` is midnight New York (a label);
`available_ts` = that date at 16:15 New York. Columns as the one-minute bars: `timestamp`, `open`, `high`, `low`, `close`,
`created_ts`, `date`. Not revised.

### SPY_DIVIDENDS (feature, vintage): SPY distributions
Loader `so.core.external_data.read_spy_dividends_pdf` (data contract version 2 of `stock_overflow_infra`). One row per
release of a distribution: a correction is a new row with its own `available_ts`, the first row stays; `get` returns the
latest release known at the moment (key `ex_date, distribution_type`). A first release is available at the ex-date's
09:30 open.

| Column | Type | Meaning |
|---|---|---|
| `date` | date | New York date of `available_ts` |
| `available_ts` | datetime (NY) | stored on the row (see above) |
| `ex_date`, `record_date`, `pay_date` | date | the distribution's dates |
| `declared_date` | date or NaT | empty when no source gives it |
| `amount_usd` | float | per share |
| `distribution_type` | str | kind of distribution |
| `currency` | str | currency of the amount |
| `vintage_kind` | str | `first_seen`, `rule_based_backfill` or `revision` |
| `ingest_run_id` | str | provenance |

### TBILL_3M (feature, vintage): 3-month T-bill rate, FRED DTB3
Loader `so.core.external_data.read_tbill_3m_pdf`. Secondary-market rate, discount basis, percent. One row per release
(ALFRED vintages; key `observation_date`). Available at the later of the vintage date and the next US federal business day
after the observation, at 16:30 New York.

| Column | Type | Meaning |
|---|---|---|
| `date` | date | New York date of `available_ts` (always after `observation_date`) |
| `available_ts` | datetime (NY) | stored on the row (see above) |
| `observation_date` | date | the day the rate describes |
| `value_pct` | float | rate in percent; NaN where FRED published no value |
| `vintage_realtime_start` | date | ALFRED vintage date |
| `vintage_kind` | str | `first_seen`, `rule_based_backfill` or `revision` |
| `ingest_run_id` | str | provenance |

### TREASURY_10Y (feature, vintage): 10-year Treasury yield, FRED DGS10
Loader `so.core.external_data.read_treasury_10y_pdf`. Constant-maturity yield, investment basis, percent (not a discount
rate). The same columns, key (`observation_date`), row kinds and clock as TBILL_3M: available at the later of the vintage
date and the next US federal business day after the observation, at 16:30 New York. NaN where FRED published no value.

The engine credits dividends and the cash rate itself (total returns); a design reads these sources only to use them as
features. The engine does not use TREASURY_10Y.

## Derived caches (computed from the SPY bars; not revised: a regeneration replaces them)

Rows from 2005-01-03, one file per session (TSDAY: one file). Each row of bar t uses only bars at or before t.
`available_ts` is the end of the row's bar (timestamp + 1 minute) unless said otherwise.

### TSIND (feature): indicators of each minute, from the session so far
Built by `so.features.snapshot_features` (`get_TSIND_dict`) from the growing snapshot of the session (bars 0..t, so it
starts cold every session). Swings are confirmed `PA_EXTREMA_ORDER` (3) bars later; the forward-shifted fields are read
from the previous row of the snapshot.

| Column | Type | Meaning |
|---|---|---|
| `timestamp` | datetime (NY) | bar start |
| `open`, `high`, `low`, `close`, `volume` | float, int | the bar |
| `avg_price` | float | (high + low) / 2 |
| `smooth_price` | float | rolling mean of `avg_price` (`PA_SMOOTH_WINDOW` 4), shifted forward inside the snapshot (hence read from the previous row) |
| `extremas_pp` | float | `avg_price` at confirmed swings, interpolated between them |
| `composite_price` | float | 0.4 × `smooth_price` + 0.6 × `extremas_pp` (`PA_COMPOSITE_BIAS`) |
| `composite_price_slope` | float | change of `composite_price` from the previous row |
| `trend` | float | −1, 0 or 1: slope below, within or above `PA_TREND_SLOPE_LIMIT` (0.01) |
| `segment` | float | number of the current run of equal `trend` values in the session (1 + trend changes so far) |
| `atr` | float | average true range (`PA_ATR_PERIOD` 10 bars) |
| `color` | int | 1 if close ≥ open, else −1 |
| `span`, `body_span` | float | high − low; abs(close − open) |
| `bot_wick_pct`, `body_pct`, `top_wick_pct` | float | lower wick, body, upper wick as shares of `span` (0 when `span` is 0) |
| `stoch_k`, `stoch_d` | float | stochastic oscillator (14, 3) |
| `macd`, `signal`, `histogram` | float | MACD (12, 26, 9) |
| `rsi` | float | RSI (14) |
| `bb_width`, `bb_bot`, `bb_mid`, `bb_top`, `bb_pct` | float | Bollinger bands (20 bars, 2 standard deviations); `bb_pct` = position of the close in the band |
| `dc_width`, `dc_bot`, `dc_mid`, `dc_top`, `dc_pct` | float | Donchian channel (20 bars); `dc_pct` = position of the close in the channel |
| `current_minima`, `current_maxima` | float | latest confirmed swing low and high |
| `ms_minima_trend`, `ms_maxima_trend`, `ms_trend` | str | market structure: `bullish`, `bearish` or empty |
| `ms_low_status`, `ms_high_status` | str | `bullish_BOS`, `bearish_BOS`, `bullish_CHOCH`, `bearish_CHOCH` or empty (break of structure, change of character) |
| `date` | date | session date |

### TSSEG (feature): swing segments of the session so far
Built by `so.features.snapshot_features` (`get_date_TSSEG_pdf`). A swing is on the row only after confirmation.

| Column | Type | Meaning |
|---|---|---|
| `timestamp`, `open`, `high`, `low`, `close`, `volume`, `avg_price` | | as TSIND |
| `cum_max` | float | running maximum high since the start of the data |
| `minima_count`, `maxima_count` | int | confirmed swing lows and highs in the session so far |
| `prev_seg_delta` | float | `avg_price` − price of the latest swing |
| `prev_seg_delta_pct` | float | `prev_seg_delta` / that swing price |
| `seg_cs_count` | int | bars since the latest swing |
| `seg` | int | swings in the session so far |
| `date` | date | session date |

### TSCTX (feature): context of each minute across sessions
Built by `so.features.context_features`. Uses previous sessions and the current session up to bar t.

| Column | Type | Meaning |
|---|---|---|
| `timestamp` | datetime (NY) | bar start |
| `minutes_since_open` | int | minutes since 09:30 (the 09:30 bar is 0) |
| `minutes_to_close` | int | minutes to the session's last bar (0 there; shorter on half days) |
| `day_of_week` | int | 0 Monday … 4 Friday |
| `overnight_gap_pct` | float | session open / previous session close − 1 |
| `prev_day_return_pct` | float | previous close / the close before it − 1 |
| `prev_day_range_pct` | float | (previous high − previous low) / previous close |
| `prev_day_high_dist_pct`, `prev_day_low_dist_pct` | float | close / previous high − 1; close / previous low − 1 |
| `intraday_return_pct` | float | close / session open − 1 |
| `daily_volatility` | float | standard deviation of the previous 20 daily close-to-close returns (`CTX_DAILY_VOLATILITY_SESSIONS`) |
| `relative_volume` | float | volume / mean volume at the same minute over the previous 20 sessions (`CTX_RELATIVE_VOLUME_SESSIONS`) |
| `ath_drawdown_pct` | float | close / running maximum high since the start of the data − 1 (0 at a new high) |
| `date` | date | session date |

### TSDAY (feature): one row per session at the decision bar
Built by `so.features.daily_features` (file `TSDAY_data.csv`). `available_ts` is the end of the decision bar. Previous
sessions are those present in the data (2007-07-02 is missing). **Not served on the feature path:** the label columns
(`fwd_*`, `y_fwd*`) and the after-decision columns `fill_open`, `session_high`, `session_low`, `session_close`; asking for
them raises.

| Column | Type | Meaning |
|---|---|---|
| `session_idx` | int | position of the session in the data |
| `date` | date | session date |
| `decision_ts` | datetime (NY) | start of the decision bar |
| `decision_idx`, `fill_idx` | int | bar indexes of the decision bar and the fill bar (decision + 1) |
| `decision_close` | float | close of the decision bar |
| `high_to_decision` | float | highest high of the session up to the decision bar |
| `session_open` | float | open of the session |
| `prev_day_return_pct`, `prev_day_range_pct` | float | as TSCTX |
| `intraday_return_pct` | float | decision close / session open − 1 |
| `daily_volatility` | float | standard deviation of the previous 20 daily returns |
| `volatility_ratio_20_60` | float | `daily_volatility` / standard deviation of the previous 60 daily returns |
| `ath_drawdown_pct` | float | decision close / running maximum high up to the decision bar − 1 |
| `return_<n>d` | float | decision close / close n sessions earlier − 1; n = 5, 20, 60, 120, 250 |
| `ma<n>_dist_pct` | float | decision close / mean close of the previous n sessions − 1; n = 50, 200 |
| `high<n>_dist_pct` | float | decision close / highest high of the last n sessions (today up to the decision bar) − 1; n = 60, 250 |
| `sessions_since_high60` | float | sessions since the highest high of the last 60 sessions (0 = today) |

### TSDAY_FWD (label): the forward label of TSDAY
The same file read as a label. `label_known_ts` is the end of session i + `LABEL_HORIZON_SESSIONS` (20), whose close is
the label's exit; rows whose horizon is not complete are dropped. Read only with `get_labels`.

| Column | Type | Meaning |
|---|---|---|
| `fwd_net_return_20d` | float | net return of buying at the fill (open + slippage) and selling at the close of session i + 20 (− slippage), with the per-share fees of `trade_execution.get_net_return_arr` |
| `y_fwd_positive` | float | 1 if `fwd_net_return_20d` > 0, else 0 |
| the TSDAY columns, `fill_open`, `session_high`, `session_low`, `session_close` | | as TSDAY; the after-decision columns are complete here |

### TSBAR (label): barrier outcome of a trade from each decision bar
Built by `so.features.barrier_labels`. One row per decision bar from 09:59 (entry at the 10:00 open,
`TRADING_START_DELAY_MINUTES` 30) to 15:58; the entry is the open of the next bar. Take profit at entry × (1 + d), stop
loss at entry × (1 − d × `RR_RATIO` (1.0)), time limit at the close of the last bar of the `MAX_HOLD_TRADING_DAYS` (10)th
session. `label_known_ts` is per row: the end of the latest exit bar across the row's delta cells (the bar where TP or SL
was hit, or the end of the horizon); a row with an unresolved cell is not finished. Read only with `get_labels`.

| Column | Type | Meaning |
|---|---|---|
| `decision_ts` | datetime (NY) | the decision bar (pairs with TSIND, TSSEG, TSCTX rows of the same `timestamp`) |
| `entry_ts` | datetime (NY) | the entry bar |
| `entry_price` | float | open of the entry bar, before slippage |
| `horizon_complete` | bool | the data holds the whole holding window |
| `rr_ratio` | float | stop-loss distance / take-profit distance |
| `<d>` (pattern) | str | one column per delta d in `config.FULL_DELTA_LIST`, written with four decimals (`0.0005` … `0.0200`, 32 columns; the 21 from `0.0010` to `0.0100` are `TRAIN_DELTA_LIST`, the rest diagnostic). Cell = `exit_bar_count|exit_price|exit_reason`: bars from entry to exit (−1 if unresolved), raw exit price before slippage (nan if unresolved), `TP`, `SL`, `TL` or `NA` |
| `date` | date | session date |

`barrier_labels.add_TSBAR_label_cols(pdf, delta_list)` parses the cells into, per delta: `y_tp_<d>` (1 take profit, 0
stop loss or time limit, NaN unresolved), `net_return_<d>` (after costs), `exit_bar_count_<d>`, `exit_reason_<d>`.

## Not registered

Anything else (macro series, news, other rates) is not a source until Nicolas approves it and it is registered first
(`docs/DATA_SOURCES.md`, "Sources the project may add later").
