"""Four checks on the 20-day LightGBM result (pre-exam only):
A risk-matched simple rules, B all 20 rebalance offsets, C random-portfolio and label-shuffle Monte Carlo,
D settings tuned on validation years only, then confirmed on test years. Each phase saves as it finishes."""
import json, os, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(sys.argv[1]); CODE = Path(sys.argv[2]); OUT = Path(sys.argv[3])
sys.path.insert(0, str(CODE))
from kairos import panel, targets, signals, backtest, metrics, features, model

S = dict(panel="data/panel/daily_v4.parquet", train_start="2017-01-03", exam_start="2025-11-28", h=20, N=[10, 20, 30], cost=5,
         val=[2019, 2020, 2021, 2022], test=[2023, 2024, 2025], seeds=[0, 1, 2], train_stride=3, n_random=1000, n_label_shuffles=5,
         grid=[dict(num_leaves=nl, min_child_samples=mc, n_estimators=ne) for nl in (15, 63) for mc in (100, 1000) for ne in (150, 500)])
S["panel"] = os.environ.get("KAIROS_PANEL", S["panel"])   # e.g. data/panel/daily_v4.parquet
QUICK = len(sys.argv) > 4 and sys.argv[4] == "quick"
if QUICK:
    S.update(panel=sys.argv[5], val=[2021], test=[2022], seeds=[0], n_random=20, n_label_shuffles=1, grid=S["grid"][:1])
YEARS = S["val"] + S["test"]
stamp = time.strftime("%Y%m%d-%H%M%S"); OUT.mkdir(parents=True, exist_ok=True)
t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
save = lambda df, name: df.to_csv(OUT / f"checks_{name}_{stamp}.csv", index=False)

p = panel.load(ROOT / S["panel"]); w = panel.wide(p); P, ID = panel.growth(w), panel.intraday(w); mask = w["in_index"]
vix = None
try:
    v = pd.read_csv("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
    vix = pd.Series(v["CLOSE"].to_numpy(), index=pd.to_datetime(v["DATE"])).astype(float)
except Exception as e:
    log("no VIX", repr(e)[:80])
ranked, regime = features.build(w, P, ID, vix); FEATS = list(ranked) + list(regime)
raw, _ = features.raw_features(w, P, ID)
h = S["h"]; D = P.index; exam_i = D.searchsorted(pd.Timestamp(S["exam_start"]))
fwd = targets.fwd_open_to_open(P, ID, h); rel = targets.sector_relative(fwd, w["gics"], mask); trad = mask & fwd.notna()
last_ok = exam_i - 1 - h - 1
i_first = D.searchsorted(pd.Timestamp(f"{YEARS[0]}-01-01"))
all_days = D[i_first:last_ok + 1]
tr_dates = D[D.searchsorted(pd.Timestamp(S["train_start"])):last_ok + 1:S["train_stride"]]
X = features.long_table(ranked, regime, mask, tr_dates); y = rel.stack().reindex(X.index); k = y.notna(); X, y = X[k][FEATS], y[k]
log("train rows", len(X))

def evaluate(score, label, offsets=(0,), Ns=None):
    rows = []
    for off in offsets:
        reb = all_days[off::h]
        for split, yrs in [("validation", S["val"]), ("test", S["test"])]:
            rb = reb[reb.year.isin(yrs)]
            if not len(rb):
                continue
            spy, rsp = fwd.loc[rb, "SPY"], fwd.loc[rb, "RSP"]
            q = metrics.rank_quality(score, rel, trad, rb)
            for n in (Ns or S["N"]):
                r = backtest.run(score, fwd, trad, w["gics"], rb, n, S["cost"], 0.25)
                a, b = metrics.summary(r.net, spy.loc[r.index], h), metrics.summary(r.net, rsp.loc[r.index], h)
                rows.append(dict(rule=label, offset=off, split=split, N=n, cagr=a["cagr"], vs_spy=a["excess_cagr"], vs_spy_lo=a["excess_lo"],
                                 vs_spy_hi=a["excess_hi"], vs_rsp=b["excess_cagr"], sharpe=a["sharpe"], max_dd=a["max_dd"], ic=q["ic_mean"], turnover=r.turnover.mean()))
    return rows

# ---- A: risk-matched simple rules (what the model's picks lean toward)
rk = lambda f: f.where(mask).rank(axis=1, pct=True)
rules = {"vol_dip (high vol + 1m loser)": rk(raw["vol_60"]) + rk(-raw["ret_21"]), "high_vol": rk(raw["vol_60"]), "dip_1m": rk(-raw["ret_21"]),
         "high_beta": rk(raw["beta_60"]), "winners": rk(signals.momentum_12_1(P))}
A = []
for name, sc in rules.items():
    A += evaluate(sc.where(mask), name)
save(pd.DataFrame(A), "A_risk_matched"); log("A done")

# ---- B: model predictions for EVERY day of the test years (3 seeds, averaged), then all 20 rebalance offsets
Xall = features.long_table(ranked, regime, mask, all_days)[FEATS]
per_seed = [model.walk_forward("lgbm_rank", X, y, Xall, D, YEARS, h, seed) for seed in S["seeds"]]
score = sum(s.rank(axis=1, pct=True) for s in per_seed) / len(per_seed)
score = score.reindex(index=D, columns=mask.columns)
score.stack().rename("score").reset_index().to_parquet(OUT / f"checks_daily_scores_{stamp}.parquet", index=False)
log("B scores done")
B = evaluate(score, "lgbm_default_seedavg", offsets=range(h), Ns=[20])
save(pd.DataFrame(B), "B_offsets"); log("B done")

# ---- C1: random portfolios (same N, sector cap, dates, costs): where does the model sit in their distribution?
C = []
reb0 = all_days[0::h]
for split, yrs in [("validation", S["val"]), ("test", S["test"])]:
    rb = reb0[reb0.year.isin(yrs)]; spy = fwd.loc[rb, "SPY"]
    rng = np.random.default_rng(7)
    for i in range(S["n_random"]):
        rs = pd.DataFrame(rng.random((len(rb), mask.shape[1])), index=rb, columns=mask.columns)
        r = backtest.run(rs.reindex(index=D), fwd, trad, w["gics"], rb, 20, S["cost"], 0.25)
        C.append(dict(kind="random_portfolio", split=split, draw=i, vs_spy=metrics.summary(r.net, spy.loc[r.index], h)["excess_cagr"]))
log("C1 done")
# ---- C2: label shuffles (permute the target within each training day) -> the model should find nothing
for sh in range(S["n_label_shuffles"]):
    s_ = model.walk_forward("lgbm_rank", X, y, Xall.loc[Xall.index.get_level_values(0).isin(reb0)], D, YEARS, h, seed=0, shuffle_seed=100 + sh)
    s_ = s_.reindex(index=D, columns=mask.columns)
    for row in evaluate(s_, f"label_shuffle_{sh}", Ns=[20]):
        C.append(dict(kind="label_shuffle", split=row["split"], draw=sh, vs_spy=row["vs_spy"], vs_rsp=row["vs_rsp"], ic=row["ic"]))
    log("C2 shuffle", sh)
save(pd.DataFrame(C), "C_montecarlo"); log("C done")

# ---- D: tune on validation years only (selection by validation rank correlation), confirm on test with 3 seeds
Dg = []
Xv = Xall.loc[Xall.index.get_level_values(0).year.isin(S["val"])]
for gi, prm in enumerate(S["grid"]):
    s_ = model.walk_forward("lgbm_rank", X, y, Xv, D, S["val"], h, seed=0, params=prm).reindex(index=D, columns=mask.columns)
    days = all_days[all_days.year.isin(S["val"])][::5]
    q = metrics.rank_quality(s_, rel, trad, days)
    Dg.append(dict(config=gi, **prm, val_ic=q["ic_mean"], val_ic_t=q["ic_t"])); log("D grid", gi, prm, round(q["ic_mean"], 4))
g = pd.DataFrame(Dg)
default_ic = metrics.rank_quality(score, rel, trad, all_days[all_days.year.isin(S["val"])][::5])["ic_mean"]
best = g.sort_values("val_ic", ascending=False).iloc[0]
chosen = {k: int(best[k]) for k in ["num_leaves", "min_child_samples", "n_estimators"]} if best.val_ic > default_ic else {}
g["default_val_ic"] = default_ic; g["chosen"] = g.config == (best.config if chosen else -1)
save(g, "D_grid")
if chosen:
    ps = [model.walk_forward("lgbm_rank", X, y, Xall, D, YEARS, h, seed, chosen) for seed in S["seeds"]]
    tuned = (sum(s.rank(axis=1, pct=True) for s in ps) / len(ps)).reindex(index=D, columns=mask.columns)
    save(pd.DataFrame(evaluate(tuned, f"lgbm_tuned {chosen}") + evaluate(score, "lgbm_default_seedavg")), "D_confirm")
else:
    save(pd.DataFrame([dict(note="no grid config beat the default on validation rank correlation; default kept", default_val_ic=default_ic)]), "D_confirm")
rec = dict(run=f"checks_{stamp}", settings={k: v for k, v in S.items() if k != "grid"}, grid=S["grid"], chosen=chosen, seconds=round(time.time() - t0))
(OUT / "experiment_log.jsonl").open("a").write(json.dumps(rec) + "\n"); log(json.dumps(rec)[:300])
