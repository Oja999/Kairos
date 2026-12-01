# Kairos data report: daily_v4 (1 Dec 2026)

**File:** `data/panel/daily_v4.parquet` (made by run `data_rebuild/20261201-081311_item5_v4b`). v3 has not been replaced yet; that waits for Ojasvi's OK.
**How to rebuild it from nothing:** `build_inputs.py`, then `rebuild_dataset.py` with `KAIROS_INPUTS` and `KAIROS_DERIVE_MARCH=1` (see REBUILD_REPORT_item4). About 20 minutes in Colab. Every outside source is pinned to the version used.

## 1. What changed from v3, in numbers
| | v3 | v4 |
|---|---|---|
| Rows | 1,780,559 | 1,477,881 |
| In-index stock-days | 1,379,327 | 1,379,505 |
| In-index days with no return (where one should exist) | 8 | 0 |
| Exits in label windows assumed 0% (no filing read) | 58 | 0 (all 100 valued from filings) |
| SPY / RSP total return 2016-2026 | 3.2671 / 2.4685 | 3.2671 / 2.4685 |
| Equal-weight in-index growth 2016-2026 | 3.7437 | 3.7482 |

- **Rows removed (302,678):** prices outside each company's window, e.g. other companies that later reused an old ticker (DTV, PLL = Piedmont Lithium, LB = LandBridge) and placeholder rows after a stock stopped trading. **No in-index day was lost.**
- **In-index days:** +178. L Brands (1,397 days as "LB") is now one company with Bath & Body Works (BBWI). Old Johnson Controls now has its own 170 days (JCI@2016), and Tyco's 2016 history moved under JCI.
- **582 in-index returns changed, across 49 stocks.** 87 changed by more than 1 point, 14 by more than 5 points. Full list: `data_rebuild/v3_to_v4_changed_returns.csv`.
- **76 exit returns changed.** Full list: `data_rebuild/v3_to_v4_changed_exits.csv`.
- **Sectors:** only JCI changed. Before September 2016, "JCI" now means Tyco (Industrials), and old Johnson Controls is JCI@2016 (Consumer Discretionary). The combined company is Consumer Discretionary from 2016-09-06, per S&P's release ("Auto Parts and Equipment"), and Industrials from the January 2017 snapshot.
  - The sector code now gives a snapshot of a reused ticker to the company that held it on that date. It used to take whichever came first. This also moved two snapshot assignments (Baker Hughes Oct 2017, Ingersoll Rand Apr 2020) to the right company, with no change to any day's sector.

## 2. The corrections, by kind (every one has a source in its CSV row)
**Events Alpaca missed or got wrong** (manual_spin_offs / manual_splits / manual_dividends):
- **Spin-offs missing:** IBM→Kyndryl (2021), Merck→Organon (2021), Yum→Yum China (2016), Pentair→nVent (2018), L Brands→Victoria's Secret (2021), Apartment Investment→AIR (2020).
- **Spin-offs coded as splits** (split neutralised, spin priced): Dow (DD 2019), Fortive (DHR 2016), Conduent (XRX 2017), Quality Care (DOC 2016).
- **Dividends:**
  - TDG $90 was counted twice.
  - Ford's 2016 supplemental $0.25 was missing.
  - SLG's $2.00 special was missing.
  - IR 2020 $0.53 belonged to Trane, not the new IR.
  - GAP 2020 $0.2425 was deferred to 2021.
  - COST 2026 $30 special was missing.
  - AIV 2020 was $8.20, paid as $0.82 cash plus stock.
- **Deal days:** Disney/Fox 2019 (1-for-3 plus $38.00 cash). The Johnson Controls/Tyco reverse merger (2016) is now modelled correctly.
- **Warrants:** GME (2025) and XRX (2026), valued at their first close.

**Wrong closing prices:**
- 292 March-2020 closes, which Alpaca got wrong after the DST switch. Fixed from Yahoo, or from minute bars where Yahoo didn't match. Now derived by the script.
- 26 others confirmed by the 16:00 closing-auction print, e.g. TSLA's S&P-inclusion day (2020-12-18), HSY 2016 and WU 2017.

**History stitching:**
- L Brands and Bath & Body Works are one company.
- Under Armour's two share classes were swapped for Apr–Dec 2016.
- Tyco's history now belongs to JCI.
- HollyFrontier history is now under DINO, and Fortune Brands under FBIN.
- Nasdaq halt days for BIIB (2020, 2023) are kept with a 0% return.

**Exits (all 100 in our windows):** valued from the completion filings: cash, stock at the acquirer's close on the target's last day, and elections at the average consideration actually paid.
- POM +20.4% (approval and close on the same day) and PARA +19.7% (proration) are real.
- SIVB, SBNY, FRC, FTR and ENDP are −100%.

## 3. Choices to confirm
1. **Mergers that form a new company** (WBD, VTRS, LIN, EVHC, EVRG) start fresh with no predecessor history. The alternative is to stitch one parent's history on, which adds momentum history but mixes two businesses.
2. **Documented approximations:**
   - BRCM election valued as a 50/50 cash/stock split (final proration never published).
   - ANDV uses the preliminary proration.
   - Spin-off children valued at their first regular-way close.
   - LEN's MRP valued at its first when-issued close.
   - Non-tradable rights (WBA, HOLX) valued at what the market implied on the last day.
3. **Two exits outside our windows stay unvalued:** DTV and AABA, neither ever used.

## 4. How it was checked
- Every in-index day was compared with Yahoo's adjusted returns (1.26M days). 28 days still differ by more than 2 points. Each was reviewed: Yahoo adjusts those spin-offs and splits differently, and ours follow the filings.
- The from-scratch rebuild matched the previous build on every price, return, sector, index flag and exit. Only Alpaca's own re-adjusted cross-check series differs.

## 5. Effect on results
All runs are pre-exam only; the exam period stays untouched.
- Runs: `runs/baselines_20261201-084556`, `runs/model_v1_20261201-103749`, `runs/checks_*_20261201-103756`. The v3 runs they compare with are `baselines_20261129-204242`, `model_v1_20261129-223818` and `checks_*_20261130-053713`.

| | v3 | v4 |
|---|---|---|
| Baselines: best rule (winners, top 20, 20-day) vs SPY | +1.5 pts/yr | +1.2 (range −5.5 to +8.3) |
| Baselines: rules beating SPY | 1 of 40 | 1 of 40 |
| Model (LightGBM, 20-day, top 20) validation vs SPY | +20.6 | +20.4 (range +1.0 to +52.1) |
| Model test years vs SPY | +0.9 | −4.4 (range −14.9 to +10.9) |
| Model test years vs RSP (equal weight) | +13.1 | +7.8 (range −3.4 to +23.8) |
| Check B, 20 start dates, test vs SPY | median −4.5, 3/20 beat | median −2.0, 6/20 beat |
| Check B, test vs RSP | +7.4, 20/20 | +9.6, 20/20 |
| Check C, scrambled labels (no information), test vs RSP | up to +9.4 | up to +10.7 |
| Check C, scrambled-label IC (max of 5) vs model's test IC | 0.020 vs 0.016 | 0.020 vs 0.022 |
| Check D, settings tuned on validation, test vs SPY | −4.4 | +6.2 (range −5.2 to +20.8) |
| Check A, risk-matched simple rules | unchanged to ±0.6 pts | |

**What it means:**
- **The verdict stands:** no edge over SPY that we can trust. Every test-year range includes zero, and a model trained on scrambled labels beats RSP by as much as the real one. "Beats RSP" mostly reflects the kind of stocks it holds, not skill.
- **The results are unstable.**
  - Tiny data fixes moved single-seed results by a median of 2.9 points (up to 17).
  - Tuning picked a different winning setting (15 leaves / 500 trees instead of 63 / 150), and that flipped the tuned test result from −4.4 to +6.2.
  - The model's test IC (0.022) now sits just above the best of only 5 scrambled-label runs (0.020). 5 runs are too few to tell.
- **The next stage settles that:** about 30 scrambled-label retrains as a fixed significance bar, plus seed and start-date spreads, for every future model.
