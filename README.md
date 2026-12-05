# Kairos

An S&P 500 stock-ranking research project by Ojasvi Maddala. It's a ground-up rebuild of an earlier model (Project Argos) whose 88% hit rate turned out to come from data leakage; tested honestly, it was about 57%. Kairos is built so that can't happen again.

**What makes it different from a typical backtest**
- **Point-in-time data.** Companies that left the index, ticker renames, spin-offs, splits and dividends are all handled, so the model only sees what was knowable on each day. Every hand correction cites its source (SEC filing, S&P release, exchange notice).
- **Cross-checked prices.** Daily returns are checked against three sources (Alpaca, Yahoo, Tiingo), and mismatches are traced and fixed.
- **One fixed test every model must pass, written before any model was judged** ([TOOLKIT_SPEC.md](TOOLKIT_SPEC.md)). A model has to beat 30 copies of itself trained on shuffled labels, hold up across seeds and all 20 rebalance start dates, and beat both SPY and a simple momentum rule. Test years stay closed until a model passes.
- **Negative results are kept.** Every run is logged in `runs/experiment_log.jsonl`, including the ones that failed.

**Status (4 Dec 2026):** the data stage and the testing gate are done. The price-and-volume model ranks stocks slightly better than luck, but not well enough to beat SPY reliably. Two variants passed the validation years and then failed the held-out test years, so neither was kept. Next: more feature work on point-in-time fundamentals from SEC filings, then paper trading on Alpaca once something passes.

## What's here
| Folder | Contents |
|---|---|
| `code/kairos/` | Library: panel loading, total returns and corporate actions, signals, targets, features, model, backtest, metrics |
| `code/scripts/` | `build_inputs.py` (downloads every input, pinned to fixed versions), `rebuild_dataset.py` (builds the panel), `run_baselines.py`, `run_model.py`, `run_checks.py`. `versions/` holds every deployed script version by content hash |
| `code/tests/` | Unit tests |
| `data/corporate_actions/manual_*.csv` | Hand corrections. **Every row cites its source** (SEC filing, S&P release, exchange notice) |
| `data/checks/` | Closing-price fixes (March 2020 and closing-auction confirmed) |
| `data/*.csv` | Index membership windows, sector history (Wikipedia snapshots), current constituents |
| `data_rebuild/*.md` | Data reports: `DATA_REPORT_v4_2026-12-01.md`, `REBUILD_REPORT_item4_2026-12-01.md`, plus v3→v4 change lists |
| `runs/` | Baseline, model and check results with their reports |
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
