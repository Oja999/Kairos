# Kairos: round 2 and the start of paper trading (7 Dec 2026)

This follows the [5 December report](SUMMARY_REPORT_2026-12-05.md), which covered the data, the testing gate and the first ten
model tests. Since then Kairos tested twelve more ideas and started paper trading on Alpaca.

## The short version

None of the twelve round-2 ideas beat the model with SEC fundamentals (e6), so e6 stays the candidate. The most useful
finding was a pattern: every model that ranked the whole S&P 500 better than e6 picked a worse top 20. Paper trading of e6
was switched on on 7 December 2026 on GitHub Actions; the first list is due on 8 December and its result in early
January 2027. The final exam year
(from 28 Nov 2025) is still sealed.

## 1. How round 2 was judged

The 2023–2025 test years had already been opened twice, so they could not judge new ideas fairly any more. Before any
round-2 result existed, the rules were tightened and written into [TOOLKIT_SPEC.md](TOOLKIT_SPEC.md) as amendment 4:

- Every idea is e6 with one thing changed.
- The luck bar is stricter, because twelve tries make a lucky pass more likely: the idea's ranking quality (IC) must clear
  the mean of the shuffled-label runs plus 2.64 standard deviations, instead of their 95th percentile.
- A new data source or model must also beat e6 itself, on ranking quality and on its return vs SPY.
- Portfolio ideas (how the ranking becomes holdings) must beat the plain top-20 portfolio on at least 15 of 20 start dates.
- The 2023–2025 years are not opened again. The best version goes to the one-time final exam, and the exam result decides
  what may be claimed about the model.

## 2. What was tested

Five new data sources, each added to e6 on its own. All were free and dated by when the information became public.

| idea | source | result |
|---|---|---|
| insider buying and selling | SEC Form 3/4/5 data sets | dropped: slightly worse than e6 |
| earnings days and Fed meetings | 8-K item 2.02 filings, Fed calendar | dropped: ranked better overall, but the top 20 beat SPY on only 11 of 20 start dates |
| short-sale volume | FINRA daily files | dropped: weaker ranking, within luck |
| company news | 8-K filings (management changes, deals, write-downs, restatements) | dropped: best-looking portfolio (19 of 20 start dates beat SPY), but its ranking was weaker than e6 and no better than luck |
| market mood | Cboe put/call ratio | dropped: one market-wide number cannot rank stocks against each other |

Alpaca's news feed was planned as the news source. Its free history now starts in April 2026, so it could not be tested on
2019–2022, and 8-K filings replaced it. CPI release days were dropped for lack of a clean free history.

Three model changes:

| idea | ranking quality (IC) | top 20 vs SPY, pts/yr | result |
|---|---|---|---|
| e6 (LightGBM ranker), for reference | 0.0184 | +6.8 | |
| CatBoost ranker | 0.0224 | −2.0 | dropped |
| small neural network | 0.0210 | +0.3 | dropped |
| blend of the three best rankers | 0.0250 | +0.0 | dropped |

Four ways of turning the ranking into holdings, all on e6's saved scores:

| idea | vs SPY, pts/yr | start dates better than the top 20 | result |
|---|---|---|---|
| hold 10 stocks | +7.4 | 14 of 20 | dropped (one short) |
| hold 30 stocks | +5.1 | 7 of 20 | dropped |
| SPY weights tilted toward the top-ranked stocks | +0.4 | 4 of 20 | dropped |
| ATR stop / stop and target / trailing stop | +3.7 / +0.6 / −4.8 | 9, 4 and 0 of 20 | dropped: simply holding for 20 days beat every exit rule |

The predicted range ("likely between −7% and +9%") was also checked. Its 10–90 range held 72.5% of actual outcomes against
the 75–85% it needed, so it is too narrow and is not shown.

## 3. What round 2 taught

Ranking all 500 stocks better is not the same as picking a better top 20. CatBoost, the neural network, the blend and the
earnings version all beat e6 on ranking quality, and all four made worse top-20 lists. e6's LightGBM ranker is trained to
get the top of the list right (its loss stops at the top 60), so it puts its skill where a top-20 list uses it. The next
models to try are versions of CatBoost and the neural network trained the same way.

The old Argos exit rule (a stop plus a target at 1.2 times the stop distance) gave up almost all of e6's return on
2019–2022.

## 4. Paper trading

Kairos publishes a signal list: the 20 S&P 500 stocks e6 ranks highest for the next 20 trading days. The rules are in
[PAPER_TRADING_SPEC.md](PAPER_TRADING_SPEC.md) and were fixed before the first signal.

- On every 20th trading day the job retrains e6 on all data up to that day, ranks the current members and publishes the
  top 20, with at most 5 per sector and one share class per company (GOOGL or GOOG, not both).
- The list is bought in equal dollar amounts on Alpaca's paper account (no real money) at the next open and held for 20
  trading days. There are no stops.
- Each list is scored against 10,000 random 20-stock lists drawn by the same rules. A list succeeds if, after 12 lists
  (about a year), its combined result beats at least 90% of random paths, and it counts as proven only if it still does
  after 24. The average S&P 500 stock, RSP, SPY and whether the picks made money are always reported next to it.
- The job runs on GitHub Actions every weekday after the close. The frozen research data sits on the `data-base` branch,
  newer days come from Alpaca on each run, and every list, order and result is saved in `paper/`.
- Research code refuses data from 28 Nov 2025 on unless it runs as the live job or the final exam.

Four dry runs on GitHub found and fixed four problems before anything traded: Alpaca's 15-minute delay on full-market
prices, a missing library, a newer pandas that kept 230 former members in the ranking (the job now uses the research-era
pandas), and old symbols Alpaca no longer knows. Live runs were switched on after a clean dry run on 7 December.

On 6 December Nasdaq and NYSE Arca moved to 23-hour trading. Kairos still buys and sells at the regular 9:30 open, and its
orders cannot fill overnight. Volume data will be checked for any shift.

## 5. What comes next

- The first paper result, when the first list's 20-day hold ends in early January 2027.
- More lists in paper trading, scored on the same terms: CatBoost and a neural network trained to get the top of the list
  right, then a sequence model (LSTM) on daily price history.
- The final exam, used once, on the model the paper results point to.
