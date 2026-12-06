"""Round-2 idea r3: off-exchange short-sale volume (FINRA Reg SHO daily files, summed over the TRF venues).

FINRA files use the ticker of the day, the panel uses each company's latest ticker. Ticker history per company comes from
the issuer ticker on every Form 3/4/5 filing (already downloaded for r1). Files are posted by 18:00 ET on the trade date,
after the close, so every feature is lagged one trading day."""
import io, re, zipfile
import numpy as np
import pandas as pd

VENUES = ["FNSQ", "FNQC", "FNYX"]          # FINRA/Nasdaq TRF Carteret, Chicago (from 2018-09), FINRA/NYSE TRF
norm = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())


def ticker_history(zip_paths):
    """(cik, tk, filed) for every insider filing: the issuer's ticker as written on that date (normalized)."""
    rows = []
    for zp in zip_paths:
        with zipfile.ZipFile(zp) as z:
            f = next(n for n in z.namelist() if n.upper().endswith("SUBMISSION.TSV"))
            s = pd.read_csv(io.BytesIO(z.read(f)), sep="\t", dtype=str, quoting=3, usecols=["ISSUERCIK", "ISSUERTRADINGSYMBOL", "FILING_DATE"])
        rows.append(s.dropna())
    s = pd.concat(rows)
    out = pd.DataFrame(dict(cik=pd.to_numeric(s.ISSUERCIK, errors="coerce"), tk=s.ISSUERTRADINGSYMBOL.map(norm),
                            filed=pd.to_datetime(s.FILING_DATE, format="%d-%b-%Y", errors="coerce"))).dropna()
    out = out[(out.tk != "") & ~out.tk.isin(["NONE", "NA", "N/A"])]
    return out.drop_duplicates(["cik", "tk", "filed"]).astype({"cik": int})


def candidates(hist, cmap, dates, syms):
    """For each panel symbol, per date, which FINRA ticker to use:
    1) the panel symbol, from 30 days before the company's first filing under it (guards against an older, unrelated
       holder of the same ticker); 2) else the ticker on its latest filing so far; 3) the panel symbol only if the
       company has no filing history at all."""
    out = {}
    for s, ciks in cmap.groupby("symbol").cik:
        if s not in syms:
            continue
        h = hist[hist.cik.isin(ciks)].sort_values("filed")
        mine = h[h.tk == norm(s)]
        own_from = mine.filed.min() - pd.Timedelta(days=30) if len(mine) else None
        asof = pd.merge_asof(pd.DataFrame({"date": dates}), h[["filed", "tk"]].rename(columns={"filed": "date"}),
                             on="date", direction="backward").tk.to_numpy() if len(h) else np.array([None] * len(dates), dtype=object)
        pick = np.where((dates >= own_from) if own_from is not None else np.zeros(len(dates), bool), norm(s), asof)
        if not len(h):
            pick = np.array([norm(s)] * len(dates), dtype=object)
        out[s] = pick
    return out


def features(daily, cand, dates, syms, panel_vol):
    """daily: rows (date, tk, short, total) summed over venues. Raw features (date x symbol), lagged one day:
    short_ratio_20: short / total FINRA volume over 20 days; short_ratio_chg: that minus the 120-day ratio;
    offex_share_20: FINRA-reported volume over all volume (panel), 20 days."""
    S = daily.pivot(index="date", columns="tk", values="short").reindex(dates)
    T = daily.pivot(index="date", columns="tk", values="total").reindex(dates)
    sh = pd.DataFrame(np.nan, index=dates, columns=syms); tot = sh.copy()
    for s, pick in cand.items():
        a, b = np.full(len(dates), np.nan), np.full(len(dates), np.nan)
        for tk in pd.unique(pick[pd.notna(pick)]):
            if tk in S:
                m = pick == tk
                a[m], b[m] = S[tk].to_numpy()[m], T[tk].to_numpy()[m]
        sh[s], tot[s] = a, b
    r = lambda x, n: x.rolling(n, min_periods=int(n * 0.75)).sum()
    f = {"short_ratio_20": r(sh, 20) / r(tot, 20),
         "short_ratio_chg": r(sh, 20) / r(tot, 20) - r(sh, 120) / r(tot, 120),
         "offex_share_20": r(tot, 20) / r(panel_vol.reindex(index=dates, columns=syms), 20)}
    return {k: v.shift(1) for k, v in f.items()}
