"""Total-return series built from raw prices + corporate actions (Alpaca's own adjusted feed misses some splits)."""
import numpy as np
import pandas as pd


def split_multipliers(ca_dir, windows=None, life=None):
    """Share multiplier on each split ex-date: 4-for-1 -> 4.0, 1-for-8 -> 0.125."""
    parts = []
    for name in ["forward_splits", "reverse_splits"]:  # unit_splits are mergers (e.g. CYBR->PANW), not splits
        try:
            s = pd.read_parquet(f"{ca_dir}/{name}.parquet")
        except FileNotFoundError:
            continue
        parts.append(s[["symbol", "ex_date", "new_rate", "old_rate"]])
    s = pd.concat(parts)
    s["date"] = pd.to_datetime(s.ex_date)
    s["symbol"] = s.symbol.str.replace(".", "-", regex=False)
    s["mult"] = s.new_rate / s.old_rate
    if windows is not None:
        s = to_entity(s, windows, life)
    mult = s.groupby(["symbol", "date"]).mult.prod()
    man = _manual(ca_dir, "manual_splits.csv")  # hand-verified rows REPLACE Alpaca's for that symbol-day
    if man is not None:
        man = man.assign(mult=man.new_rate / man.old_rate).set_index(["symbol", "date"]).mult
        mult = pd.concat([mult.drop(man.index, errors="ignore"), man]).sort_index()
    return mult


def _manual(ca_dir, name):
    try:
        m = pd.read_csv(f"{ca_dir}/{name}")
    except FileNotFoundError:
        return None
    m["date"] = pd.to_datetime(m.ex_date)
    col = "symbol" if "symbol" in m else "source_symbol"
    m["symbol"] = m[col].str.replace(".", "-", regex=False)
    return m


def symbol_windows(ca_dir, entities, membership=None):
    """Which raw ticker meant which entity when. Alpaca files corporate actions under the ticker used on the
    ex-date, so BNY's dividends before 2026-05-21 sit under BK, and 'BNY' before that is an unrelated fund.
    Walks renames backwards from each entity's current ticker. Returns rows (ticker, entity, start, end)."""
    nc = pd.read_parquet(f"{ca_dir}/name_changes.parquet")
    try:  # renames missing from Alpaca's table (pre-2021), cut dates derived from its dividend rows
        man = pd.read_csv(f"{ca_dir}/manual_renames.csv").assign(old_cusip="manual", new_cusip="manual")
        nc = pd.concat([nc, man[["old_symbol", "new_symbol", "process_date", "old_cusip", "new_cusip"]]], ignore_index=True)
    except FileNotFoundError:
        pass
    if membership is not None:  # our own S&P links (DWDP->DD, KORS->CPRI...) that Alpaca has no rename row for
        lk = membership[membership.ticker != membership.entity]
        lk = lk.assign(process_date=(pd.to_datetime(lk["max"]) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d"))
        lk = lk.rename(columns={"ticker": "old_symbol", "entity": "new_symbol"})
        have = set(zip(nc.old_symbol, nc.new_symbol))
        lk = lk[[(a, b) not in have for a, b in zip(lk.old_symbol, lk.new_symbol)]]
        nc = pd.concat([nc, lk[["old_symbol", "new_symbol", "process_date"]].assign(old_cusip="member", new_cusip="member")], ignore_index=True)
    nc = nc[(nc.old_symbol != nc.new_symbol) & ~nc.old_symbol.str.endswith(".WI")].copy()
    nc["date"] = pd.to_datetime(nc.process_date)
    for c in ["old_symbol", "new_symbol"]:
        nc[c] = nc[c].str.replace(".", "-", regex=False)
    # A rename keeps the CUSIP (HCP->PEAK->DOC, ABC->COR, BK->BNY). A changed CUSIP is a merger into a ticker
    # that has its own history (CUK->CCL, WWE->TKO): following it would throw away CCL's own dividends.
    keep = nc.old_cusip == nc.new_cusip
    if membership is not None:  # links we built ourselves for the S&P history (e.g. WRK -> SW), trusted
        links = membership[membership.ticker != membership.entity]
        keep |= pd.Series(list(zip(nc.old_symbol, nc.new_symbol)), index=nc.index).isin(set(zip(links.ticker, links.entity)))
    nc = nc[keep]
    rows = []
    for ent in entities:
        tick, end = ent, pd.Timestamp.max
        for _ in range(10):  # rename chains are short; guard against loops
            prev = nc[(nc.new_symbol == tick) & (nc.date < end)].sort_values("date").tail(1)
            start = prev.date.iloc[0] if len(prev) else pd.Timestamp.min
            rows.append((tick, ent, start, end))
            if not len(prev):
                break
            tick, end = prev.old_symbol.iloc[0], start
    return pd.DataFrame(rows, columns=["ticker", "entity", "start", "end"])


def to_entity(ca, windows, life):
    """Re-key corporate-action rows (columns symbol, date) from raw ticker to entity, keeping only rows whose
    date falls inside that ticker's window AND inside the entity's own price history (drops reused-ticker events)."""
    x = ca.merge(windows, left_on="symbol", right_on="ticker")
    x = x[(x.date >= x.start) & (x.date < x.end)]
    x = x.merge(life, left_on="entity", right_index=True)
    x = x[(x.date >= x["life_first"]) & (x.date <= x["life_last"] + pd.Timedelta(days=5))]
    return x.drop(columns=["symbol", "ticker", "start", "end", "life_first", "life_last"]).rename(columns={"entity": "symbol"})


def cash_dividends(ca_dir, windows=None, life=None):
    d = pd.read_parquet(f"{ca_dir}/cash_dividends.parquet")
    d["date"] = pd.to_datetime(d.ex_date)
    d["symbol"] = d.symbol.str.replace(".", "-", regex=False)
    d["orig_tk"] = d.symbol
    if windows is not None:
        d = to_entity(d, windows, life)
    # one dividend listed under the old AND the new ticker of one company (LB + BBWI, 2021-06-03) must count once
    # ...and one dividend listed under the old AND the new CUSIP after a CUSIP change (FRT 2020-12-31, SLG 2020-21, LIN 2023-03-13)
    g = d.groupby(["symbol", "date", "rate"])
    d = d[~(d.duplicated(["symbol", "date", "rate"]) & ((g.orig_tk.transform("nunique") > 1) | (g.cusip.transform("nunique") > 1)))]
    div = d.groupby(["symbol", "date"]).rate.sum()
    man = _manual(ca_dir, "manual_dividends.csv")  # hand-verified rows missing from Alpaca (mostly specials); REPLACE that day
    if man is not None:
        man = man.set_index(["symbol", "date"]).rate
        div = pd.concat([div.drop(man.index, errors="ignore"), man]).sort_index()
    return div


def spinoff_value(bars, ca_dir):
    """Value of child shares handed out per parent share on the ex-date (child's close that day).
    NaN where the child's price isn't in `bars` -> fetch it, or fall back to Alpaca's adjusted return."""
    s = pd.read_parquet(f"{ca_dir}/spin_offs.parquet")
    s["date"] = pd.to_datetime(s.ex_date)
    s["symbol"] = s.source_symbol.str.replace(".", "-", regex=False)
    s = s.drop_duplicates(["symbol", "date", "new_symbol"])  # Alpaca lists some events twice (XRX 2026-02-09)
    man = _manual(ca_dir, "manual_spin_offs.csv")  # hand-verified rows REPLACE Alpaca's for that symbol-day
    if man is not None:
        s = pd.concat([s[~s.set_index(["symbol", "date"]).index.isin(man.set_index(["symbol", "date"]).index)], man], ignore_index=True)
    s["child"] = s.new_symbol.str.replace(".", "-", regex=False)
    close = bars.set_index(["symbol", "date"]).c
    s["child_close"] = close.reindex(pd.MultiIndex.from_frame(s[["child", "date"]])).to_numpy()
    if "child_close_override" in s:
        s["child_close"] = s.child_close.fillna(s.child_close_override)
    try:  # child closes fetched from Alpaca with asof=ex_date (handles reused tickers)
        k = pd.read_csv(f"{ca_dir}/spinoff_child_closes.csv")
        k["date"] = pd.to_datetime(k.ex_date); k["symbol"] = k.source_symbol.str.replace(".", "-", regex=False)
        k["child"] = k.child.str.replace(".", "-", regex=False)
        k = k.set_index(["symbol", "date", "child"]).child_close
        s["child_close"] = s.child_close.fillna(pd.Series(k.reindex(pd.MultiIndex.from_frame(s[["symbol", "date", "child"]])).to_numpy(), index=s.index))
    except FileNotFoundError:
        pass
    s["value"] = s.new_rate / s.source_rate * s.child_close
    return s.groupby(["symbol", "date"]).value.sum(min_count=1)


def total_returns(bars, ca_dir, prev_ok, membership=None):
    """bars: symbol,date,c (raw), sorted. prev_ok: bool Series, previous row is the previous trading day of the same life.
    r_tr = (c_t * split_mult_t + cash_dividend_t + spinoff_value_t) / c_{t-1} - 1, NaN where prev_ok is False."""
    key = pd.MultiIndex.from_frame(bars[["symbol", "date"]])
    life = bars.groupby("symbol").date.agg(["min", "max"]).rename(columns={"min": "life_first", "max": "life_last"})
    win = symbol_windows(ca_dir, life.index, membership)
    mult = split_multipliers(ca_dir, win, life).reindex(key).fillna(1.0).to_numpy()
    spins = spinoff_value(bars, ca_dir)
    spin = spins.reindex(key)
    is_spin = key.isin(spins.index)
    spin_missing = is_spin & spin.isna().to_numpy()
    div = cash_dividends(ca_dir, win, life).reindex(key).fillna(0.0).to_numpy() + spin.fillna(0.0).to_numpy()
    prev_c = bars.groupby("symbol").c.shift().to_numpy()
    r = (bars.c.to_numpy() * mult + div) / prev_c - 1
    return pd.DataFrame({"r_tr": np.where(prev_ok.to_numpy(), r, np.nan), "split_mult": mult, "dividend": div,
                         "spin_priced": is_spin & ~spin_missing, "spin_missing": spin_missing}, index=bars.index)


def spinoff_days(ca_dir):
    s = pd.read_parquet(f"{ca_dir}/spin_offs.parquet")
    s["date"] = pd.to_datetime(s.ex_date)
    s["symbol"] = s.source_symbol.str.replace(".", "-", regex=False)
    man = _manual(ca_dir, "manual_spin_offs.csv")
    keys = set(zip(s.symbol, s.date))
    return keys | (set(zip(man.symbol, man.date)) if man is not None else set())


def reconcile(df, ca_dir, big=0.30, tol=0.03):
    """Pick one daily return from our own (r_tr) and Alpaca's adjusted (r_alp); optional r_yah (Yahoo) breaks ties.
    Rules, in order:
      agree (within tol)                      -> own
      split we recorded, Alpaca's return huge  -> own
      spin-off day in Alpaca's table          -> Alpaca (it adjusts spin-offs, we don't)
      own looks like an unrecorded event      -> Alpaca  (|own| > big, |alp| smaller, no split recorded that day)
      Yahoo available and matches one side    -> that side
      otherwise                               -> NaN, flagged 'unresolved'
    """
    spins = spinoff_days(ca_dir)
    r_tr, r_alp = df.r_tr, df.r_alp
    r_yah = df.r_yah if "r_yah" in df else pd.Series(np.nan, index=df.index)
    is_spin = pd.Series([k in spins for k in zip(df.symbol, df.date)], index=df.index)
    agree = (r_tr - r_alp).abs() <= tol
    out = pd.Series(np.nan, index=df.index); why = pd.Series("", index=df.index, dtype=object)
    one_missing = r_alp.isna() & r_tr.notna()
    out[one_missing] = r_tr[one_missing]; why[one_missing] = "own_only"
    out[agree] = r_tr[agree]; why[agree] = "agree"
    try:  # periods where Alpaca's adjusted series carries dividends its own table lacks (ETFs, some pre-2018 renames)
        per = pd.read_csv(f"{ca_dir}/alpaca_dividend_periods.csv", parse_dates=["start", "end"])
        inper = pd.Series(False, index=df.index)
        for p_ in per.itertuples():
            inper |= (df.symbol == p_.symbol) & (df.date >= p_.start) & (df.date < p_.end)
        dfa = agree & inper & (df.dividend == 0) & ((r_alp - r_tr) > 0.0005)
        out[dfa] = r_alp[dfa]; why[dfa] = "dividend_from_alpaca"
    except FileNotFoundError:
        pass
    missing = df.get("spin_missing", pd.Series(False, index=df.index)).astype(bool)
    hole = agree & missing  # neither side counted the child shares -> both understate the return
    out[hole] = np.nan; why[hole] = "spin_needs_child_price"
    rest = r_tr.notna() & r_alp.notna() & ~agree
    c0 = rest & (df.split_mult != 1) & (r_tr.abs() < big) & (r_alp.abs() > big)  # split we recorded, Alpaca missed (CSX 2021)
    out[c0] = r_tr[c0]; why[c0] = "split_own"
    rest = rest & ~c0
    priced = df.get("spin_priced", pd.Series(False, index=df.index)).astype(bool)
    cp = r_tr.notna() & is_spin & priced
    out[cp] = r_tr[cp]; why[cp] = "spinoff_own_child_priced"
    rest = rest & ~cp
    c1 = rest & is_spin & (r_alp.abs() < big)
    out[c1] = r_alp[c1]; why[c1] = "spinoff_alpaca_provisional"  # Alpaca's spin adjustment is approximate (off 1-6 pts vs child-priced)
    c2 = rest & ~c1 & (r_tr.abs() > big) & (r_alp.abs() < r_tr.abs()) & (df.split_mult == 1)
    out[c2] = r_alp[c2]; why[c2] = "unrecorded_event_alpaca"
    rest2 = rest & ~c1 & ~c2
    y_own = rest2 & ((r_yah - r_tr).abs() <= 0.01); y_alp = rest2 & ~y_own & ((r_yah - r_alp).abs() <= 0.01)
    out[y_own] = r_tr[y_own]; why[y_own] = "yahoo_confirms_own"
    out[y_alp] = r_alp[y_alp]; why[y_alp] = "yahoo_confirms_alpaca"
    # no split/spin recorded and the raw price moved < 5%: nothing happened that day, so Alpaca's figure is its own artefact (WTW 2021-12-30)
    prev_c = df.groupby("symbol").c.shift()
    raw_ok = rest2 & ~y_own & ~y_alp & (df.split_mult == 1) & ~is_spin & ((df.c / prev_c - 1).abs() < 0.05)
    out[raw_ok] = r_tr[raw_ok]; why[raw_ok] = "raw_continuous_own"
    unres = rest2 & ~y_own & ~y_alp & ~raw_ok
    why[unres] = "unresolved"
    return out, why
