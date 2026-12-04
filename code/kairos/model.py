"""Rung 2 (ridge) and rung 3 (LightGBM ranker) models, trained walk-forward with a purge gap."""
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
