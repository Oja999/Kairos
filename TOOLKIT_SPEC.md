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
