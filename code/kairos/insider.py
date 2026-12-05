"""Round-2 idea r1: insider trading from the SEC Insider Transactions Data Sets (Forms 3/4/5, quarterly zips).

Only original Form 4 filings (no amendments: first-reported, like the fundamentals), only officers and directors
(10% owners are often funds), only open-market purchases (P) and sales (S). Usable from the day after the filing date."""
import io, zipfile
import numpy as np
import pandas as pd


def _table(z, name):
    f = next(n for n in z.namelist() if n.upper().endswith(name + ".TSV"))
    return pd.read_csv(io.BytesIO(z.read(f)), sep="\t", dtype=str, quoting=3, on_bad_lines="skip")


def events(zip_path):
    """One quarter -> rows (cik, owner, filed, code, shares, value)."""
    with zipfile.ZipFile(zip_path) as z:
        sub, own, tr = _table(z, "SUBMISSION"), _table(z, "REPORTINGOWNER"), _table(z, "NONDERIV_TRANS")
    sub = sub[sub.DOCUMENT_TYPE == "4"][["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK"]]
    rel = own.RPTOWNER_RELATIONSHIP.fillna("").str.upper()
    own = own[rel.str.contains("OFFICER") | rel.str.contains("DIRECTOR")][["ACCESSION_NUMBER", "RPTOWNERCIK"]]
    own = own.drop_duplicates("ACCESSION_NUMBER")      # joint filings: one owner per filing, so a trade counts once
    tr = tr[tr.TRANS_CODE.isin(["P", "S"])][["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE"]]
    d = tr.merge(sub, on="ACCESSION_NUMBER").merge(own, on="ACCESSION_NUMBER")
    sh = pd.to_numeric(d.TRANS_SHARES, errors="coerce"); px = pd.to_numeric(d.TRANS_PRICEPERSHARE, errors="coerce")
    return pd.DataFrame(dict(cik=pd.to_numeric(d.ISSUERCIK, errors="coerce").astype("Int64"), owner=d.RPTOWNERCIK,
                             filed=pd.to_datetime(d.FILING_DATE, format="%d-%b-%Y", errors="coerce"),
                             code=d.TRANS_CODE, shares=sh, value=sh * px)).dropna(subset=["cik", "filed"])


def features(ev, cmap, dates, syms, dollar_vol):
    """Raw features (date x symbol), known at the close of each date:
    ins_buyers_90 / ins_sellers_90: distinct insiders who bought / sold in the last 90 calendar days;
    ins_net_180: purchases minus sales ($) over 180 days, divided by the stock's traded dollar value over the last 126 days."""
    ev = ev.assign(avail=ev.filed + pd.Timedelta(days=1))
    sym_of = cmap.assign(cik=cmap.cik.astype("Int64")).groupby("cik").symbol.apply(list)
    ev = ev[ev.cik.isin(sym_of.index)]
    t = dates.values.astype("datetime64[D]")
    out = {k: pd.DataFrame(np.nan, index=dates, columns=syms) for k in ("ins_buyers_90", "ins_sellers_90", "ins_net_180")}
    flow = pd.DataFrame(0.0, index=dates, columns=syms)
    for cik, e in ev.groupby("cik"):
        cols = [s for s in sym_of[cik] if s in syms]
        if not cols:
            continue
        for code, k in (("P", "ins_buyers_90"), ("S", "ins_sellers_90")):
            n = np.zeros(len(t))
            for _, a in e[e.code == code].groupby("owner").avail:
                a = np.sort(a.values.astype("datetime64[D]"))
                i = np.searchsorted(a, t, side="right") - 1          # latest trade available by each date
                ok = i >= 0
                n[ok] += (t[ok] - a[i[ok]]).astype(int) < 90
            for s in cols:
                out[k][s] = n
        v = e.assign(v=np.where(e.code == "P", 1, -1) * e.value.fillna(0)).groupby("avail").v.sum()
        v.index = v.index.values.astype("datetime64[D]")
        daily = np.zeros(len(t)); j = np.searchsorted(t, v.index.values)   # each filing lands on the first trading day >= avail
        np.add.at(daily, j[j < len(t)], v.values[j < len(t)])
        for s in cols:
            flow[s] += daily
    cal = flow.rolling("180D").sum()
    out["ins_net_180"] = cal / dollar_vol.rolling(126, min_periods=60).sum()
    for k in ("ins_buyers_90", "ins_sellers_90"):
        out[k] = out[k].fillna(0.0)
    return out
