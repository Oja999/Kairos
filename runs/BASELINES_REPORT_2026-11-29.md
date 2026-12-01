# Milestone 3: simple-rule baselines (run baselines_20261129-204242)

**Setup**
- Data: data/panel/daily_v3.parquet. Period: 2017-01-03 to 2025-11-26.
- The locked final exam (2025-11-28 onward) is untouched.
- Trading: signal at the close, buy at the next open, sell at the open h days later. Rebalance every h days.
- Long-only, equal weight, top N, sector cap 25%.
- Costs: 5 bps per side (base) or 15 bps (high), charged on the names that change.
- Exits from the index (mergers, bank failures) are included at their delisting return.
- Primary metric: annual return after costs minus SPY's, with a 90% block-bootstrap range.

**Benchmarks over the period:**
- SPY: about 14.9% a year.
- RSP (equal-weight S&P 500): about 11.0%.
- Buy everything (equal weight, our universe): about 11.6%.
- The cap-weighted index beat the equal-weighted one by about 4 points a year, which is the mega-cap era.

**Headline (base costs):**
- No simple rule beats SPY by a margin the bootstrap range can't explain away. Every range includes zero or lies below it.
- Best cell: past winners (12-1 month momentum), N=20, 20-day horizon. It returns 16.7% a year, +1.5 points over SPY (range −4.9 to +8.5). Sharpe is 0.92 vs SPY's 1.03, max drawdown −23% vs −23%.
  - Its neighbours fail (N=10: −1.0, N=30: −2.3), so by the spec's own rule it is not a robust result.
- Against equal-weight RSP, the same cell is about +5.7 points a year. Part of what looks like stock picking is just the equal-weight vs cap-weight gap, so later models will also be compared with RSP.
- Short-term reversal (5-day losers) loses after costs: weekly turnover is about 93%.
- Random picks lose 5 to 27 points a year, almost all of it costs at short horizons. Daily rebalancing costs about 25% a year at 5 bps.
- High costs (15 bps): every rule falls further behind. At 1- and 5-day horizons costs dominate.

**Ranking quality (rank correlation with the sector-relative target):**
- Momentum: about +0.012 at 1 to 5 days (t ≈ 3.1 at 1 day, ≈ 1.3 at 5 days on non-overlapping dates), fading to about 0 by 20 days.
- Reversal: about +0.006 at 1 day, about 0 beyond.
- These are weak signals. Top-minus-bottom decile spreads are about 0, so the extremes don't sort well.

**What this sets for the model (milestone 4)**
- The bar to clear is SPY after costs, and also RSP / buy-everything, to show real stock-picking skill.
- Short horizons need a much stronger signal to survive costs. 10 and 20 days are the realistic candidates, per the spec's horizon rule.
