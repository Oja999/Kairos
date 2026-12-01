"""Spec section 7 metrics, in its order of importance."""
import numpy as np
import pandas as pd


def summary(net, bench, h, n_boot=2000, seed=0):
    """net, bench: per-period returns on the same rebalance dates (h trading days each)."""
    k = 252 / h
    years = len(net) / k
    cagr = (1 + net).prod() ** (1 / years) - 1
    cagr_b = (1 + bench).prod() ** (1 / years) - 1
    ex = net - bench
    rng = np.random.default_rng(seed)
    block = max(1, int(round(63 / h)))  # ~3-month blocks keep autocorrelation
    nb = int(np.ceil(len(ex) / block))
    starts = rng.integers(0, len(ex) - block + 1, size=(n_boot, nb))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :len(ex)]
    exb = ex.to_numpy()[idx]
    nb_ = net.to_numpy()[idx]; bb_ = bench.to_numpy()[idx]
    boot = (1 + nb_).prod(1) ** (1 / years) - (1 + bb_).prod(1) ** (1 / years)
    curve = (1 + net).cumprod()
    mdd = (curve / curve.cummax() - 1).min()
    down = net[net < 0]
    return dict(
        cagr=cagr, cagr_spy=cagr_b, excess_cagr=cagr - cagr_b,
        excess_lo=np.percentile(boot, 5), excess_hi=np.percentile(boot, 95),
        sharpe=net.mean() / net.std() * np.sqrt(k),
        sortino=net.mean() / np.sqrt((down ** 2).sum() / len(net)) * np.sqrt(k) if len(down) else np.nan,
        max_dd=mdd, calmar=cagr / abs(mdd) if mdd < 0 else np.nan,
        hit_vs_spy=(ex > 0).mean(), periods=len(net), years=years)


def rank_quality(score, target, mask, dates):
    """Spearman rank correlation per date, and top-decile minus bottom-decile target, on non-overlapping dates."""
    ics, spreads = [], []
    for t in dates:
        s = score.loc[t][mask.loc[t]]; y = target.loc[t][mask.loc[t]]
        ok = s.notna() & y.notna()
        if ok.sum() < 50:
            continue
        s, y = s[ok], y[ok]
        ics.append(s.rank().corr(y.rank()))
        q = s.rank(pct=True)
        spreads.append(y[q > 0.9].mean() - y[q <= 0.1].mean())
    ics, spreads = np.array(ics), np.array(spreads)
    return dict(ic_mean=ics.mean(), ic_t=ics.mean() / ics.std() * np.sqrt(len(ics)), ic_pos=(ics > 0).mean(),
                spread_mean=spreads.mean(), n_dates=len(ics))
