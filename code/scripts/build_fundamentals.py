"""Company fundamentals from the SEC's free XBRL API (data.sec.gov), point-in-time by filing date.
usage: build_fundamentals.py ROOT          (needs open internet: run in Colab; resumable, every step writes to Drive)
Steps
 1. symbol -> SEC id (CIK): Wikipedia 'List of S&P 500 companies' quarterly revisions 2016-2026 (pinned revision ids) plus the
    2026-11-29 constituents file; anything still missing is listed in fundamentals/cik_missing.csv for hand-sourcing
    (fundamentals/cik_manual.csv: symbol,cik,source).
 2. companyfacts JSON for every CIK -> fundamentals/raw/CIK##########.json.gz (skipped if present; <= 5 requests/s).
 3. the facts we use -> fundamentals/facts.parquet: one row per reported value with its period, form and FILED date.
Generic user agent, no personal details."""
import gzip, io, json, os, sys, time
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(sys.argv[1]); D = ROOT / "data"; F = D / "fundamentals"; RAW = F / "raw"; RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "kairos-research/0.1 (personal research)", "Accept-Encoding": "gzip, deflate"}
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)
TAGS = {  # (taxonomy, tag): what it is
    ("us-gaap", "NetIncomeLoss"): "net income", ("us-gaap", "Revenues"): "revenue",
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"): "revenue", ("us-gaap", "SalesRevenueNet"): "revenue",
    ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"): "revenue", ("us-gaap", "GrossProfit"): "gross profit",
    ("us-gaap", "OperatingIncomeLoss"): "operating income", ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"): "operating cash flow",
    ("us-gaap", "Assets"): "assets", ("us-gaap", "Liabilities"): "liabilities", ("us-gaap", "StockholdersEquity"): "equity",
    ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"): "equity incl. minority",
    ("us-gaap", "EarningsPerShareDiluted"): "diluted EPS", ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"): "diluted shares",
    ("dei", "EntityCommonStockSharesOutstanding"): "shares outstanding (cover page)", ("us-gaap", "CommonStockSharesOutstanding"): "shares outstanding",
    ("us-gaap", "PaymentsOfDividends"): "dividends paid", ("us-gaap", "PaymentsForRepurchaseOfCommonStock"): "buybacks",
}

# ---------- 1. CIK map
API = "https://en.wikipedia.org/w/api.php"
def wget(params, tries=8):
    for i in range(tries):
        r = requests.get(API, params=params, headers=UA, timeout=60)
        try:
            return r.json()
        except ValueError:
            time.sleep(10 * (i + 1))
    raise RuntimeError(f"wikipedia kept refusing ({r.status_code})")

def snapshot(ts):
    j = wget(dict(action="query", prop="revisions", titles="List of S&P 500 companies", rvlimit=1, rvstart=ts, rvdir="older",
                  rvprop="ids|timestamp", format="json"))
    rv = next(iter(j["query"]["pages"].values()))["revisions"][0]
    h = wget(dict(action="parse", oldid=rv["revid"], prop="text", format="json"))["parse"]["text"]["*"]
    for t in pd.read_html(io.StringIO(h)):
        cols = [str(c).lower() for c in t.columns]
        if any("cik" in c for c in cols) and any("symbol" in c or "ticker" in c for c in cols):
            t.columns = cols; s = [c for c in cols if "symbol" in c or "ticker" in c][0]; k = [c for c in cols if "cik" in c][0]
            return t[[s, k]].rename(columns={s: "symbol", k: "cik"}).assign(revid=rv["revid"], rev_ts=rv["timestamp"])
    return None

snap_f = F / "cik_wikipedia_snapshots.csv"
snaps = pd.read_csv(snap_f) if snap_f.exists() else pd.DataFrame(columns=["symbol", "cik", "revid", "rev_ts"])
have_ts = set(snaps.rev_ts.str[:7]) if len(snaps) else set()
for y in range(2016, 2027):
    for m in ("01", "04", "07", "10"):
        if f"{y}-{m}" > time.strftime("%Y-%m"):
            continue
        try:
            t = snapshot(f"{y}-{m}-01T00:00:00Z")
        except Exception as e:
            log("snapshot", y, m, "failed", repr(e)[:80]); continue
        if t is None or t.rev_ts.iloc[0][:7] in have_ts:
            continue
        snaps = pd.concat([snaps, t], ignore_index=True); have_ts.add(t.rev_ts.iloc[0][:7]); snaps.to_csv(snap_f, index=False)
        log("snapshot", y, m, t.revid.iloc[0], len(t)); time.sleep(3)
cur = pd.read_csv(D / "wikipedia_sp500_current_2026-11-29.csv").rename(columns={"Symbol": "symbol", "CIK": "cik"})[["symbol", "cik"]]
man_f = F / "cik_manual.csv"
man = pd.read_csv(man_f)[["symbol", "cik"]] if man_f.exists() else pd.DataFrame(columns=["symbol", "cik"])
A = pd.concat([snaps[["symbol", "cik"]], cur, man]); A["symbol"] = A.symbol.astype(str).str.replace(".", "-", regex=False).str.strip()
A["cik"] = pd.to_numeric(A.cik.astype(str).str.extract(r"(\d+)")[0], errors="coerce")
cmap = A.dropna().astype({"cik": int}).drop_duplicates()
P = pd.read_parquet(D / "panel" / "daily_v4.parquet", columns=["symbol", "date", "in_index"])
syms = sorted(P[P.in_index].symbol.unique())
cmap = cmap[cmap.symbol.isin(syms)].sort_values(["symbol", "cik"]); cmap.to_csv(F / "cik_map.csv", index=False)
miss = sorted(set(syms) - set(cmap.symbol))
span = P[P.in_index & P.symbol.isin(miss)].groupby("symbol").date.agg(["min", "max"]).reset_index(); span.to_csv(F / "cik_missing.csv", index=False)
log("CIK map:", cmap.symbol.nunique(), "/", len(syms), "symbols,", cmap.cik.nunique(), "CIKs | missing", len(miss), miss)

# ---------- 2. companyfacts
ciks = sorted(cmap.cik.unique()); t0 = time.time(); n_new = 0
for i, cik in enumerate(ciks):
    f = RAW / f"CIK{cik:010d}.json.gz"
    if f.exists():
        continue
    for k in range(5):
        r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", headers=UA, timeout=120)
        if r.status_code in (200, 404):
            break
        time.sleep(5 * (k + 1))
    (f if r.status_code == 200 else f.with_suffix(".missing")).write_bytes(gzip.compress(r.content) if r.status_code == 200 else str(r.status_code).encode())
    n_new += 1; time.sleep(0.25)
    if n_new % 50 == 0:
        log("companyfacts", i + 1, "/", len(ciks), f"{time.time() - t0:.0f}s")
log("companyfacts done:", len(list(RAW.glob("*.json.gz"))), "files,", len(list(RAW.glob("*.missing"))), "not found")

# ---------- 3. facts table (point-in-time: every reported value keeps its FILED date)
rows = []
for f in sorted(RAW.glob("*.json.gz")):
    j = json.loads(gzip.decompress(f.read_bytes()))
    for (tax, tag) in TAGS:
        for unit, vals in j.get("facts", {}).get(tax, {}).get(tag, {}).get("units", {}).items():
            for v in vals:
                rows.append((int(j["cik"]), tax, tag, unit, v.get("val"), v.get("start"), v.get("end"), v.get("fy"), v.get("fp"),
                             v.get("form"), v.get("filed"), v.get("accn"), v.get("frame")))
facts = pd.DataFrame(rows, columns=["cik", "tax", "tag", "unit", "val", "start", "end", "fy", "fp", "form", "filed", "accn", "frame"])
for c in ("start", "end", "filed"):
    facts[c] = pd.to_datetime(facts[c])
facts.to_parquet(F / "facts.parquet", index=False)
log("facts:", len(facts), "rows,", facts.cik.nunique(), "companies, filed", facts.filed.min().date(), "to", facts.filed.max().date())
print("BUILD_FUNDAMENTALS_DONE", flush=True)
