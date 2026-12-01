"""Wide (date x symbol) views of the daily panel. One place that decides what 'tradable' means."""
import numpy as np
import pandas as pd


def load(path):
    p = pd.read_parquet(path, columns=["symbol", "date", "o", "h", "l", "c", "v", "vwap", "r", "life", "in_index", "gics", "delist_r"])
    p["date"] = pd.to_datetime(p.date).astype("datetime64[ns]")
    return p


def wide(p):
    w = {k: p.pivot(index="date", columns="symbol", values=k) for k in ["o", "h", "l", "c", "v", "vwap", "r", "delist_r"]}
    w["in_index"] = p.pivot(index="date", columns="symbol", values="in_index").fillna(False).astype(bool)
    w["gics"] = p.pivot(index="date", columns="symbol", values="gics")
    return w


def growth(w):
    """Total-return index P (1 on the first bar). A delisting return is applied the day AFTER the last bar,
    so a holding that spans the exit gets path-to-last-close x (1 + delisting return), then sits in cash."""
    m = (1 + w["r"]).fillna(1.0)
    d = w["delist_r"].shift(1)  # move to the day after the last bar
    m = m * (1 + d.fillna(0.0))
    return m.cumprod()


def intraday(w):
    """C/O on each day (raw prices, same share basis within a day). 1 where there was no bar."""
    f = w["c"] / w["o"]
    return f.where(np.isfinite(f) & (w["v"] > 0), np.nan)
