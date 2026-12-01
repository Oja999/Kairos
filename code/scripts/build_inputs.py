"""Rebuild every downloaded input of the Kairos panel from scratch (notebooks 01, 02, 03), pinned to the dates we used.

    python build_inputs.py /content/drive/MyDrive/Kairos OUT_DIR

Writes OUT_DIR/data/ with the same layout rebuild_dataset.py reads:
  bars_raw/, bars_all/              daily SIP bars, raw and split+dividend adjusted        (NB01 cells 9, 10, 18-6a)
  membership_windows.csv            spells + windows from the fja05680 membership file     (NB01 cells 7, 8, 17, 18-6b/6c)
  corporate_actions/*.parquet       Alpaca corporate actions 2015-06 .. 2026-11-28          (NB01 cell 12)
  corporate_actions/spinoff_child_closes.csv                                               (NB02 cell 1)
  gics_history_wikipedia.csv        quarterly Wikipedia constituents snapshots              (NB03 cell 31)
  wikipedia_sp500_current_2026-11-29.csv
Hand-sourced corrections (manual_*.csv, alpaca_dividend_periods.csv, checks/close_fixes_other.csv) are COPIED from
KAIROS/data: they are inputs we wrote, each row with its source. The March-2020 fixes are derived inside
rebuild_dataset.py (they need the built panel).
Pins: fja05680 file = last commit before 2026-11-29; Wikipedia = revision in force at the given time; Alpaca bars
for current names use asof=2026-11-28 (the day of the original download). Raw source files are kept in OUT_DIR/sources.
Keys: env APCA_KEY / APCA_SECRET. Never writes to KAIROS/data.
"""
import io, os, sys, time, json, glob, shutil, hashlib
import numpy as np
import pandas as pd
import requests

K, OUT = sys.argv[1], sys.argv[2]
DATA = f"{OUT}/data"; CA = f"{DATA}/corporate_actions"; SRC = f"{OUT}/sources"
for d in [DATA, CA, f"{DATA}/checks", SRC]: os.makedirs(d, exist_ok=True)
H = {"APCA-API-KEY-ID": os.environ["APCA_KEY"], "APCA-API-SECRET-KEY": os.environ["APCA_SECRET"]}
UA = {"User-Agent": "kairos-research/0.1 (personal research)"}
ASOF_NOW = "2026-11-28"
T0 = time.time(); LOG = open(f"{OUT}/build_inputs_log.txt", "a")


def log(*a):
    s = f"[{time.time() - T0:7.0f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True); LOG.write(s + "\n"); LOG.flush()


def get(url, **params):                                       # NB01 cell 4
    for attempt in range(6):
        r = requests.get(url, headers=H, params=params, timeout=120)
        if r.status_code in (429, 500, 502, 503): time.sleep(10 * (attempt + 1)); continue
        return r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text[:300])
    return r.status_code, r.text[:300]


def wiki_get(url, params):                                  # Wikipedia sometimes answers with an empty/HTML error page: retry with backoff
    for attempt in range(6):
        try:
            r = requests.get(url, headers=UA, timeout=60, params=params)
            if r.status_code == 200 and r.text.strip(): return r
        except requests.RequestException:
            pass
        time.sleep(5 * (attempt + 1))
    raise SystemExit(f"Wikipedia not answering: {url} {params}")


def wiki_rev(title, ts):
    j = wiki_get("https://en.wikipedia.org/w/api.php", dict(action="query", prop="revisions", titles=title,
                 rvlimit=1, rvstart=ts, rvdir="older", rvprop="ids|timestamp", format="json")).json()
    r = list(j["query"]["pages"].values())[0]["revisions"][0]
    return r["revid"], r["timestamp"]


def wiki_table(rid, name):
    h = wiki_get("https://en.wikipedia.org/w/index.php", dict(oldid=rid)).text
    open(f"{SRC}/{name}_{rid}.html", "w").write(h)
    return pd.read_html(io.StringIO(h))


# ---------------------------------------------------------------- 0. pinned sources
rid, ts = wiki_rev("List of S&P 500 companies", "2026-11-29T05:00:00Z")          # NB01 ran the night of 28 Nov (ET)
sp = wiki_table(rid, "wiki_sp500_nb01")[0]; log("Wikipedia list for NB01: rev", rid, ts, sp.shape)
rid2, ts2 = wiki_rev("List of S&P 500 companies", "2026-11-30T05:00:00Z")        # the saved 'current_2026-11-29' table
cur = wiki_table(rid2, "wiki_sp500_current")[0]; cur.to_csv(f"{DATA}/wikipedia_sp500_current_2026-11-29.csv", index=False)
log("Wikipedia current list: rev", rid2, ts2, cur.shape)
PATH = "S&P 500 Historical Components & Changes (Updated).csv"
cm = requests.get("https://api.github.com/repos/fja05680/sp500/commits", timeout=60, params=dict(path=PATH, until="2026-11-29T00:00:00Z", per_page=1)).json()
sha = cm[0]["sha"]; log("fja05680 commit", sha, cm[0]["commit"]["committer"]["date"])
txt = requests.get(f"https://raw.githubusercontent.com/fja05680/sp500/{sha}/" + requests.utils.quote(PATH), timeout=60).text
open(f"{SRC}/fja05680_{sha[:8]}.csv", "w").write(txt)
hist = pd.read_csv(io.StringIO(txt)); hist["date"] = pd.to_datetime(hist.iloc[:, 0])
log("membership file", hist.shape, hist.date.min().date(), "->", hist.date.max().date())
etf = {"Information Technology": "XLK", "Communication Services": "XLC", "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Energy": "XLE",
       "Financials": "XLF", "Health Care": "XLV", "Industrials": "XLI", "Materials": "XLB", "Real Estate": "XLRE", "Utilities": "XLU"}   # NB01 cell 3

# ---------------------------------------------------------------- 1. universe + renames -> entities (NB01 cells 7, 8)
mem = hist[hist.date >= "2015-06-01"].copy()
mem["tickers"] = mem.tickers.astype(str).str.replace(".", "-", regex=False).str.split(",")
universe = sorted(set(t for ts_ in mem.tickers for t in ts_)); log("tickers in index since mid-2015:", len(universe))
renames = []
for i in range(0, len(universe), 100):
    c, jj = get("https://data.alpaca.markets/v1/corporate-actions", symbols=",".join(universe[i:i + 100]), types="name_change", start="2015-06-01", end="2026-11-28", limit=1000)
    if c != 200: raise SystemExit(f"name_change error {c} {jj}")
    renames += jj.get("corporate_actions", {}).get("name_changes", [])
rn = pd.DataFrame(renames); rn.to_csv(f"{SRC}/alpaca_name_changes_universe.csv", index=False); log("name changes:", len(rn))
rn2 = rn[~rn.old_symbol.str.contains(r"\.WI$") & (rn.old_symbol != rn.new_symbol)].copy()
rn2["process_date"] = pd.to_datetime(rn2.process_date); rn2 = rn2.sort_values("process_date")
mem_long = mem[["date", "tickers"]].explode("tickers").rename(columns={"tickers": "ticker"})
span = mem_long.groupby("ticker").date.agg(first_member="min", last_member="max").reset_index()


def forward(sym, after):
    hops = []
    while True:
        nxt = rn2[(rn2.old_symbol == sym) & (rn2.process_date > after)]
        if nxt.empty: return sym, hops
        r0 = nxt.iloc[0]; hops.append(f"{sym}->{r0.new_symbol}@{r0.process_date.date()}"); sym, after = r0.new_symbol, r0.process_date


span[["entity", "hops"]] = span.apply(lambda r: pd.Series(forward(r.ticker, r.last_member - pd.Timedelta(days=1))), axis=1)
ent = span.groupby("entity").agg(tickers=("ticker", list), first_member=("first_member", "min"), last_member=("last_member", "max")).reset_index()
log("membership tickers", len(span), "| entities", len(ent))

# ---------------------------------------------------------------- 2. bar download jobs (NB01 cells 9, 10)
ETFS = ["SPY", "RSP", "SMH"] + sorted(etf.values())
cur_extra = sorted(set(sp.Symbol.str.replace(".", "-", regex=False)) - set(ent.entity))
ent["asof_date"] = np.where(ent.last_member >= mem.date.max() - pd.Timedelta(days=3), "", ent.last_member.dt.strftime("%Y-%m-%d"))
jobs = []
active = sorted(set(ent.loc[ent.asof_date == "", "entity"].tolist() + cur_extra + ETFS))
for i in range(0, len(active), 40): jobs.append((f"active_{i // 40:03d}", active[i:i + 40], ""))
for d, g in ent[ent.asof_date != ""].groupby("asof_date"):
    for i in range(0, len(g), 40): jobs.append((f"gone_{d}_{i // 40}", g.entity.tolist()[i:i + 40], d))
pd.DataFrame(jobs, columns=["job", "symbols", "asof_date"]).to_json(f"{DATA}/download_jobs.json", orient="records")
BAD = f"{DATA}/download_problems.csv"
COLS = ["symbol", "date", "o", "h", "l", "c", "v", "trades", "vwap"]


def fetch1(symbols, asof_date, adjust):
    out, tok = [], None
    q = ",".join(s.replace("-", ".") for s in symbols)
    while True:
        prm = {"symbols": q, "timeframe": "1Day", "start": "2015-06-01", "end": "2026-11-27", "feed": "sip", "adjustment": adjust, "limit": 10000,
               "asof": asof_date or ASOF_NOW}                   # pinned: '' meant "today" = 2026-11-28 in the original run
        if tok: prm["page_token"] = tok
        for attempt in range(6):
            r = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=H, params=prm, timeout=120)
            if r.status_code in (429, 500, 502, 503): time.sleep(10 * (attempt + 1)); continue
            break
        if r.status_code != 200: return None, f"{r.status_code} {r.text[:150]}"
        j = r.json()
        for s, bl in (j.get("bars") or {}).items():
            out += [(s.replace(".", "-"), b["t"][:10], b["o"], b["h"], b["l"], b["c"], b["v"], b.get("n"), b.get("vw")) for b in bl]
        tok = j.get("next_page_token")
        if not tok: return pd.DataFrame(out, columns=COLS), None


def fetch(symbols, asof_date, adjust):
    df, err = fetch1(symbols, asof_date, adjust)
    if err is None: return df
    parts = []
    for s in symbols:
        d1, e1 = fetch1([s], asof_date, adjust)
        if e1 is None: parts.append(d1)
        else: pd.DataFrame([[s, asof_date, adjust, e1]]).to_csv(BAD, mode="a", header=not os.path.exists(BAD), index=False)
    return pd.concat(parts) if parts else pd.DataFrame(columns=COLS)


for adjust in ["raw", "all"]:                                   # resumable: an existing job file is kept
    os.makedirs(f"{DATA}/bars_{adjust}", exist_ok=True)
    for n_, (job, symbols, asof_date) in enumerate(jobs):
        f = f"{DATA}/bars_{adjust}/{job}.parquet"
        if os.path.exists(f): continue
        df = fetch(symbols, asof_date, adjust); df["asof_date"] = asof_date; df.to_parquet(f, index=False)
        if n_ % 10 == 0: log(adjust, f"{n_ + 1}/{len(jobs)}", job, len(df))
log("bars downloaded:", {a: len(glob.glob(f"{DATA}/bars_{a}/*.parquet")) for a in ["raw", "all"]})

# ---------------------------------------------------------------- 3. corporate actions (NB01 cell 12)
ca_syms = sorted(set(span.ticker) | set(ent.entity) | set(cur_extra))
allca = {}
for i in range(0, len(ca_syms), 50):
    q = ",".join(s.replace("-", ".") for s in ca_syms[i:i + 50])
    for start, end in [("2015-06-01", "2020-12-31"), ("2021-01-01", "2026-11-28")]:
        tok = None
        while True:
            prm = {"symbols": q, "start": start, "end": end, "limit": 1000}
            if tok: prm["page_token"] = tok
            c, j = get("https://data.alpaca.markets/v1/corporate-actions", **prm)
            if c != 200: raise SystemExit(f"corporate actions error {c} {j} {start}")
            for k_, v in (j.get("corporate_actions") or {}).items(): allca.setdefault(k_, []).extend(v)
            tok = j.get("next_page_token")
            if not tok: break
for k_, v in allca.items():
    d = pd.DataFrame(v).drop_duplicates(subset=["id"] if "id" in pd.DataFrame(v).columns else None); d.to_parquet(f"{CA}/{k_}.parquet", index=False)
log("corporate actions:", {k_: len(pd.read_parquet(f"{CA}/{k_}.parquet")) for k_ in allca})

# ---------------------------------------------------------------- 4. membership windows (NB01 cells 17, 18 6a-6c)
def load(adjust):
    return pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{DATA}/bars_{adjust}/*.parquet"))], ignore_index=True)


rawb = load("raw")
cur_members = set(sp.Symbol.str.replace(".", "-", regex=False))
empty_now = sorted((cur_members | set(ETFS)) - set(rawb.symbol)); log("current members/ETFs empty in batch:", empty_now)
fix_raw, fix_all = [], []
for s in empty_now:
    for adjust, sink in [("raw", fix_raw), ("all", fix_all)]:
        d1, e1 = fetch1([s], "", adjust)
        if e1 is None: d1["asof_date"] = ""; sink.append(d1)
        else: log("still failing", s, e1)
if fix_raw:
    pd.concat(fix_raw).to_parquet(f"{DATA}/bars_raw/refetch_001.parquet", index=False); pd.concat(fix_all).to_parquet(f"{DATA}/bars_all/refetch_001.parquet", index=False)
md = mem_long.sort_values(["ticker", "date"]); mdates = pd.DatetimeIndex(sorted(mem.date.unique())); pos = {d: i for i, d in enumerate(mdates)}
md["k"] = md.date.map(pos); md["run"] = (md.groupby("ticker").k.diff() != 1).cumsum()
spells = md.groupby(["ticker", "run"]).date.agg(["min", "max"]).reset_index()
# Each row of the file is a CHANGE date listing all members from that date on, so a member stays in the index until the day
# before the next row (SIVB: last listed 2023-01-04, next row 2023-03-15 = its real removal). The original build used the last
# row date as the last day, ending every removal early (median 11 trading days for exits). Last row of the file: left open.
nxt = {d: (mdates[i + 1] if i + 1 < len(mdates) else None) for i, d in enumerate(mdates)}
spells["max"] = spells["max"].map(lambda d: d if nxt[d] is None else nxt[d] - pd.Timedelta(days=1))
dup_map = {"KORS": "CPRI", "DWDP": "DD", "SYMC": "GEN", "TMK": "GL", "HRS": "LHX", "BHGE": "BKR"}
span["entity"] = span.entity.replace(dup_map); spells["entity"] = spells.ticker.map(dict(zip(span.ticker, span.entity)))
win = spells.assign(w0=spells["min"] - pd.Timedelta(days=400), w1=spells["max"] + pd.Timedelta(days=130))
add = sp[sp.Symbol.str.replace(".", "-", regex=False).isin(cur_extra)][["Symbol", "Date added"]]
for s_, d_ in zip(add.Symbol.str.replace(".", "-", regex=False), pd.to_datetime(add["Date added"], errors="coerce")):
    win = pd.concat([win, pd.DataFrame([{"ticker": s_, "entity": s_, "min": d_, "max": pd.Timestamp("2026-11-27"), "w0": d_ - pd.Timedelta(days=400), "w1": pd.Timestamp("2026-11-27")}])])
for e_ in ETFS: win = pd.concat([win, pd.DataFrame([{"ticker": e_, "entity": e_, "min": pd.Timestamp("2016-01-04"), "max": pd.Timestamp("2026-11-27"), "w0": pd.Timestamp("2015-01-01"), "w1": pd.Timestamp("2026-11-27")}])])
win.to_csv(f"{DATA}/membership_windows.csv", index=False); log("membership windows", win.shape)

# ---------------------------------------------------------------- 5. spin-off children's first close (NB02 cell 1)
spo = pd.read_parquet(f"{CA}/spin_offs.parquet")[["source_symbol", "ex_date", "new_symbol", "new_rate", "source_rate"]]
shutil.copy(f"{K}/data/corporate_actions/manual_spin_offs.csv", f"{CA}/manual_spin_offs.csv")
man = pd.read_csv(f"{CA}/manual_spin_offs.csv")[["source_symbol", "ex_date", "new_symbol", "new_rate", "source_rate"]]
allsp = pd.concat([spo, man]).drop_duplicates(["source_symbol", "ex_date", "new_symbol"])
allsp["ex_date"] = pd.to_datetime(allsp.ex_date).dt.strftime("%Y-%m-%d")
rows = []
for x in allsp.itertuples():
    c, j = get("https://data.alpaca.markets/v2/stocks/bars", symbols=x.new_symbol, timeframe="1Day", start=x.ex_date, end=x.ex_date, adjustment="raw", feed="sip", asof=x.ex_date)
    b = j.get("bars", {}).get(x.new_symbol, []) if c == 200 and isinstance(j, dict) else []
    rows.append(dict(source_symbol=x.source_symbol, ex_date=x.ex_date, child=x.new_symbol, child_close=b[0]["c"] if b else None, child_volume=b[0]["v"] if b else None))
pd.DataFrame(rows).to_csv(f"{CA}/spinoff_child_closes.csv", index=False); log("spin-off children:", len(rows))

# ---------------------------------------------------------------- 6. quarterly GICS snapshots (NB03 cell 31)
snaps = []
for d in pd.date_range("2016-01-01", "2026-11-01", freq="QS"):
    rid_, ts_ = wiki_rev("List of S&P 500 companies", d.strftime("%Y-%m-%dT00:00:00Z"))
    t0 = wiki_table(rid_, f"wiki_snap_{d.date()}")[0]
    sc = [c for c in t0.columns if "Sector" in str(c)][0]; tc = [c for c in t0.columns if str(c) in ("Symbol", "Ticker symbol", "Ticker")][0]
    snaps.append(pd.DataFrame({"snap": d.date(), "rev_ts": ts_, "ticker": t0[tc].astype(str).str.replace(".", "-", regex=False), "gics": t0[sc]}))
    time.sleep(1)
pd.concat(snaps, ignore_index=True).to_csv(f"{DATA}/gics_history_wikipedia.csv", index=False); log("GICS snapshots:", len(snaps))

# ---------------------------------------------------------------- 7. hand-sourced corrections: copied (each row carries its source)
for f in ["manual_splits.csv", "manual_dividends.csv", "manual_exit_terms.csv", "manual_renames.csv", "alpaca_dividend_periods.csv"]:
    shutil.copy(f"{K}/data/corporate_actions/{f}", f"{CA}/{f}")
shutil.copy(f"{K}/data/checks/close_fixes_other.csv", f"{DATA}/checks/close_fixes_other.csv")

# ---------------------------------------------------------------- 8. compare with the inputs in use
def sha1(f): return hashlib.sha1(open(f, "rb").read()).hexdigest()[:8] if os.path.exists(f) else None


cmp_ = {}
for rel in ["membership_windows.csv", "wikipedia_sp500_current_2026-11-29.csv", "gics_history_wikipedia.csv", "corporate_actions/spinoff_child_closes.csv"]:
    a, b = f"{K}/data/{rel}", f"{DATA}/{rel}"
    if rel == "corporate_actions/spinoff_child_closes.csv" and not os.path.exists(a): a = f"{K}/data/checks/spinoff_child_closes.csv"
    try:
        x, y = pd.read_csv(a).astype(str), pd.read_csv(b).astype(str)
        same = x.shape == y.shape and (x.sort_values(list(x.columns)).values == y.sort_values(list(y.columns)).values).all()
        cmp_[rel] = "IDENTICAL" if same else f"DIFFERENT {x.shape} vs {y.shape}; rows only in old {len(pd.concat([x, y, y]).drop_duplicates(keep=False))}, only in new {len(pd.concat([y, x, x]).drop_duplicates(keep=False))}"
    except Exception as e: cmp_[rel] = f"compare failed {e!r}"[:200]
for k_ in sorted(allca):
    a, b = f"{K}/data/corporate_actions/{k_}.parquet", f"{CA}/{k_}.parquet"
    if not os.path.exists(a): cmp_[k_] = "new type"; continue
    x, y = pd.read_parquet(a), pd.read_parquet(b)
    key = "id" if "id" in x.columns else None
    cmp_[k_] = f"old {len(x)} new {len(y)}" + (f" | ids only old {len(set(x.id) - set(y.id))} only new {len(set(y.id) - set(x.id))}" if key else "")
for adj in ["raw", "all"]:
    x = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{K}/data/bars_{adj}/*.parquet"))], ignore_index=True)
    y = load(adj)
    m = x.merge(y, on=["symbol", "date"], how="outer", suffixes=("_o", "_n"), indicator=True)
    both = m[m._merge == "both"]
    cmp_[f"bars_{adj}"] = dict(rows_old=len(x), rows_new=len(y), only_old=int((m._merge == "left_only").sum()), only_new=int((m._merge == "right_only").sum()),
                              close_diff=int((~np.isclose(both.c_o, both.c_n, rtol=1e-9, atol=0)).sum()), vol_diff=int((both.v_o != both.v_n).sum()))
    if cmp_[f"bars_{adj}"]["only_old"] or cmp_[f"bars_{adj}"]["only_new"]:
        m[m._merge != "both"][["symbol", "date", "_merge"]].astype(str).to_csv(f"{OUT}/bars_{adj}_rows_not_matched.csv", index=False)
json.dump(cmp_, open(f"{OUT}/compare_inputs.json", "w"), indent=1, default=str)
log("COMPARE", json.dumps(cmp_, default=str))
log("DONE", OUT)
