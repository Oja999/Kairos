# Kairos paper-trading plan (DRAFT, 2026-12-06, awaiting Ojasvi's approval)

Paper money only, on Alpaca's paper environment. No real orders, no real money. Nothing here changes once trading starts;
any change is a dated amendment, written before the results it could affect.

## 1. What is being tested
Kairos produces a **signal list**: the 20 S&P 500 stocks its model ranks highest for the next 20 trading days. It is not a
fund; what a reader does with the list is up to them. Paper trading answers one question with data no model has seen:
*do the listed stocks do better than the alternatives, live?*

## 2. Lists
| list | model | status |
|---|---|---|
| L1 | e6_fundamentals: LightGBM ranker, v3 features, sector-relative 20-day target, 3 seeds averaged | starts first |
| L2 | CatBoost trained to get the top of the list right | added when built and screened |
| L3 | neural network with a top-of-list ranking loss | added when built and screened |
| L4 | sequence model (LSTM or 1D-CNN) on raw daily price history | added when built and screened |

Each list's start date is fixed in the log the day it is added; it is judged only on rebalances after that date.

## 3. Schedule and rules (all lists)
- **Signal:** after the close on a signal day, using data up to and including that close. Signal days are every 20th
  trading day from the first one (next trading day after approval).
- **Model refresh:** retrained on each signal day on all data up to 22 trading days before it (the same purge gap as the
  backtests), 3 seeds averaged.
- **List:** top 20 by score among current S&P 500 members, at most 25% from one sector (5 names).
- **Holding:** each list is held for 20 trading days, then replaced by the next one. No stops, no targets (round 2 showed
  every exit rule did worse than holding).
- **L1 orders (paper account):** equal dollar amounts, fractional shares, market orders with time-in-force *day*, sent after
  the close so they fill at the next open. Sells of names leaving the list go first, then buys and top-ups.
- **Shadow tracking (every list, L1 included):** each list's result is also computed from Alpaca prices exactly like the
  backtest (open after the signal to the open 20 trading days later, 5 bp costs on turnover), so lists are compared on
  equal terms and L1's real paper fills can be checked against it.

## 4. Yardsticks (decision needed, see §8)
Reported every rebalance for every list:
- average return of the 20 picks; equal-weight S&P 500 (RSP); SPY; the share of picks that beat the average S&P 500 stock;
  the rank correlation (IC) of the full 500-stock ranking with the next 20 days' returns.
- whether the picks made or lost money in absolute terms, so "beat the market" is never mistaken for "made money".

## 5. Success rule (fixed now, judged after 12 rebalances, about one year)
A list succeeds if, over its first 12 rebalances: its cumulative return beats the deciding yardstick **and** it beats that
yardstick on at least 7 of the 12. Reports before then are progress notes, not verdicts. Losing on either part is a
failure for that list; it is reported, not tuned.

## 6. Data each signal day
Alpaca daily bars (S&P 500 members, SPY, RSP, sector ETFs), split and dividend checks as in the panel rebuild, SEC
company facts (point-in-time rules unchanged: usable from the day after filing), current S&P 500 membership.

## 7. Records and safety
- Every rebalance writes to `Kairos/data/paper/<date>/`: the full 500-stock ranking with scores, the 20 picks with sectors,
  orders, fills, account equity, and the shadow results. A running ledger collects them; copies go to GitHub (never keys).
- API keys: only from Colab Secrets (or wherever §8 decides), passed to the job through environment variables, never
  printed, logged or committed.
- **Exam guard:** research code refuses any data from 2025-11-28 onward unless run as the final exam or the live job, so
  the untouched year stays untouched.
- The final exam stays sealed; it is used once, later, on the model the paper results point to.

## 8. Decisions for Ojasvi before building
1. **Deciding yardstick:** the average S&P 500 stock (RSP), with SPY always shown; or SPY.
2. **Where the job runs:** Colab (keys stay in Colab Secrets; the Colab tab must be open on each signal day, about once a
   month, and I run it through the Colab connection) or GitHub Actions on a schedule (fully automatic; the Alpaca paper keys
   would be stored as encrypted GitHub repository secrets, which changes the "keys only in Colab Secrets" rule).
3. **Accounts for L2–L4:** shadow tracking only (no extra accounts), or real paper orders in additional Alpaca paper
   accounts (Alpaca allows up to 3 per login; Ojasvi would create them herself).
