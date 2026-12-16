# Kairos: overnight report (29 Nov 2026)

## In one paragraph
The daily price data for the 522 symbols that are currently active is now clean, apart from 17 days, and every day that isn't plain agreement between two independent calculations is logged. I don't use Alpaca's "adjusted" prices as the truth any more. They miss real splits and spin-offs, so I rebuild total returns myself from raw prices and corporate actions, and I use Alpaca only as a second opinion. The ~1,250 "gone" symbols (delisted or removed from the index) haven't been through this layer yet. That's next, along with the Colab-only jobs listed at the bottom.

## Numbers (522 active symbols, 1,375,308 daily rows)
| outcome | rows | meaning |
|---|---|---|
| agree | 1,373,773 | my total return and Alpaca's agree within 3% (99.89% agree within 0.1%) |
| filler_or_first | 1,478 | first bar, or a bar next to a zero-volume "filler" day. No return is computed (fixes the fake +280% EXE 2021 and +72% SMCI 2020 jumps) |
| spinoff_own_child_priced | 17 | spin-off valued at the child's actual close that day |
| spinoff_alpaca_provisional | 11 | spin-off, child price not fetched yet, Alpaca's adjusted return used for now |
| unrecorded_event_alpaca | 10 | split missing from the corporate-actions table (XLK/XLY/XLE/XLU/XLB 2025-12-05, SMH 2023-05-05, BALL 2017, EXE 2020, KDP 2018, GEN 2020), so Alpaca is used |
| split_own | 2 | split I have but Alpaca's adjusted feed missed (CSX 2021-06-29: Alpaca −66.9%, true −0.7%) |
| spin_needs_child_price | 8 | **set to blank** (neither source counted the spun-off shares, both understate the return) |
| unresolved | 9 | **set to blank**, needs a third source |

Every override row is in `return_overrides_active.csv`.

## Things that broke or looked odd (and what I did)
1. **Alpaca's adjusted feed misses some splits.** CSX 2021 3:1 shows as −67%. The 2025-12-05 sector-ETF splits show as −50%. Fixed by building my own total returns.
2. **"Both sources agree" is not proof.** DuPont 2025-11-03 (Qnity spin-off) shows −57.5% in both feeds. Priced with the Qnity close, it's **+1.9%**. EQT 2018 (Equitrans) shows −57% in both feeds and JCI 2016 (Adient) −7.9%, because both feeds miss the spin-off. Those are now blank until the child prices are fetched.
3. **Alpaca's corporate-actions table is thin before 2021.** Some older spin-offs are coded as odd-ratio "splits" (DHR/Fortive 2016 and HPE 2017 are roughly right that way; DOV/Apergy 2018 isn't, so I neutralised it). I added **8 hand-verified spin-offs and 2 split corrections**, each with its SEC or company source link (`manual_spin_offs.csv`, `manual_splits.csv`). RTX's 2020-04-03 child closes (Carrier $16.92, Otis $47.32) match RTX's own tax form to the cent, which is a good check on Alpaca's SIP prices.
4. **Alpaca's own spin-off adjustment is approximate.** Where I could price the child, Alpaca was off by 1–6 percentage points (e.g. MMM 2024: Alpaca +10.5%, true +4.9%).
5. **Yahoo isn't a safe tie-breaker for spin-offs.** For DD 2019-06-03, Yahoo shows +17.8% and Alpaca +149%. The true value is +10.2% (Corteva 1-for-3 plus a 1-for-3 reverse split, both confirmed in filings).
6. **MRNA +177% on 2026-08-19** on 199M shares is after my knowledge cutoff, so I couldn't verify the event. The volume says it's real. Left as is and flagged.
7. All other days with moves above 35% (68 of them) are real events I recognise: COVID crash days, earnings (NFLX, DXCM, ORCL, ALGN…), the Biogen Aduhelm days, Carvana.

## Still open (needs Colab, so needs your two clicks)
- Fetch child prices for ETRN, ADNT, APY, DLPH (new Delphi Technologies, a reused ticker), EMBC, SLVM, ONL, ZIMV, AMTM, plus the 11 provisional ones (DTM, NXT, MRP, RAL, SOLS, VSNT, VGNT, MBGL, FTRE, …).
- Third-source check (Stooq) for the 9 unresolved days and the March 2020 Yahoo cluster.
- WestRock (WRK) history for SW before 2024. TT 2020-03-02 (Gardner Denver deal) ratio still to verify.
- Delisting returns (SIVB, FRC, SBNY, bankruptcies), the membership patch after 2026-08-18, sector labels, then the same layer for the gone symbols. After that, the final panel parquet.
- `possible_unrecorded_spinoffs_pre2021.csv` has 1,608 volume-spike drop days. It's a screening list only (mostly earnings), not a confirmed list.

## What I need from you
Open a fresh Colab connection and click **Mount Drive** and **Allow Secrets** once, then keep the tab open. Everything above that's marked Colab runs from there.
