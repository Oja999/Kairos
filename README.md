# Kairos

An S&P 500 stock-ranking research project. It's a ground-up rebuild of an earlier model (Project Argos) whose 88% hit rate turned out to come from data leakage; tested honestly, it was about 57%. Kairos is built so that can't happen again.

**What makes it different from a typical backtest**
- **Point-in-time data.** Companies that left the index, ticker renames, spin-offs, splits and dividends are all handled, so the model only sees what was knowable on each day. Every hand correction cites its source (SEC filing, S&P release, exchange notice).
- **Cross-checked prices.** Daily returns are checked against three sources (Alpaca, Yahoo, Tiingo), and mismatches are traced and fixed.
- **One fixed test every model must pass, written before any model was judged** ([TOOLKIT_SPEC.md](TOOLKIT_SPEC.md)). A model has to beat 30 copies of itself trained on shuffled labels, hold up across seeds and all 20 rebalance start dates, and beat both SPY and a simple momentum rule. Test years stay closed until a model passes.
- **Negative results are kept.** Every run is logged in `runs/experiment_log.jsonl`, including the ones that failed.

**Status (7 Dec 2026):** paper trading is live. Data, the testing gate and 22 model tests are done (plain-language reports:
[5 Dec](reports/SUMMARY_REPORT_2026-12-05.md), [7 Dec](reports/SUMMARY_REPORT_2026-12-07.md)). The best model, a LightGBM ranker with SEC
fundamentals, passed the 2019–2022 validation years but lost to SPY on the 2023–2025 test years; none of the twelve round-2
ideas (new data, CatBoost, a neural network, a blend, other portfolio rules) beat it. It now publishes a top-20 list every
20 trading days, bought on an Alpaca paper account and scored against 10,000 random same-rules lists
([PAPER_TRADING_SPEC.md](PAPER_TRADING_SPEC.md), results in `paper/`). The final exam period (from 28 Nov 2025) is still
sealed.

## What's here
| Folder | Contents |
|---|---|
| `code/kairos/` | Library: panel loading, total returns and corporate actions, signals, targets, features, model, backtest, metrics; round-2 data (insider, earnings, shortvol, filings8k), portfolio rules, and `live.py` for paper trading |
| `code/scripts/` | `build_inputs.py` (downloads every input, pinned to fixed versions), `rebuild_dataset.py` (builds the panel), `run_baselines.py`, `run_model.py`, `run_checks.py`. `versions/` holds every deployed script version by content hash |
| `code/tests/` | Unit tests |
| `data/corporate_actions/manual_*.csv` | Hand corrections. **Every row cites its source** (SEC filing, S&P release, exchange notice) |
| `data/checks/` | Closing-price fixes (March 2020 and closing-auction confirmed) |
| `data/*.csv` | Index membership windows, sector history (Wikipedia snapshots), current constituents |
| `data_rebuild/*.md` | Data reports: `DATA_REPORT_v4_2026-12-01.md`, `REBUILD_REPORT_item4_2026-12-01.md`, plus v3→v4 change lists |
| `reports/` | Dated status notes and the plain-language summary reports |
| `runs/` | Baseline, model and check results with their reports; `runs/scorecards/` has every gate verdict |
| `paper/` | Paper trading: each signal day's full ranking and list, orders, fills, the results ledger and run logs (`paper_dryrun/` holds the test runs) |
| `.github/workflows/paper.yml` | The scheduled paper-trading job (weekdays after the close) |
| `notebooks/` | Colab session snapshots |
| `audits/` | Live-week grading of the original Argos picks |

## Rebuilding the dataset from nothing (about 20 minutes in Colab)
```
APCA_KEY=... APCA_SECRET=... python build_inputs.py <Kairos dir> <out>
KAIROS_INPUTS=<out>/data KAIROS_DERIVE_MARCH=1 APCA_KEY=... APCA_SECRET=... python rebuild_dataset.py <Kairos dir> <out2>
```
Keys come from the environment (Colab Secrets). They are never written to files.

## Not in git
The bulk data (price bars, the daily panel parquet files, the rebuild runs, about 6 GB) stays in Google Drive under `Kairos/` and can be regenerated with the two commands above.
