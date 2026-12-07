"""v1 core features (spec section 5), all from data up to and including the close of day t.
Stock features are returned as cross-sectional percentile ranks among in-index stocks that day;
market-regime features are the same for every stock on a day."""
import numpy as np
import pandas as pd

from .targets import sector_mean

ETF_OF = {"Materials": "XLB", "Communication Services": "XLC", "Energy": "XLE", "Financials": "XLF", "Industrials": "XLI",
          "Information Technology": "XLK", "Consumer Staples": "XLP", "Real Estate": "XLRE", "Utilities": "XLU",
          "Health Care": "XLV", "Consumer Discretionary": "XLY"}


def _ema(x, n):
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def raw_features(w, P, ID):
    r = P.pct_change(fill_method=None)
    spy = r["SPY"]
    f = {}
    f["ret_5"] = P / P.shift(5) - 1
    f["ret_21"] = P / P.shift(21) - 1
    f["ret_63"] = P / P.shift(63) - 1
    f["mom_12_1"] = P.shift(21) / P.shift(252) - 1
    f["vol_20"] = r.rolling(20, min_periods=15).std()
    f["vol_60"] = r.rolling(60, min_periods=45).std()
    cov = r.rolling(60, min_periods=45).cov(spy)
    beta = cov.div(spy.rolling(60, min_periods=45).var(), axis=0)
    f["beta_60"] = beta
    resid = r - beta.mul(spy, axis=0)
    f["idio_vol_60"] = resid.rolling(60, min_periods=45).std()
    dv = (w["c"] * w["v"])
    f["log_dollar_vol_20"] = np.log(dv.rolling(20, min_periods=15).mean())
    f["vol_ratio_5_60"] = w["v"].rolling(5, min_periods=4).mean() / w["v"].rolling(60, min_periods=45).mean()
    f["volume_spike"] = w["v"] / w["v"].rolling(60, min_periods=45).median()
    f["vol_burst_5_60"] = r.rolling(5, min_periods=4).std() / f["vol_60"]
    overnight = (1 + r) / ID - 1                     # close(t-1) -> open(t), corporate actions included via r
    f["gap_1"] = overnight
    f["gap_abs_5"] = overnight.abs().rolling(5, min_periods=4).mean()
    f["vwap_dist"] = w["c"] / w["vwap"] - 1
    up = r.clip(lower=0); dn = (-r).clip(lower=0)
    f["rsi_14"] = 100 - 100 / (1 + up.ewm(alpha=1 / 14, adjust=False).mean() / dn.ewm(alpha=1 / 14, adjust=False).mean())
    f["macd_pct"] = (_ema(P, 12) - _ema(P, 26)) / P
    f["atr_pct_14"] = ((w["h"] - w["l"]) / w["c"]).rolling(14, min_periods=10).mean()   # same-day range, split-safe
    f["dist_200dma"] = P / P.rolling(200, min_periods=150).mean() - 1
    return f, r


def extra_features(w, P, f, r, g, mask):
    """v2 additions: short-term reversal, 52-week-high proximity, lottery (max daily return), skewness,
    illiquidity (Amihud), residual momentum, industry momentum, same-month-last-year seasonality."""
    x = {}
    x["ret_1"] = r
    x["dist_52w_high"] = P / P.rolling(252, min_periods=200).max() - 1
    x["max_ret_21"] = r.rolling(21, min_periods=15).max()
    x["skew_60"] = r.rolling(60, min_periods=45).skew()
    x["amihud_21"] = (r.abs() / (w["c"] * w["v"])).replace(np.inf, np.nan).rolling(21, min_periods=15).mean()
    resid = r - f["beta_60"].mul(r["SPY"], axis=0)
    x["resid_mom_12_1"] = (resid.rolling(231, min_periods=180).sum() / resid.rolling(231, min_periods=180).std()).shift(21)
    x["industry_mom"] = sector_mean(f["mom_12_1"], g, mask)
    x["seasonal_1y"] = P.shift(231) / P.shift(252) - 1
    return x


def build(w, P, ID, vix=None, version="v1", fund=None, regime_extra=None):
    """fund: raw fundamental features (kairos.fundamentals.build) for version 'v3'; valuation ratios are also ranked
    within each sector, since what counts as cheap differs a lot between, say, banks and software."""
    mask = w["in_index"]
    f, r = raw_features(w, P, ID)
    g = w["gics"]
    # sector relativity and rotation
    f["ret_21_vs_sector"] = f["ret_21"] - sector_mean(f["ret_21"], g, mask)
    f["mom_vs_sector"] = f["mom_12_1"] - sector_mean(f["mom_12_1"], g, mask)
    etf_21 = (P / P.shift(21) - 1)
    etf_rel = {s: etf_21[e] - etf_21["SPY"] for s, e in ETF_OF.items() if e in etf_21}
    sec_rel = pd.DataFrame(etf_rel).stack()                      # (date, sector) -> ETF minus SPY, 21 days
    gs = g.stack()
    vals = sec_rel.reindex(pd.MultiIndex.from_arrays([gs.index.get_level_values(0), gs.to_numpy()])).to_numpy()
    f["sector_etf_vs_spy_21"] = pd.Series(vals, index=gs.index).unstack().reindex(index=g.index, columns=g.columns)
    dvol = (w["c"] * w["v"])
    sec_dv = sector_mean(dvol.rolling(5).mean() / dvol.rolling(60).mean(), g, mask)
    f["sector_volume_shift"] = sec_dv
    if version == "v2":
        f.update(extra_features(w, P, f, r, g, mask))
    if version == "v3" and fund:
        f.update(fund)
        for k in ("earnings_yield", "book_to_price", "sales_to_price", "cashflow_yield"):
            x = fund[k].where(mask)
            f[k + "_in_sector"] = x - sector_mean(x, g, mask)
    # cross-sectional percentile ranks among in-index names
    ranked = {k: v.where(mask).rank(axis=1, pct=True) for k, v in f.items()}
    # market regime (same value across stocks)
    spy_trend = P["SPY"] / P["SPY"].rolling(200, min_periods=150).mean() - 1
    breadth = ((f["dist_200dma"] > 0) & mask).sum(axis=1).astype(float) / mask.sum(axis=1).astype(float)
    regime = {"spy_trend_200": spy_trend, "breadth_200": breadth, "spy_ret_21": P["SPY"] / P["SPY"].shift(21) - 1}
    if vix is not None:
        regime["vix"] = vix.reindex(P.index).ffill()
    for k, x in (regime_extra or {}).items():               # round 2: market-wide series (same for every stock)
        regime[k] = x.reindex(P.index)
    return ranked, regime


def long_table(ranked, regime, mask, dates):
    """Stack to rows (date, symbol) for in-index names on the given dates."""
    cols = {}
    idx = None
    for k, v in ranked.items():
        s = v.loc[dates].where(mask.loc[dates]).stack().dropna()   # explicit: pandas 3's stack keeps NaN rows, pandas 2 dropped them
        cols[k] = s
        idx = s.index if idx is None else idx.union(s.index)
    X = pd.DataFrame({k: v.reindex(idx) for k, v in cols.items()})
    d = X.index.get_level_values(0)
    for k, v in regime.items():
        X[k] = v.reindex(d).to_numpy()
    return X
