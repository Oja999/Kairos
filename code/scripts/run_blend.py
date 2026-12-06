"""usage: run_blend.py ROOT CODE OUT [screen|full]
Round-2 idea r8 (pre-registered: run only if two or more round-2 ideas clear rule 1): blend = average of the per-day
percentile ranks of the ideas that cleared rule 1 on their screens: r2 (LightGBM + earnings), r6 (CatBoost), r7 (MLP).
Seed s of the blend averages seed s of each part. Null run i retrains every part on the same shuffled labels
(shuffle seed 1000 + i, as the parts' own nulls) and blends them, so the luck bar is built exactly like the real blend.
Judged with the round-2 rules (amendment 4)."""
import json, sys, time
from pathlib import Path
import pandas as pd

ROOT, CODE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); sys.path.insert(0, str(CODE))
MODE = sys.argv[4] if len(sys.argv) > 4 else "screen"
from kairos import evaluate as E, model

t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
PANEL = "data/panel/daily_v4.parquet"; cache = OUT / "gate_cache"
PARTS = [("lgbm_rank", dict(feats="v3", extra=("earnings",))), ("catboost_rank", dict(feats="v3")), ("mlp", dict(feats="v3"))]
R2_REF = dict(ic=0.018381406858470783, vs_spy=0.06774764620692997)
C = [E.setup(ROOT, PANEL, log=log, **kw) for _, kw in PARTS]
c0 = C[0]
rk = lambda s, c: s.reindex(index=c0.D, columns=c0.mask.columns).rank(axis=1, pct=True)
scores = [E.model_scores(k, {}, c, c.val, cache, log=log) for (k, _), c in zip(PARTS, C)]
blend = [sum(rk(sc[s], c) for sc, c in zip(scores, C)) / len(PARTS) for s in range(len(E.RULES["seeds"]))]

n = E.RULES["n_null"] if MODE == "full" else E.RULES["n_null_screen"]
f = cache / "null_r8_blend.jsonl"
done = [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
for i in range(len(done), n):
    t1 = time.time(); parts = []
    for (k, _), c in zip(PARTS, C):
        g = cache / f"nullscores_{k}_{E._key(c, k, {})}_{i}.parquet"           # kept so a full run reuses screen nulls
        if g.exists():
            s = pd.read_parquet(g)
        else:
            Xv = c.Xall.loc[c.Xall.index.get_level_values(0).year.isin(c.val)]
            s = model.walk_forward(k, c.X, c.y, Xv, c.D, c.val, c.h, seed=i, shuffle_seed=1000 + i)
            s.columns = s.columns.astype(str); s.to_parquet(g)
        parts.append(rk(s, c))
    po = E.per_offset(sum(parts) / len(parts), c0, c0.val)
    rec = dict(run=i, ic_median=float(po.ic.median()), vs_spy_median=float(po.vs_spy.median()), seconds=round(time.time() - t1))
    with f.open("a") as fh: fh.write(json.dumps(rec) + "\n")
    done.append(rec); log("null blend", i + 1, "/", n, round(rec["ic_median"], 4), f"{rec['seconds']}s")
null = pd.DataFrame(done[:n])
card = E.gate("r8_blend", blend, null, E.winners(c0), c0, mode="full" if MODE == "full" else "screen",
              rules={**E.RULES, "null_z": 2.64}, ref=R2_REF)
E.write(card, OUT, log)
