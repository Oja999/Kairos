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

---

## 6. Update, 1 Dec evening: v4.1 is now the main dataset
**What changed after the review** (decided by Ojasvi):
1. **Merger rule B.** A combined company carries the history of the shares that converted 1-for-1. Each junction day has a sourced 1-for-1 row in `manual_splits.csv`.
   | New company | Carries the history of |
   |---|---|
   | LIN | Praxair |
   | VTRS | Mylan |
   | WBD | Discovery Series A |
   | EVRG | Westar |
   | EVHC | AmSurg |
2. **Membership bug fixed.** Each row of the membership file is a *change date*. We had ended every company's membership at the last row that listed it, instead of the day before the next row. As a result, every removal ended early (median 11 trading days for acquired companies).
   - SIVB was dropped on 2023-01-04 instead of 2023-03-14, so the backtest never held it through its collapse.
   - The fix restores **2,722 in-index days across 178 companies**.
3. **Linde:** the membership file's 2018-10-31 row lists neither Praxair nor Linde. Wikipedia gives Linde Praxair's 1992 "date added" and logs no change, so membership is continuous.
4. **Index changes after 2026-08-18:** checked complete against Wikipedia's change log.
5. **Third price source:** not done. Stooq has closed its free downloads, and FMP's free plan blocks about 90% of tickers. A free Tiingo key would allow it later.

The run was `data_rebuild/20261201-200311_v41b`. Compared with v4, it changes only the five mergers' rows and the in-index flags. No other close or return changed. SPY and RSP are unchanged, and no in-index day is left without a return.

**Switch:** `data/panel/daily_v4.parquet` now holds v4.1. v3 and the earlier v4 build are archived in `data/panel/_archive_20261201/`. Nothing was deleted.

## 7. Results on v4.1
The runs are `runs/baselines_20261201-203708`, `runs/model_v1_20261201-222707` and `runs/checks_*_20261201-222716`.

| | v3 | v4 | v4.1 |
|---|---|---|---|
| Best baseline (winners, top 20, 20-day) vs SPY | +1.5 | +1.2 | +1.2 |
| Model test vs SPY | +0.9 | −4.4 | +1.0 (range −11.8 to +17.7) |
| Model test vs RSP | +13.1 | +7.8 | +13.2 (range +0.9 to +29.1) |
| Check B, 20 start dates, test vs SPY | median −4.5, 3/20 beat | −2.0, 6/20 | **−8.1, 0/20** |
| Check B, test vs RSP | +7.4, 20/20 | +9.6, 20/20 | +3.8, 16/20 |
| Check C, scrambled-label IC (max of 5) vs model test IC | 0.020 vs 0.016 | 0.020 vs 0.022 | **0.024 vs 0.020** |
| Check D, tuned settings chosen | 63/1000/150 | 15/1000/500 | 15/100/150 |
| Check D, tuned test vs SPY | −4.4 | +6.2 | +1.1 |
| Check A, high-volatility rules, test vs SPY | | −3.3 | −9.3 |

**Verdict:**
- **There is no edge, and v4.1 makes that clearer.** Across 20 different start dates the model never beats SPY on the test years. Its prediction quality (IC 0.020) is now *below* what a model trained on scrambled labels reached (0.024).
- **The rules that buy high-volatility stocks got worse.** That's expected: the restored days are mostly companies on their way out of the index, the kind of stock those rules buy.
- **Single runs are unstable.** The tuning picked a different "best" setting on each dataset version. The seed-averaged headline moved 5 points down and 5 points back up from small data fixes (median 2.9, max 19.7 points per setting). One backtest number is therefore not evidence. The testing toolkit, the next stage, sets the bar: about 30 scrambled-label retrains plus seed and start-date spreads.

## 8. Update, 2 Dec: v4.2 (third-source check with Tiingo) is now the main dataset
Tiingo's free tier covered 499 of our companies (98.5% of in-index days; closes match ours exactly on 98.3%). Every disagreement was settled by a third source (Yahoo, the 16:00 closing-auction minute bar, or a filing) before anything changed. Run: `data_rebuild/20261202-220640_v42` (inputs `20261202_v42_inputs` = v4.1's pinned downloads + the corrected files). Same 1,479,972 rows; 392 returns and 14 closes changed. Panel sha 3aebf1e6; v4.1 kept in `data_rebuild/20261201-200311_v41b`.

**Alpaca defects found (systematic):**
- **Foreign dividends stored net of withholding tax since 2023.** Irish companies at 75% (ACN, ALLE, AON, CRH, ETN, JCI, MDT, PRGO, STE, TT, WTW, TEL, SW), NXPI at 85%. Restored to the declared gross amount (Yahoo + Tiingo), ~180 rows. 4 rows have no second source (CRH ×2, PRGO, STE) and are set from the pattern, marked `verified=pattern`.
- **Same dividend under the old and new CUSIP** after a CUSIP change was counted twice (AIV, APA, BG, FRT, GE, LIN, MRVL, SLG, STX, TPL; 32 rows). Fixed in code: `kairos/returns.py` dedupes by CUSIP.
- **Spin-offs filed as stock splits.** 10 found by scanning every split with an unusual ratio (APD, CAG, VNO, DXC, HON ×2, HSIC, FMC, VFC, FTV); Citrix/LogMeIn was missing entirely. All 11 now priced from the filing's ratio × the child's closing-cross print; the fake splits neutralised. Biggest effects: CTXS 2017-02-01 −21.9% → −1.8%; FTV 2020-10-09 +2.0% → −0.9% (vendor factor used the when-issued price); APD/CAG +0.7 to +1.1 pts.
- **IR 2020-03-02:** the 0.8824 Gardner Denver ratio (what Ingersoll-Rand plc holders received) was applied as a reverse split of Gardner Denver itself: a fake −11.7%. Neutralised.

**One-off corrections:** ~140 dividends where Tiingo and Yahoo agree and Alpaca is missing or wrong (Nov-2026 dividends not yet in Alpaca, Ford supplementals, Progressive's quarterly beside its annual, LNT 0.0005 → 0.335, Tyco 2016, S&P Global 2016, ...); Tesoro and Alcoa dividends confirmed by Alpaca under the old ticker; Aimco 2019-02-21 special dividend ≈ $1.93 (company estimate, mostly stock, `verified=estimate`); 14 closes (13 confirmed by the closing auction, plus JWN 2018-03-26 = 47.13).

**Merger rule B extended to Baker Hughes:** BHI → BHGE Class A 1:1 + $17.50 cash. BKR now carries BHI's history from 2016; 2017-07-05 = (37.25 + 17.50) / 57.68 − 1 = −5.1% (the same value the old exit carried).

**Vendor errors rejected (no change):** HCA's 2020 dividends in Tiingo and Yahoo (HCA's 10-K: suspended Q2 2020 – Feb 2021), so the two vendors are not fully independent; CoreSite's dividends filed under COR before 2023 (ours is correctly AmerisourceBergen); Tiingo's 2017-08-01 copied values, ticker-change placeholders and preferred-stock dividends.

**Left as is (documented):** HON 2016/ASIX, HPE 2017 ×2, MET 2017/BHF and GE 2019/WAB use Alpaca's spin factor (within 0.6 pts of Tiingo). Four old dividends only Tiingo shows (LM 2016-02-08, MJN 2016-09-15, CTRA/COG 2021-05-12 and 08-11) wait for a filing. ~213 companies await Tiingo's monthly reset; BRK-B needs a retry. MRNA 2026-08-19 +177% is unconfirmed by a second source but looks real (199M shares).

Details: `data/checks/sweep_20261130/c14*.csv`; notebook `07_2026-12-02_kairos-7_...`.

See section 9 for results on v4.2.

## 9. Results on v4.2 (runs of 2–3 Dec; notebook 08)
Same settings as before: 20-day horizon, top 20, 5 bp cost, test years 2023–2025, exam period untouched.

| | v4 | v4.1 | **v4.2** |
|---|---|---|---|
| Best baseline (winners, top 20, 20-day) vs SPY | +1.2 | +1.2 | unchanged (IC 0.026, same as v4.1) |
| Model test vs SPY (seed-averaged) | −4.4 | +1.0 | **−2.5** |
| Model test vs RSP | +7.8 | +13.2 | **+9.7** |
| Check B, 20 start dates, test vs SPY | −2.0, 6/20 | −8.1, 0/20 | **−9.7, 0/20** |
| Check B, test vs RSP | +9.6, 20/20 | +3.8, 16/20 | **+2.1** |
| Check B, median test IC | | 0.0204 | **0.0203** |
| Check C, model test IC (start date 0) vs best of 5 scrambled-label models | 0.022 vs 0.020 | 0.024 vs 0.024 | **0.024 vs 0.023** |
| Check D, tuned setting chosen | 15/1000/500 | 15/100/150 | **none beat the default on validation; default kept** |
| Check A, high-volatility rules, test vs SPY | −3.3 | −9.3 | −9.3 (unchanged) |

**Verdict (unchanged):**
- **No edge.** The model beats SPY on 0 of 20 start dates. Its prediction quality is at the level of models trained on scrambled labels, and the plain "past winners" signal (IC 0.026 at 20 days) is at least as good as the model (0.021).
- **Single runs remain unstable.** v4.1 → v4.2 changed 0.03% of returns, yet the model's per-setting result moved by a median 1.7 and up to 14.9 points, and the headline flipped from +1.0 to −2.5 vs SPY. Small data changes swing single backtests more than any real signal does.
- **The data sector is complete.** The next stage (testing toolkit) turns this into a standing rule: a result counts only if it clears ~30 scrambled-label retrains and holds across seeds and start dates.
