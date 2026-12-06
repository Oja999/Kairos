"""Round-2 idea r2: earnings and event days.

Earnings announcements = 8-K filings with item 2.02 (Results of Operations), from data.sec.gov submissions.
Reaction day d: the filing day if accepted before 09:30, else the next trading day. This never looks ahead whether the
SEC's acceptance clock is Eastern or UTC (a UTC reading only makes d later). FOMC: scheduled meeting end dates, published
in advance by the Fed, so 'days to the next meeting' is known on every date."""
import numpy as np
import pandas as pd

# Scheduled FOMC meetings, last day (federalreserve.gov fomchistorical2016-2020 and fomccalendars pages, read 2026-12-06).
# 2020-03-18 was scheduled and later cancelled; it stays because the schedule was what was known in advance.
FOMC = """2016-01-27 2016-03-16 2016-04-27 2016-06-15 2016-07-27 2016-09-21 2016-11-02 2016-12-14
2017-02-01 2017-03-15 2017-05-03 2017-06-14 2017-07-26 2017-09-20 2017-11-01 2017-12-13
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-03-18 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
2027-01-27 2027-03-17 2027-04-28 2027-06-09 2027-07-28 2027-09-15 2027-10-27 2027-11-17""".split()


def announcements(sub):
    """One submissions JSON block (dict of lists) -> rows (accepted) of 8-K item 2.02 filings, originals only."""
    d = pd.DataFrame({k: sub.get(k, []) for k in ("form", "items", "acceptanceDateTime")})
    d = d[(d.form == "8-K") & d["items"].fillna("").str.split(",").apply(lambda x: "2.02" in [i.strip() for i in x])]
    return pd.to_datetime(d.acceptanceDateTime.str.slice(0, 19), errors="coerce").dropna()


def reaction_days(accepted, dates):
    """Acceptance timestamps -> index positions of the reaction day in the trading calendar."""
    day = accepted.dt.normalize()
    before_open = (accepted - day) < pd.Timedelta(hours=9, minutes=30)
    i = dates.searchsorted(day.values, side="left")                         # first trading day >= filing day
    same = before_open.values & (i < len(dates)) & (dates[np.minimum(i, len(dates) - 1)] == day.values)
    i = np.where(same, i, dates.searchsorted(day.values, side="right"))     # otherwise first trading day after it
    return np.unique(i[i < len(dates)])


def features(events, P, v, g, mask):
    """events: {symbol: array of reaction-day positions}. Raw features (date x symbol), known at each close:
    earn_days_since: trading days since the last reaction day (missing if over 130);
    earn_reaction: 2-day return around it (close d-1 to close d+1) minus the sector mean, from d+1 for 63 days;
    earn_volume: volume on day d over its 60-day average before d, from d for 63 days;
    earn_due: 1 when the next report is likely within ~2 weeks (55-66 trading days since the last)."""
    from kairos.features import sector_mean
    n = len(P.index)
    r2 = P.shift(-1) / P.shift(1) - 1                                         # close d-1 -> close d+1, stored at d
    r2 = r2 - sector_mean(r2, g, mask)
    vr = v / v.shift(1).rolling(60, min_periods=40).mean()
    out = {k: pd.DataFrame(np.nan, index=P.index, columns=P.columns) for k in ("earn_days_since", "earn_reaction", "earn_volume")}
    pos = np.arange(n)
    for s, ix in events.items():
        if s not in P.columns or len(ix) == 0:
            continue
        j = np.searchsorted(ix, pos, side="right") - 1                         # latest reaction day <= t
        ok = j >= 0; last = np.where(ok, ix[np.maximum(j, 0)], -10**6); age = pos - last
        out["earn_days_since"][s] = np.where(ok & (age <= 130), age, np.nan)
        rv, vv = r2[s].to_numpy(), vr[s].to_numpy()
        lc = np.clip(last, 0, n - 1)
        out["earn_reaction"][s] = np.where(ok & (age >= 1) & (age <= 63), rv[lc], np.nan)
        out["earn_volume"][s] = np.where(ok & (age <= 63), vv[lc], np.nan)
    d = out["earn_days_since"]
    out["earn_due"] = ((d >= 55) & (d <= 66)).astype(float).where(d.notna())
    return out


def fomc_days_to(dates):
    """Trading days until the next scheduled FOMC decision (0 on the day)."""
    f = pd.DatetimeIndex(pd.to_datetime(FOMC))
    nxt = f[np.minimum(f.searchsorted(dates, side="left"), len(f) - 1)]
    return pd.Series(np.searchsorted(dates, nxt) - np.arange(len(dates)), index=dates).astype(float)
