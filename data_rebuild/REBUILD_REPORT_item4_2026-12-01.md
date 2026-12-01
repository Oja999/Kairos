# Item 4: from-scratch rebuild (1 Dec 2026)

**What can now be rebuilt from nothing (two commands, about 20 minutes in Colab):**
1. `code/scripts/versions/build_inputs_704658fd.py <Kairos> <out>` downloads every input again: the price bars, membership windows, Alpaca corporate actions, spin-off child prices, quarterly Wikipedia sector snapshots and the current S&P 500 list.
   - Notebooks 01 to 03 are ported cell by cell.
   - The outside sources are pinned to the versions we used:
     - fja05680 membership file: commit a2430f2a (7 Sep 2026; last date 2026-08-18)
     - Wikipedia list: revision 1384572480
     - Alpaca bars for current names: asof 2026-11-28
   - Raw source files are kept in `<out>/sources`.
   - The hand-sourced correction files (manual_*.csv, alpaca_dividend_periods.csv, close_fixes_other.csv) are copied as they are. They are our own sourced inputs.
2. `code/scripts/versions/rebuild_dataset_1f367fd2.py <Kairos> <out>`, run with env `KAIROS_INPUTS=<out of step 1>/data` and `KAIROS_DERIVE_MARCH=1`, builds the panel.
   - The March-2020 close fixes are now derived inside the script (notebook 04 cells 7-11), not read from a saved list.

**Check 1, inputs (run 20261201-070144_item4_inputs):**
- Identical to what we use: membership_windows.csv, the Wikipedia current list, all 44 GICS snapshots, every corporate-action record (matched by ID), and all 1,790,398 raw bars (closes and volumes).
- Spin-off child closes: the 50 original rows are identical, plus 18 rows for spin-offs added by hand since.
- Alpaca's adjusted bars differ on about 97k rows. Alpaca re-adjusts history after every new split or dividend. That series is a cross-check only.

**Check 2, March 2020 derivation:**
- It reproduces all 292 saved fixes within 0.1%.
- It adds BBWI 2020-03-24 (12.75). That day was already fixed by the auction check (close_fixes_other), with the same value.
- L Brands' pre-2021 history against Yahoo BBWI: 1,404 days, correlation 0.9999, no day more than 2 points apart.

**Check 3, panel (run 20261201-071518_item4_scratch vs 20261130-214156_item3e):**
- 1,477,881 rows on both sides, none missing or extra.
- Identical on every row: o, h, l, c, v, trades, vwap, life, **r**, r_tr, split_mult, dividend, dividend_used, asof_date, gics, sector_source, in_index, delist_r, delist_basis and c_alpaca_daily_orig.
- The membership v2/v3, sector and delisting files are identical.
- SPY total return is 3.2671 and RSP is 2.4685.
- Only differences:
  - Alpaca's adjusted cross-check series (c_adj and r_alp, about 81k rows).
  - 2 why-labels: CSX 2021-06-29 and DD 2026-06-24 go from split_own to agree, because Alpaca has since fixed its adjustment of those splits. The return is unchanged.
