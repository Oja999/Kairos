"""One-command rebuild of the Kairos daily panel from the saved downloads + saved corrections.

    python rebuild_dataset.py /content/drive/MyDrive/Kairos [OUT_DIR]

Reads (never writes) KAIROS/data: bars_raw, bars_all, corporate_actions (incl. the manual_*.csv
corrections and their sources), membership_windows.csv, gics_history_wikipedia.csv,
wikipedia_sp500_current_2026-11-29.csv, checks/close_fixes_mar2020.csv.
Network: a few hundred small Alpaca calls (recovered histories by the ticker of the time, deal prices).
Keys come from env APCA_KEY / APCA_SECRET (set them from Colab Secrets; never printed).
Writes everything to OUT_DIR (default KAIROS/data_rebuild/<timestamp>) and compares with data/panel/daily_v4.parquet (the main dataset since 2026-12-01).

Ported faithfully from notebooks 02 (cell 8), 03 (cells 7-31) and 04 (cell 13); cell refs in comments.
From scratch: run build_inputs.py first (notebooks 01-03 downloads), then this with env KAIROS_INPUTS=<its OUT>/data
and KAIROS_DERIVE_MARCH=1 (notebook 04 March-2020 derivation). Without them it reads the saved inputs in KAIROS/data.
"""
import os, sys, time, json
import numpy as np
import pandas as pd
import requests

K = sys.argv[1]
D = f"{K}/data"                                   # data in use: only read for the final comparison
DI = os.environ.get("KAIROS_INPUTS", D)          # inputs: KAIROS/data, or a from-scratch folder made by build_inputs.py
CA = f"{DI}/corporate_actions"
DERIVE_MARCH = os.environ.get("KAIROS_DERIVE_MARCH") == "1"   # re-derive the March-2020 close fixes from Yahoo + minute bars (notebook 04 cells 7-11)
OUT = sys.argv[2] if len(sys.argv) > 2 else f"{K}/data_rebuild/{time.strftime('%Y%m%d-%H%M%S')}"
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, f"{K}/code")
import kairos.returns as R

H = {"APCA-API-KEY-ID": os.environ["APCA_KEY"], "APCA-API-SECRET-KEY": os.environ["APCA_SECRET"]}
ETF = {"SPY", "RSP", "SMH", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"}
T0 = time.time()
LOG = open(f"{OUT}/rebuild_log.txt", "a")


def log(*a):
    s = f"[{time.time() - T0:6.0f}s] " + " ".join(str(x) for x in a)
    print(s, flush=True); LOG.write(s + "\n"); LOG.flush()


def get_bars(sym, start, end, asof, adjustment):           # NB03 cell 8 fetch_range
    out, tok = [], None
    while True:
        prm = dict(symbols=sym, timeframe="1Day", start=str(start), end=str(end), adjustment=adjustment, feed="sip", asof=str(asof), limit=10000)
        if tok: prm["page_token"] = tok
        for _ in range(4):
            r = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=H, params=prm, timeout=60)
            if r.status_code == 200: break
            time.sleep(3)
        if r.status_code != 200: return None
        j = r.json(); out += j.get("bars", {}).get(sym, []); tok = j.get("next_page_token")
        if not tok: return out


def bar(sym, d):                                            # NB02 cell 1
    for _ in range(3):
        r = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=H, timeout=30,
                         params=dict(symbols=sym, timeframe="1Day", start=d, end=d, adjustment="raw", feed="sip", asof=d))
        if r.status_code == 200:
            b = r.json().get("bars", {}).get(sym, [])
            return (b[0]["c"], b[0]["v"]) if b else (None, None)
        time.sleep(2)
    return ("HTTP", r.status_code)


def add_life(x, pos):                                       # gap / life / prev_ok / r_alp (NB02 cell 8, NB03 cell 15)
    g = x.groupby("symbol")
    x["gap"] = pos.reindex(x.date).to_numpy() - pos.reindex(g.date.shift()).to_numpy()
    x["life"] = (x.gap.isna() | (x.gap > 5)).groupby(x.symbol).cumsum()
    # a zero-volume day INSIDE a stock's trading life with an unchanged price, in a run of <= 3 days, is a trading halt
    # (BIIB 2020-11-06 and 2023-06-09: Nasdaq halts for FDA advisory committees): return 0 that day, next day vs the last trade
    zero = x.v == 0
    run_id = (zero != zero.groupby(x.symbol).shift()).groupby(x.symbol).cumsum()
    run_len = zero.groupby([x.symbol, run_id]).transform("sum")
    traded = x.v > 0
    seen_before = traded.groupby(x.symbol).cummax().groupby(x.symbol).shift(fill_value=False)
    seen_after = traded[::-1].groupby(x.symbol[::-1]).cummax()[::-1].groupby(x.symbol).shift(-1, fill_value=False)
    halt = zero & (run_len <= 3) & seen_before & seen_after & (x.c == g.c.shift())
    x["halt"] = halt
    ok = traded | halt
    x["prev_ok"] = (x.gap == 1) & ok & ok.groupby(x.symbol).shift(fill_value=False)
    x["r_alp"] = np.where(x.prev_ok, x.c_adj / g.c_adj.shift() - 1, np.nan)
    return x


def coverage(x, mem, cal):                                  # NB03 cell 7 / 16
    have = x[x.v > 0].groupby("symbol").date.apply(set)
    rows = []
    for m_ in mem.itertuples(index=False):
        a, b = max(pd.Timestamp(m_.min), cal[0]), min(pd.Timestamp(m_.max), cal[-1])
        if a > b: continue
        days = cal[(cal >= a) & (cal <= b)]; got = have.get(m_.entity, set())
        rows.append((m_.ticker, m_.entity, a.date(), b.date(), len(days), sum(d in got for d in days)))
    cov = pd.DataFrame(rows, columns=["ticker", "entity", "from", "to", "days", "have"])
    cov["pct"] = (cov.have / cov.days * 100).round(1)
    return cov


# ---------------------------------------------------------------- 1. saved bars -> base panel (NB02 cells 5, 8)
log("inputs from", DI, "| derive March 2020 fixes:", DERIVE_MARCH)
fr = sorted(f for f in os.listdir(f"{DI}/bars_raw") if f.endswith(".parquet"))
fa = sorted(f for f in os.listdir(f"{DI}/bars_all") if f.endswith(".parquet"))
raw = pd.concat([pd.read_parquet(f"{DI}/bars_raw/{f}") for f in fr], ignore_index=True)
adj = pd.concat([pd.read_parquet(f"{DI}/bars_all/{f}") for f in fa], ignore_index=True)
log("bar files", len(fr), len(fa), "rows", raw.shape, adj.shape)
mem = pd.read_csv(f"{DI}/membership_windows.csv")
DROP_OLD = ["KORS", "TMK", "SYMC", "HRS", "BHGE", "DWDP"]   # same history as CPRI, GL, GEN, LHX, BKR, DD
p = raw.merge(adj[["symbol", "date", "c"]].rename(columns={"c": "c_adj"}), on=["symbol", "date"], how="left")
p = p[~p.symbol.isin(DROP_OLD)]
p["date"] = pd.to_datetime(p.date)
p = p[~((p.symbol == "DD") & (p.date < "2017-09-01"))]     # Alpaca files Dow Chemical's prices under DD before the merger
p = p.sort_values(["symbol", "date"]).reset_index(drop=True)
cal = pd.Index(sorted(p.loc[p.symbol == "SPY", "date"]))
pos = pd.Series(np.arange(len(cal)), index=cal)
p = add_life(p, pos)
log("base panel", p.shape, p.symbol.nunique())

# ---------------------------------------------------------------- 2. recovered histories, refetched by the ticker of the time (NB03 cells 7-13)
cov = coverage(p, mem, cal)
cov.to_csv(f"{OUT}/coverage_before.csv", index=False)
fetched = {}
gaps = cov[(cov.pct < 99) & (cov.ticker != "XLC")]
for g_ in gaps.itertuples(index=False):
    s, a, b = g_.ticker.replace("-", "."), g_[2], g_[3]
    fetched[(g_.ticker, g_.entity)] = (get_bars(s, a, b, b, "raw"), get_bars(s, a, b, b, "all"))
log("coverage gaps refetched:", len(gaps), sorted(fetched))
more = [("YHOO", "AABA", "2016-01-04", "2017-06-16"), ("CCE", "CCEP", "2016-01-04", "2016-05-27"), ("WYN", "TNL", "2016-01-04", "2018-05-31"),
        ("AA", "ARNC", "2016-01-04", "2016-10-31"), ("XL", "SPRU", "2016-01-04", "2016-07-22"), ("BHI", "BHI", "2016-01-04", "2017-07-03"),
        ("FTI", "FTI", "2016-01-04", "2017-01-13"), ("DLPH", "APTV", "2016-01-04", "2017-12-04"), ("UA", "UAA", "2016-01-04", "2016-04-07")]
for s, e, a, b in more:
    fetched[(s, e)] = (get_bars(s, a, b, b, "raw"), get_bars(s, a, b, b, "all"))
for s, e, a, b, asof in [("AA", "ARNC", "2016-01-04", "2016-10-05", "2016-10-05"), ("AA", "ARNC", "2016-01-04", "2016-10-05", "2016-06-01"),
                         ("DLPH", "APTV", "2016-01-04", "2017-11-16", "2017-11-16"), ("DLPH", "APTV", "2016-01-04", "2017-11-16", "2017-06-01")]:
    rr = get_bars(s, a, b, asof, "raw")
    log(s, "asof", asof, None if rr is None else len(rr))
    if rr and len(rr) > 150: fetched[(s + "_early", e)] = (rr, get_bars(s, a, b, asof, "all"))
ext = [("WYND", "TNL", "2018-06-01", "2021-02-16"), ("GPS", "GAP", "2022-01-11", "2022-05-20"), ("ADS", "BFH", "2020-05-26", "2020-10-01"),
       ("HFC", "DINO", "2021-05-17", "2021-09-21"), ("FBHS", "FBIN", "2022-11-09", "2022-12-14"), ("BBBY", "BBBY", "2017-07-26", "2017-12-01"),
       ("MNK", "MNK", "2017-07-26", "2017-12-01"), ("PX", "PX", "2018-10-26", "2018-10-31"), ("LLL", "LLL", "2019-06-10", "2019-06-28"),
       ("XL", "XL", "2018-09-12", "2018-09-12"), ("SNDK", "SNDK@2016", "2016-05-12", "2016-05-12"), ("CCE", "CCE", "2016-05-31", "2016-05-31")]
for s, e, a, b in ext:
    fetched[(s + "_late", e)] = (get_bars(s, a, b, b, "raw"), get_bars(s, a, b, b, "all"))
for s, e, a, b in [("HFC", "DINO", "2017-05-14", "2018-06-15"), ("FBHS", "FBIN", "2016-01-04", "2016-06-23"),
                   ("TYC", "JCI", "2016-01-04", "2016-09-02"),
                   ("WR", "EVRG", "2016-01-04", "2018-06-04"), ("AMSG", "EVHC", "2016-01-04", "2016-12-01")]:   # merger rule B: continuing shares   # history before index entry; Tyco = today's JCI before the 2016 reverse merger
    fetched[(s + "_pre", e)] = (get_bars(s, a, b, b, "raw"), get_bars(s, a, b, b, "all"))
fetched[("XL_mid", "XL")] = (get_bars("XL", "2016-07-25", "2018-09-11", "2018-09-11", "raw"), get_bars("XL", "2016-07-25", "2018-09-11", "2018-09-11", "all"))
bad = [k for k, (rr, aa) in fetched.items() if not rr or aa is None]
log("fetched", len(fetched), "| empty or failed:", bad)
pd.concat([pd.DataFrame(rr).assign(key=k[0], ent=k[1]) for k, (rr, aa) in fetched.items() if rr], ignore_index=True).to_parquet(f"{OUT}/recovered_bars_raw.parquet", index=False)
pd.concat([pd.DataFrame(aa).assign(key=k[0], ent=k[1]) for k, (rr, aa) in fetched.items() if aa], ignore_index=True).to_parquet(f"{OUT}/recovered_bars_all.parquet", index=False)

COLS = ["symbol", "date", "o", "h", "l", "c", "v", "trades", "vwap", "asof_date", "c_adj"]


def todf(key, ent, a=None, b=None):
    rr, aa = fetched[key]
    d = pd.DataFrame(rr).merge(pd.DataFrame(aa)[["t", "c"]].rename(columns={"c": "c_adj"}), on="t", how="left")
    d = d.rename(columns={"t": "date", "n": "trades", "vw": "vwap"})
    d["date"] = pd.to_datetime(d.date.str[:10]); d["symbol"] = ent; d["asof_date"] = "refetch:" + key[0]
    if a: d = d[d.date >= a]
    if b: d = d[d.date <= b]
    return d[COLS]


def keep(sym, a=None, b=None, ent=None):
    d = p[p.symbol == sym].copy()
    if a: d = d[d.date >= a]
    if b: d = d[d.date <= b]
    if ent: d["symbol"] = ent
    return d[COLS]


plan = {
    "AABA": [todf(("YHOO", "AABA"), "AABA"), keep("AABA")],
    "CCE": [todf(("CCE", "CCEP"), "CCE", b="2016-05-27")],
    "TNL": [todf(("WYN", "TNL"), "TNL", b="2018-05-31"), todf(("WYND_late", "TNL"), "TNL"), keep("TNL", a="2021-02-17")],
    "HWM": [todf(("AA_early", "ARNC"), "HWM", b="2016-10-05"), todf(("AA", "ARNC"), "HWM", a="2016-10-06", b="2016-10-31"),
            keep("ARNC", a="2016-11-01", b="2020-03-31", ent="HWM"), keep("HWM", a="2020-04-01")],
    "XL": [todf(("XL", "SPRU"), "XL", b="2016-07-22"), todf(("XL_mid", "XL"), "XL"), todf(("XL_late", "XL"), "XL")],
    "LLL": [todf(("LLL", "JXJT"), "LLL"), todf(("LLL_late", "LLL"), "LLL")],
    "BFH": [todf(("ADS", "BFH"), "BFH"), todf(("ADS_late", "BFH"), "BFH"), keep("BFH", a="2022-04-04")],
    "BBBY": [todf(("BBBY", "NXH"), "BBBY"), todf(("BBBY_late", "BBBY"), "BBBY")],
    "DD": [todf(("DD", "DD"), "DD", b="2017-08-31"), keep("DD", a="2017-09-01")],
    "DINO": [todf(("HFC_pre", "DINO"), "DINO"), todf(("HFC", "DINO"), "DINO"), todf(("HFC_late", "DINO"), "DINO"), keep("DINO", a="2022-03-15")],
    "GAP": [todf(("GPS", "GAP"), "GAP"), todf(("GPS_late", "GAP"), "GAP"), keep("GAP", a="2024-08-22")],
    "FBIN": [todf(("FBHS_pre", "FBIN"), "FBIN"), todf(("FBHS", "FBIN"), "FBIN"), todf(("FBHS_late", "FBIN"), "FBIN"), keep("FBIN", a="2022-12-15")],
    # Merger rule B (user decision 2026-12-01): a combined company inherits the history of the shares that carried over 1:1
    # (sources in manual_splits.csv rows on each junction day): Praxair -> Linde plc, Mylan -> Viatris, Discovery Series A -> WBD,
    # Westar -> Evergy, AmSurg -> Envision Healthcare Corp. The other side (Linde AG, Upjohn, WarnerMedia, Great Plains, old Envision,
    # Discovery Series C) keeps its own exit where it was an S&P 500 member.
    "LIN": [todf(("PX", "RPC"), "LIN"), todf(("PX_late", "PX"), "LIN", b="2018-10-30"), keep("LIN", a="2018-10-31")],   # PX's last trade 10-30 (its 10-31 bar is a placeholder)
    "VTRS": [keep("MYL", b="2020-11-16", ent="VTRS"), keep("VTRS", a="2020-11-17")],
    "WBD": [keep("DISCA", b="2022-04-08", ent="WBD"), keep("WBD", a="2022-04-11")],
    "EVRG": [todf(("WR_pre", "EVRG"), "EVRG"), keep("EVRG", a="2018-06-05")],
    "EVHC": [todf(("AMSG_pre", "EVHC"), "EVHC"), keep("EVHC", a="2016-12-02")],
    "MNK": [todf(("MNK", "MNKTQ"), "MNK"), todf(("MNK_late", "MNK"), "MNK")],
    "SNDK@2016": [todf(("SNDK", "SNDK"), "SNDK@2016"), todf(("SNDK_late", "SNDK@2016"), "SNDK@2016")],
    # Baker Hughes Inc -> BHGE Class A 1:1 + $17.50 special dividend (2017-07-03 close; BHGE trades from 07-05): merger rule B
    "BKR": [todf(("BHI", "BHI"), "BKR"), keep("BKR", a="2017-07-05")],
    "FTI": [todf(("FTI", "FTI"), "FTI", b="2017-01-13"), keep("FTI", a="2017-01-17")],
    "APTV": [todf(("DLPH_early", "APTV"), "APTV", b="2017-11-16"), keep("APTV", a="2017-11-17")],
    # Under Armour: until 2016-12-06 class A traded as "UA" and class C as "UA.C"; on 2016-12-07 they became UAA and UA.
    # The literal-ticker download therefore has the two classes SWAPPED for 2016-04-08..2016-12-06 (Yahoo: UA=26.49, UAA=31.40 on 2016-10-27)
    "UAA": [todf(("UA", "UAA"), "UAA", b="2016-04-07"), keep("UA", a="2016-04-08", b="2016-12-06", ent="UAA"), keep("UAA", a="2016-12-07")],
    "UA": [keep("UAA", a="2016-04-08", b="2016-12-06", ent="UA"), keep("UA", a="2016-12-07")],
    # JCI/Tyco 2016 was a REVERSE merger: Tyco was the legal survivor (0.955 consolidation) and took the JCI ticker. Old Johnson Controls
    # (ticker JCI until 2016-09-02) is a separate company that exits with $5.7293 + 0.8357 new shares (10-Q FY2017 Q3).
    "JCI@2016": [keep("JCI", b="2016-09-02", ent="JCI@2016")],
    "JCI": [todf(("TYC_pre", "JCI"), "JCI"), keep("JCI", a="2016-09-06")],
    "BBWI": [keep("LB", b="2021-08-02", ent="BBWI"), keep("BBWI", a="2021-08-03")],   # L Brands renamed BBWI after the VSCO spin; "LB" later = LandBridge
    "SNDK": [keep("SNDK", a="2024-01-01")],
}
drop = set(plan) | {"ARNC", "SPRU", "JXJT", "NXH", "RPC", "MNKTQ", "CCEP", "LB", "PX", "MYL", "DISCA", "BHI"}
p2 = pd.concat([p[~p.symbol.isin(drop)][COLS]] + [pd.concat(v, ignore_index=True).drop_duplicates("date") for v in plan.values()], ignore_index=True)
p2 = p2.sort_values(["symbol", "date"]).reset_index(drop=True)
log("joined panel", p2.shape, p2.symbol.nunique(), "dup sym/date:", int(p2.duplicated(["symbol", "date"]).sum()))

# ---------------------------------------------------------------- 3. membership v2 (relabels, split spells) and v3 (Aug-Nov 2026 changes) (NB03 cells 14, 15, 19, 28, 30)
m2 = mem.copy()
xlc0 = str(p.loc[p.symbol == "XLC", "date"].min().date())   # XLC launched 2018-06-19; its window started 2016 like the other ETFs
m2.loc[m2.ticker == "XLC", "min"] = xlc0
m2["entity"] = m2.entity.replace({"JXJT": "LLL", "SPRU": "XL", "RPC": "LIN", "PX": "LIN", "NXH": "BBBY", "MNKTQ": "MNK", "ARNC": "HWM", "LB": "BBWI",
                                  "MYL": "VTRS", "DISCA": "WBD"})   # merger rule B
m2.loc[(m2.ticker == "LIN") & (m2["min"] == "2018-11-06"), "min"] = "2018-10-31"   # membership file's 2018-10-31 row lists neither PX nor LIN; Wikipedia gives LIN
# "Date added" 1992-07-01 (= Praxair's) and its change log has no Praxair/Linde entry: one continuous member (merger rule B)
m2.loc[m2.ticker == "LB", "max"] = "2021-08-02"   # no S&P change for LB in July 2021 (Wikipedia changes list only BBWI's removal 2024-10-01): continuous with BBWI
m2.loc[(m2.ticker == "CCEP") & (m2["max"] <= "2016-12-31"), "entity"] = "CCE"
m2.loc[(m2.ticker == "SNDK") & (m2["max"] <= "2016-12-31"), "entity"] = "SNDK@2016"


def split_spell(m, tk, cut_last, first_new, ent_old, ent_new):
    r = m[m.ticker == tk].iloc[0].copy(); m = m[m.ticker != tk]
    a = r.copy(); a["max"] = cut_last; a["entity"] = ent_old
    b = r.copy(); b["min"] = first_new; b["entity"] = ent_new
    return pd.concat([m, pd.DataFrame([a, b])], ignore_index=True)


m2 = split_spell(m2, "IR", "2020-03-02", "2020-03-03", "TT", "IR")       # S&P: Gardner Denver (new IR) added 2020-03-03; old IR plc stayed as TT
m2 = split_spell(m2, "BHGE", "2017-07-03", "2017-07-05", "BHI", "BKR")   # Baker Hughes Inc until the GE merger
m2 = split_spell(m2, "JCI", "2016-09-02", "2016-09-06", "JCI@2016", "JCI")   # old Johnson Controls until the Tyco reverse merger
if not (m2.ticker == "TYC").any():                                           # Tyco was an S&P 500 member until 2016-09-02; lost in the universe build
    m2 = pd.concat([m2, pd.DataFrame([dict(ticker="TYC", run=np.nan, min="2015-06-04", max="2016-09-02", entity="JCI", w0="2014-04-30", w1="2017-01-10")])], ignore_index=True)
for tk, ent in [("IR", "TT"), ("BHGE", "BHI"), ("JCI", "JCI@2016")]:
    i = m2[(m2.ticker == tk) & (m2.entity == ent)].index; m2.loc[i, "w1"] = (pd.to_datetime(m2.loc[i, "max"]) + pd.Timedelta(days=130)).dt.strftime("%Y-%m-%d")
for tk, ent in [("IR", "IR"), ("BHGE", "BKR"), ("JCI", "JCI")]:
    i = m2[(m2.ticker == tk) & (m2.entity == ent)].index; m2.loc[i, "w0"] = (pd.to_datetime(m2.loc[i, "min"]) - pd.Timedelta(days=400)).dt.strftime("%Y-%m-%d")
m2.loc[(m2.ticker == "BHGE") & (m2.entity == "BHI"), "entity"] = "BKR"   # merger rule B: BHI history continues as BKR (spells still meet 07-03/07-05)
m2.to_csv(f"{OUT}/membership_windows_v2.csv", index=False)
m_ca = m2.copy()                                            # relabels are not renames: stop them acting as rename links for corporate actions
fix = (m_ca.ticker == "CCEP") & (m_ca.entity == "CCE") | (m_ca.ticker == "SNDK") & (m_ca.entity == "SNDK@2016")
m_ca.loc[fix, "ticker"] = m_ca.loc[fix, "entity"]
m_ca.loc[(m_ca.ticker == "BHGE") & (m_ca["max"] == "2017-07-03"), "ticker"] = "BHI"   # Alpaca files Baker Hughes Inc actions under BHI
# ticker JCI belongs to old Johnson Controls until 2016-09-02 and to the combined company after: no overlap for corporate actions
m_ca.loc[(m_ca.ticker == "JCI") & (m_ca.entity == "JCI@2016"), "w1"] = "2016-09-02"
m_ca.loc[(m_ca.ticker == "JCI") & (m_ca.entity == "JCI"), "w0"] = "2016-09-03"

END_FILE, END = "2026-08-18", str(cal[-1].date())
m3 = m2.copy()
m3.loc[m3["max"] == END_FILE, "max"] = END
for tk, last_d in {"TAP": "2026-09-18", "TTD": "2026-09-18", "BLDR": "2026-09-18", "WBD": "2026-10-05", "CTVA": "2026-10-05", "KVUE": "2026-10-29"}.items():
    i = m3[(m3.ticker == tk) & (m3["max"] == END)].index
    m3.loc[i, "max"] = last_d; m3.loc[i, "w1"] = (pd.Timestamp(last_d) + pd.Timedelta(days=130)).strftime("%Y-%m-%d")
for tk, d0 in [("BE", "2026-09-21"), ("P", "2026-09-21"), ("ILMN", "2026-09-21"), ("VYLR", "2026-10-01"), ("TWLO", "2026-10-06"), ("OKTA", "2026-10-30")]:
    if ((m3.ticker == tk) & (m3["max"] == END)).any(): log("already open", tk); continue
    m3 = pd.concat([m3, pd.DataFrame([dict(ticker=tk, run=np.nan, min=d0, max=END, entity=tk,
                    w0=(pd.Timestamp(d0) - pd.Timedelta(days=400)).strftime("%Y-%m-%d"), w1="2027-04-06")])], ignore_index=True)
m3.loc[m3.ticker == "KVUE", "max"] = "2026-11-03"          # S&P: Okta replaced Kenvue before the open on 2026-11-04 (press.spglobal.com 2026-10-30)
m3.loc[(m3.ticker == "OKTA") & (m3["max"] == END), "min"] = "2026-11-04"
m3.to_csv(f"{OUT}/membership_windows_v3.csv", index=False)
log("membership v2", m2.shape, "v3", m3.shape)

# ---------------------------------------------------------------- 4. total returns + reconcile against Alpaca (NB03 cells 15, 19, 20)
q = add_life(p2.copy(), pos)
t = R.total_returns(q[["symbol", "date", "c"]], CA, q.prev_ok, m_ca)
for c in t.columns: q[c] = t[c].to_numpy()
q["r"], q["why"] = R.reconcile(q, CA)
manual_keys = set()
for f_, dc in [("manual_dividends.csv", "ex_date"), ("manual_splits.csv", "ex_date"), ("manual_spin_offs.csv", "ex_date")]:
    mf = pd.read_csv(f"{CA}/{f_}"); sc = "source_symbol" if "source_symbol" in mf else "symbol"
    manual_keys |= set(zip(mf[sc].str.replace(".", "-", regex=False), pd.to_datetime(mf[dc])))
mk = pd.Series([k in manual_keys for k in zip(q.symbol, q.date)], index=q.index)
ov = mk & q.prev_ok & q.r_tr.notna() & q.why.isin(["unresolved", "agree"]) & (q.r.isna() | ((q.r - q.r_tr).abs() > 1e-9))
q.loc[ov, "r"] = q.loc[ov, "r_tr"]; q.loc[ov, "why"] = "manual_correction_own"
log("sourced corrections that overrode Alpaca's adjusted series:", q[ov][["symbol", "date"]].astype(str).values.tolist())
q.loc[~q.prev_ok, "why"] = "no_return_first_gap_or_filler"
log("why:", q.why.value_counts().to_dict())
log("blank where a return should exist:", q[q.r.isna() & q.prev_ok][["symbol", "date", "why"]].astype(str).values.tolist())
cov2 = coverage(q, m2, cal); cov2.to_csv(f"{OUT}/membership_price_coverage.csv", index=False)
log("spells under 99% coverage:", cov2[cov2.pct < 99].values.tolist())
v1cols = ["symbol", "date", "o", "h", "l", "c", "v", "trades", "vwap", "life", "r", "why", "r_tr", "r_alp", "split_mult", "dividend", "c_adj", "asof_date"]
v1 = q[v1cols].copy(); v1["asof_date"] = v1.asof_date.astype(str)
v1.to_parquet(f"{OUT}/daily_v1.parquet", index=False)

# ---------------------------------------------------------------- 5. delisting returns (NB03 cells 18, 22-25)
life_ = q.groupby("symbol").date.agg(["min", "max"]).rename(columns={"min": "life_first", "max": "life_last"})
win_ = R.symbol_windows(CA, life_.index, m2)
last = q.groupby("symbol").date.max()
ended = last[last < cal[-1] - pd.Timedelta(days=10)]
mspan = m2.groupby("entity")["max"].max()
cm = pd.read_parquet(f"{CA}/cash_mergers.parquet").assign(kind="cash")
sm = pd.read_parquet(f"{CA}/stock_mergers.parquet").assign(kind="stock")
scm = pd.read_parquet(f"{CA}/stock_and_cash_mergers.parquet").assign(kind="stock+cash")
mg = pd.concat([cm.rename(columns={"rate": "cash_rate"}), sm, scm], ignore_index=True)
mg["sym"] = mg.acquiree_symbol.str.replace(".", "-", regex=False); mg["eff"] = pd.to_datetime(mg.effective_date)
tick_of = win_.groupby("entity").ticker.apply(set)
lastbar = q[q.v > 0].groupby("symbol").agg(last_date=("date", "max"))
lastbar["last_close"] = q[q.v > 0].groupby("symbol").c.last()
rows = []
for ent in ended.index:
    ld = lastbar.loc[ent, "last_date"] if ent in lastbar.index else None
    ticks = tick_of.get(ent, {ent}) | {ent}
    cand = mg[mg.sym.isin(ticks) & (mg.eff >= ld - pd.Timedelta(days=10)) & (mg.eff <= ld + pd.Timedelta(days=40))] if ld is not None else mg.iloc[0:0]
    # Alpaca can list one deal as several rows (DO: a cash-only row AND the full cash+stock row): take the most complete
    c0 = cand.assign(pri=cand.kind.map({"stock+cash": 0, "stock": 1, "cash": 2})).sort_values(["eff", "pri"]).head(1)
    rows.append(dict(entity=ent, last_date=ld, last_close=lastbar.loc[ent, "last_close"] if ld is not None else None,
                     member_until=mspan.get(ent), kind=c0.kind.iloc[0] if len(c0) else None,
                     acquirer=c0.acquirer_symbol.iloc[0] if len(c0) else None, cash=c0.cash_rate.iloc[0] if len(c0) else None,
                     stock_rate=c0.acquirer_rate.iloc[0] if len(c0) else None, eff=c0.eff.iloc[0] if len(c0) else None))
dl = pd.DataFrame(rows).sort_values("last_date")
acq_close = q.set_index(["symbol", "date"]).c


def acquirer_px(acq, d):
    """Acquirer close on the target's LAST trading day (same moment as the target's last price), else its first close within 10 days after."""
    force = acq.startswith("alpaca:")                       # ticker reused in our panel by a different entity (CCE) or not yet linked (WBD)
    acq = acq[7:] if force else acq
    px = None if force else acq_close.get((acq.replace(".", "-"), d))
    if px is not None: return px, d
    if not force and acq in acq_close.index.get_level_values(0):          # panel entity that only starts trading a few days later (BKR, LIN)
        s_ = acq_close.loc[acq]; s_ = s_[(s_.index >= d) & (s_.index <= d + pd.Timedelta(days=10))]
        if len(s_): return float(s_.iloc[0]), s_.index[0]
    b_ = get_bars(acq, d.strftime("%Y-%m-%d"), (d + pd.Timedelta(days=10)).strftime("%Y-%m-%d"), (d + pd.Timedelta(days=10)).strftime("%Y-%m-%d"), "raw")
    return (b_[0]["c"], pd.Timestamp(b_[0]["t"][:10])) if b_ else (np.nan, None)


def deal_value(r):
    v = r.cash if pd.notna(r.cash) else 0.0
    if r.kind in ("stock", "stock+cash") and pd.notna(r.stock_rate):
        px, d_ = acquirer_px(str(r.acquirer), r.last_date)
        v += r.stock_rate * px
    return v


mt = dl[dl.kind.notna()].copy()
mt["value"] = mt.apply(deal_value, axis=1)
mt["terminal_r"] = mt.value / mt.last_close - 1
psky = bar("PSKY", "2025-08-07")
log("PSKY", psky)
w1 = m2.groupby("entity").w1.max()
dlist = dl.merge(mt[["entity", "value", "terminal_r"]], on="entity", how="left")
dlist["basis"] = np.where(dlist.kind.notna(), "deal terms from Alpaca corporate actions", "no deal row: assumed acquisition, price had converged (terminal 0) - unverified")
dlist["delist_r"] = dlist.terminal_r.where(dlist.kind.notna(), 0.0)


def setr(e, r, basis):
    i = dlist.entity == e; dlist.loc[i, "delist_r"] = r; dlist.loc[i, "basis"] = basis


for e in ["SIVB", "SBNY", "FRC"]: setr(e, -1.0, "bank failure: FDIC receivership, common shareholders wiped out")
for e in ["FTR", "ENDP"]: setr(e, -1.0, "bankruptcy, equity cancelled (after its S&P label window)")
# PARA Class B: $15 cash OR 1 PSKY; cash elections oversubscribed -> 285,889,212 of ~633,631,183 Class B shares got cash (8-K12B,
# sec.gov/Archives/edgar/data/2041610/000119312525175046). Value = what the average Class B share received. Range: all-stock +6.3% .. cash-elector +24.4%.
PARA_CASH = 285889212 / (469241289 + 17059865 + 147330029)
setr("PARA", (PARA_CASH * 15.0 + (1 - PARA_CASH) * psky[0]) / 11.04 - 1,
     f"Skydance deal: average Class B consideration, {PARA_CASH:.4f} x $15 cash + {1 - PARA_CASH:.4f} x PSKY first close {psky[0]} (8-K12B proration)")
# Non-tradable payment rights: valued at what the market implied on the last day (last close - cash), i.e. no information from after the exit
setr("WBA", 0.0, "cash $11.45 + non-transferable right up to $3.00 (VillageMD proceeds); right valued at market-implied $0.53 (last close 11.98 - 11.45). Range -4.4% (right worth 0) .. +20.6% (full $3)")
setr("HOLX", 0.0, "cash $76 + non-tradable CVR up to $3.00 (Breast Health revenue FY26/27); CVR valued at market-implied $0.01. Range -0.0% (0) .. +3.9% (full $3)")
for e, why in [("DO", "Noble deal: $5.65 cash + 0.2316 NE per share (Alpaca stock+cash row), NE priced on DO's last day"),
               ("TGNA", "Nexstar deal closed 2026-03-19 at $22.00 cash, same day as FCC approval; spread had not closed (verified)"),
               ("PLL", "Sayona merger -> Elevra: 0.35133 ELVR ADS per PLL share; ELVR's first US close (2025-09-02) used, no ADS trade earlier"),
               ("CMA", "Fifth Third deal: 1.8663 FITB per CMA, FITB priced on CMA's last day (both closes set in the same index-change auction)")]:
    dlist.loc[dlist.entity == e, "basis"] = why
# Takeovers with no Alpaca deal row (mostly 2016-2020): terms read from each completion 8-K (manual_exit_terms.csv, one source URL per row)
mt_ = pd.read_csv(f"{CA}/manual_exit_terms.csv")
for t_ in mt_.itertuples(index=False):
    i = dlist.entity == t_.entity
    if not i.any(): log("exit terms for an entity with no exit:", t_.entity); continue
    ld_, lc_ = pd.Timestamp(dlist.loc[i, "last_date"].iloc[0]), float(dlist.loc[i, "last_close"].iloc[0])
    v_, pxd = float(t_.cash) + float(t_.cvr_value), None
    if isinstance(t_.acquirer, str) and t_.acquirer:
        px, pxd = acquirer_px(t_.acquirer, pd.Timestamp(t_.px_date) if isinstance(t_.px_date, str) and t_.px_date else ld_)
        v_ += float(t_.ratio) * px
    setr(t_.entity, v_ / lc_ - 1, f"{t_.note}; value {v_:.4f} (acquirer {t_.acquirer or '-'} priced {pxd.date() if pxd is not None else '-'}) | {t_.source_url}")
    dlist.loc[i, "value"] = v_
setr("ABMD", 0.0, "J&J deal: $380 cash + non-tradeable CVR up to $35; CVR valued at market-implied (last close - cash) | "
     "https://www.sec.gov/Archives/edgar/data/815094/000119312522311074/d353287d8k.htm")
for e in ["MNK", "BBBY"]:
    dlist.loc[dlist.entity == e, "basis"] = "NOT an exit: our price window ends here (end of label window); the company kept trading. delist_r 0 is never used"
miss_ = dlist[dlist.kind.isna() & ~dlist.entity.isin(set(mt_.entity) | {"ABMD", "MNK", "BBBY", "SIVB", "SBNY", "FRC", "FTR", "ENDP"})]
log("exits still without sourced terms:", miss_[["entity", "last_date", "member_until"]].astype(str).values.tolist())
log("manual exit values:", dlist[dlist.entity.isin(mt_.entity)][["entity", "delist_r"]].round(4).values.tolist())
# Election deal with no proration (FL: $24 cash OR 0.1168 DKS): FL's last price had converged to the cash leg, so cash is what the marginal holder got
fl_last = dlist.loc[dlist.entity == "FL", "last_close"]
if len(fl_last): setr("FL", 24.0 / float(fl_last.iloc[0]) - 1, "Dick's deal: election $24 cash or 0.1168 DKS; last price converged to the $24 cash leg (market-revealed)")
dlist["in_label_window"] = dlist.apply(lambda r: pd.notna(w1.get(r.entity)) and r.last_date <= pd.Timestamp(w1.get(r.entity)), axis=1)
dlist.to_csv(f"{OUT}/delisting_returns.csv", index=False)
log("delistings", len(dlist), "in window", int(dlist.in_label_window.sum()))

# ---------------------------------------------------------------- 6. point-in-time GICS by entity (build/sectors.py)
g = pd.read_csv(f"{DI}/gics_history_wikipedia.csv", parse_dates=["snap"])
cur = pd.read_csv(f"{DI}/wikipedia_sp500_current_2026-11-29.csv")
g = pd.concat([g, pd.DataFrame({"snap": pd.Timestamp("2026-11-29"), "ticker": cur.Symbol.str.replace(".", "-", regex=False), "gics": cur["GICS Sector"]})])
# dated classification at a company switch, between quarterly snapshots: combined Johnson Controls entered as Auto Parts & Equipment
# (S&P DJI release 2016-08-25, press.spglobal.com/2016-08-25-Mettler-Toledo-International-Set-to-Join-the-S-P-500-...)
g = pd.concat([g, pd.DataFrame({"snap": [pd.Timestamp("2016-09-06")], "ticker": ["JCI"], "gics": ["Consumer Discretionary"]})], ignore_index=True)
g["gics"] = g.gics.replace({"Telecommunication Services": "Communication Services", "Telecommunications Services": "Communication Services",
                            "Communications Services": "Communication Services"})
mm = m3.copy(); mm["min"] = pd.to_datetime(mm["min"]); mm["max"] = pd.to_datetime(mm["max"])
ALIAS = {"DPS": "KDP", "LUK": "JEF", "WYN": "WYND", "HCN": "WELL", "PCLN": "BKNG", "CBG": "CBRE", "COH": "TPR", "DLPH": "APTV",
         "TSO": "ANDV", "BHI": "BHGE", "YHOO": "AABA", "AA": "ARNC", "MHFI": "SPGI", "ACE": "CB", "KORS": "CPRI", "Q": "IQV", "UA-C": "UA"}
g["ticker"] = g.ticker.where(~(g.ticker.isin(ALIAS) & (g.snap < "2026-01-01")) | (g.ticker == "Q") & (g.snap > "2025-01-01"), g.ticker.map(ALIAS))
x = g.merge(mm[["ticker", "entity", "min", "max"]], on="ticker", how="left")
hit = x[(x.snap >= x["min"] - pd.Timedelta(days=100)) & (x.snap <= x["max"] + pd.Timedelta(days=100))].copy()
# a reused ticker can match two spells within 100 days (JCI 2016: old Johnson Controls to 09-02, combined company from 09-06):
# give the snapshot to the spell that held the ticker ON the snapshot date, else the nearest one (was: whichever came first)
hit["dist"] = np.maximum((hit["min"] - hit.snap).dt.days, 0) + np.maximum((hit.snap - hit["max"]).dt.days, 0)
hit = hit.sort_values(["snap", "ticker", "dist"]).drop_duplicates(["snap", "ticker"])
sec = hit[["snap", "entity", "gics"]].drop_duplicates(["snap", "entity"]).sort_values(["entity", "snap"])
sec.to_csv(f"{OUT}/sector_snapshots_by_entity.csv", index=False)
log("sector snapshot rows", len(sec), "unmapped", len(g) - len(hit))

# ---------------------------------------------------------------- 7. v2 = v1 + sector + in_index + delisting return (build/build_panel_v2.py)
pv = v1.copy(); pv["date"] = pv.date.astype("datetime64[ns]")
sec = sec.sort_values("snap"); sec["snap"] = sec.snap.astype("datetime64[ns]")
dl2 = dlist.copy(); dl2["last_date"] = pd.to_datetime(dl2.last_date).astype("datetime64[ns]")
pv = pv.sort_values(["date", "symbol"])
pv = pd.merge_asof(pv, sec.rename(columns={"snap": "date", "entity": "symbol"}), on="date", by="symbol", direction="backward")
first = sec.groupby("entity").gics.first()
miss = pv.gics.isna() & ~pv.symbol.isin(ETF)
pv.loc[miss, "gics"] = pv.loc[miss, "symbol"].map(first)
pv["sector_source"] = np.where(miss & pv.gics.notna(), "backfilled_first_snapshot", np.where(pv.gics.notna(), "point_in_time", "none"))
pv["in_index"] = False
mm["min"] = mm["min"].astype("datetime64[ns]"); mm["max"] = mm["max"].astype("datetime64[ns]")
for r in mm.itertuples():
    if r.entity in ETF: continue
    pv.loc[(pv.symbol == r.entity) & (pv.date >= r.min) & (pv.date <= r.max), "in_index"] = True
pv = pv.merge(dl2[["entity", "last_date", "delist_r", "basis"]].rename(columns={"entity": "symbol", "last_date": "date", "basis": "delist_basis"}),
              on=["symbol", "date"], how="left")
pv = pv.sort_values(["symbol", "date"]).reset_index(drop=True)
pv.to_parquet(f"{OUT}/daily_v2.parquet", index=False)
day = pv[pv.in_index].groupby("date").size()
log("v2", pv.shape, "in-index names/day", day.min(), day.max())

# ---------------------------------------------------------------- 8. v3 = Alpaca's wrong March 2020 closes replaced (notebook 04 cell 13; fixes from checks/close_fixes_mar2020.csv)
def derive_march(p):
    """Notebook 04 cells 7, 8, 10, 11: Alpaca's daily closes on 2020-03-09/12/16/18 are wrong (post-DST bar boundary).
    Fix = Yahoo close scaled to Alpaca's split basis on calm February days (if off > 0.25%); where Yahoo is missing or
    doesn't match the company, the last regular-session trade from Alpaca minute bars (if off > 1%)."""
    import yfinance as yf
    def bars_min(sym, start, end, asof):
        out, tok = [], None
        while True:
            prm = dict(symbols=sym, timeframe="1Min", start=start, end=end, adjustment="raw", feed="sip", limit=10000, asof=asof)
            if tok: prm["page_token"] = tok
            for _ in range(4):
                r = requests.get("https://data.alpaca.markets/v2/stocks/bars", headers=H, params=prm, timeout=60)
                if r.status_code == 200: break
                time.sleep(3)
            j = r.json(); b = j.get("bars") or {}
            for s_, v in b.items():
                for x in v: x["symbol"] = s_
                out += v
            tok = j.get("next_page_token")
            if not tok: return pd.DataFrame(out)
    def rth_daily(df, close_minute):
        t = pd.to_datetime(df.t, utc=True).dt.tz_convert("America/New_York")
        df = df.assign(et=t, date=t.dt.tz_localize(None).dt.normalize()); tt = df.et.dt.strftime("%H:%M")
        df = df[(tt >= "09:30") & (tt <= close_minute)]
        return df.sort_values("et").groupby(["symbol", "date"]).agg(c=("c", "last")).reset_index()
    win = p[p.date.between("2020-02-03", "2020-04-30")][["symbol", "date", "c", "v"]]
    syms = sorted(win.symbol.unique())
    Y = yf.download(syms, start="2020-02-03", end="2020-05-01", auto_adjust=False, progress=False, threads=True)["Close"]
    Y = Y.stack().rename("c_y").reset_index().rename(columns={"Date": "date", "Ticker": "symbol"}); Y["date"] = pd.to_datetime(Y.date); Y["date"] = Y.date.dt.tz_localize(None) if Y.date.dt.tz is not None else Y.date
    w = win.merge(Y, on=["symbol", "date"], how="left")
    calm = w[w.date.between("2020-02-03", "2020-02-21")].groupby("symbol").apply(lambda x: (x.c / x.c_y).median())
    w["c_y_adj"] = w.c_y * w.symbol.map(calm); w["off"] = w.c / w.c_y_adj - 1
    outside = w[~w.date.between("2020-03-09", "2020-03-24")]
    persist = outside[outside.off.abs() > 0.0025].groupby("symbol").size(); yahoo_suspect = set(persist[persist > 5].index)
    log("March fix: Yahoo not trusted for", sorted(yahoo_suspect))
    BAD_DATES = pd.to_datetime(["2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18"])
    fy = w[w.date.between("2020-03-09", "2020-03-24") & (w.off.abs() > 0.0025) & ~w.symbol.isin(yahoo_suspect) & w.c_y_adj.notna()][["symbol", "date", "c", "c_y_adj"]]
    fy = fy.assign(source="yahoo_close_scaled").rename(columns={"c": "c_alpaca_daily", "c_y_adj": "c_fixed"})
    TICK2020 = {"CTRA": "COG", "HWM": "ARNC", "RTX": "UTX", "PARA": "VIAC", "SW": "WRK", "EXE": "CHK", "DAY": "CDAY", "ESV": "VAL",
                "VTRS": "MYL", "WBD": "DISCA"}   # merger rule B: in March 2020 these histories traded under the old ticker
    need = win[win.date.isin(BAD_DATES) & (win.v > 0) & (~win.symbol.isin(set(w[w.c_y.notna()].symbol)) | win.symbol.isin(yahoo_suspect))][["symbol", "date", "c"]]
    mins = []
    for s in sorted(need.symbol.unique()):
        b = bars_min(s.replace("-", "."), "2020-03-09", "2020-03-19", "2020-03-19")
        if len(b): mins.append(rth_daily(b, "15:59"))
    mn = pd.concat(mins) if mins else pd.DataFrame(columns=["symbol", "date", "c"]); mn["symbol"] = mn.symbol.str.replace(".", "-", regex=False)
    need = need.merge(mn.rename(columns={"c": "c_min"}), on=["symbol", "date"], how="left")
    fm = need[((need.c / need.c_min - 1).abs() > 0.0025) & ~need.symbol.isin(TICK2020)].rename(columns={"c": "c_alpaca_daily", "c_min": "c_fixed"})
    fm = fm.assign(source="alpaca_minute_last_trade_1559")
    ex = []
    for e, tk in TICK2020.items():                              # ticker of the time
        b = bars_min(tk, "2020-03-09", "2020-03-19", "2020-03-19")
        if len(b): x = rth_daily(b, "15:59"); x["symbol"] = e; ex.append(x)
    ex = pd.concat(ex) if ex else pd.DataFrame(columns=["symbol", "date", "c"])
    fe = win[win.symbol.isin(TICK2020) & win.date.isin(BAD_DATES)][["symbol", "date", "c"]].merge(ex.rename(columns={"c": "c_min"}), on=["symbol", "date"])
    fe = fe.rename(columns={"c": "c_alpaca_daily", "c_min": "c_fixed"}).assign(source="alpaca_minute_last_trade_1559 (ticker of the time)")
    mins_all = pd.concat([fm, fe]); mins_all = mins_all[(mins_all.c_alpaca_daily / mins_all.c_fixed - 1).abs() > 0.01]
    out = pd.concat([fy, mins_all], ignore_index=True)[["symbol", "date", "c_alpaca_daily", "c_fixed", "source"]]
    out["pct_alpaca_vs_fixed"] = ((out.c_alpaca_daily / out.c_fixed - 1) * 100).round(3)
    return out


if DERIVE_MARCH:
    fm_ = derive_march(pv); fm_.to_csv(f"{OUT}/close_fixes_mar2020_derived.csv", index=False)
    sv_ = pd.read_csv(f"{D}/checks/close_fixes_mar2020.csv", parse_dates=["date"]); sv_["symbol"] = sv_.symbol.replace({"LB": "BBWI", "PX": "LIN", "MYL": "VTRS", "DISCA": "WBD"})
    j_ = sv_.merge(fm_, on=["symbol", "date"], how="outer", suffixes=("_saved", "_derived"), indicator=True)
    both_ = j_[j_._merge == "both"]
    log("March fixes derived", len(fm_), "| saved", len(sv_), "| both", len(both_), "| only saved", int((j_._merge == "left_only").sum()),
        "| only derived", int((j_._merge == "right_only").sum()), "| |c_fixed diff| > 0.1%:", int(((both_.c_fixed_saved / both_.c_fixed_derived - 1).abs() > 0.001).sum()))
    j_[j_._merge != "both"][["symbol", "date", "_merge"]].astype(str).to_csv(f"{OUT}/close_fixes_mar2020_unmatched.csv", index=False)
    march = fm_
else:
    march = pd.read_csv(f"{DI}/checks/close_fixes_mar2020.csv", parse_dates=["date"])
fixes = pd.concat([march, pd.read_csv(f"{DI}/checks/close_fixes_other.csv", parse_dates=["date"])], ignore_index=True)   # other = auction-confirmed (item 3)
fixes["symbol"] = fixes.symbol.replace({"LB": "BBWI", "PX": "LIN", "MYL": "VTRS", "DISCA": "WBD"})          # L Brands is stored as BBWI (one company)
fixes = fixes.drop_duplicates(["symbol", "date"], keep="last")
fmap = fixes.set_index(["symbol", "date"]).c_fixed
key = pv.set_index(["symbol", "date"]).index
hit = key.isin(fmap.index)
prev_c_old = pv.groupby("symbol").c.shift()
imp = np.where(pv.why == "dividend_from_alpaca", (1 + pv.r_alp) * prev_c_old - pv.c * pv.split_mult, 0.0)   # Alpaca's implied cash that day
pv["dividend_used"] = pv.dividend + np.nan_to_num(imp)
pv.loc[hit, "c_alpaca_daily_orig"] = pv.loc[hit, "c"]
pv.loc[hit, "c"] = fmap.reindex(key[hit]).to_numpy()
prev_c = pv.groupby("symbol").c.shift()
same_life = (pv.groupby("symbol").life.shift() == pv.life) & pv.r_tr.notna()
r_new = (pv.c * pv.split_mult + pv.dividend_used) / prev_c - 1
touch = hit | pd.Series(hit, index=pv.index).groupby(pv.symbol).shift(1, fill_value=False).to_numpy()
upd = touch & same_life
pv.loc[upd, "r_tr"] = r_new[upd]; pv.loc[upd, "r"] = r_new[upd]
pv.loc[upd, "why"] = np.where(pv.loc[upd, "date"].between("2020-03-01", "2020-03-31"), "close_fixed_mar2020", "close_fixed_auction")
# keep each company's rows only inside its windows [w0, w1] (ETFs: all). Drops other companies reusing an old ticker
# (DTV 2016-19, PLL = Piedmont Lithium, LB = LandBridge) and placeholder tails after a company stopped trading
win3 = m3.groupby("entity")[["w0", "w1"]].agg(list)
keep_ = pd.Series(False, index=pv.index)
for e_, (w0s, w1s) in win3.iterrows():
    i_ = pv.symbol == e_
    for a0, a1 in zip(w0s, w1s): keep_ |= i_ & (pv.date >= pd.Timestamp(a0)) & (pv.date <= pd.Timestamp(a1))
keep_ |= pv.symbol.isin(ETF)
lastv = pv.symbol.map(pv[pv.v > 0].groupby("symbol").date.max())
keep_ &= ~((pv.v == 0) & (pv.date > lastv))
log("trimmed rows:", int((~keep_).sum()), "| entities removed entirely:", sorted(set(pv.symbol) - set(pv[keep_].symbol)))
pv[~keep_][["symbol", "date", "c", "v"]].to_csv(f"{OUT}/trimmed_rows.csv", index=False)
pv = pv[keep_].reset_index(drop=True)
log("halt days kept with return 0:", pv[pv.v.eq(0) & pv.r.notna()][["symbol", "date"]].astype(str).values.tolist()[:20])
pv.to_parquet(f"{OUT}/daily_v3.parquet", index=False)
log("v3", pv.shape, "fixed closes", int(hit.sum()), "returns recomputed", int(upd.sum()))
for s in ["SPY", "RSP"]:
    log(s, "total return", round((1 + pv[pv.symbol == s].r.fillna(0)).prod() - 1, 4))

# ---------------------------------------------------------------- 9. compare with the panel in use
old = pd.read_parquet(f"{D}/panel/daily_v4.parquet")
old["date"] = pd.to_datetime(old.date).astype("datetime64[ns]")
cmp_ = old.merge(pv, on=["symbol", "date"], how="outer", suffixes=("_old", "_new"), indicator=True)
# c_adj / r_alp (Alpaca's adjusted series, used only as a cross-check) can differ: Alpaca re-adjusts history after later dividends/splits
rep = {"rows_old": len(old), "rows_new": len(pv), "only_old": int((cmp_._merge == "left_only").sum()), "only_new": int((cmp_._merge == "right_only").sum()),
       "cols_only_old": sorted(set(old.columns) - set(pv.columns)), "cols_only_new": sorted(set(pv.columns) - set(old.columns))}
b = cmp_[cmp_._merge == "both"]
for c in ["o", "h", "l", "c", "v", "vwap", "c_adj", "r", "r_tr", "r_alp", "split_mult", "dividend", "dividend_used", "delist_r"]:
    a_, n_ = b[c + "_old"].astype(float), b[c + "_new"].astype(float)
    diff = ~(np.isclose(a_, n_, rtol=1e-9, atol=1e-12) | (a_.isna() & n_.isna()))
    rep[c] = int(diff.sum())
    if diff.any(): b[diff][["symbol", "date", c + "_old", c + "_new"]].to_csv(f"{OUT}/diff_{c}.csv", index=False)
for c in ["why", "in_index", "gics", "sector_source", "life", "asof_date", "delist_basis"]:
    both_null = b[c + "_old"].isna() & b[c + "_new"].isna()
    ne = (b[c + "_old"].astype(str) != b[c + "_new"].astype(str)) & ~both_null
    rep[c] = int(ne.sum())
    if ne.any(): b[ne][["symbol", "date", c + "_old", c + "_new"]].to_csv(f"{OUT}/diff_{c}.csv", index=False)
cmp_[cmp_._merge != "both"][["symbol", "date", "_merge"]].to_csv(f"{OUT}/diff_rows.csv", index=False)
for f in ["membership_windows_v2.csv", "membership_windows_v3.csv", "sector_snapshots_by_entity.csv", "panel/delisting_returns.csv"]:
    a_ = pd.read_csv(f"{D}/{f}").astype(str); n_ = pd.read_csv(f"{OUT}/{os.path.basename(f)}").astype(str)
    rep[f] = "identical" if a_.shape == n_.shape and (a_.values == n_.values).all() else f"DIFFERENT {a_.shape} vs {n_.shape}"
json.dump(rep, open(f"{OUT}/compare_with_main.json", "w"), indent=1)
log("COMPARE", json.dumps(rep))
log("DONE", OUT)
