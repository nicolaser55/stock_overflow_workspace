# Research brief: idea R1, short-term index reversal (key `R:index_reversal`)

Written 2026-12-10 by Nicolas with Claude (chat, claude-opus-5-5, web) for cycle 2, before selection.
**Sources only:** what the literature says and how its samples overlap ours. No rules and no candidates (decision D2 of
the cycle-1 runbook), so the chat model is not a designer. It contains no number about any run of ours. Figures from a
sample that runs past 2024 are left out and described in words.

## 1. Sources and what each found
- **Baltussen, van Bekkum and Da (2019)**, "Indexing and stock market serial dependence around the world", *Journal of
  Financial Economics* 132(1), 26-48. Read: most of the accepted manuscript.
  - 20 stock indexes in 15 countries, from 1951 or each index's start to the end of 2016. Excess returns built from
    prices and total returns.
  - Serial dependence of daily index returns turned from positive to negative. For the S&P 500, the daily first-order
    autocorrelation is 0.103 before March 1999 and -0.076 after. The multi-day measure (the last four daily returns,
    weighted 4, 3, 2, 1) averages below zero after 1999 in all 20 indexes, significantly in 13.
  - Trading against that measure has an annualized Sharpe ratio of about 0.67 on the S&P 500 after March 1999. No costs
    are deducted: the authors say it needs frequent rebalancing and may not be exploitable after costs.
  - The parts read do not test up moves apart from down moves, streaks of up days, or a long-only rule.
- **Portnaya (2026)**, "The Bounce Has No Direction", arXiv preprint 2606.29591, not peer reviewed. Read: up to the
  middle of section 7. Prices adjusted for splits and dividends; SPY, 1993 to mid-2026.
  - The lag-1 reversal comes from the size of moves, not their direction. The paper says a rule that is short after up
    days and long after down days has no statistical support.
  - A small reversal in direction appears at lag 3, significant at 5%. No correction for testing several lags was seen.
  - No split between up and down moves was seen. Its results by subperiod were not read.
- **CXO Advisory**, "Trade stock market streak reversals" (a web article, not peer reviewed). Read through an automated
  summary. S&P 500 daily closes, January 1990 to June 2016.
  - After up streaks of three to six days: weak reversals. After down streaks: stronger ones. The size does not grow
    steadily with the length of the streak.
  - It calls most effects small next to trading costs, which it ignores. Long streaks are few. It does not say whether
    the next-day return after an up streak is below zero or only below average.

## 2. Overlap with our data (idea list, point 7)
Our development data runs from 2005 to mid-2025. Baltussen et al. overlap 2005-2016, CXO 2005 to mid-2016, and Portnaya
all of it. The test is largely a replication on years the authors saw. The clean part is about mid-2016 on, for the
first and third sources only.

## 3. Replication and out-of-sample evidence
- The change of sign holds across markets, by the authors' own tests (Baltussen et al.).
- None of these sources tests a direction or streak rule out of sample, and no independent test was found. The search
  was short.

## 4. Corrections to the idea list
- Baltussen et al. is a published paper (*JFE* 2019; sample to 2016), not a 2016 working paper.

## 5. For the protocol (facts, not rules)
- State the overlap. State that the published measure is a weighted sum of past returns traded both ways and without
  costs, while ours is long-only, after costs, on prices without dividends added back.
- State that the published evidence for direction after up moves is weak: one preprint contradicts it at lag 1.
