"""usage: run_portfolio.py ROOT CODE OUT
Round-2 portfolio ideas r9 (tilted index), r10 (top 10 / top 30) and r11 (exit rules) on the base model's cached
validation scores (e6_fundamentals, 3 seeds averaged). Rule (TOOLKIT_SPEC amendment 4): kept only if it beats the base
portfolio on >= 15 of 20 start dates and its median excess vs SPY is above zero. r11 is compared with the time exit of
the same engine, so both sides price trades the same way."""
import json, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT, CODE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); sys.path.insert(0, str(CODE))
from kairos import evaluate as E, metrics, fundamentals, portfolio as pf

t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
PANEL = "data/panel/daily_v4.parquet"
c = E.setup(ROOT, PANEL, feats="v3", log=log)
scores = E.model_scores("lgbm_rank", {}, c, c.val, OUT / "gate_cache", log=log)        # cached by the e6 gate run
avg = sum(s.rank(axis=1, pct=True) for s in scores) / len(scores)
R, N, cost = E.RULES, E.RULES["N"], E.RULES["cost_bps"]
ex = lambda net, bench: metrics.summary(net, bench, c.h, n_boot=1)["excess_cagr"]
rbs = [c.all_days[o::c.h][c.all_days[o::c.h].year.isin(c.val)] for o in range(c.h)]

base = E.per_offset(avg, c, c.val)
res = {"base_top20": base.vs_spy.to_list()}
for n in (10, 30):
    res[f"r10_top{n}"] = E.per_offset(avg, c, c.val, n=n).vs_spy.to_list()
log("top N done")

fd = ROOT / "data" / "fundamentals"
mcap = np.exp(fundamentals.build(pd.read_parquet(fd / "facts.parquet"), pd.read_csv(fd / "cik_map.csv"), ROOT / PANEL, c.P.index, list(c.P.columns))["log_mcap"])
tilt, caponly = [], []
for rb in rbs:
    r = pf.run_tilt(avg, c.fwd, c.trad, mcap, rb, cost)
    tilt.append(ex(r.net, c.fwd.loc[r.index, "SPY"])); caponly.append(ex(r.cap_only, c.fwd.loc[r.index, "SPY"]))
res["r9_tilt"] = tilt; res["check_cap_weight_only"] = caponly
log("tilt done; cap-weight-only vs SPY median", round(float(np.median(caponly)) * 100, 2), "pts/yr")

p = pd.read_parquet(ROOT / PANEL, columns=["symbol", "date", "o", "h", "l", "c", "c_adj"]); p["date"] = pd.to_datetime(p.date)
f = (p.c_adj / p.c).where(p.c > 0)
A = {k: (p[k] * f).groupby([p.date, p.symbol]).first().unstack().reindex(index=c.P.index, columns=c.P.columns) for k in "ohlc"}
tr = pd.concat([A["h"] - A["l"], (A["h"] - A["c"].shift()).abs(), (A["l"] - A["c"].shift()).abs()]).groupby(level=0).max()
atr = tr.rolling(14, min_periods=10).mean()
spy = A["o"]["SPY"]
for rule in ("time", "atr_stop", "atr_target", "trailing"):
    out = []
    for rb in rbs:
        r = pf.run_exits(avg, c.trad, c.w["gics"], rb, c.h, N, cost, R["sector_cap"], A["o"], A["h"], A["l"], A["c"], atr, rule)
        i = [c.P.index.get_loc(d) for d in r.index]
        b = pd.Series(spy.iloc[[k + 1 + c.h for k in i]].to_numpy() / spy.iloc[[k + 1 for k in i]].to_numpy() - 1, index=r.index)
        out.append(ex(r.net, b))
    res[f"r11_{rule}"] = out; log("exits", rule, "median", round(float(np.median(out)) * 100, 2))

def verdict(x, ref):
    x, ref = np.array(x), np.array(ref); beat = int((x > ref).sum()); med = float(np.median(x))
    return dict(median_vs_spy=med, beats_ref=beat, kept=bool(beat >= R["min_offsets"] and med > 0))

V = {k: verdict(v, res["base_top20"]) for k, v in res.items() if k.startswith(("r9", "r10"))}
V.update({k: verdict(v, res["r11_time"]) for k, v in res.items() if k.startswith("r11") and k != "r11_time"})
stamp = time.strftime("%Y%m%d-%H%M%S")
md = [f"# Round-2 portfolio ideas (r9 tilt, r10 top N, r11 exits) — {stamp}", "",
      f"Base: e6_fundamentals scores (3 seeds), validation years {c.val}, panel {c.panel_sha}. Kept if it beats its reference on "
      f">= {R['min_offsets']} of 20 start dates and median excess vs SPY > 0 (amendment 4).", "",
      "| idea | median vs SPY, pts/yr | start dates beating reference | reference | kept |", "|---|---|---|---|---|"]
for k, v in V.items():
    ref = "time exit, same engine" if k.startswith("r11") else "base top 20"
    md.append(f"| {k} | {v['median_vs_spy']*100:+.1f} | {v['beats_ref']}/20 | {ref} | {'**yes**' if v['kept'] else 'no'} |")
md += ["", f"References: base top 20 median {np.median(res['base_top20'])*100:+.1f}; time exit (same engine) median "
       f"{np.median(res['r11_time'])*100:+.1f}. Check: cap weights with no tilt vs SPY median {np.median(caponly)*100:+.1f} pts/yr "
       "(should be near 0; the gap is float adjustment, index timing and costs)."]
sc = OUT / "scorecards"; sc.mkdir(parents=True, exist_ok=True)
(sc / f"{stamp}_r9_r11_portfolio.md").write_text("\n".join(md))
(sc / f"{stamp}_r9_r11_portfolio.json").write_text(json.dumps(dict(verdicts=V, per_offset=res), indent=1))
with (OUT / "experiment_log.jsonl").open("a") as fh:
    for k, v in V.items():
        fh.write(json.dumps(dict(time=stamp, name=k, mode="portfolio", verdict="KEPT" if v["kept"] else "FAIL", **v)) + "\n")
print("\n".join(md), flush=True)
