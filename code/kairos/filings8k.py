"""Round-2 idea r4 (replaces Alpaca news, which has no history before 2026-04): official company news from 8-K filings.

Item groups (SEC Form 8-K item numbers). Every filing is dated like the earnings reaction day (kairos.earnings): the
filing day if accepted before 09:30, else the next trading day, so it is known by that day's close."""
import numpy as np
import pandas as pd

GROUPS = {"k8_mgmt": {"5.02"},                                   # officer / director departure or appointment
          "k8_deal": {"1.01", "2.01"},                           # material agreement; completed acquisition or sale
          "k8_bad": {"1.02", "2.05", "2.06", "3.01", "4.02"},    # agreement ended, restructuring, impairment, delisting notice, restatement
          "k8_other": {"7.01", "8.01"}}                          # Reg FD release, other events


def filings(sub):
    """One submissions JSON block -> rows (accepted, items set) for original 8-Ks."""
    d = pd.DataFrame({k: sub.get(k, []) for k in ("form", "items", "acceptanceDateTime")})
    d = d[d.form == "8-K"]
    return pd.DataFrame({"accepted": pd.to_datetime(d.acceptanceDateTime.str.slice(0, 19), errors="coerce"),
                         "items": d["items"].fillna("").map(lambda s: {i.strip() for i in s.split(",") if i.strip()})}).dropna()


def features(ev, dates, syms):
    """ev: {symbol: DataFrame(pos, items)}. Raw features: per group, number of filings in the last 60 trading days;
    k8_count_rel: all 8-Ks except earnings-only ones in the last 20 days vs the stock's own 250-day rate."""
    n = len(dates)
    cnt = {k: pd.DataFrame(0.0, index=dates, columns=syms) for k in list(GROUPS) + ["all"]}
    for s, e in ev.items():
        if s not in syms or e.empty:
            continue
        for k, its in list(GROUPS.items()) + [("all", None)]:
            m = e["items"].map(lambda x: bool(x - {"2.02", "9.01"}) if its is None else bool(x & its))
            pos = e.pos[m].to_numpy(); pos = pos[pos < n]
            a = np.zeros(n); np.add.at(a, pos, 1.0); cnt[k][s] = a
    f = {k: cnt[k].rolling(60, min_periods=1).sum() for k in GROUPS}
    f["k8_count_rel"] = cnt["all"].rolling(20, min_periods=1).sum() / (cnt["all"].rolling(250, min_periods=120).sum() * 20 / 250 + 0.5)
    return f
