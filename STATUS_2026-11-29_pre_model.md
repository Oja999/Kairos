# Kairos: pre-model data work (29 Nov 2026, morning)

## Done
- **Delisting returns** (`data/panel/delisting_returns.csv`, 122 exits):
  - 55 deals priced from Alpaca's merger terms. Value received vs last close is within ±3% for almost all of them, which is itself a check.
  - SIVB, SBNY, FRC set to −100%: FDIC receivership, shareholders wiped out (press coverage cited in the chat).
  - 58 older exits with no deal row assumed to be acquisitions at ~0% (price had converged). These are marked unverified.
  - Flagged: CMA (+9.3%, the last bar looks off vs Fifth Third), PARA (Skydance election), WBA/HOLX (CVRs valued at 0), DO/TGNA (Alpaca terms incomplete; outside label windows).
- **Membership patched to 2026-11-27** (`data/membership_windows_v3.csv`), from Wikipedia's history page: FERG, RDDT, BE, P, ILMN, VYLR, TWLO, OKTA in; EA, AVB, TAP, TTD, BLDR, WBD, CTVA, KVUE out.
  - Wikipedia's two OKTA dates disagreed (Oct 30 vs Nov 4). S&P's press release settles it: Nov 4.
  - The resulting member list matches Wikipedia's current 503 exactly (PSKY = SKYD rename).
- **Point-in-time GICS sectors** from 45 dated Wikipedia snapshots (quarterly 2016→2026, plus today):
  - Every in-index day has a sector.
  - Real reclassifications are captured: the 2016 Real Estate sector, the 2018 Communication Services reshuffle, the 2023 payments → Financials move.
  - Index size per day stays between 499 and 506.
  - Return-correlation sectors agree only 78% with GICS, so they're not used as the label.
- **Panel v2** (sector, in_index, delist_r) built by `code/build/build_panel_v2.py`. It needs one Colab run to write the 100 MB file to Drive (the upload route here refused a file that large).

## New problem found: Alpaca daily bars are wrong for 9–19 March 2020
Right after the US switched to daylight saving time (8 March 2020), Alpaca's daily closes differ from the official closes. Example: SPY 2020-03-12 shows 255.24, while the official close is about 248 (still to be confirmed against minute bars). The ~220 Alpaca-vs-Yahoo disagreements in that week are this, not a Yahoo shift (tested: Yahoo doesn't match Alpaca on t±1 either).
- **Fix:** rebuild those days' open/high/low/close from Alpaca minute bars (09:30–16:00 ET) for every symbol, then recheck against Yahoo. Needs Colab.
- **Also to check:** every other daylight-saving switch (2016–2026) the same way.
