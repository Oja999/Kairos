"""Round-2 portfolio ideas: change how the ranking becomes holdings, not the ranking itself (TOOLKIT_SPEC amendment 4).

r9 tilted index: hold every in-index stock at its market-cap weight times a tilt that runs linearly from 0 (worst rank)
   to 2 (best rank); settings fixed before any result. Approximates SPY when the ranking is ignored.
r11 exits: the base top-20 portfolio, but each position can leave early by a stop; the money waits in cash until the
   next rebalance. Gaps are honoured (a stop below the open fills at the open); if stop and target are both touched on
   the same day, the stop counts. Stop distance 2 x ATR(14) at entry; target 1.2 x the stop distance (old Argos design)."""
import numpy as np
import pandas as pd

from kairos.backtest import pick


def run_tilt(score, fwd, tradable, mcap, dates, cost_bps):
    """Per rebalance date t: weights over tradable names with known market cap; return over fwd (open t+1 -> t+1+h)."""
    rows, w_old = [], None
    for t in dates:
        ok = tradable.loc[t] & mcap.loc[t].notna() & fwd.loc[t].notna()
        s = score.loc[t][ok]; m = mcap.loc[t][ok]
        r = s.rank(pct=True).fillna(0.5)                      # unscored names stay at cap weight
        w = m * (2 * r).where(s.notna(), 1.0); w = w / w.sum()
        cap_w = m / m.sum()
        turn = 1.0 if w_old is None else float(w.sub(w_old, fill_value=0).abs().sum()) / 2
        gross = float((w * fwd.loc[t, w.index]).sum())
        rows.append(dict(date=t, gross=gross, cap_only=float((cap_w * fwd.loc[t, w.index]).sum()),
                         cost=2 * turn * cost_bps / 1e4, turnover=turn))
        w_old = w
    d = pd.DataFrame(rows).set_index("date"); d["net"] = d.gross - d.cost
    return d


def run_exits(score, tradable, gics, dates, h, n, cost_bps, cap, O, H, L, C, atr, rule):
    """rule: 'time' | 'atr_stop' | 'atr_target' | 'trailing'. O/H/L/C adjusted daily prices (date x symbol).
    Entry at the open the day after the signal, exit at the open h days later (as fwd_open_to_open) unless stopped."""
    idx = {d: i for i, d in enumerate(O.index)}; Ov, Hv, Lv, Cv, Av = (x.to_numpy() for x in (O, H, L, C, atr))
    col = {c: j for j, c in enumerate(O.columns)}
    rows, held = [], set()
    for t in dates:
        names = pick(score.loc[t], tradable.loc[t], gics.loc[t], n, cap, None, None)
        if not names:
            continue
        a = idx[t] + 1; b = a + h
        if b >= len(O.index):
            break
        rets, n_stop = [], 0
        for s in names:
            j = col[s]; e = Ov[a, j]; k = 2 * Av[idx[t], j]
            if not (e > 0) or not (k > 0):
                rets.append(np.nan); continue
            stop, tgt, hi, out = e - k, e + 1.2 * k, e, None
            for i in range(a, b):
                if rule == "trailing":
                    stop = max(stop, hi - k)
                if rule != "time" and Lv[i, j] <= stop:
                    out = min(Ov[i, j], stop) if i > a else min(e, stop); break
                if rule == "atr_target" and Hv[i, j] >= tgt:
                    out = max(Ov[i, j], tgt) if i > a else tgt; break
                hi = max(hi, Hv[i, j])
            rets.append((out if out is not None else Ov[b, j]) / e - 1); n_stop += out is not None
        new = set(names); turn = 1.0 if not held else len(new - held) / len(names)
        # an early exit is an extra sell now and, if the name is picked again, an extra buy at the next rebalance
        cost = 2 * (turn + n_stop / len(names)) * cost_bps / 1e4
        g = float(np.nanmean(rets))
        rows.append(dict(date=t, gross=g, cost=cost, net=g - cost, stopped=n_stop / len(names)))
        held = new
    return pd.DataFrame(rows).set_index("date")
