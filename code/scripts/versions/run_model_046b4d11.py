"""Milestone 4: first ranking model on the v1 core features, walk-forward with a purge gap, judged with the
same backtest and metrics as the baselines. Pre-exam period only."""
import hashlib, json, os, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]); CODE = Path(sys.argv[2]); OUT = Path(sys.argv[3])
sys.path.insert(0, str(CODE))
from kairos import panel, targets, signals, backtest, metrics, features, model

S = dict(panel="data/panel/daily_v4.parquet", train_start="2017-01-03", test_years=list(range(2019, 2026)), exam_start="2025-11-28",
         validation_years=[2019, 2020, 2021, 2022], horizons=[1, 5, 10, 20], N=[10, 20, 30], cost_bps=[5, 15], sector_cap=0.25,
         train_stride=3, models={"ridge": [0], "lgbm_rank": [0, 1, 2]})
S["panel"] = os.environ.get("KAIROS_PANEL", S["panel"])   # e.g. data/panel/daily_v4.parquet
if len(sys.argv) > 4 and sys.argv[4] == "quick":
    S.update(panel=sys.argv[5], test_years=[2021, 2022], horizons=[10], N=[20], cost_bps=[5], models={"ridge": [0], "lgbm_rank": [0]})
t0 = time.time()
log = lambda *a: print(round(time.time() - t0), *a, flush=True)
p = panel.load(ROOT / S["panel"]); w = panel.wide(p); P, ID = panel.growth(w), panel.intraday(w); mask = w["in_index"]
vix = None
try:
    v = pd.read_csv("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
    vix = pd.Series(v["CLOSE"].to_numpy(), index=pd.to_datetime(v["DATE"])).astype(float)
    log("VIX loaded from CBOE", vix.index.min().date(), vix.index.max().date())
except Exception as e:
    log("VIX unavailable, regime runs without it:", repr(e)[:100])
ranked, regime = features.build(w, P, ID, vix)
FEATS = list(ranked) + list(regime)
log("features built:", len(FEATS))
D = P.index
exam_i = D.searchsorted(pd.Timestamp(S["exam_start"]))
mom = signals.momentum_12_1(P).where(mask)
res, rq, imps, preds_all = [], [], [], []
for h in S["horizons"]:
    fwd = targets.fwd_open_to_open(P, ID, h)
    rel = targets.sector_relative(fwd, w["gics"], mask)
    tradable = mask & fwd.notna()
    i_first = D.searchsorted(pd.Timestamp(f"{S['test_years'][0]}-01-01"))
    last_ok = exam_i - 1 - h - 1
    reb = D[i_first:last_ok + 1:h]
    tr_dates = D[D.searchsorted(pd.Timestamp(S["train_start"])):last_ok + 1:S["train_stride"]]
    Xtr_all = features.long_table(ranked, regime, mask, tr_dates)
    ytr_all = rel.stack().reindex(Xtr_all.index)
    keep = ytr_all.notna()
    Xtr_all, ytr_all = Xtr_all[keep], ytr_all[keep]
    Xte_all = features.long_table(ranked, regime, mask, reb)
    scores = {}
    for kind, seeds in S["models"].items():
        for seed in seeds:
            out = []
            for yr in S["test_years"]:
                te = reb[(reb.year == yr)]
                if not len(te):
                    continue
                cut = D[D.searchsorted(te[0]) - (h + 2)]              # last train label must end before the test block starts
                dtr = Xtr_all.index.get_level_values(0)
                trm = dtr <= cut
                Xte = Xte_all[Xte_all.index.get_level_values(0).isin(te)]
                pr, imp = model.fit_predict(kind, Xtr_all[trm][FEATS], ytr_all[trm], pd.Series(dtr[trm], index=Xtr_all[trm].index), Xte[FEATS], seed)
                out.append(pd.Series(pr, index=Xte.index))
                if imp is not None:
                    imps.append(dict(h=h, model=kind, seed=seed, year=yr, **dict(zip(FEATS, imp))))
            sc = pd.concat(out).unstack()
            scores[f"{kind}_s{seed}"] = sc
            log("h", h, kind, "seed", seed, "done")
    lg = [k for k in scores if k.startswith("lgbm")]
    if len(lg) > 1:
        z = [scores[k].rank(axis=1, pct=True) for k in lg]
        scores["lgbm_rank_seedavg"] = sum(z) / len(z)
    for k, sc in scores.items():
        preds_all.append(sc.stack().rename("score").to_frame().assign(h=h, model=k))
    rows_rule = dict(**{k: v.reindex(index=D, columns=mask.columns) for k, v in scores.items()}, winners=mom)
    for split, yrs in [("validation", S["validation_years"]), ("test", [y for y in S["test_years"] if y not in S["validation_years"]]), ("all", S["test_years"])]:
        rb = reb[reb.year.isin(yrs)]
        if not len(rb):
            continue
        spy, rsp = fwd.loc[rb, "SPY"], fwd.loc[rb, "RSP"]
        for name, sc in rows_rule.items():
            q = metrics.rank_quality(sc, rel, tradable, rb)
            rq.append(dict(h=h, split=split, signal=name, **q))
        for cost in S["cost_bps"]:
            r_all = backtest.run(mask.astype(float).where(mask), fwd, tradable, w["gics"], rb, None, cost, cap=None)
            base = dict(h=h, split=split, cost_bps=cost)
            res.append(dict(base, rule="SPY", N=None, **metrics.summary(spy, spy, h)))
            res.append(dict(base, rule="RSP", N=None, **metrics.summary(rsp, spy, h)))
            res.append(dict(base, rule="buy_everything", N=None, **metrics.summary(r_all.net, spy.loc[r_all.index], h)))
            for n in S["N"]:
                for name, sc in rows_rule.items():
                    r = backtest.run(sc, fwd, tradable, w["gics"], rb, n, cost, S["sector_cap"])
                    m_spy = metrics.summary(r.net, spy.loc[r.index], h)
                    m_rsp = metrics.summary(r.net, rsp.loc[r.index], h)
                    res.append(dict(base, rule=name, N=n, **m_spy, excess_vs_rsp=m_rsp["excess_cagr"], rsp_lo=m_rsp["excess_lo"], rsp_hi=m_rsp["excess_hi"], turnover=r.turnover.mean()))
    log("h", h, "evaluated")
stamp = time.strftime("%Y%m%d-%H%M%S"); OUT.mkdir(parents=True, exist_ok=True)
pd.DataFrame(res).to_csv(OUT / f"model_v1_{stamp}.csv", index=False)
pd.DataFrame(rq).to_csv(OUT / f"model_v1_rank_{stamp}.csv", index=False)
pd.DataFrame(imps).to_csv(OUT / f"model_v1_importance_{stamp}.csv", index=False)
pd.concat(preds_all).reset_index().to_parquet(OUT / f"model_v1_oos_predictions_{stamp}.parquet", index=False)
files = ["panel.py", "targets.py", "signals.py", "backtest.py", "metrics.py", "features.py", "model.py"]
code_hash = hashlib.sha1(b"".join((CODE / "kairos" / f).read_bytes() for f in files)).hexdigest()[:10]
rec = dict(run=f"model_v1_{stamp}", settings=S, features=FEATS, vix=vix is not None, code_sha1=code_hash, seconds=round(time.time() - t0),
           note="walk-forward by year, purge h+2 days, fixed default hyperparameters (no tuning), pre-exam only")
(OUT / "experiment_log.jsonl").open("a").write(json.dumps(rec) + "\n")
log(json.dumps(rec)[:400])
