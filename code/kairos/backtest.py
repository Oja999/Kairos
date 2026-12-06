"""Rebalance every h days (style A), long-only top N, equal weight, sector cap, costs on turnover."""
import math
import numpy as np
import pandas as pd


def pick(score_row, tradable_row, sector_row, n, cap, held=None, buffer=None, company=None):
    """Top n by score under a sector cap. buffer: a held name still ranked within the top `buffer` is kept first
    (fewer trades for names that only slipped a little). company: symbol -> company id (paper trading, 2026-12-06): at most
    one share class per company, the higher-ranked one (GOOGL and GOOG are one company)."""
    s = score_row[tradable_row & score_row.notna()].sort_values(ascending=False)
    if n is None:
        return list(s.index)
    order = list(s.index)
    if held and buffer:
        keep = [x for x in order[:buffer] if x in held]
        order = keep + [x for x in order if x not in set(keep)]
    per = math.ceil(cap * n) if cap else n
    out, count, seen = [], {}, set()
    for sym in order:
        sec = sector_row.get(sym)
        if count.get(sec, 0) >= per:
            continue
        if company is not None:
            co = company.get(sym, sym)
            if co in seen:
                continue
            seen.add(co)
        out.append(sym); count[sec] = count.get(sec, 0) + 1
        if len(out) == n:
            break
    return out


def run(score, fwd, tradable, gics, dates, n, cost_bps, cap=0.25, buffer=None):
    """dates: rebalance dates (every h-th trading day). fwd: open(t+1)->open(t+1+h) return.
    Returns a DataFrame: one row per rebalance with gross, cost, net, holdings count, turnover."""
    rows, held = [], set()
    for t in dates:
        names = pick(score.loc[t], tradable.loc[t], gics.loc[t], n, cap, held, buffer)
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


def run_stagger(score, P, tradable, gics, days, h, n, cost_bps, cap=0.25, bench="SPY"):
    """Staggered portfolio: h equal sleeves, sleeve k rebalances on days[k::h] and holds its top n (equal weight).
    Combined return per window between consecutive days[0::h] = mean of the sleeves' returns over that window.
    Trades are assumed at the close one day after the signal (conservative vs the open-based run());
    returns from the total-return index P, so dividends, splits and delistings are included. Costs as in run()."""
    pos = {d: i for i, d in enumerate(P.index)}; Pv = P.to_numpy(); col = {c: j for j, c in enumerate(P.columns)}
    sleeves = []
    for k in range(h):
        held, lst = set(), []
        for t in days[k::h]:
            names = pick(score.loc[t], tradable.loc[t], gics.loc[t], n, cap)
            if not names:
                continue
            new = set(names); turn = 1.0 if not held else len(new - held) / len(names)
            lst.append((pos[t] + 1, [col[x] for x in names], turn)); held = new
        sleeves.append(lst)
    grid = [pos[t] + 1 for t in days[0::h]]
    grid = [g for g in grid if g < len(P.index)]
    rows = []
    for a, b in zip(grid[:-1], grid[1:]):
        if any(not [e for e in lst if e[0] <= a] for lst in sleeves):
            continue                       # measure only windows where every sleeve is already invested (fair vs the benchmark)
        rets = []
        for lst in sleeves:
            g, x = 1.0, a
            hold = [e for e in lst if e[0] <= a][-1][1]
            for st, names, turn in [e for e in lst if a < e[0] <= b]:
                if hold is not None:
                    g *= np.nanmean(Pv[st, hold] / Pv[x, hold])
                g *= 1 - 2 * turn * cost_bps / 1e4; hold, x = names, st
            if hold is None:
                continue
            g *= np.nanmean(Pv[b, hold] / Pv[x, hold]); rets.append(g - 1)
        if rets:
            rows.append(dict(date=P.index[a], net=float(np.mean(rets)), bench=Pv[b, col[bench]] / Pv[a, col[bench]] - 1, sleeves=len(rets)))
    return pd.DataFrame(rows).set_index("date")
