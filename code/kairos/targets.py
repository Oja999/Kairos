"""Forward returns, traded the way the backtest trades: signal at close t, buy at the open of t+1,
sell at the open of t+1+h. Open-to-open over h days = ID(t+1) * P(t+1+h)/P(t+1) / ID(t+1+h),
where P is the total-return index and ID = close/open of that day."""
import numpy as np
import pandas as pd


def fwd_open_to_open(P, ID, h):
    id_in = ID.shift(-1)                       # day t+1: must have traded, or we can't enter
    id_out = ID.shift(-(1 + h)).fillna(1.0)    # no bar on exit day (delisted) -> already in cash
    g = P.shift(-(1 + h)) / P.shift(-1)
    return (id_in * g / id_out - 1).where(id_in.notna())


def sector_mean(x, gics, mask):
    """Equal-weighted mean of x over in-index stocks of the same sector, per day (broadcast back)."""
    x = x.where(mask)
    long = x.stack().rename("x").to_frame().join(gics.stack().rename("s"), how="inner")
    m = long.groupby([long.index.get_level_values(0), "s"]).x.transform("mean")
    return m.unstack().reindex(index=x.index, columns=x.columns)


def sector_relative(fwd, gics, mask):
    return fwd - sector_mean(fwd, gics, mask)
