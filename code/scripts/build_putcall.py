"""usage: build_putcall.py ROOT CODE [PANEL_REL]
Round-2 idea r5, market mood: Cboe put/call ratios (total and equity). History to 2019-10-04 from Cboe's CSV archive,
after that from Cboe's daily statistics files (cdn.cboe.com). Cboe publishes after the close, so values are lagged one
trading day. Writes data/putcall/raw.csv and data/putcall/regime.parquet (market-wide series)."""
import io, sys, time
from pathlib import Path
import pandas as pd
import requests

ROOT, CODE = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[3] if len(sys.argv) > 3 else "data/panel/daily_v4.parquet")
from kairos import panel

UA = {"User-Agent": "kairos-research/0.1 (personal research)"}
out = ROOT / "data" / "putcall"; out.mkdir(parents=True, exist_ok=True)
A = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/"


def archive(name, col):
    t = requests.get(A + name, headers=UA, timeout=60).text.splitlines()
    i = next(k for k, l in enumerate(t) if l.upper().startswith("DATE,"))
    x = pd.read_csv(io.StringIO("\n".join(t[i:])), skipinitialspace=True)
    return pd.Series(pd.to_numeric(x.iloc[:, 4], errors="coerce").to_numpy(), index=pd.to_datetime(x.iloc[:, 0]), name=col)


old = pd.concat([archive("totalpc.csv", "pc_total"), archive("equitypc.csv", "pc_equity")], axis=1)
D = panel.wide(panel.load(PANEL))["c"].index
rows = []
for d in D[D > old.index.max()]:
    r = requests.get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{d:%Y-%m-%d}_daily_options", headers=UA, timeout=30)
    if r.ok:
        v = {x["name"]: x["value"] for x in r.json()["ratios"]}
        rows.append((d, float(v["TOTAL PUT/CALL RATIO"]), float(v["EQUITY PUT/CALL RATIO"])))
    time.sleep(0.1)
new = pd.DataFrame(rows, columns=["date", "pc_total", "pc_equity"]).set_index("date")
pc = pd.concat([old[old.index >= "2015-01-01"], new]).sort_index()
pc.to_csv(out / "raw.csv")
pc = pc.reindex(D).ffill(limit=3)
reg = pd.DataFrame({"pc_total_5": pc.pc_total.rolling(5).mean(), "pc_equity_5": pc.pc_equity.rolling(5).mean(),
                    "pc_equity_z": (pc.pc_equity.rolling(5).mean() - pc.pc_equity.rolling(250, min_periods=120).mean())
                                   / pc.pc_equity.rolling(250, min_periods=120).std()}).shift(1)
reg.to_parquet(out / "regime.parquet")
print("put/call days:", len(pc.dropna()), "| archive to", old.index.max().date(), "| daily files", len(new),
      "| missing panel days after 2016:", int(pc.loc["2016":].pc_total.isna().sum()), flush=True)
