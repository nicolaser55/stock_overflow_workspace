# Research brief: idea C6, the earnings-season cycle (key `C:earnings_season_cycle`)

Written 2026-12-10 by Nicolas with Claude (chat, claude-opus-5-5, web and literature search) for cycle 3, before
selection. **Sources only:** what the literature says and how its samples overlap ours. No rules and no candidates
(decision D2 of the cycle-1 runbook). It contains no number about any run of ours. Purpose: pipeline learning.

"Season openers" below are January, April, July and October, the first month of each quarter. The papers call them
"newsy" months.

## 1. Sources and what each found
- **Guo (2025)**, "Earnings Extrapolation and Predictable Stock Market Returns", *Review of Financial Studies* 38(6),
  1730-1782. Read: the August 2022 working paper, through an automated summary. The published version was not read.
  - US market (CRSP value-weighted), monthly, 1926 to 2021. Signal: the sum of the market's returns in the four most
    recent season openers before the month.
  - The signal's slope is lower in season openers than in the other months: difference -0.232 (t = -4.93). Other
    months continue in the signal's direction; season openers reverse it.
  - By decade the difference is negative every time. 2000-2009: -0.209 (t = -1.75). From 2010: -0.291 (t = -2.80).
  - The continuation slope alone, the part this idea uses, is weaker: 0.091 (t = 1.41) in 2000-2009 and 0.146
    (t = 2.19) from 2010.
  - Other countries: similar, weak before 1974, and only marginal after 2000 on a small sample.
  - Its trading strategy goes long and short and is built to hold no market exposure on average. No long-only rule and
    no comparison with buy-and-hold.
- **Guo and Wachter (2026)**, "Correlation Neglect in Asset Prices", NBER working paper 35753, not peer reviewed. Read
  through an automated summary.
  - US market, monthly, 1926-2024. A different signal: one past month only, and third months of a quarter are not
    predicted.
  - Second months continue the first month's return; season openers reverse the second month's. Difference -0.548
    (t = -4.29) in the full sample, -0.341 (t = -3.17) in 1974-2024. No split after 2000.
  - Its out-of-sample forecast of the market's return over cash is negative in 24% of months.
  - Other countries, 1926-2021: continuation holds, 0.113 (t = 3.62); the reversal alone does not, -0.046 (t = -1.15).

## 2. What the sources do not say
- Neither reports the average return of the months a long-only rule would skip, so **neither shows that they earned less
  than cash**. Reading it from Guo's slopes: after weak season openers the other months could fall below cash; after
  strong ones, season openers from 2010 would almost never have. This is our inference from in-sample estimates.
- Neither reports costs or results for a long-only rule.

## 3. Overlap with our data (idea list, point 7)
Our development data runs from 2005 to mid-2025. Guo's draft overlaps it to 2021 (the last decade's row has 137 months,
so about May 2021: inferred). Guo and Wachter overlap nearly all of it. The test is largely a replication on years the
authors saw.

## 4. Replication and out-of-sample evidence
- No independent US replication was found. The search covered the papers that cite Guo (2025) and two literature
  databases. Two 2026 papers on China were found by title and not read.
- The decade, country and industry results are the authors' own.

## 5. Corrections to the idea list
None: C6 is a new entry.

## 6. For the protocol (facts, not rules)
- State the overlap, and that the papers' tests are regressions and long-short strategies while ours is long-only and
  after costs.
- The slopes above were estimated partly on our own development years. A threshold taken from them would be
  look-ahead, so any threshold must come from data before each decision.
- State how the rule differs from the closed family T, which also leaves the market after weak returns.
