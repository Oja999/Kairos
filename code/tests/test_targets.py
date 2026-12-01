import numpy as np, pandas as pd, sys
sys.path.insert(0, "/home/claude/kairos/src")
from kairos import panel, targets, backtest

def toy():
    d = pd.bdate_range("2020-01-01", periods=6)
    # A: opens/closes known; B: delisted after day 3 with -100%
    o = pd.DataFrame({"A": [10, 11, 12, 13, 14, 15], "B": [20, 20, 20, np.nan, np.nan, np.nan]}, index=d, dtype=float)
    c = pd.DataFrame({"A": [10.5, 11.5, 12.5, 13.5, 14.5, 15.5], "B": [20, 20, 20, np.nan, np.nan, np.nan]}, index=d, dtype=float)
    r = c / c.shift() - 1
    v = o.notna().astype(float)
    dl = pd.DataFrame(np.nan, index=d, columns=["A", "B"]); dl.iloc[2, 1] = -1.0
    return dict(o=o, c=c, v=v, r=r, delist_r=dl)

def test_open_to_open_matches_prices():
    w = toy(); P = panel.growth(w); ID = panel.intraday(w)
    f = targets.fwd_open_to_open(P, ID, 2)
    # signal day 0 -> buy open day1 (11) -> sell open day3 (13): +18.18%
    assert abs(f.iloc[0]["A"] - (13 / 11 - 1)) < 1e-12

def test_delisting_wipes_out_holding():
    w = toy(); P = panel.growth(w); ID = panel.intraday(w)
    f = targets.fwd_open_to_open(P, ID, 2)
    assert abs(f.iloc[0]["B"] - (-1.0)) < 1e-12   # bought day1 open, last bar day2, -100% after
    assert np.isnan(f.iloc[2]["B"])                 # no bar on day3 -> can't enter

def test_sector_cap():
    s = pd.Series({"a": 5, "b": 4, "c": 3, "d": 2}); t = pd.Series(True, index=s.index)
    g = pd.Series({"a": "X", "b": "X", "c": "X", "d": "Y"})
    assert backtest.pick(s, t, g, 4, 0.5) == ["a", "b", "d"]

for f in [test_open_to_open_matches_prices, test_delisting_wipes_out_holding, test_sector_cap]:
    f(); print("ok", f.__name__)
