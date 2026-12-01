"""Point-in-time GICS sector per entity per day, from quarterly Wikipedia snapshots of the S&P 500 constituents table."""
import sys
import pandas as pd

D = sys.argv[1]
g = pd.read_csv(f"{D}/gics_history_wikipedia.csv", parse_dates=["snap"])
cur = pd.read_csv(f"{D}/wikipedia_sp500_current_2026-11-29.csv")  # today's table: covers names added after the last quarterly snapshot
g = pd.concat([g, pd.DataFrame({"snap": pd.Timestamp("2026-11-29"), "ticker": cur.Symbol.str.replace(".", "-", regex=False), "gics": cur["GICS Sector"]})])
g["gics"] = g.gics.replace({"Telecommunication Services": "Communication Services", "Telecommunications Services": "Communication Services",
                            "Communications Services": "Communication Services"})
m = pd.read_csv(f"{D}/membership_windows_v3.csv", parse_dates=["min", "max"])
# ticker on snapshot date -> entity: the membership spell of that ticker covering the date (pad 100 days: Wikipedia edits lag)
ALIAS = {"DPS": "KDP", "LUK": "JEF", "WYN": "WYND", "HCN": "WELL", "PCLN": "BKNG", "CBG": "CBRE", "COH": "TPR", "DLPH": "APTV",
         "TSO": "ANDV", "BHI": "BHGE", "YHOO": "AABA", "AA": "ARNC", "TYC": "JCI", "MHFI": "SPGI", "ACE": "CB", "KORS": "CPRI", "Q": "IQV", "UA-C": "UA"}
g["ticker"] = g.ticker.where(~(g.ticker.isin(ALIAS) & (g.snap < "2026-01-01")) | (g.ticker == "Q") & (g.snap > "2025-01-01"), g.ticker.map(ALIAS))
x = g.merge(m[["ticker", "entity", "min", "max"]], on="ticker", how="left")
ok = (x.snap >= x["min"] - pd.Timedelta(days=100)) & (x.snap <= x["max"] + pd.Timedelta(days=100))
hit = x[ok].drop_duplicates(["snap", "ticker"])
miss = g[~g.set_index(["snap", "ticker"]).index.isin(hit.set_index(["snap", "ticker"]).index)]
print("snapshot rows", len(g), "mapped", len(hit), "unmapped", len(miss))
print("unmapped tickers:", miss.groupby("ticker").snap.agg(["min", "max", "size"]).sort_values("size", ascending=False).head(40).to_string())
sec = hit[["snap", "entity", "gics"]].drop_duplicates(["snap", "entity"]).sort_values(["entity", "snap"])
sec.to_csv(f"{D}/sector_snapshots_by_entity.csv", index=False)
# changes of sector per entity (reclassifications) - sanity
ch = sec.groupby("entity").gics.nunique(); print("entities with >1 sector over time:", int((ch > 1).sum()))
print(sec[sec.entity.isin(ch[ch > 1].index)].groupby("entity").apply(lambda d: " -> ".join(d.drop_duplicates("gics").apply(lambda r: f"{r.gics}@{r.snap.date()}", axis=1))).head(60).to_string())
