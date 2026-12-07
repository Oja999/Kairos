"""Live data for paper trading (PAPER_TRADING_SPEC.md): current S&P 500 membership, the frozen research panel extended
with new days from Alpaca, fresh SEC company facts, and random same-rules lists for scoring a signal list."""
import gzip, io, json, time
import numpy as np
import pandas as pd
import requests

from kairos import secfacts
from kairos.backtest import pick

UA = {"User-Agent": "kairos-research/0.1 (personal research)"}
ETF = ["SPY", "RSP", "SMH", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]
BARS = "https://data.alpaca.markets/v2/stocks/bars"
WIKI = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def members():
    """Current S&P 500 constituents: symbol (panel style, BRK-B), GICS sector, SEC CIK."""
    t = pd.read_html(io.StringIO(requests.get(WIKI, headers=UA, timeout=60).text))[0]
    return pd.DataFrame(dict(symbol=t["Symbol"].str.replace(".", "-", regex=False), gics=t["GICS Sector"], cik=t["CIK"].astype(int)))


def _get(url, H, params, tries=5):
    for k in range(tries):
        r = requests.get(url, headers=H, params=params, timeout=60)
        if r.status_code == 200:
            return r.json()
        if r.status_code == 400:                         # a bad request will not get better by retrying
            break
        time.sleep(3 * (k + 1))
    r.raise_for_status()


def bars(H, syms, start, end, adjustment):
    """Daily SIP bars for many symbols: rows (symbol, date, o, h, l, c, v, vwap). A chunk Alpaca rejects (400, usually an
    old symbol it does not know) is retried one symbol at a time, and rejected symbols are skipped."""
    rows = []
    chunks = [[s.replace("-", ".") for s in syms[i:i + 100]] for i in range(0, len(syms), 100)]
    while chunks:
        chunk, tok = chunks.pop(0), None
        while True:
            p = dict(symbols=",".join(chunk), timeframe="1Day", start=start, end=end, adjustment=adjustment, feed="sip", limit=10000)
            if tok:
                p["page_token"] = tok
            try:
                j = _get(BARS, H, p)
            except requests.HTTPError as e:
                if e.response is None or e.response.status_code != 400:
                    raise
                if len(chunk) > 1:
                    chunks += [[s] for s in chunk]
                else:
                    print("Alpaca does not know", chunk[0], "- skipped", flush=True)
                break
            for s, bs in (j.get("bars") or {}).items():
                rows += [(s.replace(".", "-"), b["t"][:10], b["o"], b["h"], b["l"], b["c"], b["v"], b.get("vw")) for b in bs]
            tok = j.get("next_page_token")
            if not tok:
                break
    d = pd.DataFrame(rows, columns=["symbol", "date", "o", "h", "l", "c", "v", "vwap"])
    d["date"] = pd.to_datetime(d.date)
    return d


def extend(base, mem, H, end, also=()):
    """Research panel + every day after its last date, for current members and the ETFs. Returns come from Alpaca's
    split- and dividend-adjusted closes; prices and volume stay raw, as in the panel. Members that are new since the panel
    get ~13 months of history (the longest feature looks back 252 trading days); before today they count as not in the
    index. Membership after the panel is today's list (fine for scoring today; past signals keep their own saved universe)."""
    last = base.date.max()
    old = set(base.symbol)
    syms = sorted(set(mem.symbol) | set(ETF) | set(also))
    new = [s for s in syms if s not in old]
    parts = []
    for group, start in (([s for s in syms if s in old], last - pd.Timedelta(days=10)), (new, last - pd.Timedelta(days=420))):
        if not group:
            continue
        raw = bars(H, group, f"{start:%Y-%m-%d}", end, "raw")
        adj = bars(H, group, f"{start:%Y-%m-%d}", end, "all").sort_values(["symbol", "date"])
        adj["r"] = adj.groupby("symbol").c.pct_change()
        parts.append(raw.merge(adj[["symbol", "date", "r"]], on=["symbol", "date"]))
    x = pd.concat(parts, ignore_index=True)
    x = x[(x.date > last) | x.symbol.isin(new)].dropna(subset=["r"])
    g = mem.set_index("symbol").gics
    lastg = base[base.date == last].set_index("symbol").gics
    x["gics"] = x.symbol.map(g).fillna(x.symbol.map(lastg))
    x["in_index"] = x.symbol.isin(set(mem.symbol)) & (x.date > last)
    x["life"], x["delist_r"] = 1, np.nan
    cols = [c for c in base.columns if c in x.columns]
    return pd.concat([base, x[cols]], ignore_index=True).sort_values(["date", "symbol"]).reset_index(drop=True)


def refresh_facts(ciks, log=print):
    """Fresh SEC company facts for the given CIKs (data.sec.gov, <= 4 requests a second) -> facts table."""
    rs, t0 = [], time.time()
    for i, cik in enumerate(sorted(set(int(c) for c in ciks))):
        for k in range(5):
            r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                             headers={**UA, "Accept-Encoding": "gzip, deflate"}, timeout=120)
            if r.status_code in (200, 404):
                break
            time.sleep(5 * (k + 1))
        if r.status_code == 200:
            rs += secfacts.rows(r.json())
        time.sleep(0.25)
        if (i + 1) % 100 == 0:
            log("company facts", i + 1, f"{time.time() - t0:.0f}s")
    return secfacts.table(rs)


def random_lists(universe, sector, n, cap, draws=10000, seed=0, company=None):
    """`draws` random same-rules lists: n names from the universe, at most ceil(cap*n) per sector, one share class per company."""
    rng = np.random.default_rng(seed)
    syms = list(universe)
    out = []
    for _ in range(draws):
        sc = pd.Series(rng.random(len(syms)), index=syms)
        out.append(pick(sc, pd.Series(True, index=syms), sector, n, cap, company=company))
    return out
