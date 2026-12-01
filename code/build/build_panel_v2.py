"""Panel v2 = v1 + point-in-time GICS sector + in-index flag + delisting return. Writes daily_v2.parquet."""
import sys
import numpy as np
import pandas as pd

D = sys.argv[1]
p = pd.read_parquet(f"{D}/panel/daily_v1.parquet")
sec = pd.read_csv(f"{D}/sector_snapshots_by_entity.csv", parse_dates=["snap"]).sort_values("snap")
m = pd.read_csv(f"{D}/membership_windows_v3.csv", parse_dates=["min", "max"])
m["min"] = m["min"].astype("datetime64[ns]"); m["max"] = m["max"].astype("datetime64[ns]")
dl = pd.read_csv(f"{D}/panel/delisting_returns.csv", parse_dates=["last_date"]); dl["last_date"] = dl.last_date.astype("datetime64[ns]")
ETF = {"SPY", "RSP", "SMH", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"}

p["date"] = p.date.astype("datetime64[ns]"); sec["snap"] = sec.snap.astype("datetime64[ns]")
p = p.sort_values(["date", "symbol"])
p = pd.merge_asof(p, sec.rename(columns={"snap": "date", "entity": "symbol"}), on="date", by="symbol", direction="backward")
# names added after the last quarterly snapshot: their sector as of their first snapshot (today's table)
first = sec.groupby("entity").gics.first()
miss = p.gics.isna() & ~p.symbol.isin(ETF)
p.loc[miss, "gics"] = p.loc[miss, "symbol"].map(first)        # before an entity's first snapshot: its first known sector
p["sector_source"] = np.where(miss & p.gics.notna(), "backfilled_first_snapshot", np.where(p.gics.notna(), "point_in_time", "none"))
# in the S&P 500 that day (spell min..max, by entity)
p["in_index"] = False
for r in m.itertuples():
    if r.entity in ETF: continue
    i = (p.symbol == r.entity) & (p.date >= r.min) & (p.date <= r.max)
    p.loc[i, "in_index"] = True
# delisting return sits on the entity's last bar, applied AFTER that day's close
p = p.merge(dl[["entity", "last_date", "delist_r", "basis"]].rename(columns={"entity": "symbol", "last_date": "date", "basis": "delist_basis"}),
            on=["symbol", "date"], how="left")
p = p.sort_values(["symbol", "date"]).reset_index(drop=True)
p.to_parquet(f"{D}/panel/daily_v2.parquet", index=False)

# --- checks
print(p.shape, p.symbol.nunique())
print("in-index names per day: min", p[p.in_index].groupby("date").size().min(), "max", p[p.in_index].groupby("date").size().max())
nos = p[p.in_index & p.gics.isna()]
print("in-index rows with no sector:", len(nos), sorted(nos.symbol.unique())[:30])
print(p[p.in_index].groupby("date").gics.nunique().value_counts().to_dict())
print("sector source:", p[p.in_index].sector_source.value_counts().to_dict())
print("delisting returns attached:", int(p.delist_r.notna().sum()), "of", len(dl))
print(p[p.delist_r.notna() & (p.delist_r.abs() > 0.03)][["symbol", "date", "delist_r", "delist_basis"]].to_string(index=False))
day = p[p.in_index].groupby("date").size()
print("days with <495 or >510 names:", day[(day < 495) | (day > 510)].to_string()[:1500])
