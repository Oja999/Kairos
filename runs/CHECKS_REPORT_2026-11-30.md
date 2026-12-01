# Four checks on the 20-day LightGBM result (run checks_20261130-053713, pre-exam only)

## A. Risk-matched simple rules (top 20, 5 bps)
| Rule | Validation vs SPY | Test vs SPY | Test vs RSP |
|---|---|---|---|
| Buy 1-month losers | +16.3 | −13.1 | −0.9 |
| High volatility + 1-month loser | +12.0 | −5.4 | +6.8 |
| High beta | +8.4 | −1.6 | +10.6 |
| Past winners | +0.8 | +1.6 | +13.8 |
| Model (median of the 20 start days, see B) | +1.4 | −4.5 | +7.4 |

Most of the model's validation gain is what "buy volatile stocks that just fell" earned in 2019–2022, above all the 2020 rebound. That tilt stopped paying in 2023–2025.

## B. All 20 rebalance start days (model, top 20)
- Vs SPY: validation median +1.4 (range −7.1 to +18.5), beating SPY on 12 of 20 start days. Test median −4.5 (range −11.4 to +3.4), beating SPY on 3 of 20.
- Vs RSP: test median +7.4, beating RSP on 20 of 20 start days.
- The earlier +20.6 (validation) and +0.9 (test) came from a lucky start day near the top of the range.
- Ranking quality is steady across start days: rank correlation 0.010 to 0.026 on test, always positive.

## C. Monte Carlo
- **Random portfolios** (1,000 draws, same N, sector cap, dates and costs): the model beats 98% of them on test, but they are equal-weight random picks, so this mostly says "beats equal weight".
- **Scrambled-target retrains** (5 models trained on targets shuffled within each day): they still reach rank correlations up to +0.020, and beat RSP on test by +1.0 to +9.4.
  - Factor tilts (volatility, size) held steadily can do that by luck. So beating the equal-weight index is not evidence of skill here.
  - The real model's rank correlation (about 0.017 to 0.023) is above the scrambled average (about 0.005), but only about 1 to 2 scrambled standard deviations above it. That is weak evidence of some real ranking information.

## D. Tuning on validation years only
- 8 settings tried. The best (63 leaves, at least 1,000 rows per leaf, 150 trees) has validation rank correlation 0.0245 vs the default's 0.0234.
- Confirmed on test with 3 seeds: rank correlation improves (0.030 vs 0.023), but the portfolio gets worse vs SPY (top 20: −4.4 vs +3.4 at start day 0).

## Verdict
- On price and volume features alone, there is no edge over SPY after costs.
- There is weak ranking information. It doesn't survive the test years or the scrambled-target comparison by a convincing margin.
- The exam stays locked. Nothing here is ready for paper trading.

## Suggested next steps
1. The spec's feature experiment groups, where published research suggests real information beyond price:
   - SEC fundamentals with true filing dates
   - earnings dates and post-earnings drift
   - insider purchases (Form 4)
   - FINRA short-sale volume
2. Make the significance check stronger: about 30 scrambled retrains (overnight), so the bar the real model must clear is measured properly.
3. Portfolio construction aware of SPY's mega-cap weighting, e.g. a version that ranks within size buckets or caps the volatility tilt, so a tilt can't pass for skill.
