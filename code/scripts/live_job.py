"""usage: live_job.py BASE PAPER CODE [--dry-run]       env: APCA_KEY, APCA_SECRET (Alpaca PAPER keys), KAIROS_MODE=live
The paper-trading job (PAPER_TRADING_SPEC.md), run every weekday after the close. Idempotent: rerunning a day is harmless.
  BASE   frozen research data: data/panel/daily_v4.parquet, data/fundamentals/{facts.parquet, cik_map.csv}
  PAPER  the repo's paper/ folder: config.json, ledger.csv, <signal date>/ ...
Each run: (1) stop unless today is a trading day and the market has closed; (2) extend the panel with new days from Alpaca;
(3) settle every past signal whose 20-day hold has ended (shadow result, random-list percentile, IC, RSP, SPY; L1 fills);
(4) on a signal day (every 20th trading day from config.start): refresh SEC facts, retrain, rank, save the list, and send L1's
paper orders (market, day, fractional; they fill at the next open). --dry-run does everything except send orders."""
import json, os, sys, tempfile, time
from pathlib import Path
import numpy as np
import pandas as pd
import requests

BASE, PAPER, CODE = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); sys.path.insert(0, str(CODE))
DRY = "--dry-run" in sys.argv
os.environ["KAIROS_MODE"] = "live"
from kairos import evaluate as E, live, model, panel, targets, backtest, features

H = {"APCA-API-KEY-ID": os.environ["APCA_KEY"], "APCA-API-SECRET-KEY": os.environ["APCA_SECRET"]}
API = "https://paper-api.alpaca.markets/v2"
N, CAP, HOLD, COST = E.RULES["N"], E.RULES["sector_cap"], 20, E.RULES["cost_bps"]
t0 = time.time(); log = lambda *a: print(f"[{time.time() - t0:5.0f}s]", *a, flush=True)
PAPER.mkdir(parents=True, exist_ok=True)


def api(method, path, **kw):
    for i in range(4):                       # reads retry through a brief Alpaca outage; orders are never re-sent blind
        try:
            r = requests.request(method, API + path, headers=H, timeout=60, **kw); break
        except requests.exceptions.ConnectionError:   # includes connect timeouts
            if method != "GET" or i == 3: raise
            log(f"{method} {path}: no connection, retry in {60 * (i + 1)}s"); time.sleep(60 * (i + 1))
    if r.status_code >= 400:
        raise RuntimeError(f"{method} {path}: {r.status_code} {r.text[:200]}")
    return r.json() if r.text else None


# ---------- 1. the latest finished trading day (GitHub's scheduler can start runs hours late, even after midnight)
clock = api("GET", "/clock")
now = pd.Timestamp(clock["timestamp"]).tz_convert("America/New_York")
cal = pd.to_datetime([d["date"] for d in api("GET", "/calendar", params=dict(start="2025-01-01", end=f"{now:%Y-%m-%d}"))])
if clock["is_open"]:
    log("market open now; orders would fill mid-session, so this run does nothing"); sys.exit(0)
done_days = cal[cal + pd.Timedelta(hours=16) <= now.tz_localize(None)]
today = done_days[-1]                                                  # the session whose close this run acts on
cfg_f = PAPER / "config.json"
if not cfg_f.exists():
    cfg_f.write_text(json.dumps(dict(start=f"{today:%Y-%m-%d}", hold=HOLD, n=N, sector_cap=CAP, cost_bps=COST,
                                     lists={"L1": dict(kind="lgbm_rank", feats="v3", seeds=[0, 1, 2], added=f"{today:%Y-%m-%d}",
                                                       orders=True)}), indent=1))
cfg = json.loads(cfg_f.read_text())
trade_days = done_days[done_days >= pd.Timestamp(cfg["start"])]
signal_today = DRY or (len(trade_days) > 0 and (len(trade_days) - 1) % HOLD == 0 and trade_days[-1] == today)   # a dry run always ranks
log("today", today.date(), "| trading day", len(trade_days), "since start", cfg["start"], "| signal day" if signal_today else "")

# ---------- 2. data: research panel + new days
root = Path(tempfile.mkdtemp()); (root / "data" / "panel").mkdir(parents=True); (root / "data" / "fundamentals").mkdir()
mem = live.members(); log("S&P 500 members:", len(mem))
base = pd.read_parquet(BASE / "data/panel/daily_v4.parquet"); base["date"] = pd.to_datetime(base.date)
sig_dirs = lambda: sorted(x.name for x in PAPER.iterdir() if x.is_dir() and x.name[:2] == "20")
held = sorted({s for d in sig_dirs() for f in (PAPER / d).glob("ranking_*.csv")       # members ranked on past signal days
                for s in pd.read_csv(f).query("company.astype('str').str.isdigit()", engine="python").symbol})
# free plan: full-market (SIP) bars must be at least 15 minutes old, so ask up to 20 minutes ago (the close is long past)
# ...and never past that session: overnight trades after 8 pm already carry the next day's date
sip_end = min(pd.Timestamp(clock["timestamp"]).tz_convert("UTC") - pd.Timedelta(minutes=20),
              pd.Timestamp(f"{today + pd.Timedelta(days=1):%Y-%m-%d}T04:00:00Z")).strftime("%Y-%m-%dT%H:%M:%SZ")
pnl = live.extend(base, mem, H, sip_end, also=held)      # past lists' names stay priced after leaving the index
pnl.to_parquet(root / "data/panel/live.parquet"); log("panel through", pnl.date.max().date(), "| rows", len(pnl))
cmap = pd.concat([pd.read_csv(BASE / "data/fundamentals/cik_map.csv"), mem[["symbol", "cik"]]]).drop_duplicates(["symbol", "cik"])
cmap.to_csv(root / "data/fundamentals/cik_map.csv", index=False)
if signal_today:
    facts = live.refresh_facts(mem.cik, log)
    old = pd.read_parquet(BASE / "data/fundamentals/facts.parquet")
    facts = pd.concat([old[~old.cik.isin(set(facts.cik))], facts], ignore_index=True)    # fresh where fetched, else research copy
else:
    facts = pd.read_parquet(BASE / "data/fundamentals/facts.parquet")
facts.to_parquet(root / "data/fundamentals/facts.parquet")

w = panel.wide(panel.load(root / "data/panel/live.parquet")); P, ID = panel.growth(w), panel.intraday(w)
fwd = targets.fwd_open_to_open(P, ID, HOLD)

# ---------- 3. settle past signals whose hold has ended
led_f = PAPER / "ledger.csv"
led = pd.read_csv(led_f) if led_f.exists() else pd.DataFrame(columns=["signal", "list"])
for d in sig_dirs():
    t = pd.Timestamp(d)
    if t not in P.index or P.index.get_loc(t) + 1 + HOLD >= len(P.index):
        continue                                                   # exit open not reached yet
    for lf in sorted((PAPER / d).glob("ranking_*.csv")):
        name = lf.stem.split("_", 1)[1]
        if ((led.signal == d) & (led.list == name)).any():
            continue
        rk = pd.read_csv(lf); picks = rk[rk.picked].symbol.tolist()
        f = fwd.loc[t]; uni = rk.symbol[rk.symbol.isin(f.dropna().index)].tolist()
        gross = float(f[picks].fillna(0).mean())
        prev = led[(led.list == name)].sort_values("signal")
        prev_p = set(pd.read_csv(PAPER / prev.signal.iloc[-1] / f"ranking_{name}.csv").query("picked").symbol) if len(prev) else set()
        turn = 1.0 if not prev_p else len(set(picks) - prev_p) / len(picks)
        rl = live.random_lists(uni, rk.set_index("symbol").sector, N, CAP, seed=int(t.strftime("%Y%m%d")),
                               company=rk.set_index("symbol").company.astype(str) if "company" in rk else None)
        rr = np.array([f[x].mean() for x in rl])
        np.save(PAPER / d / f"random_{name}.npy", rr)
        rel = f[uni] - f[uni].mean()
        ic = float(rk.set_index("symbol").score[uni].rank().corr(rel.rank()))
        row = dict(signal=d, list=name, exit=f"{P.index[P.index.get_loc(t) + 1 + HOLD]:%Y-%m-%d}", picks=len(picks),
                   gross=gross, net=gross - 2 * turn * COST / 1e4, turnover=turn, pct_vs_random=float((rr < gross).mean()),
                   random_median=float(np.median(rr)), avg_stock=float(f[uni].mean()), spy=float(f["SPY"]), rsp=float(f["RSP"]),
                   beat_avg_share=float((f[picks] > f[uni].mean()).mean()), ic=ic, made_money=gross > 0)
        led = pd.concat([led, pd.DataFrame([row])], ignore_index=True); log("settled", d, name, {k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()})
led.to_csv(led_f, index=False)

# L1 fills: record final order states once
for d in sig_dirs():
    of, ff = PAPER / d / "orders_L1.csv", PAPER / d / "fills_L1.csv"
    if of.exists() and not ff.exists() and not DRY:
        o = pd.read_csv(of); st = []
        for cid in o.client_order_id.dropna():
            try:
                x = api("GET", "/orders:by_client_order_id", params=dict(client_order_id=cid))
                st.append(dict(client_order_id=cid, status=x["status"], filled_qty=x.get("filled_qty"), filled_avg_price=x.get("filled_avg_price"), filled_at=x.get("filled_at")))
            except RuntimeError as e:
                st.append(dict(client_order_id=cid, status=str(e)[:80]))
        st = pd.DataFrame(st)
        if len(st) and st.status.isin(["filled", "canceled", "expired", "rejected"]).all():
            st.to_csv(ff, index=False); log("fills recorded", d)

# ---------- 4. signal day: rank, list, orders
if signal_today:
    out = PAPER / f"{today:%Y-%m-%d}"; out.mkdir(exist_ok=True)
    c = E.setup(root, "data/panel/live.parquet", feats="v3", exam_start=f"{today + pd.Timedelta(days=1):%Y-%m-%d}",
                val=(today.year - 1,), test=(), log=log)
    Xt = features.long_table(c.ranked, c.regime, c.mask, pd.DatetimeIndex([today]))[c.feats]
    for name, spec in cfg["lists"].items():
        if spec["kind"] != "lgbm_rank" or ((out / f"ranking_{name}.csv").exists() and not DRY):
            continue
        dtr = pd.Series(c.X.index.get_level_values(0), index=c.X.index)
        sc = sum(pd.Series(model.fit_predict(spec["kind"], c.X, c.y, dtr, Xt, seed=s)[0], index=Xt.index.get_level_values(1)).rank(pct=True)
                 for s in spec["seeds"]) / len(spec["seeds"])
        sec = w["gics"].loc[today]
        co = mem.set_index("symbol").cik.astype(str)                     # one share class per company (spec 3)
        picks = backtest.pick(sc, pd.Series(True, index=sc.index), sec, N, CAP, company=co)
        rk = pd.DataFrame(dict(symbol=sc.index, score=sc.values, sector=sec.reindex(sc.index).values,
                               company=co.reindex(sc.index).fillna(pd.Series(sc.index, index=sc.index)).values)).sort_values("score", ascending=False)
        rk["rank"] = range(1, len(rk) + 1); rk["picked"] = rk.symbol.isin(picks)
        rk.to_csv(out / f"ranking_{name}.csv", index=False)
        log(name, "list:", ", ".join(picks))
        if spec.get("orders") and not DRY:
            acct = api("GET", "/account"); eq = float(acct["equity"]); target = eq * 0.98 / N
            pos = {p["symbol"].replace(".", "-"): p for p in api("GET", "/positions")}
            orders = []
            for s, p in pos.items():                                  # sells first: names leaving the list
                if s not in picks:
                    orders.append(dict(symbol=s, side="sell", qty=p["qty"]))
            for s in picks:
                mv = float(pos[s]["market_value"]) if s in pos else 0.0; px = float(w["c"].loc[today, s])
                diff = target - mv
                if diff > 1:
                    orders.append(dict(symbol=s, side="buy", notional=round(diff, 2)))
                elif diff < -1:
                    orders.append(dict(symbol=s, side="sell", qty=f"{min(-diff / px, float(pos[s]['qty'])):.6f}"))
            sent = []
            for o in orders:
                cid = f"kairos-{name}-{today:%Y%m%d}-{o['symbol']}-{o['side']}"
                body = dict(symbol=o["symbol"].replace("-", "."), side=o["side"], type="market", time_in_force="day", client_order_id=cid,
                            **({"qty": o["qty"]} if "qty" in o else {"notional": str(o["notional"])}))
                try:
                    r = api("POST", "/orders", json=body); sent.append({**o, "client_order_id": cid, "status": r["status"]})
                except RuntimeError as e:
                    sent.append({**o, "client_order_id": cid, "status": "error: " + str(e)[:120]})
            pd.DataFrame(sent).to_csv(out / f"orders_{name}.csv", index=False)
            log(name, "orders sent:", len(sent), "| equity", round(eq, 2), "| errors", sum(str(x["status"]).startswith("error") for x in sent))
        elif DRY:
            log(name, "dry run: no orders sent")
    json.dump(dict(signal=f"{today:%Y-%m-%d}", panel_through=f"{pnl.date.max():%Y-%m-%d}", members=len(mem), features=len(c.feats),
                   train_rows=int(len(c.X)), dry_run=DRY, seconds=round(time.time() - t0)), open(out / "run.json", "w"), indent=1)
log("done")
