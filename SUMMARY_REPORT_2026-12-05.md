# Kairos: what we built, what we tested, what we learned (5 Dec 2026)

## The short version
Kairos tried to pick 20 S&P 500 stocks a month that would beat the market (SPY). After a week of building clean data and a
strict, pre-written test, the answer is **no model beat SPY in a way that held up**. Two versions looked good on 2019–2022 and
both lost clearly to SPY on 2023–2025, the years we kept sealed. Their picks did beat the *average* stock a little, but not the
handful of giant companies that carried SPY in those years.

That is a real result, not a failure of the work. The earlier project this replaced (Project Argos) reported an 88% hit rate that
turned out to come from data leakage (about 57% when tested honestly). Kairos was built so that kind of false success can't
happen, and it didn't: it told us the truth.

## 1. The data (sector 1)
A model trained on bad prices learns nonsense, so we rebuilt the price history of every company that was in the S&P 500 at any
point since 2016, including the ones that later left. The final dataset (v4.2) has 1,479,972 company-days.

What we found and fixed, every fix with a cited source (SEC filing, S&P release, exchange notice):
- **Companies that left the index** were cut off up to weeks early (Silicon Valley Bank was dropped before its collapse).
  Fixed: 2,722 index days restored.
- **Spin-offs** (a company hands shareholders shares in a new company) were missing or recorded as stock splits, so some days
  showed losses that never happened. Citrix showed −22% on a day it really fell about 2%. 21 spin-offs fixed.
- **Dividends**: Irish-registered companies' dividends were stored after Irish tax (25% too small since 2023); some dividends
  were counted twice; about 140 were missing or wrong.
- **Closing prices**: 292 wrong closes in March 2020 and 40 others, each checked against the official 4pm closing auction.
- **Mergers**: companies that merged keep one continuous history (Linde, Viatris, Warner Bros. Discovery, Evergy, Baker Hughes).

Prices were checked against independent sources: Yahoo for every company, and Tiingo for 499 of them (the free tier's limit). Lesson: two sources agreeing is not proof.
Several errors appeared in two sources at once (for example HCA's 2020 dividends, which HCA's own annual report says it never paid).

Details: `data_rebuild/DATA_REPORT_v4_2026-12-01.md`.

## 2. The testing gate (sector 2)
The data work showed something important: fixing 0.03% of the daily returns moved a single backtest result by up to 15
percentage points a year. **One backtest number is noise.** So we wrote one fixed test, before judging any model with it, that
every model must pass (`TOOLKIT_SPEC.md`):

1. **Better than luck:** the model must out-rank 95% of 30 copies of itself trained on scrambled data (which can only learn luck).
2. **Not a fluke of one run:** each of 3 random seeds must clear that bar on its own.
3. **Beats SPY consistently:** on at least 15 of the 20 possible monthly start days.
4. **Beats a simple rule:** "buy last year's winners", on at least 15 of 20 start days.

Judged on 2019–2022 only. 2023–2025 stays sealed and is opened once, only for a model that passes; the model is kept only if it
also beats SPY there. Everything from 28 Nov 2025 on is a locked final exam that nothing has touched.

The gate was checked on itself first: random guessing fails it, and a model that cheats by seeing the future passes it.

## 3. Everything we tested (sector 3)
| # | Idea | Result on 2019–2022 | Sealed 2023–2025 |
|---|---|---|---|
| 1 | Current model (price and volume features) | Better than luck, but beat SPY on only 11/20 start days: **fail** | not opened |
| 2 | Split money into 20 slices trading on different days | +4.5 pts/yr vs SPY, but the plausible range dipped below zero: **fail** | not opened |
| 3 | Keep a stock while it stays in the top 40 | **Pass**: +5.2 pts/yr, 16/20 start days | **−6.0 pts/yr vs SPY, 2/20**: discarded |
| 4 | Hold 10 days instead of 20 | Loses to SPY: **fail** (screen) | not opened |
| 5 | Hold 5 days | Loses on every start day: **fail** (screen) | not opened |
| 6 | Learn to beat all stocks, not just the own industry | 13/20 start days: **fail** (screen) | not opened |
| 7 | 8 extra price features (52-week high, reversal, ...) | Barely helped: **fail** (screen) | not opened |
| 8 | Simple linear model | Not better than luck: **fail** (screen) | not opened |
| 9 | LightGBM predicting returns directly | Best ranking skill, still 11/20: **fail** (screen) | not opened |
| 10 | **+ company financials from SEC filings** | **Pass**: +6.8 pts/yr, 16/20, p = 0.03 | **−9.4 pts/yr vs SPY, 0/20**: discarded |

"Screen" = a shorter 10-run check; it already broke the rules, so the full test wasn't worth running.

For test 10 we downloaded the financial reports of 727 companies from the SEC (about 1.49 million reported figures; 3 more had none, two of them banks that filed with the FDIC instead) and built 17 measures:
cheapness (earnings, book value, sales, cash flow and payouts against the price), profitability, debt, earnings quality, asset
growth, size, and the latest quarterly earnings change. Each number is used only from the day after it was filed. Spot checks
against Apple, JPMorgan, Microsoft and Exxon filings matched.

## 4. Why nothing beat SPY
- **The models do rank stocks better than luck**, weakly (rank correlation about 0.02). That is a real but small skill.
- **In 2023–2025 SPY was carried by a few giant companies** (Nvidia, Microsoft, Apple, Meta). A 20-stock portfolio that weights
  every pick equally almost never holds enough of them to keep up. Both passing models still beat the *average* stock (the
  equal-weight fund RSP) by +5.9 and +2.3 points a year, but lost to SPY by 6 and 9 points.
- **Small results swing a lot.** Which day of the month the portfolio trades changed the result by up to 20 points a year.
- **With 10 ideas tested at a 95% bar, one or two lucky passes are expected.** We got two, and the sealed years caught both.

## 5. What we learned
1. **Free data needs serious checking.** Most of the week went into data, and it mattered: the errors were large enough to create
   or hide a strategy on their own.
2. **Decide the test before looking at results**, and keep some years sealed. Without that, both "passing" models would have
   looked like winners.
3. **Beating the average stock and beating SPY are different goals.** Over 2023–2025 they gave opposite answers.
4. **Negative results are results.** Every run is logged (`runs/experiment_log.jsonl`), including all the failures.

## 6. Honest caveats
- The sealed years 2023–2025 have now been opened twice. Judging new ideas on them would be peeking; the only untouched data is the
  locked exam year (28 Nov 2025 onwards).
- About 213 companies were not yet cross-checked against Tiingo (free-tier limit); four old dividends wait for a filing.
- Results are before taxes and assume 5 basis points of trading cost per trade.
- The best models' advantage over the average stock is small and was only measured on one 3-year period.

## 7. Where the files are
| What | Where |
|---|---|
| The test rules and every verdict | `TOOLKIT_SPEC.md` |
| Data reports | `data_rebuild/DATA_REPORT_v4_2026-12-01.md` |
| Scorecards, one per test | `runs/scorecards/` |
| Code | `code/kairos/` (library), `code/scripts/` (runs) |
| Colab sessions | `notebooks/` (index in `notebooks/README.md`) |
| Hand corrections with sources | `data/corporate_actions/manual_*.csv`, `data/fundamentals/cik_manual.csv` |
