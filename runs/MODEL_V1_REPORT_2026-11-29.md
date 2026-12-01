# Milestone 4: first ranking model (run model_v1_20261129-223818)

**Setup**
- 27 features: the v1 core, with VIX from CBOE. Missing for now: turnover (needs shares outstanding) and earnings dates (needs EDGAR).
- Walk-forward by year 2019–2025: train on all earlier data, with a gap of h+2 days before each test year.
- Fixed default settings, no tuning.
- Validation = 2019–2022, test = 2023 to 2025-11. The locked exam (2025-11-28 on) is untouched.
- Same backtest as the baselines: next-open entry, top N, 25% sector cap, 5 or 15 bps per side, exits from the index included.
- Checks passed:
  - Look-ahead: features on a date are identical with or without later data.
  - SPY and RSP yearly total returns match the published figures, 2017–2024.

**Ranking quality (rank correlation with the sector-relative target)**
- LightGBM ranker (average of 3 seeds) is positive at 5, 10 and 20 days, in both splits, for every seed. 20 days: about +0.023 overall (t ≈ 1.8).
- The ridge model is about 0, and so is past winners at 20 days. At 1 day, nothing beats simple momentum.

**Portfolio, top 20, 5 bps**

| Horizon | Split | Return a year | vs SPY (90% range) | vs RSP (90% range) | Sharpe | Max drawdown |
|---|---|---|---|---|---|---|
| 20d LightGBM | validation | 34.8% | +20.6 (+0.1 to +52.8) | +20.0 | 0.93 | −19% |
| 20d LightGBM | test | 23.6% | +0.9 (−11.9 to +18.6) | +13.1 (+0.2 to +30.5) | 1.21 | −12% |
| 20d past winners | test | 24.3% | +1.6 | +13.8 | 1.24 | −18% |
| 10d LightGBM | test | 20.9% | −1.7 | +9.8 | 1.07 | −18% |

- At 1 and 5 days every model loses to SPY: costs and weak signals.
- At 15 bps, the 20-day test result vs SPY goes to −1.1.
- Seeds at 20 days vs SPY: validation +15 to +22, test +1 to +5. They agree in direction.

**Reasons for caution (why this is not an edge yet)**
1. **It depends on 2020.** By year: 2019 +16% (SPY +34%), 2020 +103% (SPY +18%), 2021 +51% (+25%), 2022 −6% (−14%), 2023 −1% (+20%), 2024 +27% (+30%), 2025 so far +44% (+13%). Most of the validation gain is the COVID rebound.
2. **The picks lean toward volatile, recently-down stocks** (average percentile among all stocks: volatility 0.66, beta 0.57, 1-month return 0.38, dollar volume 0.68). Some of the gain may be a risk tilt rather than skill. That needs separating with a matching simple rule.
3. **On the test years it doesn't beat SPY** by more than noise. It does clearly beat the equal-weight index, as did past winners.

**Next checks (still on pre-exam data)**
- Risk-matched simple rule, e.g. a high-volatility dip-buying rule, to see how much the model adds.
- Rebalance-day robustness: all 20 possible start offsets for the 20-day cycle.
- Shuffle test (Monte Carlo): retrain on scrambled labels.
- Settings tuned only on validation years, then confirmed on test years.
- Then the feature experiment groups, one at a time.
