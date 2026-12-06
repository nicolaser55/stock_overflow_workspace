# Research brief: idea X1, nearness to the 52-week high (key `X:near_52w_high`)

Written 2026-12-06 by Nicolas with Claude (chat, claude-opus-5-5, web search) for plan P-20261206-01, before selection.
**Sources only:** this brief reports what the literature says and how its samples overlap ours. It proposes no rules
and no candidates (decision D2 of the cycle-1 runbook), so the chat model is not a designer of the experiment. It
contains no number about any run of ours.

## 1. The source of the idea
- Li, Jun and Yu, Jianfeng (2012), "Investor attention, psychological anchors, and stock return predictability",
  *Journal of Financial Economics* 104(2), 401-419. Working-paper title: "Psychological Anchors, Underreaction,
  Overreaction, and Asset Prices".
- Claim: two proxies built from the Dow Jones Industrial Average, nearness to its 52-week high and nearness to its
  historical high, predict the aggregate market return with opposite signs. Nearness to the 52-week high predicts
  higher future returns (read as underreaction to news); nearness to the historical high predicts lower future
  returns (read as overreaction).
- The authors report that the proxies carry information not captured by traditional macroeconomic predictors, that
  Monte Carlo simulations and a comparison with the NYSE/Amex market-cap index confirm significance, and that the
  results are robust across the G7 countries.
- The working paper discusses the case where the historical high equals the 52-week high as the one where the
  52-week-high anchor matters most. This matches the joint condition of the plan's rules; the exact form used in the
  paper (a ratio, a regression interaction or a split sample) was not re-checked here.

## 2. Measure, data and horizon (what was checked, what was not)
- Index: the Dow Jones Industrial Average, a price index (no dividends). The working paper plots the index in logs
  over **1963 to 2008**. The sample of the published version was not re-checked (the full text is behind a paywall and
  the working-paper file refused automated reading); treat 1963-2008 as the working-paper sample.
- Method: time-series predictive regressions of future (excess) market returns on the two nearness measures, with
  controls (past returns, macroeconomic variables). The paper does **not** test a trading rule with thresholds, an
  exit and a re-entry, or costs. A significant regression slope does not imply that a 0/1 rule at fixed thresholds
  beats buy-and-hold after costs.
- Not re-checked: whether nearness uses daily closes or intraday highs; the exact return horizons (monthly is the
  usual unit in this literature); the frequency of the predictor.

## 3. Overlap with our data (idea list, point 7)
- Our development span is 2005-2024. The working-paper sample (1963-2008) overlaps it in 2005-2008: about four of our
  twenty years, including the start of the 2007-2009 decline. The remaining years are, for our test, outside the
  paper's sample. The test is therefore mostly an out-of-sample check of the published effect on a different index
  (SPY tracks the S&P 500, not the Dow); only the holdout and the live test are fully out of sample.

## 4. Replication and out-of-sample evidence
- Later papers cite the market-level effect (for example Hong, Jordan and Liu, "Industry information and the 52-week
  high effect", *Pacific-Basin Finance Journal*, SSRN working paper 2011), but this search found **no independent
  replication of the market-level timing effect after 2008**. The G7 robustness is the authors' own.
- Related cross-sectional evidence (stocks, not the index): momentum and 52-week-high momentum are reported to work
  mainly when a stock's 52-week high is close to its historical high (a 2022 *Finance Research Letters* article; authors
  not re-checked). This supports the state dependence, not the market-timing rule.
- General caution: many published market-return predictors fail out of sample (Goyal and Welch, NBER working paper
  10483, 2004; Campbell and Thompson 2008, *Review of Financial Studies*).

## 5. Corrections to the idea list
- None needed. The entry's mechanism and evidence match the sources read. Add to the evidence line: working-paper
  sample 1963-2008 (Dow, price index), effect stated in regressions, no trading rule tested, no later independent
  replication found.

## 6. What this means for the protocol (facts for Nicolas; not rules)
- The protocol must state: the overlap (2005-2008), that the paper's measure is the Dow price index while ours is
  SPY's price, that the paper tested regressions and not a threshold rule, and the overlap with earlier designs that
  exited on drawdowns from a high (exp07's lights, exp02's stop), as the plan says.
