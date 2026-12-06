"""usage: build_shortvol.py ROOT CODE [PANEL_REL]
FINRA daily short sale volume (venues in kairos.shortvol.VENUES) for every panel trading day, kept only for tickers the
S&P 500 companies have used (data/shortvol/raw/<year>.parquet, resumable by year), then data/shortvol/features.parquet."""
import io, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
import requests

ROOT, CODE = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[3] if len(sys.argv) > 3 else "data/panel/daily_v4.parquet")
from kairos import shortvol as sv, panel

UA = {"User-Agent": "kairos-research/0.1 (personal research)"}
out = ROOT / "data" / "shortvol"; raw = out / "raw"; raw.mkdir(parents=True, exist_ok=True)
w = panel.wide(panel.load(PANEL)); D = w["c"].index; syms = list(w["c"].columns)
cmap = pd.read_csv(ROOT / "data" / "fundamentals" / "cik_map.csv")
hist = sv.ticker_history(sorted((ROOT / "data" / "insider" / "raw").glob("*_form345.zip")))
cand = sv.candidates(hist, cmap, D, syms)
want = {t for p in cand.values() for t in pd.unique(p[pd.notna(p)])}
print("tickers to collect:", len(want), flush=True)


def day(d):
    rows = []
    for v in sv.VENUES:
        for k in range(4):
            try:
                r = requests.get(f"https://cdn.finra.org/equity/regsho/daily/{v}shvol{d:%Y%m%d}.txt", headers=UA, timeout=60)
                break
            except Exception:
                time.sleep(3 * (k + 1))
        else:
            raise RuntimeError(f"{v} {d.date()} unreachable")
        if r.status_code != 200:
            continue                                     # venue not live yet (Chicago before 2018-09) or holiday
        x = pd.read_csv(io.StringIO(r.text), sep="|", dtype={"Symbol": str})
        x = x[pd.to_numeric(x["Date"], errors="coerce").notna()]
        rows.append(pd.DataFrame(dict(tk=x.Symbol.map(sv.norm), short=x.ShortVolume.astype(float), total=x.TotalVolume.astype(float))))
    if not rows:
        return None
    x = pd.concat(rows); x = x[x.tk.isin(want)].groupby("tk", as_index=False).sum()
    return x.assign(date=d)


for y in sorted(set(D.year)):
    f = raw / f"{y}.parquet"
    if f.exists() and y < pd.Timestamp.today().year:
        continue
    with ThreadPoolExecutor(4) as ex:
        parts = [p for p in ex.map(day, D[D.year == y]) if p is not None]
    pd.concat(parts).to_parquet(f); print("year", y, "days", len(parts), flush=True)

daily = pd.concat([pd.read_parquet(f) for f in sorted(raw.glob("*.parquet"))])
F = sv.features(daily, cand, D, syms, w["v"])
long = pd.concat({k: x.stack(future_stack=True) for k, x in F.items()}, axis=1); long.index.names = ["date", "symbol"]
long.reset_index().to_parquet(out / "features.parquet")
m = w["in_index"].stack().reindex(long.index).fillna(False).astype(bool)
print("features:", {k: round(float(long.loc[m, k].notna().mean()), 3) for k in long.columns}, "(share of in-index days present)", flush=True)
print("median short ratio (in-index):", round(float(long.loc[m, "short_ratio_20"].median()), 3), flush=True)
