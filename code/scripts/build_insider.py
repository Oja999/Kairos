"""usage: build_insider.py ROOT CODE [PANEL_REL]
Downloads the SEC Insider Transactions Data Sets (2015 Q1 to the latest quarter) into data/insider/raw, then writes
data/insider/events.parquet and data/insider/features.parquet (date, symbol, ins_* raw features). Resumes: zips already
downloaded are kept."""
import sys, time, urllib.request
from pathlib import Path
import pandas as pd

ROOT, CODE = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[3] if len(sys.argv) > 3 else "data/panel/daily_v4.parquet")
from kairos import insider, panel

UA = {"User-Agent": "kairos-research/0.1 (personal research)"}
BASES = ["https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/",
         "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/"]
out = ROOT / "data" / "insider"; raw = out / "raw"; raw.mkdir(parents=True, exist_ok=True)

frames = []
for y in range(2015, pd.Timestamp.today().year + 1):
    for q in range(1, 5):
        f = raw / f"{y}q{q}_form345.zip"
        if not f.exists():
            for b in BASES:
                try:
                    data = urllib.request.urlopen(urllib.request.Request(b + f.name, headers=UA), timeout=120).read()
                    f.write_bytes(data); print("downloaded", f.name, len(data) // 1_000_000, "MB", flush=True); break
                except Exception as e:
                    last = repr(e)[:80]
                time.sleep(0.5)
            else:
                print("not available:", f.name, last, flush=True); continue
        frames.append(insider.events(f).assign(quarter=f"{y}q{q}"))
ev = pd.concat(frames, ignore_index=True)
ev.to_parquet(out / "events.parquet")
print("events:", len(ev), "| purchases", int((ev.code == "P").sum()), "| sales", int((ev.code == "S").sum()),
      "| quarters", ev.quarter.nunique(), "| last filing", ev.filed.max().date(), flush=True)

w = panel.wide(panel.load(PANEL))
dv = w["c"] * w["v"]
cmap = pd.read_csv(ROOT / "data" / "fundamentals" / "cik_map.csv")
F = insider.features(ev, cmap, dv.index, list(dv.columns), dv)
long = pd.concat({k: v.stack(future_stack=True) for k, v in F.items()}, axis=1)
long.index.names = ["date", "symbol"]
long.reset_index().to_parquet(out / "features.parquet")
m = w["in_index"].stack().reindex(long.index).fillna(False).astype(bool)
print("features:", {k: round(float(long.loc[m, k].ne(0).mean()), 3) for k in long.columns}, "(share of in-index days nonzero)", flush=True)
