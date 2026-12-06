# Kairos testing toolkit (sector 2): the gate every model must pass

Fixed on 2026-12-03, before any model was judged with it. Changing a rule later needs a written reason here, and every
model judged under the old rule must be re-judged. Approved by Ojasvi ("Go", 2026-12-03 05:36 ET).

## Why
v4.1 → v4.2 changed 0.03% of daily returns, yet single backtest results moved by a median 1.7 and up to 14.9 points a year.
One backtest number is noise. A result counts only if it clears a bar that luck cannot.

## What is judged
- **Validation years 2019–2022 only**, 20-day horizon, top 20 stocks, equal weight, 25% sector cap, 5 bp cost,
  buy at the open after the signal. Every one of the 20 possible rebalance start dates (offsets) is scored.
- The model is trained walk-forward (purge gap h+2 days) with **3 seeds**.
- **Null:** the same model retrained **30 times** with the target shuffled within each training day. These can only learn
  luck. Statistic for each run = median over the 20 offsets of the rank correlation (IC), the same statistic as the real model.
- **Simple rule to beat:** past winners (12-1 momentum), same dates and portfolio rules.

## The four rules (all must hold)
1. **Better than luck:** the median IC over all seed × offset results is above the **95th percentile** of the 30 null runs.
2. **Every seed clears the bar:** each seed's own median IC is above that same bar (no rescue by averaging).
3. **Beats SPY consistently:** the seed-averaged portfolio's median excess return over SPY is above zero, and it is positive
   on **at least 15 of 20** start dates.
4. **Beats past winners:** the seed-averaged portfolio beats the winners portfolio on **at least 15 of 20** start dates.

## Verdicts
- **PASS** only in full mode (30 null runs) with all four rules. Anything else is FAIL.
- **Screen** mode (10 null runs) is for exploration and can never PASS.
- **Test years 2023–2025** are opened only after a PASS, once (`evaluate.confirm`). They report; they cannot change the verdict.
- **Exam period (from 2025-11-28)** stays locked; nothing in the toolkit reads it.

## How to run
`code/scripts/run_gate.py ROOT CODE OUT MODE [MODEL]` with MODE = selftest | quick | screen | full.
Output: `runs/scorecards/<stamp>_<model>.md/.json` and a line in `runs/experiment_log.jsonl`.
Null runs and model scores are cached in `runs/gate_cache/` per setup (model, settings, features, panel), so a disconnect
resumes and a later model with the same setup reuses its null.

## Self-test (2026-12-03, panel 3aebf1e6)
The gate itself was checked with no training: null = 30 random score sets (p95 IC 0.002).
- Random scores: **FAIL** on all four rules (IC −0.001).
- A signal that cheats by seeing the future target (IC 0.09): **PASS** on all four (+35 pts/yr, 20/20 start dates).

## First verdicts (2026-12-03, panel 3aebf1e6, Colab notebook 09)
- **Self-test in Colab** (27 features incl. VIX): random **FAIL** (IC −0.001), future leak **PASS** (IC 0.093, +35 pts/yr, 20/20).
- **lgbm_default (current model): FAIL** — scorecard `runs/scorecards/20261203-124245_lgbm_default.md`, run time 1h52m.

| rule | result | detail |
|---|---|---|
| 1 better than luck | pass | median IC 0.0182 vs null p95 0.0098 (null runs: mean −0.0013, max 0.0170; none of 30 reached the model) |
| 2 every seed clears the bar | pass | 0.0165, 0.0191, 0.0185 |
| 3 beats SPY consistently | **FAIL** | median +2.9 pts/yr but only 11/20 start dates positive (need 15) |
| 4 beats past winners | pass | 15/20 start dates (exactly the bar); winners median −2.0 pts/yr |

**Reading:** on 2019–2022 the model's ranking is better than luck: weak (IC ≈ 0.018) but real. It does not turn into a
reliably better portfolio. Results depend on the start date in blocks: offsets 0–8 and 18–19 beat SPY by +1 to +18 pts/yr,
offsets 9–17 lose 0.5 to 5 pts/yr. A portfolio that wins or loses depending on which day of the month it rebalances is not an edge.
Earlier checks (5 null runs, test years) read the same IC as no better than chance; the 30-run gate on validation years is the
stricter test and supersedes that reading for validation years. Test years stay closed (no PASS).

## Amendments (2026-12-03 21:00 ET, approved by Ojasvi: "begin with all the experiments" after the sector-3 plan; written before any sector-3 result)
1. **Staggered portfolio (experiment e1):** it produces one combined result, so rule 3 is replaced *for this portfolio only* by:
   its excess return over SPY on the validation years is above zero **and** the low end of its bootstrap 90% range is above zero
   (3-month block bootstrap, `metrics.summary`). Rules 1, 2 and 4 unchanged. Construction: 20 equal sleeves, sleeve k rebalances
   on start date k; trades at the close one day after the signal; windows counted only once every sleeve is invested.
2. **Confirmation:** a PASS is kept only if the test years (opened once) also show median IC above the rule-1 bar **and** a
   positive result vs SPY (median over start dates; the staggered result for e1). Otherwise the model is discarded.
3. **Other horizons (e2b 10-day, e2c 5-day):** there are h start dates instead of 20, so rule 3 and rule 4 need the same share,
   75%: 8 of 10, 4 of 5.

## Sector-3 experiment list (each = current model with one thing changed; screen first, full gate only if the screen looks promising)
| name | change |
|---|---|
| e1_stagger | 20 staggered sleeves (amendment 1); reuses the full null of lgbm_default |
| e2a_buffer40 | keep a held stock while it still ranks in the top 40; reuses the null |
| e2b_h10 / e2c_h5 | 10-day / 5-day holding period (new null) |
| e3_market_target | learn the return vs all stocks instead of vs the stock's own sector (new null) |
| e4_features_v2 | + 8 features: 1-day reversal, distance to 52-week high, max daily return (lottery), skewness, illiquidity (Amihud), residual momentum, industry momentum, same-month-last-year (new null) |
| e5a_ridge / e5b_lgbm_reg | linear model / LightGBM predicting the return instead of a ranking (new null) |

## Sector-3 results (2026-12-04, panel 3aebf1e6, Colab notebook 10; queue `run_queue.py`, 2h 15m)
| experiment | mode | verdict | why (validation years 2019–2022) |
|---|---|---|---|
| e1_stagger | full | **FAIL** | rules 1, 2, 4 pass; staggered portfolio +4.5 pts/yr vs SPY but bootstrap 90% range −7.5 to +25.5 (low end must be > 0) |
| e2a_buffer40 | full | **PASS → discarded at confirmation** | all four rules pass (IC 0.018 vs bar 0.0098; +5.2 pts/yr, 16/20 start dates; beats winners 17/20). Test years 2023–2025 (opened once): IC 0.020 (above the bar) but **−6.0 pts/yr vs SPY, positive on only 2/20 start dates** → amendment 2: not kept. Versus equal-weight RSP it was +5.9 pts/yr. |
| e4_features_v2 | screen | would fail | IC 0.017 (bar 0.013); +1.4 pts/yr, 11/20; beats winners 11/20 |
| e3_market_target | screen | would fail | IC 0.020 (bar 0.015); +4.4 pts/yr, 13/20; beats winners 14/20 |
| e5b_lgbm_reg | screen | would fail | best IC so far 0.027 (bar 0.007); +2.6 pts/yr, 11/20; beats winners 14/20 |
| e5a_ridge | screen | would fail | IC 0.0095 below the bar 0.012 (not better than luck); +4.0 pts/yr, 16/20; winners 19/20 |
| e2b_h10 | screen | would fail | IC 0.008; −2.5 pts/yr, 4/10 start dates |
| e2c_h5 | screen | would fail | IC 0.005, one seed below the bar; −5.3 pts/yr, 0/5 |

**Reading:** every tree model ranks stocks better than luck (IC 0.017–0.027), but none turns that into a portfolio that
reliably beats SPY. The one validation pass (buffer) did not hold in 2023–2025, a period when SPY was carried by a few very
large companies: the picks still beat the average stock (RSP +5.9) but not SPY (−6.0). Shorter holding periods are worse.
Tests run so far under the gate: 9 (lgbm_default + 8). Test years have now been opened once, for e2a_buffer40 only.

## e6_fundamentals: company financials from SEC filings (2026-12-04, notebook 13; test #10 under the gate)
Data: XBRL financials of 727 companies from data.sec.gov (730 SEC ids; FRC and SBNY filed with the FDIC, one wrong Wikipedia id), generic user agent, 1,486,291 reported values, each usable from the day
after its filing date; first-reported values only (no restatements); all 714 in-index symbols mapped to SEC ids
(9 hand-confirmed against the SEC's own records, `data/fundamentals/cik_manual.csv`). 17 features: earnings, book, sales,
cash-flow and payout yields (4 also within sector), gross profitability, ROE, accruals, leverage, size, asset growth, quarterly
EPS change vs a year earlier (same filing, split-safe), days since last report. Share counts checked against NI/EPS.

| step | result |
|---|---|
| screen (10 null runs) | all four rules pass |
| **full gate (30 null runs), 2019–2022** | **PASS**: IC 0.0184 vs bar 0.0138 (p = 0.03); seeds 0.0215 / 0.0195 / 0.0163; +6.8 pts/yr vs SPY, 16/20 start dates; beats winners 19/20 |
| **test years 2023–2025 (opened once)** | IC 0.0093 (below the bar); **−9.4 pts/yr vs SPY, 0/20 start dates**; +2.3 vs equal-weight RSP → amendment 2: **not kept** |

**Reading:** the second validation pass in a row that did not survive the sealed years. Both failed the same way: in 2023–2025
the picks did a little better than the average stock (RSP) but far worse than cap-weighted SPY, which a few mega-caps carried.
With 10 tests at a 95% bar, 1–2 lucky validation passes are expected; the test-year rule caught both.

## Amendment 4 and the round-2 plan (2026-12-05, written before any round-2 result)
Approved by Ojasvi on 2026-12-05 ("Final exam once"). The test years 2023–2025 have been opened twice and can no longer judge
new ideas fairly, so round 2 is judged like this:

**Base.** Every round-2 idea is the e6_fundamentals setup (v3 features, LightGBM ranker, h=20, top 20) with one thing changed.

**Stricter luck bar (replaces rule 1's 95th percentile for round 2).** Round 2 tries up to 12 ideas, so the false-pass rate is
split across them: bar = mean + 2.64 × standard deviation of the 30 null runs (one-sided 0.05 / 12, normal approximation;
30 runs are too few to read a 99.6th percentile directly). Rules 2–4 are unchanged.

**Rule 5 (data and model ideas only): better than the base.** The idea's median IC and its median excess vs SPY must both be
above the base's (e6: IC 0.0184, +6.8 pts/yr on 2019–2022). A data group that does not improve on the version without it
is dropped, as planned when the rebuild was specified.

**Portfolio ideas (top N, exits, tilted index)** change how the ranking is turned into holdings, not the ranking itself, so
rules 1–2 do not apply. Each is kept only if it beats the base portfolio on at least 15 of 20 start dates, with median
excess vs SPY above zero.

**No confirmation step.** 2023–2025 is not opened again. Ideas that pass are combined into one final candidate.

**Round-2 list** (in this order; cheapest and most promising first):
| # | idea | source / change |
|---|---|---|
| r1 | insider buying | SEC Form 3/4/5 quarterly data sets (free, from 2006): open-market purchases and sales by officers and directors, counted from the filing date |
| r2 | earnings and event days | earnings dates from 8-K item 2.02 filings (data.sec.gov); days to and since earnings; FOMC and CPI day flags |
| r3 | short-sale volume | FINRA daily short sale volume (consolidated file from Aug 2018; per-venue files summed before that) |
| r4 | news | Alpaca news feed (Benzinga, from 2015): article counts and headline tone per stock, dated by publication time |
| r5 | market mood | CBOE put/call ratio (free archive to Oct 2019, daily pages after); dropped if too costly to collect |
| r6 | CatBoost | CatBoost ranker in place of LightGBM |
| r7 | neural network | a small feed-forward network on the same features |
| r8 | blend | average of the best ranking models' scores (only if two or more pass rule 1) |
| r9 | tilted index | hold SPY weights, shifted toward top-ranked stocks and away from bottom-ranked ones (addresses the mega-cap drag that sank e2a and e6) |
| r10 | top N | hold 10 or 30 stocks instead of 20 |
| r11 | exits | time exit (current) vs ATR stop, ATR stop + target, trailing stop |
| r12 | predicted range | 10th/50th/90th percentile return forecasts; display only, kept if the 80% range holds 75–85% of outcomes |

**Final candidate.** The base plus every data group that passed, using the best passing model, with the portfolio choices
that passed. If nothing passes, the candidate is the e6_fundamentals setup with any passing portfolio choices.

**Final exam (once).** The locked period from 2025-11-28 to the latest data is opened once, for the final candidate only.
Deciding comparison: SPY. Pass = median excess vs SPY above zero **and** positive on at least 15 of 20 start dates.
IC, the e6 null bar and equal-weight RSP are reported alongside. Paper trading follows on Alpaca whatever the exam says,
because it costs nothing and is the only new evidence left; the exam decides what we may claim about the model.

**Round-2 change before any r4 result (2026-12-06):** Alpaca's free news feed now returns nothing before 2026-04-29
(provider fiscal.ai; tested from Colab), so it cannot be judged on 2019–2022. r4 uses the news source the plan also named:
SEC 8-K filings (already downloaded with r2). Features: counts over 60 trading days of management changes (item 5.02),
deals (1.01, 2.01), bad news (1.02, 2.05, 2.06, 3.01, 4.02) and other releases (7.01, 8.01), plus recent 8-K volume vs
the stock's own norm. Headline tone is dropped (no free history). CPI release flags are dropped from r2 (no clean free
history of release dates); FOMC days are kept.

## Round-2 results (2026-12-06, panel 3aebf1e6, Colab notebooks 14–15; screen = 10 null runs, judged on 2019–2022)
Base for rule 5: e6_fundamentals, IC 0.0184, +6.8 pts/yr vs SPY. Luck bar = null mean + 2.64 sd (amendment 4).

| # | idea | verdict | IC (bar) | vs SPY, pts/yr | start dates > SPY | why |
|---|---|---|---|---|---|---|
| r1 | insider buying (Form 4) | screen: would fail | 0.0171 (0.0189) | +5.8 | 17/20 | worse than the base on IC and return |
| r2 | earnings + FOMC days | screen: would fail | **0.0198 (0.0154)** | +2.7 | 11/20 | ranks better overall, but the top 20 got worse |
| r3 | FINRA short volume | screen: would fail | 0.0161 (0.0207) | +6.0 | 12/20 | below base and luck; one seed 0.0101 |
| r4 | 8-K company news | screen: would fail | 0.0168 (0.0246) | +7.8 | 19/20 | best portfolio, but ranking weaker than base and within luck |
| r5 | Cboe put/call (market mood) | screen: would fail | 0.0159 (0.0189) | +1.8 | 11/20 | market-wide only; hurt the picks |

Portfolio ideas on the e6 scores (scorecard `20261206-100730_r9_r11_portfolio`): none kept.
Top 10 +7.4 (beats top 20 on 14/20, needs 15); top 30 +5.1 (7/20); tilted index +0.4 (4/20); ATR stop +3.7 (9/20 vs the
time exit); stop + 1.2x target +0.6 (4/20); trailing stop −4.8 (0/20). Checks: cap weights without tilt vs SPY −0.05 pts/yr;
the exit engine's time exit +6.85 (the base engine +6.8).

r12 predicted range (`20261206-101302_r12_ranges`): 10–90 range held 72.5% of outcomes (needs 75–85%): not kept.
Too narrow, worst in 2020 (62.4%). A conformal widening fitted on training data is a candidate for a later, pre-registered test.

| # | idea | verdict | IC (bar) | vs SPY, pts/yr | start dates > SPY | why |
|---|---|---|---|---|---|---|
| r6 | CatBoost ranker | screen: would fail | **0.0224 (0.0085)** | −2.0 | 10/20 | ranks better, top 20 worse |
| r7 | small neural network | screen: would fail | **0.0210 (0.0126)** | +0.3 | 10/20 | ranks better, top 20 worse |
| r8 | blend of r2 + r6 + r7 (run because 3 ideas cleared rule 1) | screen: would fail | **0.0250 (0.0109)** | +0.0 | 10/20 | best ranking of all, top 20 no better than SPY |

**Pattern.** Every model that ranked the whole S&P 500 better than the base (r2, r6, r7, r8) picked a worse top 20. The
base LightGBM ranker is trained to get the top of the list right (lambdarank truncated at 60); the others spread their skill
over the whole list, which a long-only top-20 portfolio does not use.

**Final candidate (amendment 4: nothing passed).** e6_fundamentals unchanged: LightGBM ranker on v3 features
(price/volume + point-in-time SEC fundamentals), sector-relative 20-day target, top 20, 25% sector cap, time exit at 20 days,
equal weight, 5 bp costs. Next: the single-use final exam on 2025-11-28 onward, only with Ojasvi's go-ahead.
