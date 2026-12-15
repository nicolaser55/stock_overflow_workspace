# Stock Overflow: stage-1 research plan (ideas, budget ledger, data)

**Closed on 2026-12-16: section 9.** The rest of this document is kept as the record of how stage 1 was run.

*Written 2026-10-29 by Claude with Nicolas's decisions of the same day. It replaces the draft idea list of
2026-10-29 (`claude/IDEA_LIST_DRAFT_2026-10-29.md`, kept for history). **Nothing in the idea list has been tested on
our data**; "evidence" means what the cited authors report. Use this document when the roadmap reaches step R5
(`docs/AGENTIC_ROADMAP.md`). The agent tooling for that step is proposed separately in
`claude/PROPOSAL_2026-10-29_models_and_setups.md` (decisions pending there).*

**How to resume.** (1) Check that every prerequisite in section 3 is done. (2) Nicolas edits the idea list
(`docs/IDEA_LIST.md`): remove, add or reorder. (3) Collect the data of section 5 for the ideas that stay. (4) The ledger of
section 4 decides which ideas are still allowed; the planner picks among them, most promising first.

**Note (2026-11-04).** Written before the pilot scope (design 6.7): the verdict's N then counted the trial log only,
from the judge v1 freeze on (**since 2026-11-10 it counts the pilot designs again**: trial log and ledger together, 260
at the baseline); "existing experiments" in the family ledger means the nine as rerun at
the freeze, not their pilot versions. **Update (2026-11-10):** section 2 now gives the judge v1 baseline on total
returns (R4b); the earlier price-only numbers (cash at 0%) are kept in section 2.1 and marked as such where sections 6
and 7 quote them. All these numbers are Nicolas's records: the planner gets a numbers-free brief instead (roadmap R5). After the freeze, a few ideas from
this list are run by hand before the agents (roadmap, judge v1 freeze).

---

## 1. Decisions taken (Nicolas, 2026-10-29)

1. **Existing experiments count against their family's budget** (3 ideas per family, 5 variants per idea). They are
   assigned to families in section 4.
2. **Nicolas collects the extra data** (section 5) when the research reaches this stage.
3. **Dividends and T-bill interest are added before any agent runs** (roadmap step R4b), so every grade the planner
   sees is on a total-return basis.
4. **exp13's origin** is documented from the git history (section 7); the results log gets a note row.

Earlier decisions that bind this plan (design 2026-10-28): the planner picks the most promising idea first and sees
only grades; the coder never sees results; budget 5 variants per idea and 3 ideas per family; every variant is counted
in the multiple-testing N; a pass is frozen and paper-traded on data after its freeze date.

## 1.1 Decisions taken (Nicolas, 2026-11-17, after the codebase and pipeline review)

Taken before any design has passed the verdict. They are not amended after a result.

**Amended on 2026-12-08** (audit AUD-20261207, recommendation R-1; project document
`claude/DECISIONS_2026-12-08_r1_method.md`), before any design reached the lower tier: points 2, 4, 5 and 7, and new
points 10 and 11. No recorded result or verdict changes.

1. **Goal.** More total return than buy-and-hold after costs. Lower risk is not the aim (Nicolas already holds SPY
   and similar ETFs long term); the 90% band stays reported only. A long-only, unlevered strategy gains only by being
   in cash on sessions that would have lost, so a realistic edge is a few points a year at most.
2. **The multiple-testing bar stays as it is** (N with the pilot included, V frozen; no counting of "independent"
   designs). What it means: with N = 266, the frozen V and 42 scored quarters, a path needs a quarterly excess Sharpe
   ratio of about 0.58 over buy-and-hold, about 1.2 a year. A single untuned design would need about 0.5 a year on
   this span. Published timing effects, where they hold, are around 0.3-0.5 a year. **Any edge of the size published
   for long-only index timing is expected to fail it** (about 1.2 a year is needed at N = 274; published effects are
   about 0.3-0.5): the full verdict is a falsification screen. The lower tier (point 4) nominates, and the holdout and
   the live test carry the evidence (amended 2026-12-08). A fail on multiple testing alone is not evidence that an edge
   is absent. Each result is read by
   the parts that carry information: the return at zero and at standard slippage, the constant-exposure baseline, the
   plain random-timing count (draws at or above the path, of the registered draws) and consistency.
3. **A reported-only distance to the bar** in every report: the path's quarterly excess Sharpe ratio, the bar it was
   compared with, and the plain random-timing count. It changes no verdict and no grade; the grade file keeps its
   no-digits rule. Built in B9 part 2b (2026-12-02): `multiple_testing_dict.bar_quarter_excess_sharpe`, the smallest
   quarterly excess Sharpe ratio at which the deflated Sharpe probability reaches 0.95 with the path's quarters, skew
   and kurtosis and the verdict's V and N (`null` when undefined or unreachable), and one report.md line.
4. **A lower tier, "candidate for a small live test"** (decided 2026-11-17, before any result reached it; project doc
   `claude/RULE_2026-11-17_lower_tier.md`). Never called a pass; the full verdict stays the only pass; not part of the
   judge, not in the grades and not shown to agents. Nicolas reads it from `report.md` / `report.json`. A frozen design
   reaches it when all of these hold on its development run:
   (a) every verdict part passes except multiple testing and consistency: return strictly above buy-and-hold after
   standard costs; baselines (strictly above constant exposure and above at least 95 of the 100 registered random-timing
   draws, `random_timing_beaten_count`); look-ahead; and, **in place of consistency** (amended 2026-12-08, D9), the path
   is still strictly above buy-and-hold after costs once the sessions of its best rolling 12-month window (the window,
   among those the consistency rule uses, with the largest excess over buy-and-hold) are removed from both paths. The
   full verdict keeps consistency;
   (b) still strictly above buy-and-hold at $0.02 slippage (`cost_sensitivity_list`) and with cash at the T-bill yield
   minus 0.5% (`cash_rate_sensitivity_dict`);
   (c) the idea is in `docs/IDEA_LIST.md` with a published mechanism and out-of-sample evidence, recorded in the
   protocol before the first run; the version is 1.0 or a `bug-fix` amendment (not `data-dependent`), and "Derived
   from:" is `none`.
   **Computed in `report.json` `lower_tier_dict` (PR-J2)** (also one line in `report.md` and in Nicolas's e-mail; never
   in the grade, the status, `state.json` or `visible/`); part (c)'s reading of the idea list stays Nicolas's.
   Then: at most **two** such designs go to the holdout in stage 1, in the order they reach the tier (a third waits for
   stage 2). **A design that reaches the tier is frozen and evaluated once on its confirming data (point 5) before
   anyone studies what made it good**; after that Nicolas may study it. Any later design that uses an element learned
   from it carries `Derived from: expNN (element learned from its lower-tier result)`, is labelled data-dependent and
   cannot reach the tier itself; what the study learns stays out of agent lessons and briefs, or enters only as a
   numbers-free note Nicolas writes (amended 2026-12-08, D6). A holdout confirmation (point 5) allows a live test whose amount, length (about 2-3 months) and stop rule
   are written per strategy before it starts. What it means: (a) needs roughly an annual information ratio of 0.5; a
   no-edge design meets the random-timing condition about 5% of the time, so over the remaining experiments one may
   reach the tier by luck, and the holdout confirms a no-edge design about half the time. The tier is a small, bounded
   bet on weak evidence, not evidence of an edge. Checked on 2026-11-17 against every current result: none reaches it
   (exp13 fails consistency and is derived from exp12's results; exp14 is below buy-and-hold after costs).
5. **Holdout rule.** A holdout evaluation (12 months, once per design, run only by Nicolas) **confirms** a design when
   all three hold on the window: (a) the run is valid (the look-ahead check passes, no undeclared source was read);
   (b) its total return after costs (standard slippage and fees, dividends and T-bill interest on both sides) is
   strictly above buy-and-hold's; (c) it is strictly above the constant-exposure baseline's. Random timing,
   consistency and multiple testing are reported, not decisive: one year cannot support them. A design that fails is
   dropped; there is no second evaluation of it, on any window, or of a version derived from it after the result. A
   **confirmed** design may get a forward-only evaluation on sessions after its last one. **Confirming data** (amended
   2026-12-08, D4) are the sessions after the latest of: the training cutoff of every model that designed the design
   (`records/designing_models.csv`) or produced an input it reads; 2026-04-15 (the last date protocol-1.0 experiments
   read); and the design's freeze date. Today that is from 2026-07-01. The window is moved to cover them when the first
   design reaches the lower tier, not before; the mechanism is written with the refresh-and-slide procedure, before any
   slide. The repeat rule and the two-design cap are enforced by `so.core.holdout.check_evaluation_precondition_dict`
   (and `scripts/holdout_evaluate.py`, PR-J2, D8). A design with no
   edge beats buy-and-hold in a given year about half the time, so a confirmation means "not contradicted by new
   data"; a failure is the more informative outcome. The holdout report still applies the development verdict, which
   cannot pass on one year (consistency needs 24 decisive windows); its own label (`holdout_label_dict`: confirmed,
   not confirmed or invalid) is in the holdout report and the evaluation's print since B9 part 2b (2026-12-02).
6. **Other indices confirm; they do not search.** A design that reaches the lower tier or passes is tested frozen,
   without re-tuning, on similar indices (QQQ, IWM and others). No "any stock" support is built until a second symbol
   is actually needed; experiments come first.
7. **End of stage 1** (amended 2026-12-08, D5; this point is the only source of the rule): after **25 supervised
   experiments** or when the family budget (section 4) is spent, whichever comes first. Counted from exp14 (experiment
   1 of 25), hand-designed and agent experiments together. Reruns, pre-run fixes and amended versions of an experiment
   do not count as new experiments. Each plan states its purpose in one line, `Purpose: research` or
   `Purpose: pipeline learning`: pipeline-learning cycles teach how the automated pipeline should work and may use any
   eligible idea; **research ends earlier**, when the eligible ideas rated above "low" in `docs/IDEA_LIST.md` are
   spent. A lower-tier result from a pipeline-learning cycle is read with that label. **Review point:** after exp20,
   Nicolas decides whether research continues, with one paragraph written then (what was learned, what is left). If
   nothing reaches even the lower tier, that is the stage-1 result, recorded as a negative result with its size
   (point 10).
8. **Forward data.** Nicolas keeps downloading new data into the quarantine. The development view and the holdout
   window stay frozen (no `refresh_development_view.py`) until a deliberate refresh, so results stay comparable and
   the new months stay untouched by any experiment. The refresh and its slide rule are in `pipeline/README.md`.
9. **Research practice.**
   - Prefer ideas that trade rarely and stay invested most of the time: costs removed exp14's small gross gain.
   - Rank eligible ideas by expected turnover and by out-of-sample evidence (replications across periods and
     markets), not only by the size of the reported effect.
   - About 3-5 candidates per version (was about 3-15), so the plain random-timing count stays readable.
   - One prediction line in each protocol, written before the first run: the expected direction of the effect and
     the part of the verdict most likely to fail.
   - Two Claude reviews per experiment (brief and protocol; design and tests). The third is replaced by the
     readiness check and a diff showing that only the DRAFT marker changed.
10. **Scored span and power** (2026-12-08, D3 and D7). From the next new experiment version on, a **rule design** sets
   `FOLD_TRAIN_WINDOW_YEARS` to the smallest value its warm-up allows (the template's 1: scoring from about 2006), so
   the 2008-09 crash is scored; a **model design** keeps the training window its protocol needs; a source that starts
   later sets its own start. The convention "same scored span as exp14 and the frozen V" is retired (V stays the frozen
   reference: its dispersion is not smaller than a longer path's own sampling noise). exp14-exp16 keep their sealed
   settings. Such rows are not comparable in span with the nine baseline rows. Each protocol states, before its first
   run, `Scored span: from <first quarter> (reason)` and `Power: at a true annual edge of 0.5 over random timing, the
   random-timing condition alone passes with probability about P over this span`, with P about 49% over 10.5 years
   and about 71% over 19.5 years (audit M1, an estimate). At the end of stage 1, one paragraph states the size of edge
   the stage could have found.
11. **The text-data stage** (decided in principle 2026-12-08, T1-T9; built only after the stage-1 research
   concludes, except the forward collection of news, which starts now on the infra side). Its design is
   `docs/TEXT_DATA_PIPELINE.md` in `stock_overflow_infra`. The research rules, fixed now: a model that produced an
   input counts for the confirming data like a designing model (`records/input_models.csv`, created with the first such
   source); rows a language model produced are in-sample before that model's training cutoff, so the registry refuses
   them for earlier decisions unless they come from a point-in-time model vintage trained before the row's date; a model
   never runs inside design code (scores are computed offline by a protected data-building step and registered as a
   source); a scoring recipe (model, vintage, prompt, aggregation) is registered before any design reads it, and a new
   recipe is a new source; a text idea's out-of-sample evidence must be for an index or the market, or its protocol
   says why not; text designs count in the same N and face the same verdict and holdout; collected news is quarantine
   data, and items inside a holdout window are holdout data.

---

## 2. Baseline: the nine experiments under judge v1 (total returns, 2026-11-11)

**Reference baseline from 2026-11-16 (roadmap R4f):** judge commit `e4da312` (PR #47, R4e + R4f), N = 260, V frozen
(0.013139771685914705 over 80 designs). Reran 2026-11-15 in the order exp02, exp03, exp04, exp05, exp06, exp07, exp12,
exp13, exp01, no reset, under the rule `claude/RULE_2026-11-15_R4f_rerun_of_the_nine.md`: all nine EQUIVALENT to the
R4d final runs below. Every total return and failed part in the table is unchanged; all nine fail. Run ids:
`exp02_stop_reentry_20261115155747854506`, `exp03_ath_exit_20261115165249676430`,
`exp04_trend_exit_20261115172619121900`, `exp05_vol_scaled_exposure_20261115174711595785`,
`exp06_capped_regret_reentry_20261115180350301944`, `exp07_warning_lights_exit_20261115183241505900`,
`exp12_vix_fear_reentry_20261115184734993576`, `exp13_e1m1_robustness_20261115191757428426`,
`exp01_minute_entry_20261115193823172094`.

**R4d final baseline (2026-11-13/14), for the record:** judge `12142ab` (PR #42), V read from the frozen reference
`store04_experiments/judge/v_reference.json` (built under STOP just before the reset of 2026-11-13, backup
`reset_20261113_131212`). Rule stated 2026-11-13 before the rerun: each rerun equivalent to its previous run (decisions
and scoring numbers identical; other differences explained by N or V; the V inputs differing only in source, reference
hash and design count), and the reference rebuilt from the new trial log reproducing (80 designs, variance within
1e-12). Result: 9 of 9 equivalent, the reference reproduced exactly (difference 0.0); the deflated Sharpe probability
moved with V and stays far from a pass (largest exp13, 0.081, before 0.071).

**Superseded as the reference by the R4d final baseline (2026-11-13/14):** judge `12142ab` (PR #42), frozen V
reference `judge/v_reference.json` (V 0.013139771685914705 over 80 designs), N = 260 with the pilot, records reset
2026-11-13. Under the rule stated before that rerun, all nine are equivalent to the rows below (differences only through
V), so every total return and failed part in the table below still holds; the results-log rows of 2026-11-13/14 are the
current ones. From 2026-11-14 the verdict label is `pass` / `fail` and the return part passes only strictly above
buy-and-hold (roadmap R4e); none of the nine changes (none is in the 90-100% band).

Judge hash `b7ec40bc1d31be1f`, judge commit `c0924b9` (deployed), the verdict's N = 260 (pilot included, decided
2026-11-10), development records reset on 2026-11-10 with the kill switch set (PR #39). Total returns on both sides:
SPY dividends reinvested and T-bill interest on cash, for the strategy, buy-and-hold and the baselines (R4b).
Results-log rows of 2026-11-11. This rerun supersedes the 2026-11-09/10 one (judge `3b51ca4a3578852a`, N in queue
order, results-log rows PR #36, withdrawn by the reset note): every total return and failed part below is the same in
both; only the multiple-testing part's N changed, and it failed in both.

| Experiment | Family (sec. 4) | Prior-only vs buy-and-hold | Failed parts | Look-ahead |
|---|---|---|---|---|
| exp01_minute_entry | L | +131.61% vs +280.26% | return, consistency, baselines, multiple-testing | pass |
| exp02_stop_reentry | L | +194.57% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp03_ath_exit | X | +173.08% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp04_trend_exit | T | +86.10% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp05_vol_scaled_exposure | V | +196.47% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp06_capped_regret_reentry | T | +196.19% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp07_warning_lights_exit | T | +88.19% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp12_vix_fear_reentry | V | +167.89% vs +256.72% | return, consistency, baselines, multiple-testing | pass |
| exp13_e1m1_robustness | V (part of exp12's idea) | +344.27% vs +256.72% | consistency, multiple-testing | pass |

Notes:
- All nine fail the verdict; eight of nine lose to buy-and-hold on return. exp01's buy-and-hold differs because minute
  mode scores a different span. These returns are not comparable with section 2.1 (price returns, cash at 0%):
  buy-and-hold now also earns the dividends that time in cash misses.
- exp13 beats buy-and-hold on return only because its rule was selected after seeing the data (section 7); the verdict
  fails it on consistency and multiple testing, as on price returns.
- **N:** every run was judged at N = 260 (pilot included). In the superseded 2026-11-09/10 rerun, N grew in queue
  order (exp02 at 18, exp04 at 42); the equivalence check of exp02 and exp04 shows that only the multiple-testing part
  changed between the two (deflated Sharpe probability 0.025 -> 0.0038 for exp02, 0.00016 -> 0.000028 for exp04).
- exp06 was interrupted twice by Windows Update restarts and resumed the same run; its result equals the earlier one
  (roadmap, open item).
- **Deflated-Sharpe check on total returns (2026-11-10):** 10,000 no-skill draws on exp04 and exp02; the centered counts
  are at most 1.20 times the expected count (exp02 at N = 100; 1.04 at N = 260; exp04 at most 0.59). Below the 3x rule,
  so the DSR is kept; but on total returns it is about fair, no longer conservative as on price returns (at most 0.24).
  The counts are small (6 against 5 expected, 2 against 1.9), so these ratios are noisy.

### 2.1 Earlier baseline, price returns (phase C, 2026-10-28/29; withdrawn by the 2026-11-09 resets)

First valid baseline at the time. Judge hash `ad4a601ec218bc09`, judge commit `cc094bd`, run commit `1685b17`, N = 260 designs
tried. The rows of 2026-10-23..25 in `docs/RESULTS_LOG.md` were withdrawn by the 2026-10-25 audit; these replace them.
Every return reproduced the earlier run exactly; the only change is the new multiple-testing part of the verdict.

| Experiment | Family (sec. 4) | Prior-only vs buy-and-hold | Failed parts | Look-ahead |
|---|---|---|---|---|
| exp01_minute_entry | L | +101.73% vs +217.35% | return, consistency, baselines, multiple-testing | pass |
| exp02_stop_reentry | L | +148.41% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp03_ath_exit | X | +134.86% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp04_trend_exit | T | +45.46% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp05_vol_scaled_exposure | V | +148.95% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp06_capped_regret_reentry | T | +104.12% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp07_warning_lights_exit | T | +50.43% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp12_vix_fear_reentry | V | +128.78% vs +199.04% | return, consistency, baselines, multiple-testing | pass |
| exp13_e1m1_robustness | V (part of exp12's idea) | +273.85% vs +199.04% | consistency, multiple-testing | pass |

Notes: exp01's buy-and-hold differs because minute mode scores a different span. Returns are price returns with cash
at 0% (R4b changes this). exp13 beats buy-and-hold on return only because its rule was selected after seeing the data
(section 7); the verdict fails it.

What the exp02 report shows in detail (read 2026-10-29): Sharpe 0.686 vs 0.680, maximum drawdown −22.9% vs −34.2%,
about 77% average exposure, above 58 of 100 random-timing draws (needed 95), deflated Sharpe probability 0.003
(needed 0.95). Typical of the family: less risk, less return, no timing skill shown.

---

## 3. Prerequisites before the first agent cycle (roadmap)

- **R2** referee = the deployed commit; **R3** core fixes from the audit; **R4** results visible only as grades.
- **R4b** total returns: SPY dividends and T-bill interest on cash in the engine and the baselines (decided
  2026-10-29). **Done** (PR #31, 2026-11-09).
- **Full rerun of the nine experiments** after R2-R4b (one batch, exp01 included because its returns change too:
  about 3 hours for the eight daily ones plus 11-14 hours for exp01). **Done 2026-11-09/10** (section 2); the family
  ledger of section 4 is unchanged (no experiment was added or dropped).
- **Judge v1 freeze** (added 2026-11-04): R4b plus the deflated-Sharpe diagnostic; then the development records are
  reset (`scripts/reset_records.py`, the count of designs kept) and the nine rerun once, which is the baseline.
  **Done 2026-11-10** apart from the open items in the roadmap's freeze section.
- **A few hand-designed experiments** from this list (decided 2026-11-04), pre-registered and queued by Nicolas and
  Claude under the same rules, to check the queue, the grades and the status files in practice before agents rely on
  them.
- **R5** agent runtime chosen (proposal of 2026-10-29), file formats, planner and coder prompts, a numbers-free brief
  for the planner, and **no general internet for code-running agents** (decided 2026-11-04).

---

## 4. Family budget ledger (decided: existing experiments count)

Assignment by each experiment's primary mechanism (proposed by Claude 2026-10-29; Nicolas may move any). Variants
spent before the budget existed are not refunded or charged; they are already in N.

**A variant is a protocol version (decided by Nicolas on 2026-11-14).** Each idea has at most 5 versions, across all the
experiments filed under it (an experiment itself has at most three per family; a derived experiment such as exp13
spends a version of its source idea). Grid width is limited separately: about 3-5 candidates per version (2026-11-17;
was about 3-15), every candidate a design in N. Every new protocol carries `Family: <letter>, idea <id>, variant <k>
of 5`; since B9 part 2a (2026-12-01) the runner checks it against `records/family_ledger.csv` (one row per experiment
version: the version's row must equal the line, the idea's variants are unique and at most 5 and this one is the next,
a family holds at most 3 ideas), so the budget is enforced, not checked by hand (the nine older experiments are in it with
their short name as the idea id, exp13 as variant 2 of idea `exp12`); this table stays the readable view. The ledger row
(before the run) and this table are updated in Nicolas's selection pull request when the idea is selected, before the agent starts
(2026-11-18; earlier: in the pull request that brings the tests), and after the run in the records pull request. The nine
experiments below are protocol 1.0 and keep their assignment; they are not relabelled.

| Family | Ideas used | Slots left | Experiments | Eligible new ideas (`docs/IDEA_LIST.md`) |
|---|---|---|---|---|
| **T** Trend / time-series momentum | 3 | **0 (closed)** | exp04 (200-day exit), exp06 (trend or near-high exit + buy-stop re-entry), exp07 (warning lights) | none; T1-T4 parked |
| **V** Volatility and risk state | 2 | 1 | exp05 (realized-volatility scaling); exp12 + exp13 (VIX-based re-entry; exp08, the pre-reset VIX signal gate, belongs to the same idea) | none recommended: V1 deferred 2026-11-18 (post-publication dismissal), V2, V3 weak |
| **L** Learned models | 2 | 1 | exp01 (minute take-profit model), exp02 (trailing stop + model re-entry) | none proposed |
| **X** Anchors and highs | 2 | 1 | exp03 (sell near the all-time high); exp16 (X1 nearness to the 52-week high; variant 1 of 5, 4 candidates; selected 2026-12-06, run 2026-12-07, cycle 1 of R6; agent era: no grade here) | none left |
| **C** Calendar and event windows | 2 | 1 | exp15 (C2 pre-turn-of-month exit; variant 1 of 5, 4 candidates; run 2026-11-18: fail, behind buy-and-hold even at zero slippage, random timing at the median); exp18 (C6 earnings-season cycle; variant 1 of 5, 3 candidates; selected 2026-12-10, run 2026-12-10, cycle 3 of R6; purpose: pipeline learning; agent era: no grade here) | C3-C5 weak (screen 2026-11-18); C1 deferred 2026-11-17 |
| **I** Intraday | 1 | 2 | exp14 (I1 last-half-hour exit on weak days; variant 1 of 5, 6 candidates; run 2026-11-16: fail, the gain disappears after costs) | I2, I3 |
| **R** Short-term reversal | 1 | 2 | exp17 (R1 short-term overbought step-aside; variant 1 of 5, 3 candidates; selected 2026-12-10, run 2026-12-10, cycle 2 of R6; purpose: pipeline learning; agent era: no grade here) | R2 |
| **M** Macro and valuation | 1 | 2 | exp19 (M3 yield-curve spread screen; variant 1 of 5, 3 candidates; selected 2026-12-15, run 2026-12-15, cycle 4 of R6; purpose: research; agent era: no grade here) | M1, M2 (T3 could move here as a macro idea) |

Points to settle when resuming:
- exp12 + exp13 used 2 variants under one idea (two protocol versions in all: exp12 1.0 and the derived exp13 1.0;
  7 candidates). Counted as candidates, as first written on 2026-10-29, it was 7; superseded by the 2026-11-14 rule.
- If Nicolas prefers T3 ("trend gate with unemployment confirmation") it can be filed under M (its new element is the
  macro signal), using an M slot.
- Pre-reset experiments exp09-exp11 were planned but never run; they use no budget.

---

## 5. Data to collect (Nicolas, when the stage is reached)

Every new source is registered first (`docs/DATA_SOURCES.md`: loader, time zone, timestamp convention, availability
rule, revision policy). The availability clock is what keeps a rule from seeing a value before it was public.

| # | Data | Needed for | Availability to record | Notes |
|---|---|---|---|---|
| 5.1a | SPY dividends: ex-date, pay date, amount, 2005 → today | **R4b (before agents)** | ex-date open | Price data stays IBKR's; dividends are corporate-action data |
| 5.1b | 3-month T-bill rate, daily, 2005 → today | **R4b (before agents)** | next business day | The rate earned on cash |
| 5.2 | FOMC meeting and statement dates, scheduled **and unscheduled**, 2005 → today | C1, C3 | scheduled: when the calendar was published; unscheduled: the announcement time | |
| 5.3 | Macro release calendar (CPI, Employment Situation; date and time) | C3 | release time | |
| 5.4 | Unemployment rate **first releases** (vintages, e.g. ALFRED UNRATE) | M2 (T3) | release date | The revised series leaks future information |
| 5.5 | Shiller CAPE, monthly | M1 | with its publication lag | Low power in 20 years; lowest priority |
| 5.6 | 10-year Treasury yield (FRED DGS10), daily, with vintages | M3 | the DTB3 clock | Collected by `stock_overflow_infra` (data contract version 3); registered as `TREASURY_10Y` (2026-12-13, a judge change); in the development view since the refresh of 2026-12-14 |

Data we already have: SPY 1-minute bars from 2005, VIX and VIX3M (1-minute and daily; VIX3M starts later), the daily
feature set `TSDAY`. Ideas I1-I3, V1, X1, R1, R2, C2, C4, C5 need nothing new.
Note 2026-11-12: since R4c (merged 2026-11-11) the runner can express I1 and I2: a daily fractional design declares
`INTRADAY_DECISION_TIME_LIST` (e.g. `["15:30"]`) and decides at those times as well (`docs/RUNNER_DESIGN.md`,
"Intraday decision times"). Before R4c neither could be run as written.

---

## 6. The idea list

Moved to its own file on 2026-11-16: **`docs/IDEA_LIST.md`** (v1, agreed by Nicolas). It holds the constraints, the
ideas with their status, data needs and caveats, and the ideas considered and not recommended. The first
hand-designed experiment is **I1** (exp14, family I, idea I1); run 2026-11-16, fail (results log).

---

## 7. exp13's origin (from the git history, 2026-10-09)

- exp12 (VIX fear re-entry, 2026-10-09) tested six rules. Its honest prior-only path lost to buy-and-hold and exp12
  stopped. Looking back at the six rules, **E1M1** (exit below the 200-day average; also re-enter when VIX has fallen 15%
  from its peak since the exit) was the best: +314.80% vs +235.39% on 2015-2026, labelled "optimistic, best of 6".
- Nicolas then commissioned exp13 (2026-10-09) as a **data-dependent robustness study** of E1M1, overriding exp12's own
  "last VIX test" commitment. Its protocol discloses this (commit `afe6b42`).
- Its verdict (commits `c79e7b4` → `05ac8c3`, audited 2026-10-09): **E1M1 IS NOT ROBUST.** On 2005-2014 it made
  +53.32% vs +73.09% (the VIX re-entry bought into the 2008 crash); only 11 of 36 neighbouring variants beat
  buy-and-hold (E1M1 ranked 1 of 36, "a spike"); a selection-aware placebo gave p = 0.088; without its single best
  episode (2020-03-16) it falls below buy-and-hold.
- On 2026-10-23 the rule was ported to the new runner as a one-candidate experiment (exp13 v1.0). Its +273.85% vs
  +199.04% (price returns) is the same after-the-fact selection; the runner's consistency and multiple-testing parts
  reject it. On total returns (judge v1 baseline, 2026-11-10): +344.27% vs +256.72%, rejected by the same two parts.
- **For the thesis:** exp13 is a worked example of selection bias: a rule chosen because it looked best can beat
  buy-and-hold on return and still be noise. The results log gets a note row saying so.

---

## 8. Open questions for later

- Which 3 of C1-C5; which idea takes the last V slot (V1 recommended); keep or drop I3 (`docs/IDEA_LIST.md`).
- Move T3 to family M or leave it parked.
- Whether a parked idea may replace a used idea's slot (proposed: no; a family closes for good).
- The agent setup decisions in `claude/PROPOSAL_2026-10-29_models_and_setups.md`.

---

## 9. Stage 1 closed (2026-12-16)

*Decided by Nicolas on 2026-12-16, after an independent strategic review (claude.ai project document
`claude/STRATEGY_REVIEW_2026-12-16.md`). This is the closing paragraph that section 1.1 points 7 and 10 ask for. It
changes no recorded result or verdict.*

**What was tested.** Long-only, unlevered timing of SPY against SPY buy-and-hold, on total returns after costs, through
one point-in-time judge: 15 experiments. The nine baseline experiments (exp01-exp07, exp12, exp13, protocol 1.0) and six
stage-1 experiments (exp14 and exp15 hand-designed; exp16 to exp19 in agent cycles 1 to 4), across eight families:
trend (T), volatility and risk state (V), learned models (L), anchors and highs (X), calendar (C), intraday (I),
short-term reversal (R) and macro (M, the yield curve).

**The result.** All 15 fail the verdict, and none reached the lower tier (point 4). exp13 is above buy-and-hold on
return only because its rule was chosen after exp12's results were seen (section 7). The closest independent attempt,
exp14, had a small gain before costs and ended just below buy-and-hold after them. The sealed holdout window was never
evaluated.

**The size of edge this setup could have found.** The full verdict needs a quarterly excess Sharpe ratio over
buy-and-hold of about 1.2 a year, while published long-only index-timing effects are about 0.3 to 0.5 a year (point 2).
With one asset and a handful of independent decisions a year, the random-timing condition alone passes a true edge of
0.5 a year only about half the time over 10.5 scored years (point 10). So the stage could find a large timing edge, not
the kind the literature reports. The negative result is therefore: **no tested SPY timing rule beat buy-and-hold, and an
edge of the published size would most likely have gone undetected**. It is not evidence that no such edge exists.

**Why it closes early.** Six of the 25 planned supervised experiments ran (exp14 to exp19), before the exp20 review
point. By 2026-12-10 no eligible idea in `docs/IDEA_LIST.md` passed the planner's own lessons (the time out of the market
must earn less than cash), and the review found the question itself near the limit of what one index can answer:
being out of the market only pays on days that lose more than the T-bill rate, and those days are rare and hard to
predict.

**What comes next (outside this repository).** A new repository (v2) widens the question from "when to hold SPY" to
"which long-only portfolio of stocks or ETFs beats SPY's total return", with a fast research lane, a validation lane on a
reserved period and paper trading before any money. v2 reuses this repository's ideas: point-in-time reads, the
look-ahead check, the cost model and the count of every design tried. The registered holdout window
(2025-08-14 to 2026-08-13) stays sealed and is reserved as v2's untouched check period. This repository is archived
read-only after this note.

---

## Sources

Read in this session (pages or PDFs fetched). **Not re-checked in this session**, cited from general knowledge:
Faber 2007, Moskowitz-Ooi-Pedersen 2012, Antonacci 2013, Ariel 1987, Lucca & Moench 2015 (its numbers come from the
Kurov et al. paper below), Lakonishok & Smidt 1988 (via Quantpedia).


- Zakamulin, "A Comprehensive Look at the Empirical Performance of Moving Average Trading Strategies", SSRN 2015 — https://papers.ssrn.com/abstract=2677212
- Kurov, Halova Wolfe & Gilbert, "The Disappearing Pre-FOMC Announcement Drift" (2020 draft) — https://www.skidmore.edu/economics/documents/KurovWolfeGilbert-TheDisappearingPre-FOMC-Announce-Drift-200914.pdf
- Bartolini, "Trading costs wipe out the overnight return anomaly", Alpha Architect 2020 — https://alphaarchitect.com/trading-costs-wipe-out-the-overnight-return-anomaly/
- Gao, Han, Li & Zhou, "Market Intraday Momentum", JFE 2018 — https://profiles.wustl.edu/en/publications/market-intraday-momentum/
- CXO Advisory, first and last half-hours linked — https://cxoadvisory.com/calendar-effects/first-and-last-half-hours-of-trading-linked
- Baltussen, Da, Lammers & Martens, "Hedging Demand and Market Intraday Momentum", JFE 2021 — https://pure.eur.nl/en/publications/hedging-demand-and-market-intraday-momentum/
- Zarattini, Aziz & Barbon, "Beat the Market: An Effective Intraday Momentum Strategy for SPY", 2024 — https://concretumgroup.com/beat-the-market-an-effective-intraday-momentum-strategy-for-sp500-etf-spy/ and https://alexandria.unisg.ch/server/api/core/bitstreams/a99aba00-f967-49b3-aceb-f544dc386e0b/content
- Opening-range breakout replication, MQL5 blog, Sept 2026 — https://www.mql5.com/en/blogs/post/776235 ; original: https://papers.ssrn.com/abstract=4416622
- Cederburg, O'Doherty, Wang & Yan, volatility-managed portfolios (summary) — https://alphaarchitect.com/does-portfolio-timing-based-on-volatility-signals-outperform-buy-and-hold/
- Harvey et al., "The Impact of Volatility Targeting", JPM 2018 — https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf
- Turn of the month (Lakonishok & Smidt; McConnell & Xu) — https://quantpedia.com/strategies/turn-of-the-month-in-equity-indexes ; https://ideas.repec.org/a/taf/ufajxx/v64y2008i2p49-64.html
- Jacobsen & Zhang, "The Halloween Indicator: Everywhere and All the Time" — https://www.bnains.org/backtest/periode/The_Halloween_Indicator_everywhere_and_all_the_time_-_Ben_Jacobsen_%26_Cherry_Y._Zhang.pdf
- Goyal, Welch & Zafirov, RFS 2024 — https://www.sfi.ch/en/publications/a-comprehensive-2022-look-at-the-empirical-performance-of-equity-premium-prediction
- McLean & Pontiff, JF 2016 — https://Www.Gwern.net/doc/economics/2016-mclean.pdf
- Fassas on VIX term structure (CXO summary) — https://cxoadvisory.com/volatility-effects/change-in-vix-futures-term-structure-as-stock-market-return-predictor
- Connors' short-term strategies (CXO review) — https://cxoadvisory.com/technical-trading/a-few-notes-on-short-term-trading-strategies-that-work
- Li & Yu, JFE 2012 — https://academicnewsletter.sufe.edu.cn/info/356820
- Hurst, Ooi & Pedersen, "A Century of Evidence on Trend-Following Investing" — https://www.TrendFollowing.com/whitepaper/Century_Evidence_Trend_Following.pdf
- Bollerslev, Tauchen & Zhou, RFS 2009 — https://scholars.duke.edu/publication/732839
- Lou, Polk & Skouras, JFE 2019 — https://personal.lse.ac.uk/polk/research/TugOfWar.pdf
- Cieslak, Morse & Vissing-Jorgensen, "Stock Returns over the FOMC Cycle" — https://papers.ssrn.com/abstract=2687614
- Savor & Wilson, JFQA 2013 — https://ideas.repec.org/a/cup/jfinqa/v48y2013i02p343-375_00.html
- Portnaya, "The Bounce Has No Direction", arXiv 2026 — https://arxiv.org/pdf/2606.29591
- Baltussen, van Bekkum & Da on indexing and serial dependence (CXO summary) — https://www.cxoadvisory.com/technical-trading/effect-of-tracking-products-on-short-term-equity-index-trendingreversal
- CXO, combining market trend and economic trend — https://www.cxoadvisory.com/economic-indicators/combine-market-trend-and-economic-trend-signals/
- Stivers & Sun on option-expiration weeks (CXO summary) — https://cxoadvisory.com/calendar-effects/option-expiration-week-stock-return-drill-down
- Asness, "Sin a Little", AQR 2015 — https://www.aqr.com/insights/perspectives/sin-a-little
- Boyarchenko, Larsen & Whelan; "The Disappearing Overnight Drift" — https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/
