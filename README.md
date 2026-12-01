# Kairos

*Trading oracle.*

An S&P 500 stock-ranking research project, rebuilt from Project Argos with a clean, reproducible dataset.

**Status (1 Dec 2026):** the data stage is complete. The verdict so far is that a model using only price and volume shows no reliable edge over SPY. The next stage is a testing toolkit: a scrambled-label significance bar and seed/start-date spreads that every model must clear.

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
