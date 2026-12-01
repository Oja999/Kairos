# Kairos: afternoon session (29 Nov 2026)

## Where the morning session stopped
The Colab tab went stale while sector history was downloading. That download had finished (data/gics_history_wikipedia.csv).
Sectors and panel v2 were built in the workspace, but the 100 MB file could not be uploaded from there. Nothing was lost.

## Done now
1. **Panel v2 written to Drive** from code/build/build_panel_v2.py. It adds point-in-time GICS sector, an in_index flag and delist_r.
   - Every in-index day has a sector.
   - Index size per day: 499 to 506.
2. **Alpaca's March 2020 closes fixed → data/panel/daily_v3.parquet** (the file to use).
   - On 2020-03-09, -12, -16 and -18, Alpaca's daily close is wrong for many stocks. SPY 03-12 shows 255.24 against the official 248.11; CCL and NCLH are off by about 23%.
   - Since 2022, Alpaca's daily close equals Yahoo's official close on 100% of SPY days. Only March 2020 has errors above 0.3%.
   - 292 closes replaced, every one logged with its source in data/checks/close_fixes_mar2020.csv:
     - 260 from Yahoo, scaled to Alpaca's split basis using calm February days.
     - 32 from Alpaca minute bars (last trade before 16:00, using the ticker of the time), and only where off by more than 1%.
   - 6 symbols whose Yahoo history doesn't match (CBOE, HWM, ODFL, RTX, SW, TT) were not taken from Yahoo.
   - 580 daily returns recomputed (the fixed day and the day after). Dividends kept.
   - Check: compounded Mar–Apr 2020 returns are unchanged for every stock (one, WMB, moves by 0.18%), so the fix only moved returns between days.
   - SPY now shows −7.8% on 03-09, −9.5% on 03-12, +8.5% on 03-13 and −10.9% on 03-16, matching the official closes.
   - The SPY total return over the whole period is unchanged at +327%.

## Still open (none blocks modelling)
- AIV 2020-11-03 / 12-15 (`needs_review`); GME and XRX warrant days; LEN and FTI provisional spin-off values.
- CMA's last bar looks off (its delisting return is +9.3%); PARA's Skydance election is provisional.
- 58 pre-2020 acquisitions use an assumed delisting return of 0.
