"""Rebalance every h days (style A), long-only top N, equal weight, sector cap, costs on turnover."""
import math
import numpy as np
import pandas as pd


def pick(score_row, tradable_row, sector_row, n, cap):
    s = score_row[tradable_row & score_row.notna()].sort_values(ascending=False)
    if n is None:
        return list(s.index)
    per = math.ceil(cap * n) if cap else n
    out, count = [], {}
    for sym in s.index:
        sec = sector_row.get(sym)
        if count.get(sec, 0) >= per:
            continue
        out.append(sym); count[sec] = count.get(sec, 0) + 1
        if len(out) == n:
            break
    return out


def run(score, fwd, tradable, gics, dates, n, cost_bps, cap=0.25):
    """dates: rebalance dates (every h-th trading day). fwd: open(t+1)->open(t+1+h) return.
    Returns a DataFrame: one row per rebalance with gross, cost, net, holdings count, turnover."""
    rows, held = [], set()
    for t in dates:
        names = pick(score.loc[t], tradable.loc[t], gics.loc[t], n, cap)
        if not names:
            continue
        new = set(names)
        k = len(names)
        # one-way turnover with equal weights; drift ignored (small at these horizons)
        turn = 1.0 if not held else len(new - held) / k
        gross = fwd.loc[t, names].fillna(0.0).mean()
        cost = 2 * turn * cost_bps / 1e4  # buy the new names and sell the dropped ones
        rows.append(dict(date=t, n=k, turnover=turn, gross=gross, cost=cost, net=gross - cost))
        held = new
    return pd.DataFrame(rows).set_index("date")
