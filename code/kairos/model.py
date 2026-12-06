"""Rung 2 (ridge), rung 3 (LightGBM ranker / regressor) and round-2 models (CatBoost ranker, small neural network),
trained walk-forward with a purge gap."""
import numpy as np
import pandas as pd


def gauss_rank(y, by):
    """Per-day rank of the target mapped to a normal score (robust to fat tails)."""
    from scipy.stats import norm
    pr = y.groupby(by).rank(pct=True)
    return pd.Series(norm.ppf(pr.clip(0.001, 0.999)), index=y.index)


def fit_predict(kind, Xtr, ytr, dtr, Xte, seed=0, params=None):
    if kind == "ridge":
        from sklearn.linear_model import Ridge
        med = Xtr.median()
        m = Ridge(alpha=10.0).fit(Xtr.fillna(med), gauss_rank(ytr, dtr))
        return m.predict(Xte.fillna(med)), None
    if kind == "lgbm_rank":
        import lightgbm as lgb
        # relevance labels 0..4 = quintile of the sector-relative target within each day
        lab = (ytr.groupby(dtr).rank(pct=True) * 5).clip(upper=4.999).astype(int)
        order = np.argsort(dtr.to_numpy(), kind="stable")
        Xs, ls, ds = Xtr.iloc[order], lab.iloc[order], dtr.to_numpy()[order]
        grp = pd.Series(ds).groupby(ds, sort=False).size().to_numpy()
        kw = dict(objective="lambdarank", n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=200,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=seed, verbose=-1,
                  lambdarank_truncation_level=60, label_gain=[0, 1, 2, 3, 4])
        kw.update(params or {})
        m = lgb.LGBMRanker(**kw)
        m.fit(Xs, ls, group=grp)
        return m.predict(Xte), m.feature_importances_
    if kind == "lgbm_reg":
        import lightgbm as lgb
        kw = dict(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=200, subsample=0.8, subsample_freq=1,
                  colsample_bytree=0.8, random_state=seed, verbose=-1)
        kw.update(params or {})
        m = lgb.LGBMRegressor(**kw).fit(Xtr, gauss_rank(ytr, dtr))
        return m.predict(Xte), m.feature_importances_
    if kind == "lgbm_q":                               # round 2, r12: quantile of the raw sector-relative return
        import lightgbm as lgb
        kw = dict(objective="quantile", alpha=0.5, n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=200,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=seed, verbose=-1)
        kw.update(params or {})
        m = lgb.LGBMRegressor(**kw).fit(Xtr, ytr)
        return m.predict(Xte), None
    if kind == "catboost_rank":                        # round 2, r6: same quintile labels as lgbm_rank, YetiRank loss
        from catboost import CatBoostRanker, Pool
        lab = (ytr.groupby(dtr).rank(pct=True) * 5).clip(upper=4.999).astype(int)
        order = np.argsort(dtr.to_numpy(), kind="stable")
        gid = pd.factorize(dtr.to_numpy()[order])[0]
        kw = dict(loss_function="YetiRank", iterations=300, learning_rate=0.08, depth=6, random_seed=seed, verbose=0,
                  thread_count=-1, bootstrap_type="Bernoulli", subsample=0.8)
        kw.update(params or {})
        m = CatBoostRanker(**kw).fit(Pool(Xtr.iloc[order], lab.iloc[order].to_numpy(), group_id=gid))
        return m.predict(Xte), None
    if kind == "mlp":                                  # round 2, r7: small feed-forward network on the same features
        from sklearn.neural_network import MLPRegressor
        med = Xtr.median(); mu = Xtr.fillna(med).mean(); sd = Xtr.fillna(med).std().replace(0, 1)
        z = lambda X: ((X.fillna(med) - mu) / sd).clip(-5, 5).to_numpy(np.float32)
        kw = dict(hidden_layer_sizes=(64, 32), alpha=1e-3, batch_size=2048, learning_rate_init=1e-3, max_iter=30,
                  early_stopping=True, validation_fraction=0.1, n_iter_no_change=4, random_state=seed)
        kw.update(params or {})
        m = MLPRegressor(**kw).fit(z(Xtr), gauss_rank(ytr, dtr).to_numpy())
        return m.predict(z(Xte)), None
    raise ValueError(kind)


def walk_forward(kind, X, y, Xp, D, years, h, seed=0, params=None, shuffle_seed=None):
    """Train on rows dated <= (first prediction date of the year - h - 2 trading days); predict that year's rows of Xp.
    shuffle_seed: permute the target within each training day (a model that should learn nothing)."""
    dX = X.index.get_level_values(0); dP = Xp.index.get_level_values(0)
    if shuffle_seed is not None:
        rng = np.random.default_rng(shuffle_seed)
        y = y.groupby(dX).transform(lambda s: rng.permutation(s.to_numpy()))
    out = []
    for yr in years:
        te = dP[dP.year == yr]
        if not len(te):
            continue
        cut = D[D.searchsorted(te.min()) - (h + 2)]
        trm = dX <= cut
        Xte = Xp[dP.year == yr]
        pr, _ = fit_predict(kind, X[trm], y[trm], pd.Series(dX[trm], index=X.index[trm]), Xte, seed, params)
        out.append(pd.Series(pr, index=Xte.index))
    return pd.concat(out).unstack()
