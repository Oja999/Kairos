"""usage: build_8k.py ROOT CODE [PANEL_REL]
8-K filing features from the submissions JSON already cached by build_earnings.py (data/earnings/raw) ->
data/filings8k/features.parquet (date, symbol, k8_*)."""
import json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT, CODE = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[3] if len(sys.argv) > 3 else "data/panel/daily_v4.parquet")
from kairos import filings8k as k8, panel

raw = ROOT / "data" / "earnings" / "raw"; out = ROOT / "data" / "filings8k"; out.mkdir(parents=True, exist_ok=True)
w = panel.wide(panel.load(PANEL)); D = w["c"].index; syms = list(w["c"].columns)
cmap = pd.read_csv(ROOT / "data" / "fundamentals" / "cik_map.csv")
per_cik = {}
for cik in cmap.cik.unique():
    f = raw / f"CIK{cik:010d}.json"
    if not f.exists():
        continue
    j = json.loads(f.read_text())
    blocks = [j["filings"]["recent"]] + [json.loads((raw / x["name"]).read_text()) for x in j["filings"].get("files", []) if (raw / x["name"]).exists()]
    per_cik[cik] = pd.concat([k8.filings(b) for b in blocks])


def pos_of(acc):
    day = acc.dt.normalize(); pre = ((acc - day) < pd.Timedelta(hours=9, minutes=30)).to_numpy()
    i = D.searchsorted(day.values, side="left")
    same = pre & (i < len(D)) & (D[np.minimum(i, len(D) - 1)] == day.values)
    return np.where(same, i, D.searchsorted(day.values, side="right"))


ev = {}
for s, ciks in cmap.groupby("symbol").cik:
    e = pd.concat([per_cik[c] for c in ciks if c in per_cik] or [pd.DataFrame(columns=["accepted", "items"])])
    e = e[e.accepted >= "2015-01-01"]
    ev[s] = pd.DataFrame({"pos": pos_of(e.accepted) if len(e) else [], "items": e["items"].to_numpy()})
F = k8.features(ev, D, syms)
long = pd.concat({k: x.stack(future_stack=True) for k, x in F.items()}, axis=1); long.index.names = ["date", "symbol"]
long.reset_index().to_parquet(out / "features.parquet")
m = w["in_index"].stack().reindex(long.index).fillna(False).astype(bool)
print("8-K filings:", sum(len(e) for e in ev.values()), "| mean over in-index days:", {k: round(float(long.loc[m, k].mean()), 3) for k in long.columns}, flush=True)
