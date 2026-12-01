# Live week audit: old Argos leaderboards, Apr 27 – May 1, 2026

Graded on 2026-11-29 with real full-market (SIP) daily prices from Alpaca. Raw data, every graded trade and per-ticker results are in this folder.

## What was graded
- **5 leaderboards × 15 picks = 75 picks, 35 different stocks.**
  - Mon (Apr 27, 16:30): from the output you pasted into the Gemini chat.
  - Tue (Apr 28, 16:21), Wed (Apr 29, 18:22), Thu (Apr 30, 17:13), Fri (May 1, 15:57): from your screenshots.
- **Your rule:** each list is held for 5 trading days (Monday's list until the next Monday, and so on). Each pick uses its own stop and target from the list, and is sold at the close of day 5 if neither is hit.
- **Two entry assumptions:**
  - **A:** filled at the listed price.
  - **B (realistic):** bought at the next morning's open, since every list except Friday's was produced after the market closed.
- **Conservative rules:**
  - When the stop and the target are touched on the same day, it counts as a loss.
  - A gap through a level fills at the open price.
- **Corporate actions:** none inside the window except small dividends (PG, TXN, WMT), which were ignored.

## Results with the system's own stops and targets

| | A: listed price | B: next open (realistic) |
|---|---|---|
| Trades | 75 | 74 (NXPI Tue skipped: it opened at $281, above its $249.71 target) |
| Win rate | 64.0% | 60.8% |
| Average return per trade | +3.80% | +2.77% |
| Median return | +2.26% | +1.98% |
| SPY over the same windows | +1.52% | +1.51% |
| **Average excess vs SPY** | **+2.28%** | **+1.26%** |
| Beat SPY | 56.0% | 55.4% |

**Outcomes (B):** 21 hit the target (6 of them by gapping over it), 11 hit the stop, 42 timed out.

**By list day (B), excess vs SPY:** Mon −0.12% · Tue +2.46% · Wed +2.19% · Thu +2.22% · Fri −0.35%

## The catch: it was the chip rally, not stock picking
- **43 of 75 picks (57%) were semiconductor stocks.** The semiconductor ETF (SMH) rose **+3.8% to +10.6%** over each list's 5-day window.
- **Plain 5-day hold, no stops:** average pick +4.71% vs SPY +1.84% vs the equal-weight S&P 500 (RSP) +0.78%. The median pick was +2.39%.
- **Compared with each stock's own sector or industry ETF** (semiconductors vs SMH, other stocks vs their sector fund):
  - **average excess −0.15%, median −2.05%**
  - **only 36% beat their own sector**
  - **non-semiconductor picks averaged −1.15%** while SPY made +1.68%
- **Luck check:** resampling by stock (picks overlap heavily: ADI appeared all 5 days), the 90% range for excess over the stock's own sector is **−2.8% to +2.7%**. That's no evidence of skill at picking stocks.
- **Conclusion:** the old model made money that week because it piled into semiconductors during a sharp semiconductor rally. Within each sector, its picks did no better than chance. The gain came from **sector exposure (beta), not stock picking (alpha)**, and one week can't tell whether that sector call was skill or luck.

## Gemini's version vs the real prices
- Real outcomes (B): **21 target hits, 11 stops, 42 time exits.** Gemini claimed 12 target hits, 9 stops and 17 "flushes" across 38 stocks.
- **Of Gemini's 12 "target hits",** only INTC, MCHP, QCOM and SWKS actually hit a target. AMAT, CDNS and COHR were never on any list. Gemini had GLW as a win; it actually stopped out.
- **Of Gemini's 9 "stop-outs",** only NVDA actually stopped. C, CL, CPB and SCHW were never on any list. Gemini had KO as a stop; it actually hit its target.

## Data-quality note
The terminal's "LIVE CLOSE" differed from the official closing price by −0.53% on average, and by up to −5.4% (FICO, Thu). That's the IEX single-exchange feed it used. Kairos uses the full-market feed.

## Caveats
One week, one market mood, overlapping picks. This grades the old system honestly on its only live test. It says nothing about the new one.
