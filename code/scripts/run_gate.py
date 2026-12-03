"""Run the sector-2 gate (kairos/evaluate.py, rules in TOOLKIT_SPEC.md).
usage: run_gate.py ROOT CODE OUT MODE [MODEL]
  MODE selftest : checks the gate itself, no training. Null = 30 random score sets. Random scores must FAIL,
                  a signal that cheats by seeing the future target must PASS.
  MODE screen   : MODEL against 10 null retrains. Can never PASS.
  MODE full     : MODEL against 30 null retrains. The only mode whose PASS counts; then test years are opened once.
  MODE quick    : smoke test of screen on one validation year, 2 null runs (minutes).
env KAIROS_PANEL (default data/panel/daily_v4.parquet)."""
import os, sys, time
from pathlib import Path
import numpy as np
import pandas as pd

ROOT, CODE, OUT, MODE = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4]
NAME = sys.argv[5] if len(sys.argv) > 5 else "lgbm_default"
sys.path.insert(0, str(CODE))
from kairos import evaluate as E

MODELS = {"lgbm_default": ("lgbm_rank", {}), "ridge": ("ridge", {})}
t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
cache = OUT / "gate_cache"; cache.mkdir(parents=True, exist_ok=True)
kw = dict(val=(2021,), test=(2022,)) if MODE == "quick" else {}
c = E.setup(ROOT, os.environ.get("KAIROS_PANEL", "data/panel/daily_v4.parquet"), log=log, **kw)
base = E.winners(c)

if MODE == "selftest":
    rng = np.random.default_rng(0); shape = (len(c.D), c.mask.shape[1])
    rnd = lambda: pd.DataFrame(rng.random(shape), index=c.D, columns=c.mask.columns).where(c.mask)
    null = pd.DataFrame([dict(ic_median=E.per_offset(rnd(), c, c.val).ic.median()) for _ in range(E.RULES["n_null"])])
    log("random null p95", round(float(np.percentile(null.ic_median, 95)), 4))
    leak = lambda s: c.rel.rank(axis=1, pct=True) + pd.DataFrame(np.random.default_rng(s).normal(0, 3, shape), index=c.D, columns=c.mask.columns)
    cards = {"selftest_random": E.gate("selftest_random", [rnd() for _ in range(3)], null, base, c),
             "selftest_future_leak": E.gate("selftest_future_leak", [leak(s).where(c.mask) for s in range(3)], null, base, c)}
    for card in cards.values(): E.write(card, OUT, log)
    ok = cards["selftest_random"]["verdict"] == "FAIL" and cards["selftest_future_leak"]["verdict"] == "PASS"
    log("SELFTEST", "OK: random fails, future leak passes" if ok else "PROBLEM: gate does not separate noise from signal")
    sys.exit(0 if ok else 1)

kind, params = MODELS[NAME]
n = {"full": E.RULES["n_null"], "screen": E.RULES["n_null_screen"], "quick": 2}[MODE]
seeds = (0,) if MODE == "quick" else E.RULES["seeds"]
scores = E.model_scores(kind, params, c, c.val, cache, seeds, log)
null = E.null_runs(kind, params, c, n, cache, log)
card = E.gate(NAME, scores, null, base, c, mode="full" if MODE == "full" else "screen")
if card["verdict"] == "PASS":
    card["confirm"] = E.confirm(card, E.model_scores(kind, params, c, c.test, cache, seeds, log), c)
E.write(card, OUT, log)
