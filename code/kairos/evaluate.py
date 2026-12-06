"""Sector 2: one gate for every model. The rules are fixed in TOOLKIT_SPEC.md before any model is judged.

A model is judged on the VALIDATION years only, on all h rebalance start dates (offsets), against
  - a null: the same model retrained n_null times on labels shuffled within each training day (pure luck),
  - the simple rule it must beat: past winners (12-1 momentum).
It PASSES only in full mode and only if all four rules hold. Test years are opened once, after a pass (confirm()).
Null runs and model scores are cached per setup, so a disconnect resumes instead of restarting."""
import hashlib, json, time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd

from kairos import panel, targets, signals, backtest, metrics, features, model

EXAM_START = "2025-11-28"            # the sealed final-exam year starts here (TOOLKIT_SPEC; PAPER_TRADING_SPEC 7)
RULES = dict(null_pct=95, n_null=30, n_null_screen=10, min_offsets=15, seeds=(0, 1, 2), N=20, cost_bps=5, sector_cap=0.25)
# min_offsets is 15 of 20 start dates (75%); for other horizons h the same share applies: ceil(0.75 * h).


def setup(root, panel_rel, h=20, train_start="2017-01-03", exam_start="2025-11-28",
          val=(2019, 2020, 2021, 2022), test=(2023, 2024, 2025), train_stride=3, target="sector", feats="v1", extra=(), log=print):
    """target: 'sector' = return minus its sector's mean (default); 'market' = return minus the mean of all in-index stocks.
    feats: 'v1' (default) or 'v2' (v1 + eight anomaly features, features.extra_features)."""
    """Everything the gate needs, built once: panel, forward returns, features, training table."""
    import os
    if pd.Timestamp(exam_start) > pd.Timestamp(EXAM_START) and os.environ.get("KAIROS_MODE") not in ("live", "exam"):
        raise RuntimeError("exam guard: data from 2025-11-28 on is sealed; only the live job or the final exam may use it")
    root = Path(root); pf = root / panel_rel
    sha = hashlib.sha1(pf.read_bytes()).hexdigest()[:8]
    p = panel.load(pf); w = panel.wide(p); P, ID = panel.growth(w), panel.intraday(w); mask = w["in_index"]
    vix = None
    try:
        v = pd.read_csv("https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv")
        vix = pd.Series(v["CLOSE"].to_numpy(), index=pd.to_datetime(v["DATE"])).astype(float)
    except Exception as e:
        log("VIX unavailable:", repr(e)[:80])
    fund = None
    if feats == "v3":
        from kairos import fundamentals
        fd = root / "data" / "fundamentals"
        fund = fundamentals.build(pd.read_parquet(fd / "facts.parquet"), pd.read_csv(fd / "cik_map.csv"), pf, P.index, list(P.columns))
        log("fundamentals:", {k: round(float(v.where(mask).notna().sum().sum() / mask.sum().sum()), 2) for k, v in fund.items()})
    reg = {}; base_keys = set(fund or {})
    for name in extra:                                        # round 2: raw features from data/<name>/features.parquet
        rf = root / "data" / name / "regime.parquet"          # optional market-wide series (date index)
        if rf.exists():
            r_ = pd.read_parquet(rf); r_.index = pd.to_datetime(r_.index); reg.update({k: r_[k] for k in r_})
        ff = root / "data" / name / "features.parquet"       # per-stock series (absent for market-wide-only data)
        if ff.exists():
            x = pd.read_parquet(ff); x["date"] = pd.to_datetime(x.date)
            for k in x.columns.drop(["date", "symbol"]):
                fund[k] = x.pivot(index="date", columns="symbol", values=k).reindex(index=P.index, columns=P.columns)
        log(name + ":", [k for k in fund if k not in base_keys] + list(reg))
    ranked, regime = features.build(w, P, ID, vix, version=feats, fund=fund, regime_extra=reg if extra else None); fnames = list(ranked) + list(regime)
    D = P.index; exam_i = D.searchsorted(pd.Timestamp(exam_start))
    fwd = targets.fwd_open_to_open(P, ID, h); trad = mask & fwd.notna()
    rel = targets.sector_relative(fwd, w["gics"], mask) if target == "sector" else fwd.where(mask).sub(fwd.where(mask).mean(axis=1), axis=0)
    last_ok = exam_i - 1 - h - 1                              # last day whose h-day target ends before the exam
    years = list(val) + list(test)
    all_days = D[D.searchsorted(pd.Timestamp(f"{years[0]}-01-01")):last_ok + 1]
    tr_dates = D[D.searchsorted(pd.Timestamp(train_start)):last_ok + 1:train_stride]
    X = features.long_table(ranked, regime, mask, tr_dates); y = rel.stack().reindex(X.index); k = y.notna(); X, y = X[k][fnames], y[k]
    Xall = features.long_table(ranked, regime, mask, all_days)[fnames]
    log("setup: panel", sha, "| h", h, "| target", target, "| features", feats, len(fnames), "| train rows", len(X))
    opts = {k_: v_ for k_, v_ in dict(target=target).items() if v_ != "sector"}   # non-default options enter the cache key
    return SimpleNamespace(w=w, P=P, mask=mask, D=D, h=h, fwd=fwd, rel=rel, trad=trad, all_days=all_days, X=X, y=y, Xall=Xall,
                           feats=fnames, val=list(val), test=list(test), panel_sha=sha, train_start=train_start, train_stride=train_stride,
                           opts=opts, buffer=None, portfolio="single", ranked=ranked, regime=regime)


def per_offset(score, c, years, n=RULES["N"]):
    """One row per rebalance start date (offset 0..h-1): rank quality and net excess CAGR vs SPY and RSP."""
    rows = []
    for off in range(c.h):
        rb = c.all_days[off::c.h]; rb = rb[rb.year.isin(years)]
        q = metrics.rank_quality(score, c.rel, c.trad, rb)
        r = backtest.run(score, c.fwd, c.trad, c.w["gics"], rb, n, RULES["cost_bps"], RULES["sector_cap"], c.buffer)
        ex = lambda b: metrics.summary(r.net, c.fwd.loc[r.index, b], c.h, n_boot=1)["excess_cagr"]
        rows.append(dict(offset=off, ic=q["ic_mean"], vs_spy=ex("SPY"), vs_rsp=ex("RSP")))
    return pd.DataFrame(rows)


def _key(c, kind, params, extra=""):
    d = dict(kind=kind, params=params or {}, feats=c.feats, panel=c.panel_sha, h=c.h, val=c.val, test=c.test,
             train_start=c.train_start, stride=c.train_stride, extra=extra)
    if c.opts: d["opts"] = c.opts                                   # absent for the default setup: old caches stay valid
    s = json.dumps(d, sort_keys=True)
    return hashlib.sha1(s.encode()).hexdigest()[:10]


def model_scores(kind, params, c, years, cache, seeds=RULES["seeds"], log=print):
    """Walk-forward scores (date x symbol) for each seed; cached as parquet so a rerun reuses them."""
    out = []
    for sd in seeds:
        f = Path(cache) / f"scores_{kind}_{_key(c, kind, params, f'{years}')}_s{sd}.parquet"
        if f.exists():
            s = pd.read_parquet(f)
        else:
            Xp = c.Xall.loc[c.Xall.index.get_level_values(0).year.isin(years)]
            s = model.walk_forward(kind, c.X, c.y, Xp, c.D, years, c.h, seed=sd, params=params)
            s.columns = s.columns.astype(str); s.to_parquet(f)
        out.append(s.reindex(index=c.D, columns=c.mask.columns)); log("scores", kind, "seed", sd, "ready")
    return out


def null_runs(kind, params, c, n, cache, log=print):
    """Same model, labels shuffled within each training day, validation years only. One line per run, appended as it
    finishes (resumable). Statistic = median over offsets of the IC, exactly as for the real model (per seed)."""
    f = Path(cache) / f"null_{kind}_{_key(c, kind, params)}.jsonl"
    done = [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
    Xv = c.Xall.loc[c.Xall.index.get_level_values(0).year.isin(c.val)]
    for i in range(len(done), n):
        t0 = time.time()
        s = model.walk_forward(kind, c.X, c.y, Xv, c.D, c.val, c.h, seed=i, params=params, shuffle_seed=1000 + i)
        po = per_offset(s.reindex(index=c.D, columns=c.mask.columns), c, c.val)
        rec = dict(run=i, ic_median=float(po.ic.median()), vs_spy_median=float(po.vs_spy.median()), seconds=round(time.time() - t0))
        with f.open("a") as fh: fh.write(json.dumps(rec) + "\n")
        done.append(rec); log("null", kind, i + 1, "/", n, round(rec["ic_median"], 4), f"{rec['seconds']}s")
    return pd.DataFrame(done[:n])


def gate(name, seed_scores, null, base_score, c, mode="full", rules=RULES, ref=None):
    """The four rules (TOOLKIT_SPEC.md). Returns the scorecard dict; verdict PASS only in full mode with a full null."""
    avg = sum(s.rank(axis=1, pct=True) for s in seed_scores) / len(seed_scores)
    po_seed = [per_offset(s, c, c.val) for s in seed_scores]
    po_avg, po_base = per_offset(avg, c, c.val), per_offset(base_score, c, c.val)
    thr = float(np.percentile(null.ic_median, rules["null_pct"])) if "null_z" not in rules else \
        float(null.ic_median.mean() + rules["null_z"] * null.ic_median.std())      # amendment 4 (round 2)
    pooled_ic = float(pd.concat([p.ic for p in po_seed]).median())
    seed_ic = [float(p.ic.median()) for p in po_seed]
    pos = int((po_avg.vs_spy > 0).sum()); beat = int((po_avg.vs_spy > po_base.vs_spy).sum())
    m = rules["min_offsets"] if c.h == 20 else int(np.ceil(0.75 * c.h))
    checks = {
        "1 better than luck": dict(ok=pooled_ic > thr, value=pooled_ic, bar=thr,
                                   says=f"median IC over seeds x offsets {pooled_ic:.4f} vs " + (f"null mean + {rules['null_z']} sd" if "null_z" in rules else f"null p{rules['null_pct']}") + f" {thr:.4f}"),
        "2 every seed clears the bar": dict(ok=all(v > thr for v in seed_ic), value=seed_ic, bar=thr,
                                            says="per-seed median IC " + ", ".join(f"{v:.4f}" for v in seed_ic)),
        "3 beats SPY consistently": dict(ok=bool(po_avg.vs_spy.median() > 0 and pos >= m), value=float(po_avg.vs_spy.median()), bar=0.0,
                                         says=f"median {po_avg.vs_spy.median()*100:+.1f} pts/yr; {pos}/{c.h} start dates positive (need {m})"),
        "4 beats past winners": dict(ok=beat >= m, value=beat, bar=m,
                                     says=f"beats winners on {beat}/{c.h} start dates (need {m}); winners median {po_base.vs_spy.median()*100:+.1f} pts/yr"),
    }
    if ref is not None:                                       # amendment 4, rule 5: better than the base (e6)
        checks["5 better than the base"] = dict(ok=bool(pooled_ic > ref["ic"] and po_avg.vs_spy.median() > ref["vs_spy"]),
            value=[pooled_ic, float(po_avg.vs_spy.median())], bar=[ref["ic"], ref["vs_spy"]],
            says=f"IC {pooled_ic:.4f} vs base {ref['ic']:.4f}; {po_avg.vs_spy.median()*100:+.1f} vs base {ref['vs_spy']*100:+.1f} pts/yr")
    if c.portfolio == "stagger":
        st = stagger_result(avg, c, c.val)
        checks["3 beats SPY consistently"] = dict(ok=bool(st["excess_cagr"] > 0 and st["excess_lo"] > 0), value=st["excess_cagr"], bar=0.0,
            says=f"staggered portfolio (amendment 1): {st['excess_cagr']*100:+.1f} pts/yr, bootstrap 90% range "
                 f"{st['excess_lo']*100:+.1f} to {st['excess_hi']*100:+.1f} (low end must be above 0)")
    full = mode == "full" and len(null) >= rules["n_null"]
    verdict = ("PASS" if all(v["ok"] for v in checks.values()) else "FAIL") if full else \
              ("SCREEN: would fail" if not all(v["ok"] for v in checks.values()) else "SCREEN: looks promising (not a pass)")
    return dict(name=name, verdict=verdict, mode=mode, n_null=len(null), panel=c.panel_sha, years=c.val, checks=checks,
                setup=dict(h=c.h, features=len(c.feats), buffer=c.buffer, portfolio=c.portfolio, **c.opts),
                offsets=dict(model=po_avg.to_dict("list"), winners=po_base.to_dict("list")),
                null=dict(ic_median=null.ic_median.round(5).tolist(), p_value=float((null.ic_median >= pooled_ic).mean())))


def stagger_result(score, c, years):
    days = c.all_days[c.all_days.year.isin(years)]
    r = backtest.run_stagger(score, c.P, c.trad, c.w["gics"], days, c.h, RULES["N"], RULES["cost_bps"], RULES["sector_cap"])
    return metrics.summary(r.net, r.bench, c.h)


def confirm(card, seed_scores, c):
    """Test years, once, only after a PASS. Reports the same numbers; it cannot change the verdict."""
    if card["verdict"] != "PASS":
        raise ValueError("test years stay closed: the model did not pass the gate")
    avg = sum(s.rank(axis=1, pct=True) for s in seed_scores) / len(seed_scores)
    po = per_offset(avg, c, c.test)
    out = dict(test_ic_median=float(po.ic.median()), test_vs_spy_median=float(po.vs_spy.median()),
               test_offsets_positive=int((po.vs_spy > 0).sum()), test_vs_rsp_median=float(po.vs_rsp.median()))
    if c.portfolio == "stagger":
        out["test_stagger_vs_spy"] = float(stagger_result(avg, c, c.test)["excess_cagr"])
    # amendment 2: a PASS is kept only if the test years also show IC above the luck bar and a positive result vs SPY
    bar = card["checks"]["1 better than luck"]["bar"]
    out["kept"] = bool(out["test_ic_median"] > bar and out.get("test_stagger_vs_spy", out["test_vs_spy_median"]) > 0)
    return out


def winners(c):
    return signals.momentum_12_1(c.P).where(c.mask).rank(axis=1, pct=True)


def write(card, out, log=print):
    """Scorecard as markdown + json in out/scorecards, one line in out/experiment_log.jsonl."""
    out = Path(out); (out / "scorecards").mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S"); base = out / "scorecards" / f"{stamp}_{card['name']}"
    base.with_suffix(".json").write_text(json.dumps(card, indent=1, default=float))
    L = [f"# {card['name']}: **{card['verdict']}**", "",
         f"Mode {card['mode']} | null runs {card['n_null']} | panel {card['panel']} | judged on validation years {card['years']} | "
         f"p-value vs null {card['null']['p_value']:.2f}", "", "| rule | result | detail |", "|---|---|---|"]
    L += [f"| {k} | {'pass' if v['ok'] else 'FAIL'} | {v['says']} |" for k, v in card["checks"].items()]
    if "confirm" in card:
        L += ["", f"Test-year confirmation: {card['confirm']}"]
    base.with_suffix(".md").write_text("\n".join(L) + "\n")
    with (out / "experiment_log.jsonl").open("a") as fh:
        fh.write(json.dumps(dict(run=f"gate_{stamp}", name=card["name"], verdict=card["verdict"], mode=card["mode"], panel=card["panel"],
                                 checks={k: bool(v["ok"]) for k, v in card["checks"].items()}), default=float) + "\n")
    log("\n".join(L)); return base
