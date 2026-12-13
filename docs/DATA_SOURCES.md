# Data sources (point-in-time)

Decided by Nicolas on 2026-10-11. Every value of every dataset has an `available_ts`: the moment it could have been known.
A decision at `decision_ts` may use only values with `available_ts <= decision_ts`. Designs read data through
`so.core.point_in_time.DataContext`. In the holdout runner that is the only door, so the whole-session cut and the
perturbation check cover every source. Labels may look forward. A model trained at time t uses only rows whose
`label_known_ts` is before t (`DataContext.get_labels`).

The code and the evidence for the clocks already in the registry are in `so/core/point_in_time.py`. The columns and types
of every registered source, with coverage dates, are in `docs/agents/DATA_DICTIONARY.md` (2026-12-03).

## How to register a source

Add one entry to `SOURCE_SPEC_DICT` in `so/core/point_in_time.py` before any design reads the source. An unregistered
name raises. The entry has:

| Field | What to write |
|---|---|
| name | Short stable id (`SPY_1MIN`, `VIX_DAILY`, …) |
| loader | The existing function that reads the files. The holdout runner does not let a design call it. |
| time zone | `America/New_York` unless the source is stored in another zone |
| timestamp convention | What the timestamp means, with the evidence (a file, a session, a vendor note). Not an assumption. |
| availability rule | The function that adds `available_ts` to every row |
| revision policy | `not revised`, with the reason, or `vintage`: the first print is stored, and each revision is a new row with its own `available_ts` |
| role | `feature` or `label` |
| holdout | The existing guards. Development stops at the window start. The runner stops at the window end. |

When the evidence is unclear, choose the later time. The default for a 1-minute bar whose label might be the start or
the end is the start, so `available_ts = label + 1 minute`. The default for a VIX-family daily bar is that date at
16:15 America/New_York. If a daily print's release time is in doubt, use the next session's open.

`add_available_ts_pdf` stamps a frame. `get_as_of_pdf` keeps rows with `available_ts <= as_of_ts`. `DataContext.get`
is the feature door. A label source raises there. `DataContext.get_labels` keeps rows with `label_known_ts` strictly
before the cutoff. `check_feature_available_ts` raises when a feature row's `available_ts` is after its decision.

## Sources registered now

| Name | Role | Availability | Revision |
|---|---|---|---|
| `SPY_1MIN` | feature | bar start; knowable one minute later | not revised |
| `VIX_1MIN` | feature | bar start; knowable one minute later | not revised |
| `VIX_DAILY` | feature | the bar date at 16:15 New York | not revised |
| `VIX3M_1MIN` | feature | bar start; knowable one minute later | not revised |
| `VIX3M_DAILY` | feature | the bar date at 16:15 New York | not revised |
| `SPY_DIVIDENDS` | feature | `available_ts` stored on each row: a first release at the ex-date's 09:30 New York open; a correction at the time it was retrieved | vintage, key `ex_date, distribution_type` |
| `TBILL_3M` | feature | `available_ts` stored on each row: the later of FRED's first posting (ALFRED vintage date) and the next US federal business day after the observation, at 16:30 New York; before ALFRED's earliest vintage (about late 2005), the next federal business day at 16:30 | vintage, key `observation_date` |
| `TREASURY_10Y` | feature | the same clock as `TBILL_3M` (FRED DGS10, written with the DTB3 layout, data contract version 3) | vintage, key `observation_date` |
| `TSIND` | feature | end of the snapshot bar; a swing stored on its own bar waits `PA_EXTREMA_ORDER` bars (3) | not revised (cache recomputed from the bars) |
| `TSSEG` | feature | same; the snapshot shows a swing only after it is confirmed | not revised |
| `TSCTX` | feature | end of bar t; the row uses only bars `<= t` | not revised |
| `TSDAY` | feature | end of the decision bar. Forward-return columns and the after-decision columns (`fill_open`, `session_high`, `session_low`, `session_close`) are not served on this path | not revised |
| `TSDAY_FWD` | label | same TSDAY files; `label_known_ts` is the end of session i + `LABEL_HORIZON_SESSIONS` (the label sells at that close); unfinished rows dropped | not revised |
| `TSBAR` | label | `label_known_ts` is the end of the bar where TP or SL was hit, or the end of the horizon | not revised |

**SPY dividends and the 3-month T-bill rate** (approved by Nicolas on 2026-11-08, research-integrity rule 2). They are
written into the quarantine by the ingest repository `stock_overflow_infra` (data contract version 2, now
version 3 with DGS10; `docs/DATA_CONTRACT.md` there) and reach the view only through the refresh. The files carry their own `available_ts`, and
`date` is its New York date, so the refresh's row cut on `date` and the registry's guard agree. `so.core.external_data`
reads them and refuses another contract version.
- Dividends: State Street's historical-distributions file, cross-checked against Yahoo Finance (amounts within 0.0005 USD;
  Nasdaq gives no history for SPY). Disagreements are settled from State Street's filings and recorded in the quarantine.
  The 09:30 ex-date clock assumes the amount was public by that open. State Street announces before the ex-date, but this
  cannot be proven for every past row.
- T-bill: FRED DTB3 (H.15 secondary market, discount basis, percent). `value_pct` is NaN where FRED published no value.
- 10-year Treasury (registered 2026-12-13 for idea M3; data contract version 3): FRED DGS10 (H.15, constant maturity,
  investment basis, percent), in `store01_rawzone/fred_dgs10/dgs10.csv` with the DTB3 columns, key, kinds and clock, read by
  `so.core.external_data.read_treasury_10y_pdf` with the same checks. A feature only; the engine does not use it.
- The accounting uses of both (dividends credited on the ex-date to the shares held at the previous close; cash earning
  day t's rate from close t to close t+1, converted to an investment yield) belong to the engine (R4b). They are not
  design inputs and do not use these feature clocks.

The SPY evidence is the raw files: 2005-01-03 has 390 bars from 09:30 through 15:59, and the half day 2005-11-25 has
210 bars from 09:30 through 12:59. That is a start label. Raw SPY files are named by year, month or day
(`ohlcv_data_YYYY.csv`, `ohlcv_data_YYYYMM.csv`, `ohlcv_data_YYYYMMDD.csv`). Their `date` column disagrees with
`timestamp` on 21 sessions of 2005-2008 and is not used. The 2006 SPY file has an extra `highest_val` column. VIX 2005-10-03 runs 09:31 through 16:14, and VIX3M
2009-08-12 runs 09:31 through 15:59. The inventory says that label is not proven, so the same later rule is used.
VIX daily timestamps are midnight New York (observed on 2005-10-03). The decision moment is the end of the 15:58 bar,
15:59:00, which is the decision bar `so.features.daily_features` uses; the fill is the open of the next bar.

## Sources the project may add later

These are not registered and must not be downloaded until Nicolas approves the source (research-integrity rule 2).
The registration pattern is fixed now so a later design does not invent a clock after seeing results.

**Daily macro series** (a release calendar). `available_ts` is the official release time, not the period the number
describes. A figure for March that is released in April is invisible until the April release. If the agency revises
the number, the policy is `vintage`: store the first release, and store each revision as a new row with its own
`available_ts` (an ALFRED-style history). `get_as_of_pdf` returns the release that was the latest one known at the
decision, not the latest revision that exists today.

**News or text.** `available_ts` is the publish time plus a delay. The delay covers the time until the item could
actually have been seen (a wire delay, or the time until the next decision bar). A timestamp that is only a calendar
day uses the end of that day, not the open. The body is not revised in place; a correction is a new row with its own
`available_ts`.

**Values a model produced** (decided 2026-12-08, `docs/STAGE1_RESEARCH_PLAN.md` section 1.1 point 11; none
registered yet). A score a language model gave a news item is a feature like any other, with two more rules. Each row
names the model, its vintage and its training cutoff, and rows dated before that cutoff are refused for decisions (the
model may remember what followed), unless the row comes from a point-in-time model vintage trained before the row's own
date. The model never runs inside design code: a protected data-building step computes the scores offline with one
registered recipe (model, vintage, prompt, how item scores become a value per decision time) and stores them; a new
recipe is a new source. `available_ts` is the item's own `available_ts` (above), or the time the score was computed if
that is later.

**Other dividend or rate series.** `available_ts` is the time the value was public. For SPY's dividends that is the
ex-date's open (registered above): a dividend first known on the morning of the ex-date is not available at the previous
session's 15:59 decision. For a rate, it is the publication time. If the series is revised, use vintage storage, as for
macro data.
