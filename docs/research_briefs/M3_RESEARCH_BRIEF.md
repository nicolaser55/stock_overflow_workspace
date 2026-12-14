# Research brief: idea M3, the yield-curve spread screen (key `M:yield_curve_spread`)

Written 2026-12-14 by Nicolas with Claude (chat, claude-opus-5-5, literature search) for cycle 4, after the planner's plan
and before selection. Rewritten 2026-12-15 because the first file was lost: every Resnick and Shoesmith figure below was
checked again against the printed article (pp. 82-90); the other sources are given as recorded in the notes of the
checks of 2026-12-10 to 2026-12-14. **Sources only:** what the literature says and how its samples overlap ours. No rules
and no candidates (decision D2 of the cycle-1 runbook). It contains no number about any run of ours. Purpose: research.

"Spread" below is a long Treasury yield minus a short one, in percentage points. "Out" means holding bills instead of
stocks.

## 1. Sources and what each found
- **Resnick and Shoesmith (2002)**, "Using the Yield Curve to Time the Stock Market", *Financial Analysts Journal*
  58(3), 82-90, doi 10.2469/faj.v58.n3.2540. Read in full (Nicolas's printed copy).
  - Data (p. 83): monthly, January 1960 to December 1999; S&P 500 index levels and the spread between the composite
    yield of 10-year-plus Treasury bonds and the three-month Treasury bill (Figure 2's title, p. 84).
  - A bear market is six or more consecutive months of a generally declining market (p. 83; the exact method in
    Appendix A); nine bear markets in 1960-1999.
  - Model (p. 83, Equation 1): a probit of "bear market k months later" on the spread in month t. Estimated first on
    1960-1970, then re-estimated month by month, but only once the market's state was known (Appendix A and note 4:
    the delay was 0 to 9 months; no delay in 160 of the 348 months).
  - The spread's coefficient is significant for one to three months ahead (Table 1, p. 84; text p. 85); the paper uses one month.
  - Table 2 (p. 85) maps bear-market probabilities one month ahead to spreads: 30% at 0.55, 40% at -0.17, 50% at -0.83.
    Note 5 (p. 89): these come from the probit estimated with data through December 1999.
  - Simulation (p. 85): January 1971 to December 1999; S&P 500 total monthly returns with dividends; 30-day T-bill
    returns; each month, stocks if the bear-market probability for next month is below the screen, bills if above it.
    Screens 30%, 40% and 50%. Switching is assumed costless (p. 85).
  - Table 3A (p. 86): compound annual return 14.17% for buy-and-hold; 15.84%, 16.05% and 16.46% for the 30%, 40% and
    50% screens. Terminal wealth per dollar 46.71 against 71.19, 74.93 and 83.02.
  - Sub-periods (Table 3B-3D): 1971-1980 and 1981-1990 all three screens ahead; 1991-1999 the 40% and 50% screens equal
    to buy-and-hold (21.05%) and the 30% screen below it (20.06%).
  - Henriksson-Merton test (Table 4, p. 86; 348 months): the timing coefficient is significant only for the 50% screen.
  - Where the gain came from (p. 87): the bear markets of February 1973 to December 1974 and November 1980 to March 1982.
    A false alarm at the 50% screen in October 1978 kept the investor out until June 1980, at about the same wealth
    as staying in (1.19 against 1.18 per dollar).
  - Note 7 (p. 89): a version that held a stock share equal to the continuous probability did not prove successful.
  - Conclusion (p. 88): a smaller supply of long Treasury securities may make the signal different or less reliable.
- **Fama and French (2019)**, "Inverted Yield Curves and Expected Stock Returns", working paper, first draft
  2019-07-28, not peer reviewed, no DOI found. Read through an automated reading of the draft (a copy hosted by
  pwlcapital.com).
  - US 1975-2018 (and other markets). Six spreads: 5- or 10-year bond yields minus 1-month, 1-year or 2-year yields.
    The 10-year minus 3-month spread is not among them.
  - The active strategy replaces the market with one-month bills after the spread has been negative at month-ends
    (three month-ends, as we read the draft), over horizons of one, two, three and five years, each month's signal
    moving a slice of the portfolio.
  - Table 4: the active strategy's average return minus the market's is negative in all 24 US cells (six spreads, four
    horizons), with small t-statistics. The authors find no evidence that inverted curves predict stocks earning less
    than bills.
- **Moench and Stein (2025)**, "Equity Premium Predictability over the Business Cycle", *Journal of Financial and
  Quantitative Analysis* 61(3), 1216-1246, doi 10.1017/s0022109025102093 (online 2025-09-02). The accepted version was
  read on 2026-12-10; on 2026-12-14 only the VoxEU summary (2021) was reachable.
  - Recession probabilities from a probit on the term spread forecast the equity premium in and out of sample
    (abstract). A correction for a break in the spread's mean in 1982 helps further (abstract).
  - Out-of-sample period 1980-2020. Gains are reported as certainty-equivalent returns of mean-variance weights over
    the historical mean (Table 7), not as a switch between stocks and cash. Returns below cash are shown only around
    NBER-dated recessions (Table 1).
  - VoxEU summary: recessions 1951-2019; a model with the term spread alone does poorly for horizons under a year; NBER
    dates are known only with a delay (up to about two years).

## 2. What the sources do not say
- Resnick and Shoesmith name no data source, and do not say whether the bill rate is on a discount or a bond-equivalent
  basis, or whether the monthly values are averages or month-end values.
- Their Table 2 thresholds come from one model fitted through 1999. Their simulated returns come from the models
  re-estimated month by month, so **the fixed thresholds of Table 2 were never themselves tested** in the paper.
- They do not say which side a probability exactly equal to the screen falls on.
- Only Resnick and Shoesmith show the months out earning less than bills, and only in aggregate (the strategy beat
  buy-and-hold, and differs from it only in the months out). By sub-period, not in 1991-1999.
- None reports trading costs.

## 3. Overlap with our data (idea list, point 7)
Our development data runs from 2005 to mid-2025. Resnick and Shoesmith end in 1999: no overlap, and their thresholds
were fixed in 2002. Fama and French overlap it to 2018; Moench and Stein to 2020. By published accounts the 10-year
minus 3-month spread was inverted from 2022-10-25 to 2024-12-13 and no NBER recession was dated in that span (as
recorded in the idea entry).

## 4. Replication and out-of-sample evidence
- No test of Resnick and Shoesmith's screens on data after 1999 was found.
- Fama and French's test is the nearest later evidence, with different spreads and a different switching rule, and it
  goes against the idea.

## 5. Corrections to the idea list
None. The entry's figures match the article.

## 6. For the protocol (facts, not rules)
- State that the paper used the composite 10-year-plus yield and an unstated bill basis and monthly sampling, and how
  the series we use differ.
- State that the thresholds come from Table 2 (model through December 1999) and that the paper's own simulation used
  re-estimated models instead.
- State that the paper's switching was costless and monthly, between the S&P 500 with dividends and 30-day bills.
