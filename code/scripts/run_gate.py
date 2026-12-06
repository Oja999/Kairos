"""Run the sector-2 gate (kairos/evaluate.py, rules in TOOLKIT_SPEC.md).
usage: run_gate.py ROOT CODE OUT MODE [EXPERIMENT]  (names in EXPS below)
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

# Sector-3 experiments (plan approved 2026-12-03): each is the current model with one thing changed.
EXPS = {
    "lgbm_default":      dict(kind="lgbm_rank"),
    "e1_stagger":        dict(kind="lgbm_rank", portfolio="stagger"),   # 20 sleeves on different start dates (amendment 1)
    "e2a_buffer40":      dict(kind="lgbm_rank", buffer=40),             # keep a held stock while it ranks in the top 40
    "e2b_h10":           dict(kind="lgbm_rank", h=10),                  # 10-day holding period
    "e2c_h5":            dict(kind="lgbm_rank", h=5),                   # 5-day holding period
    "e3_market_target":  dict(kind="lgbm_rank", target="market"),       # learn return vs all stocks, not vs own sector
    "e4_features_v2":    dict(kind="lgbm_rank", feats="v2"),            # + 8 anomaly features
    "e5a_ridge":         dict(kind="ridge"),                            # linear model
    "e5b_lgbm_reg":      dict(kind="lgbm_reg"),                         # LightGBM predicting the return, not a ranking
    "e6_fundamentals":   dict(kind="lgbm_rank", feats="v3"),            # + company fundamentals from SEC filings (point-in-time)
    # Round 2 (TOOLKIT_SPEC amendment 4): base = e6; stricter luck bar, rule 5 (beat the base), no test-year confirmation.
    "r1_insider":        dict(kind="lgbm_rank", feats="v3", extra=("insider",), round=2),
    "r2_earnings":       dict(kind="lgbm_rank", feats="v3", extra=("earnings",), round=2),   # earnings days/reaction + FOMC
    "r3_shortvol":       dict(kind="lgbm_rank", feats="v3", extra=("shortvol",), round=2),   # FINRA off-exchange short volume
    "r4_8k":             dict(kind="lgbm_rank", feats="v3", extra=("filings8k",), round=2),  # official company news: 8-K item counts
                                                                                             # (Alpaca news has no history before 2026-04)
    "r5_putcall":        dict(kind="lgbm_rank", feats="v3", extra=("putcall",), round=2),    # market mood: Cboe put/call ratios
    "r6_catboost":       dict(kind="catboost_rank", feats="v3", round=2),                    # CatBoost ranker instead of LightGBM
    "r7_mlp":            dict(kind="mlp", feats="v3", round=2),                              # small neural network (64-32)
}
R2_REF = dict(ic=0.018381406858470783, vs_spy=0.06774764620692997)       # e6_fundamentals full gate, 20261204-225629
t0 = time.time(); log = lambda *a: print(round(time.time() - t0), *a, flush=True)
cache = OUT / "gate_cache"; cache.mkdir(parents=True, exist_ok=True)
X_ = EXPS[NAME]
kw = dict(val=(2021,), test=(2022,)) if MODE == "quick" else {}
kw.update({k: X_[k] for k in ("h", "target", "feats", "extra") if k in X_})
c = E.setup(ROOT, os.environ.get("KAIROS_PANEL", "data/panel/daily_v4.parquet"), log=log, **kw)
c.buffer, c.portfolio = X_.get("buffer"), X_.get("portfolio", "single")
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

kind, params = X_["kind"], X_.get("params", {})
n = {"full": E.RULES["n_null"], "screen": E.RULES["n_null_screen"], "quick": 2}[MODE]
seeds = (0,) if MODE == "quick" else E.RULES["seeds"]
scores = E.model_scores(kind, params, c, c.val, cache, seeds, log)
null = E.null_runs(kind, params, c, n, cache, log)
r2 = X_.get("round") == 2
card = E.gate(NAME, scores, null, base, c, mode="full" if MODE == "full" else "screen",
              rules={**E.RULES, "null_z": 2.64} if r2 else E.RULES, ref=R2_REF if r2 else None)
if card["verdict"] == "PASS" and not r2:
    card["confirm"] = E.confirm(card, E.model_scores(kind, params, c, c.test, cache, seeds, log), c)
E.write(card, OUT, log)
