"""Point-in-time fundamental features from SEC filings (data/fundamentals/facts.parquet, built by build_fundamentals.py).

Rule: a reported number is usable from the trading day AFTER its filing date. For each period the value as first
reported is used (later restatements are ignored), and a value older than 450 days is treated as missing.
Flows (income, revenue, cash flow) use the latest fiscal year from a 10-K; the earnings change uses quarterly
(3-month) EPS against the same quarter a year earlier. Market value = raw close x shares outstanding, with the
share count carried forward through later splits (panel split_mult)."""
import numpy as np
import pandas as pd

FLOW = {"ni": ["NetIncomeLoss"], "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
        "RevenueFromContractWithCustomerIncludingAssessedTax"], "gp": ["GrossProfit"], "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "div": ["PaymentsOfDividends"], "bb": ["PaymentsForRepurchaseOfCommonStock"]}
STOCK = {"assets": ["Assets"], "liab": ["Liabilities"], "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
         "shares": ["EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"]}
STALE = 450


def _first_reported(f):
    """One value per (cik, end[, start]) = the earliest filing that reported it; tag priority breaks ties."""
    f = f.sort_values(["cik", "end", "start", "filed", "prio"])
    return f.drop_duplicates(["cik", "end", "start"], keep="first")


def _series(facts, tags, kind):
    f = facts[facts.tag.isin(tags)].copy()
    f["prio"] = f.tag.map({t: i for i, t in enumerate(tags)})
    if kind == "annual":
        f = f[f.start.notna() & ((f.end - f.start).dt.days.between(350, 380)) & f.form.isin(["10-K", "10-K/A", "20-F", "40-F", "10-KT"])]
    elif kind == "quarter":
        f = f[f.start.notna() & ((f.end - f.start).dt.days.between(80, 100))]
    else:  # instant
        f = f[f.start.isna()]
    f = _first_reported(f)
    return f[["cik", "end", "filed", "val"]]


def _asof(ev, cmap, dates, syms, avail_lag=1):
    """Events (cik, end, filed, val) -> wide date x symbol: at each date the value with the latest period end among
    events filed at least avail_lag days before; missing if that filing is older than STALE days."""
    ev = ev.assign(avail=ev.filed + pd.Timedelta(days=avail_lag)).sort_values(["avail", "end"])
    # running 'latest period known so far' per cik: keep events that advance the period end
    ev["mx"] = ev.groupby("cik").end.cummax()
    ev = ev[ev.end >= ev.mx]
    out = {}
    d = pd.DataFrame({"date": dates})
    for sym, ciks in cmap.groupby("symbol").cik:
        if sym not in syms:
            continue
        e = ev[ev.cik.isin(ciks)].sort_values("avail")
        if e.empty:
            continue
        e = e.assign(mx=e.end.cummax()); e = e[e.end >= e.mx]
        m = pd.merge_asof(d, e[["avail", "val", "end"]].rename(columns={"avail": "date"}), on="date", direction="backward")
        v = m.val.where((m.date - m.end).dt.days <= STALE + 120)
        out[sym] = v.to_numpy()
    return pd.DataFrame(out, index=dates).reindex(columns=syms)


def _prev_year(ev):
    """For each event, the same item one year earlier (period end 330-400 days before), as first reported."""
    e = ev.sort_values(["cik", "end"])
    m = pd.merge_asof(e.assign(key=e.end - pd.Timedelta(days=365)).sort_values("key"),
                      e[["cik", "end", "val"]].rename(columns={"end": "pend", "val": "pval"}).sort_values("pend"),
                      left_on="key", right_on="pend", by="cik", direction="nearest", tolerance=pd.Timedelta(days=35))
    return m


def build(facts, cmap, panel_path, dates, syms):
    """Raw (unranked) fundamental features, date x symbol, all known at the close of each date."""
    facts = facts[facts.unit.isin(["USD", "USD/shares", "shares"])]
    A = {k: _asof(_series(facts, t, "annual"), cmap, dates, syms) for k, t in FLOW.items()}
    S = {k: _asof(_series(facts, t, "instant"), cmap, dates, syms) for k, t in STOCK.items() if k != "shares"}
    # share count carried through later splits: shares_t = shares_filed x product of split_mult after the filing
    p = pd.read_parquet(panel_path, columns=["symbol", "date", "c", "split_mult"])
    p["date"] = pd.to_datetime(p.date).astype("datetime64[ns]")
    c = p.pivot(index="date", columns="symbol", values="c").reindex(index=dates, columns=syms)
    lsm = np.log(p.pivot(index="date", columns="symbol", values="split_mult").reindex(index=dates, columns=syms).fillna(1.0)).cumsum()
    sh_ev = _series(facts, STOCK["shares"], "instant")
    sh_ev = sh_ev[sh_ev.val > 0]
    sh = _asof(sh_ev, cmap, dates, syms)
    # split factor between the share-count filing and today: exp(lsm_t - lsm_at_avail); approximate with the as-of filing date
    av = _asof(sh_ev.assign(val=sh_ev.filed.astype("int64").astype(float)), cmap, dates, syms)          # filing date as a number
    lsm_at = pd.DataFrame(index=dates, columns=syms, dtype=float)
    for s in syms:
        if s in av and av[s].notna().any():
            idx = dates.searchsorted(pd.to_datetime(av[s].dropna().astype("int64")), side="right") - 1
            v = np.full(len(dates), np.nan); v[av[s].notna().to_numpy()] = lsm[s].to_numpy()[np.clip(idx, 0, len(dates) - 1)]
            lsm_at[s] = v
    mcap = c * sh * np.exp(lsm - lsm_at)
    mcap = mcap.where(mcap > 0)
    f = {}
    f["earnings_yield"] = A["ni"] / mcap
    f["book_to_price"] = S["equity"] / mcap
    f["sales_to_price"] = A["rev"] / mcap
    f["cashflow_yield"] = A["cfo"] / mcap
    f["payout_yield"] = (A["div"].fillna(0) + A["bb"].fillna(0)).where(A["div"].notna() | A["bb"].notna()) / mcap
    f["gross_profitability"] = A["gp"] / S["assets"]
    f["roe"] = A["ni"] / S["equity"].where(S["equity"] > 0)
    f["accruals"] = (A["ni"] - A["cfo"]) / S["assets"]
    f["leverage"] = S["liab"] / S["assets"]
    f["log_mcap"] = np.log(mcap)
    # asset growth and quarterly earnings change need the value one year earlier
    a_ev = _series(facts, STOCK["assets"], "instant"); ag = _prev_year(a_ev); ag["val"] = ag.val / ag.pval - 1
    f["asset_growth"] = _asof(ag.dropna(subset=["val"])[["cik", "end", "filed", "val"]], cmap, dates, syms)
    q = _series(facts[facts.unit == "USD/shares"], ["EarningsPerShareDiluted"], "quarter"); qd = _prev_year(q); qd["val"] = qd.val - qd.pval
    eps_chg = _asof(qd.dropna(subset=["val"])[["cik", "end", "filed", "val"]], cmap, dates, syms)
    split_since = np.exp(lsm - lsm_at)                      # EPS is per old share: scale price back to the filing's share basis
    f["eps_change_to_price"] = eps_chg / (c * split_since)
    # days since the latest quarterly or annual report (post-earnings drift timing)
    fl = facts[facts.form.isin(["10-Q", "10-K", "10-Q/A", "10-K/A"])][["cik", "filed"]].drop_duplicates()
    fl = fl.assign(end=fl.filed, val=fl.filed.astype("int64").astype(float))
    last = _asof(fl, cmap, dates, syms, avail_lag=1)
    f["days_since_report"] = (np.asarray(dates.astype("int64"))[:, None] - last) / 86400e9
    return {k: v.replace([np.inf, -np.inf], np.nan) for k, v in f.items()}
