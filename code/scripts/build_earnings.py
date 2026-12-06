"""usage: build_earnings.py ROOT CODE [PANEL_REL]
Earnings announcement dates (8-K item 2.02) for every mapped SEC id from data.sec.gov submissions (cached in
data/earnings/raw), then data/earnings/features.parquet (date, symbol, earn_*) and data/earnings/regime.parquet (fomc)."""
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
import requests

ROOT, CODE = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[3] if len(sys.argv) > 3 else "data/panel/daily_v4.parquet")
from kairos import earnings, panel

UA = {"User-Agent": "kairos-research/0.1 (personal research)", "Accept-Encoding": "gzip, deflate"}
out = ROOT / "data" / "earnings"; raw = out / "raw"; raw.mkdir(parents=True, exist_ok=True)


def get(name):
    f = raw / name
    if f.exists():
        return json.loads(f.read_text())
    for k in range(5):
        r = requests.get("https://data.sec.gov/submissions/" + name, headers=UA, timeout=60)
        if r.status_code == 200:
            f.write_text(r.text); time.sleep(0.15); return r.json()
        if r.status_code == 404:
            return None
        time.sleep(5 * (k + 1))
    raise RuntimeError(f"{name}: {r.status_code}")


cmap = pd.read_csv(ROOT / "data" / "fundamentals" / "cik_map.csv")
acc = {}
for i, cik in enumerate(sorted(cmap.cik.unique())):
    j = get(f"CIK{cik:010d}.json")
    if j is None:
        continue
    blocks = [j["filings"]["recent"]] + [get(x["name"]) for x in j["filings"].get("files", [])]
    acc[cik] = pd.concat([earnings.announcements(b) for b in blocks if b])
    if i % 100 == 0:
        print("submissions", i, flush=True)

w = panel.wide(panel.load(PANEL)); P = panel.growth(w); D = P.index
ev = {}
for s, ciks in cmap.groupby("symbol").cik:
    a = pd.concat([acc[c] for c in ciks if c in acc] or [pd.Series(dtype="datetime64[ns]")])
    ev[s] = earnings.reaction_days(a[a >= "2015-01-01"], D) if len(a) else np.array([], int)
pd.DataFrame([(s, str(D[i].date())) for s, ix in ev.items() for i in ix], columns=["symbol", "reaction_day"]).to_csv(out / "reaction_days.csv", index=False)
F = earnings.features(ev, P, w["v"], w["gics"], w["in_index"])
long = pd.concat({k: x.stack(future_stack=True) for k, x in F.items()}, axis=1); long.index.names = ["date", "symbol"]
long.reset_index().to_parquet(out / "features.parquet")
pd.DataFrame({"fomc_days_to": earnings.fomc_days_to(D)}).to_parquet(out / "regime.parquet")
m = w["in_index"].stack().reindex(long.index).fillna(False).astype(bool)
yrs = pd.Series([len(ix) for ix in ev.values()]).describe().round(1).to_dict()
print("announcements per symbol:", yrs, flush=True)
print("features:", {k: round(float(long.loc[m, k].notna().mean()), 3) for k in long.columns}, "(share of in-index days present)", flush=True)
