# Kairos notebooks: what each one did

These are the Colab session notebooks, saved with their outputs. They are a record of the work. The code meant to be rerun lives in `code/` (and, once written, the one-command rebuild script).

## 01_2026-11-28_night (was Scratchpad 1), 21 cells
- **Cells 0–1:** Drive and Colab Secrets setup; Alpaca paper account and SIP data reachable.
- **Cells 2–3, 11:** Milestone 1, grading the old Argos live week (27 Apr – 1 May 2026) with SIP prices, plus the sector-relative and luck checks. → `audits/live_week_2026-04-27/`
- **Cells 4–6:** spec open questions.
  - Alpaca keeps delisted history.
  - The corporate-actions endpoint works.
  - The news feed is recent only.
  - The fja05680 membership file covers 1996 to 2026-08-18.
- **Cells 7–8:** universe since mid-2015 (763 tickers). Rename chains map each ticker to one company ("entity").
- **Cells 9–10, 13:** resumable download of daily SIP bars (raw, split, all) in jobs of 40, with asof for companies that left. → `data/bars_*`, `download_jobs.json`, `download_log.txt`
- **Cell 12:** corporate actions for every symbol involved. → `data/corporate_actions/*.parquet`
- **Cells 14–16:** combined panel plus first automatic checks. Found 13 symbols with no data.
- **Cells 17–19:** fixed DOW (reused symbol) and company windows. Clean panel: right company, right window, zero-volume filler cut. Cell 19 errored; it was a diagnostic.
- **Cell 20:** returns within each "life", plus the Yahoo cross-check of every daily return. → `data/check_alpaca_vs_yahoo.csv`

## 02_2026-11-29_morning (was Scratchpad 2), 9 cells
- **Cells 1–3:** spun-off companies' closes on ex-dates (asof = ex-date). → `data/checks/spinoff_child_closes.csv`, `corporate_actions/spinoff_child_closes.csv`
- **Cells 4–6:** loaded all bars. Found 7 duplicate histories (old and new ticker filed twice). → `data/checks/duplicate_histories.csv`
- **Cell 8:** first full-panel run. Errored on a pandas name clash (`.first`), fixed in notebook 03.

## 03_2026-11-29 (was Scratchpad 3), 32 cells
- **Cells 0–3:** total returns for all 740 series, plus the review of every move over 40%.
- **Cell 4:** "split that didn't move like a split" check. Found CNX, TGNA, SW, EQT and HON spin-offs coded as splits.
- **Cells 5–7:**
  - Reused-ticker identity breaks (JXJT = L3, SPRU = XL Group, ARNC → HWM).
  - Membership price-coverage check: 14 periods with no prices. → `data/checks/membership_price_coverage.csv`
- **Cells 8–13:** recovered those histories by fetching the ticker of the time, joined them into company histories, and checked the joins.
- **Cells 14–15:** verified manual corporate actions (with sources) and membership relabels. → `corporate_actions/manual_*.csv`, `data/membership_windows_v2.csv`
- **Cells 16–21:** remaining overrides, rename-window dividend fixes and Alpaca-dividend periods. → `data/panel/daily_v1.parquet`, `data/checks/return_overrides_full.csv`
- **Cells 22–25:** delisting returns (deal terms, bank failures). → `data/panel/delisting_returns.csv`
- **Cells 26–30:** membership patched to 2026-11-27 from Wikipedia's history page; OKTA's date confirmed with S&P. → `data/membership_windows_v3.csv`, `data/wikipedia_sp500_*`
- **Cell 31:** 45 dated Wikipedia snapshots for point-in-time GICS sectors. → `data/gics_history_wikipedia.csv`
- Note: cell 0 was overwritten later in the session, so its first version is lost.

## 04_2026-11-29to30 (kairos 4), 33+ cells
- **Cells 1–2:** built panel v2 (sector, in-index flag, delisting return). → `data/panel/daily_v2.parquet`
- **Cells 3–13:** March 2020 close errors in Alpaca, found and fixed (Yahoo plus minute bars). → `data/panel/daily_v3.parquet`, `data/checks/close_fixes_mar2020.csv`
- **Cells 15–19:** milestone 3 baselines. → `runs/baselines_*`, `runs/BASELINES_REPORT_2026-11-29.md`
- **Cells 20–24:** milestone 4 first ranking model. → `runs/model_v1_*`, `runs/MODEL_V1_REPORT_2026-11-29.md`
- **Cells 25–31:** the four checks. → `runs/checks_*`, `runs/CHECKS_REPORT_2026-11-30.md`
- **Cells 32+:** saving and filing these notebooks.
- Note: cells 0 and 25 were overwritten during the session (setup cells), so their first versions are lost.

## 06_2026-12-01to02 (kairos 6), RECONSTRUCTED
- The original scratchpad was never saved. This file rebuilds its steps (setup, Tiingo download thread, keep-alive) and records its result on Drive: 499 company files + 9 empty markers in `data/checks/sweep_20261130/tiingo/`. Not a verbatim copy.

## 07_2026-12-02 (kairos 7), 38 cells
- **Cells 1-5:** full Tiingo comparison, closing-auction check of close mismatches, Nordstrom minute data. -> `c14_*`, `c14b_*`
- **Cells 6-13:** dividend audit (Yahoo third source, Irish/Dutch net-of-tax, CUSIP duplicates, COR check). -> `c14c_*`, `c14d_*`, `c14e_*`
- **Cells 18-24:** CUSIP dedupe installed in `kairos/returns.py`; 347 dividend corrections; 14 close fixes.
- **Cells 25-33:** spin-off audit, split-ratio scan, filings-based spin values, BKR rule B. -> `manual_*.csv`
- **Cells 34-36:** v4.2 inputs and rebuild (`data_rebuild/20261202-220640_v42`).
- Note: the browser connection dropped before the final save; the last 12 cells were written back from the exact code sent, without outputs (results are in the files above).

## 08_2026-12-02 (kairos 8), 3 cells
- **Cell 1:** checks v4.2 panel (sha 3aebf1e6), starts baselines, then model and checks in parallel. -> `runs/*_20261202-224750/-224754`, `runs/model_v1_*_20261203-013720`, logs `runs/_logs_v42/`
- **Cell 2:** keep-alive until done, then saves this notebook automatically.

## 09_2026-12-03 (kairos 9), testing-toolkit gate
- **Cell 0:** setup; removes the stray file `code/kairos/_local_mirror_check.txt` (user-approved).
- **Cell 1:** checks file fingerprints (evaluate 06667b5c, run_gate 916be3ce, panel 3aebf1e6); runs the gate self-test, then the full gate on lgbm_default. -> `runs/scorecards/`, `runs/gate_cache/`, logs `runs/_logs_gate/`
- **Cell 2:** keep-alive until done, then saves this notebook automatically.

## 10_2026-12-04 (kairos 10), sector-3 experiments
- **Cell 0:** installs the checked code versions (evaluate 81cc64e0, backtest 1c3040b8, model ae64997b, features 3f843fbd, run_gate db2cfb7d; old copies in `code/_archive_20261204/`), starts `run_queue.py`.
- **Cell 1:** keep-alive until the queue finished, then saved this notebook automatically. Results: `runs/scorecards/20261204-*`, logs `runs/_logs_gate/`.

## 11_2026-12-04 (kairos 11), RECONSTRUCTED
- Put the correct spec + index on Drive from Colab; SEC reachable from Colab (data.sec.gov 200, www.sec.gov 403); first CIK map from Wikipedia revisions.

## 12_2026-12-04 (kairos 12), SEC download
- `scripts/build_fundamentals.py` (a5c10457) in the background: CIK map, 721 companyfacts files, `data/fundamentals/facts.parquet`.

## 13_2026-12-04 (kairos 13), RECONSTRUCTED (auto-save ran after the connection dropped)
- 9 SEC ids confirmed by name -> `cik_manual.csv`; code installed; chain: rebuild facts (730 companies) -> screen -> full gate e6_fundamentals: PASS on 2019–2022, not kept after test years (see TOOLKIT_SPEC).

## 14_2026-12-06 (kairos 14), round-2 data builds and first screens
- Copies the code into place (sha-checked); downloads the SEC insider files (saved once through the built-in browser after
  sec.gov refused Colab) and builds insider features; earnings dates from 8-K filings; FINRA short volume with ticker
  history from Form 3/4/5 filings; first screens r1 (insider) and r2 (earnings). -> `data/insider`, `data/earnings`,
  `data/shortvol`, `runs/scorecards/*_r1_insider.md`
- The snapshot holds the first 19 cells. The Colab connection dropped after it; the later cells of that session (8-K and
  put/call builds, the Alpaca news test that found no history before 2026-04) are not in it. Their code is in
  `code/scripts/build_8k.py`, `build_putcall.py`, `build_news.py`.

## 15_2026-12-06 (kairos 15), round-2 queue
- Restarts the stuck queue as one sequential job (r2–r5, then r6 CatBoost and r7 neural network), runs the portfolio ideas
  (r9–r11) and predicted ranges (r12) on e6's cached scores, then the r8 blend with its own blended null runs; copies the
  final TOOLKIT_SPEC into place. -> `runs/scorecards/20261206-*`, logs `runs/_logs_gate/`

## Not yet in a rerunnable script (being fixed: `code/scripts/rebuild_dataset.py`)
- Universe and entity mapping, the download, and the first clean panel (notebook 01, cells 7–20).
- Duplicate-history removal, recovered histories and joins, membership relabels (notebook 03, cells 5–15).
- Delisting returns and membership patching (notebook 03, cells 22–30).
- March 2020 fix (notebook 04, cells 3–13).

## Rules from now on
- Never overwrite a cell; always add a new one, so the record stays complete.
- Snapshot the notebook into this folder at the end of every session and before any long run.
