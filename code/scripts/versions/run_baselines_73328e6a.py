"""Milestone 3: simple-rule baselines on the pre-exam period, with costs. Writes one results table + a run record."""
import hashlib, json, os, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]); CODE = Path(sys.argv[2]); OUT = Path(sys.argv[3])
sys.path.insert(0, str(CODE))
from kairos import panel, targets, signals, backtest, metrics

S = dict(panel="data/panel/daily_v3.parquet", start="2017-01-03", exam_start="2025-11-28",
         horizons=[1, 5, 10, 20], N=[10, 20, 30], cost_bps=[5, 15], sector_cap=0.25, random_seeds=20)
S["panel"] = os.environ.get("KAIROS_PANEL", S["panel"])   # e.g. data/panel/daily_v4.parquet
if len(sys.argv) > 4 and sys.argv[4] == "quick":   # smoke test: few configs, panel name override
    S.update(panel=sys.argv[5], horizons=[5, 20], N=[20], cost_bps=[5], random_seeds=2)
t0 = time.time()
p = panel.load(ROOT / S["panel"]); w = panel.wide(p)
P, ID = panel.growth(w), panel.intraday(w)
mask = w["in_index"]
mom = signals.momentum_12_1(P)
scores = {
    "winners": mom.where(mask),
    "sector_leaders": (mom - targets.sector_mean(mom, w["gics"], mask)).where(mask),
    "reversal_5d": signals.reversal_5(P).where(mask),
}
dates_all = P.index
exam_i = dates_all.searchsorted(pd.Timestamp(S["exam_start"]))
rows, rq = [], []
for h in S["horizons"]:
    fwd = targets.fwd_open_to_open(P, ID, h)
    rel = targets.sector_relative(fwd, w["gics"], mask)
    tradable = mask & fwd.notna()
    i0 = dates_all.searchsorted(pd.Timestamp(S["start"]))
    last_ok = exam_i - 1 - h - 1                  # exit open (t+1+h) must fall before the exam starts
    reb = dates_all[i0:last_ok + 1:h]
    spy = fwd.loc[reb, "SPY"]; rsp = fwd.loc[reb, "RSP"]
    for name, sc in scores.items():
        rq.append(dict(h=h, signal=name, **metrics.rank_quality(sc, rel, tradable, reb)))
    everything = mask.astype(float).where(mask)
    for cost in S["cost_bps"]:
        for bname, bser in [("SPY", spy), ("RSP", rsp)]:
            rows.append(dict(h=h, rule=bname, N=None, cost_bps=0, **metrics.summary(bser, spy, h), turnover=0.0))
        r_all = backtest.run(everything, fwd, tradable, w["gics"], reb, None, cost, cap=None)
        rows.append(dict(h=h, rule="buy_everything", N=None, cost_bps=cost, **metrics.summary(r_all.net, spy.loc[r_all.index], h), turnover=r_all.turnover.mean()))
        for n in S["N"]:
            for name, sc in scores.items():
                r = backtest.run(sc, fwd, tradable, w["gics"], reb, n, cost, S["sector_cap"])
                rows.append(dict(h=h, rule=name, N=n, cost_bps=cost, **metrics.summary(r.net, spy.loc[r.index], h), turnover=r.turnover.mean()))
            rnd = []
            for seed in range(S["random_seeds"]):
                rs = pd.DataFrame(np.random.default_rng(seed).random(mask.shape), index=mask.index, columns=mask.columns).where(mask)
                r = backtest.run(rs, fwd, tradable, w["gics"], reb, n, cost, S["sector_cap"])
                rnd.append(metrics.summary(r.net, spy.loc[r.index], h))
            rd = pd.DataFrame(rnd)
            rows.append(dict(h=h, rule=f"random_mean_of_{S['random_seeds']}", N=n, cost_bps=cost, **rd.mean().to_dict(),
                             turnover=np.nan, random_excess_p95=rd.excess_cagr.quantile(0.95)))
    print("h", h, "done", round(time.time() - t0), "s", flush=True)
res = pd.DataFrame(rows).drop_duplicates(subset=["h", "rule", "N", "cost_bps"])
rqd = pd.DataFrame(rq)
stamp = time.strftime("%Y%m%d-%H%M%S")
OUT.mkdir(parents=True, exist_ok=True)
res.to_csv(OUT / f"baselines_{stamp}.csv", index=False); rqd.to_csv(OUT / f"baselines_rank_{stamp}.csv", index=False)
code_hash = hashlib.sha1(b"".join((CODE / "kairos" / f).read_bytes() for f in sorted(["panel.py", "targets.py", "signals.py", "backtest.py", "metrics.py"]))).hexdigest()[:10]
rec = dict(run=f"baselines_{stamp}", settings=S, code_sha1=code_hash, panel_rows=len(p), seconds=round(time.time() - t0),
           first_rebalance=str(dates_all[i0].date()), note="pre-exam only; exam period untouched")
(OUT / "experiment_log.jsonl").open("a").write(json.dumps(rec) + "\n")
print(json.dumps(rec))
