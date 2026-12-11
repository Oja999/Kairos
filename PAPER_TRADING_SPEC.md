# Kairos paper-trading plan (approved by Ojasvi 2026-12-06)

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
- **List:** top 20 by score among current S&P 500 members, at most 25% from one sector (5 names), and at most one share
  class per company (by SEC CIK; e.g. GOOGL and GOOG: the higher-ranked one stays). Added 2026-12-06 by Ojasvi, before
  the first signal; the random comparison lists follow the same rule. The backtests allowed both classes, so live lists
  differ from tested ones only in the rare months when two classes of one company make the top 20.
- **Holding:** each list is held for 20 trading days, then replaced by the next one. No stops, no targets (round 2 showed
  every exit rule did worse than holding).
- **L1 orders (paper account):** equal dollar amounts, fractional shares, market orders with time-in-force *day*, sent after
  the close so they fill at the next open. Sells of names leaving the list go first, then buys and top-ups.
- **Shadow tracking (every list, L1 included):** each list's result is also computed from Alpaca prices exactly like the
  backtest (open after the signal to the open 20 trading days later, 5 bp costs on turnover), so lists are compared on
  equal terms and L1's real paper fills can be checked against it.

## 4. Yardsticks
**Deciding yardstick: random lists built by the same rules.** On every signal day the job draws 10,000 random 20-stock
lists from the same S&P 500 members, with the same 25% sector limit and the same 20-day hold, and records where the real
list lands among them (its percentile). This compares like with like and states the role of luck directly.

Reported every rebalance for every list, never deciding: average return of the 20 picks; equal-weight S&P 500 (RSP); SPY;
whether the picks made or lost money in absolute terms; the share of picks beating the average S&P 500 stock; the rank
correlation (IC) of the full 500-stock ranking with the next 20 days' returns.

## 5. Success rule (fixed now)
After 12 rebalances (about one year), a list **succeeds** if its compounded 12-rebalance return beats at least **90%** of
compounded returns of random same-rules lists (each random path redrawn every rebalance). Otherwise it fails, and that is
reported, not tuned. A list that succeeds at 12 is a candidate; it counts as **proven** only if it still clears the same
90% bar at 24 rebalances. Reports before 12 are progress notes, not verdicts.

## 6. Data each signal day
Alpaca daily bars (S&P 500 members, SPY, RSP, sector ETFs), split and dividend checks as in the panel rebuild, SEC
company facts (point-in-time rules unchanged: usable from the day after filing), current S&P 500 membership.

## 7. Records and safety
- Every rebalance writes to `Kairos/data/paper/<date>/`: the full 500-stock ranking with scores, the 20 picks with sectors,
  orders, fills, account equity, and the shadow results. A running ledger collects them; copies go to GitHub (never keys).
- API keys: Alpaca paper keys from GitHub repository secrets (§8), passed to the job through environment variables, never
  printed, logged or committed.
- **Exam guard:** research code refuses any data from 2025-11-28 onward unless run as the final exam or the live job, so
  the untouched year stays untouched.
- The final exam stays sealed; it is used once, later, on the model the paper results point to.

## 8. Decisions (Ojasvi, 2026-12-06)
1. Deciding yardstick: random same-rules lists, 90% bar (§4–5). RSP and SPY always shown. Not 99%: her choice.
2. The job runs on **GitHub Actions** on a schedule. The Alpaca **paper** keys are stored by Ojasvi as encrypted repository
   secrets `APCA_KEY` and `APCA_SECRET` (this replaces "keys only in Colab Secrets" for the paper keys only; all other keys
   stay in Colab Secrets). The job keeps its own data copy in GitHub's storage; the Drive copy stays the research copy.
3. L2–L4 are **shadow-tracked only**; real paper orders go through one paper account, for L1.

## 9. Implementation notes (2026-12-06, before the first run)
- Job: `code/scripts/live_job.py`, run by `.github/workflows/paper.yml` on weekdays at 21:45 UTC; manual runs default to a
  dry run (no orders, records in `paper_dryrun/`). Frozen research data lives on the `data-base` branch; days after
  2026-11-27 are refetched from Alpaca (SIP daily bars; returns from Alpaca's split- and dividend-adjusted closes) on every
  run. Membership and sectors: Wikipedia's current S&P 500 list. Fundamentals: refreshed from data.sec.gov on signal days.
- The random-list comparison uses returns before costs on both sides (random lists have no turnover history); net returns
  after the 5 bp costs are reported alongside.
- Rehearsed offline on 2026-12-06 with Alpaca and Wikipedia stubbed: ranking on 2026-11-27 (no outcome looked at) and a
  full signal-to-settlement cycle on 2025-06-02 → 2025-07-02 (gross return matched an independent calculation).
- 2026-12-07: four GitHub dry runs fixed, in order: Alpaca's 15-minute delay on SIP bars (request up to 20 minutes ago),
  a missing scikit-learn, pandas 3 keeping empty rows in the ranking (pinned the research-era pandas 2.2 stack and made
  the row drop explicit), and old symbols Alpaca rejects (skipped one by one). Clean dry run: 503 members ranked, 20 picks.
  Live runs switched on via `paper/ENABLED`.
- 2026-12-11: GitHub started scheduled runs 5 to 14 hours late (9–11 Dec), and runs that land while the market is open
  do nothing by design. A signal day with no run landing between its close and the next open would be skipped, so the
  workflow now has eight schedules: weekdays 21:45 and 23:45 UTC, then 01:15, 03:15, 05:15, 07:15, 09:15 and 11:15 UTC
  Tuesday to Saturday. First orders (signal 2026-12-08): all 20 filled between 14:30 and 14:34 UTC on 9 Dec.
