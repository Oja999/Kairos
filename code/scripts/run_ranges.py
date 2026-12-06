"""usage: run_ranges.py ROOT CODE OUT
Round-2 idea r12: predicted range (display only). LightGBM quantile models (10th, 50th, 90th percentile) of each stock's
20-day return vs its sector, walk-forward on the validation years, base features (v3). Kept if the 10-90 range holds
75-85% of actual outcomes (TOOLKIT_SPEC amendment 4)."""
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT, CODE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); sys.path.insert(0, str(CODE))
from kairos import evaluate as E, model

t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
c = E.setup(ROOT, "data/panel/daily_v4.parquet", feats="v3", log=log)
Xv = c.Xall.loc[c.Xall.index.get_level_values(0).year.isin(c.val)]
Q = {}
for a in (0.1, 0.5, 0.9):
    Q[a] = model.walk_forward("lgbm_q", c.X, c.y, Xv, c.D, c.val, c.h, seed=0, params=dict(alpha=a)).stack()
    log("quantile", a, "done")
y = c.rel.stack().reindex(Q[0.5].index)
d = pd.DataFrame({"lo": Q[0.1], "mid": Q[0.5], "hi": Q[0.9], "y": y}).dropna()
d["inside"] = (d.y >= d.lo) & (d.y <= d.hi)
yr = d.groupby(d.index.get_level_values(0).year).agg(coverage=("inside", "mean"), width=("hi", "mean"), below=("lo", "mean"))
cov = float(d.inside.mean()); kept = 0.75 <= cov <= 0.85
crossed = float((d.lo > d.hi).mean())
below_lo, above_hi = float((d.y < d.lo).mean()), float((d.y > d.hi).mean())
stamp = time.strftime("%Y%m%d-%H%M%S")
md = [f"# r12 predicted range — {stamp}", "", f"Validation years {c.val}; {len(d):,} stock-days; target = 20-day return vs sector.", "",
      f"**Coverage of the 10-90 range: {cov*100:.1f}%** (kept if 75-85%) → {'**kept**' if kept else 'not kept'}", "",
      f"Below the low end {below_lo*100:.1f}% (ideal 10), above the high end {above_hi*100:.1f}% (ideal 10); "
      f"low end above high end on {crossed*100:.2f}% of rows.", "",
      "| year | coverage | mean range width |", "|---|---|---|"] + \
     [f"| {i} | {r.coverage*100:.1f}% | {(r.width - r.below)*100:.1f} pts |" for i, r in yr.iterrows()]
(OUT / "scorecards" / f"{stamp}_r12_ranges.md").write_text("\n".join(md))
with (OUT / "experiment_log.jsonl").open("a") as fh:
    fh.write(json.dumps(dict(time=stamp, name="r12_ranges", mode="calibration", verdict="KEPT" if kept else "FAIL", coverage=cov,
                             below=below_lo, above=above_hi)) + "\n")
print("\n".join(md), flush=True)
