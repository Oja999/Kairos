"""Round-2 idea r4: news flow and headline tone (Alpaca news feed, from Benzinga; tone scored by FinBERT).

An article counts on trading day t only if it was published before 16:00 ET on t (otherwise from the next trading day).
News tickers are the ones used at the time; they are mapped to panel symbols with the same per-date ticker choice as
the short-volume data (kairos.shortvol.candidates)."""
import numpy as np
import pandas as pd


def day_of(created_utc, dates):
    """UTC publish times -> trading-day positions at which the article is known by the close."""
    et = pd.to_datetime(created_utc, utc=True).dt.tz_convert("America/New_York")
    d = et.dt.tz_localize(None).dt.normalize()
    after = (et.dt.hour >= 16).to_numpy()
    i = dates.searchsorted(d.values, side="left")                      # first trading day >= publish date
    same = (i < len(dates)) & (dates[np.minimum(i, len(dates) - 1)] == d.values) & ~after
    return np.where(same, i, dates.searchsorted(d.values + np.where(after, np.timedelta64(1, "D"), np.timedelta64(0, "D")), side="left"))


def features(arts, cand, dates, syms):
    """arts: rows (pos, tk, tone) one per article-ticker pair (tone = P(positive) - P(negative)).
    Raw features: news_count_5 (articles over 5 days vs the stock's own 120-day rate), news_tone_5, news_tone_20
    (mean tone; missing when there were no articles)."""
    n = len(dates)
    key = {}
    for s, pick in cand.items():                                       # (position, ticker) -> panel symbol
        for i, tk in enumerate(pick):
            if tk is not None and tk == tk:
                key[(i, tk)] = s
    a = arts.assign(sym=[key.get((p, t)) for p, t in zip(arts.pos, arts.tk)]).dropna(subset=["sym"])
    a = a[a.pos < n]
    cnt = a.groupby(["pos", "sym"]).size().unstack().reindex(index=range(n), columns=syms).fillna(0.0)
    ton = a.groupby(["pos", "sym"]).tone.sum().unstack().reindex(index=range(n), columns=syms).fillna(0.0)
    cnt.index = ton.index = dates
    c5, c20, t5, t20 = cnt.rolling(5).sum(), cnt.rolling(20).sum(), ton.rolling(5).sum(), ton.rolling(20).sum()
    base = cnt.rolling(120, min_periods=60).mean() * 5
    return {"news_count_5": c5 / (base + 0.5), "news_tone_5": (t5 / c5).where(c5 > 0), "news_tone_20": (t20 / c20).where(c20 > 0)}
