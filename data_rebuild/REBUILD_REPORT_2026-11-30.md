# Dataset rebuild check (30 Nov 2026)

**Script:** code/scripts/rebuild_dataset.py. Run: `python rebuild_dataset.py <Kairos folder> [out dir]`. Alpaca keys go in env APCA_KEY / APCA_SECRET.
It takes about 4 minutes in Colab and writes only into data_rebuild/<timestamp>/. data/ is never touched.

**What it redoes, in one pass:**
- the panel built from the saved bar downloads
- the recovered histories, refetched by the ticker of the time (42 Alpaca requests, raw responses saved)
- the joins
- membership v2 and v3
- total returns and the Alpaca reconcile, with every manual correction read from its CSV
- delisting returns, including the deal prices fetched live
- point-in-time sectors
- panel v2
- the March 2020 close fix

**Result against data/panel/daily_v3.parquet (run 20261130-080326):**
- Rows: 1,780,559 vs 1,780,559, with none missing on either side. The columns are the same.
- These columns match on every row: open, high, low, close, volume, VWAP, **total return r**, r_tr, split multiplier, dividend, dividend_used, delisting return, why-code, in_index, sector source and life.
- gics and delist_basis also match. The script's first comparison counted blank-vs-blank as a difference (fixed in the script).
- These files are identical: membership_windows_v2.csv, membership_windows_v3.csv, sector_snapshots_by_entity.csv and delisting_returns.csv.
- SPY total return is 3.2671 and RSP is 2.4685, the same as before.
- **One expected difference:** Alpaca's dividend-adjusted close (c_adj), and the return check computed from it (r_alp), differ on 1,616 rows. They are all BFH 2016–2020 (×0.997) and DD 2016–17 (×2.645).
  - Alpaca re-adjusts old history after later dividends and splits.
  - c_adj is only used as a cross-check, and every return and why-code came out the same.

**Found and fixed on the way:** Drive's code/kairos/returns.py was an older version than the one that built the data. Notebook 03 had run a copy written straight into Colab.
- The old Drive copy is kept in code/kairos/_drive_copy_before_20261130/.
- Drive now has the real one (sha1 4013634d…, identical to notebook 03's).

**Rows still blank where a return should exist:** 4, all known open items.
- AIV 2020-11-03 and 2020-12-15 (needs_review)
- GME 2025-10-03 and XRX 2026-02-09 (warrant distributions with no price)

**Not yet in the script (inputs read as saved):**
- the bulk bar download, universe and first membership file (notebook 01)
- the quarterly Wikipedia sector snapshots
- the Yahoo/minute-bar derivation of the March 2020 fixes (the fixes themselves are applied from checks/close_fixes_mar2020.csv)
