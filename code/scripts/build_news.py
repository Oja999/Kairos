"""usage: build_news.py ROOT CODE STEP [PANEL_REL]     (env APCA_KEY, APCA_SECRET for STEP fetch)
STEP fetch : Alpaca news headlines (2015-10 to today) into data/news/raw/<YYYY-MM>.parquet, resumable by month.
STEP score : FinBERT tone per headline into data/news/scored/<YYYY-MM>.parquet, resumable by month.
STEP build : data/news/features.parquet (date, symbol, news_*)."""
import os, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
import requests

ROOT, CODE, STEP = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]; sys.path.insert(0, str(CODE))
PANEL = ROOT / (sys.argv[4] if len(sys.argv) > 4 else "data/panel/daily_v4.parquet")
out = ROOT / "data" / "news"; raw, scored = out / "raw", out / "scored"
raw.mkdir(parents=True, exist_ok=True); scored.mkdir(parents=True, exist_ok=True)
months = pd.period_range("2015-10", pd.Timestamp.today(), freq="M")
this = pd.Timestamp.today().to_period("M")

if STEP == "fetch":
    H = {"APCA-API-KEY-ID": os.environ["APCA_KEY"], "APCA-API-SECRET-KEY": os.environ["APCA_SECRET"]}
    for m in months:
        f = raw / f"{m}.parquet"
        if f.exists() and m < this:
            continue
        rows, tok = [], None
        while True:
            p = dict(start=f"{m.start_time:%Y-%m-%d}T00:00:00Z", end=f"{m.end_time:%Y-%m-%d}T23:59:59Z", limit=50,
                     sort="asc", include_content="false", exclude_contentless="false")
            if tok: p["page_token"] = tok
            for k in range(6):
                r = requests.get("https://data.alpaca.markets/v1beta1/news", params=p, headers=H, timeout=60)
                if r.status_code == 200: break
                time.sleep(10 * (k + 1) if r.status_code == 429 else 5)
            r.raise_for_status(); j = r.json()
            rows += [(a["id"], a["created_at"], a["headline"], ",".join(a.get("symbols") or [])) for a in j["news"]]
            tok = j.get("next_page_token"); time.sleep(0.32)                      # free plan: 200 calls a minute
            if not tok: break
        pd.DataFrame(rows, columns=["id", "created_at", "headline", "symbols"]).to_parquet(f)
        print("fetched", m, len(rows), flush=True)

elif STEP == "score":
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    tok = AutoTokenizer.from_pretrained("ProsusAI/finbert"); mdl = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert").eval()
    lab = {v.lower(): k for k, v in mdl.config.id2label.items()}
    dev = "cuda" if torch.cuda.is_available() else "cpu"; mdl.to(dev)
    for m in months:
        f, g = raw / f"{m}.parquet", scored / f"{m}.parquet"
        if not f.exists() or (g.exists() and m < this):
            continue
        a = pd.read_parquet(f); a = a[a.symbols != ""]
        tone = []
        for i in range(0, len(a), 128):
            x = tok(a.headline.iloc[i:i + 128].fillna("").tolist(), padding=True, truncation=True, max_length=64, return_tensors="pt").to(dev)
            with torch.no_grad():
                pr = torch.softmax(mdl(**x).logits, -1).cpu().numpy()
            tone.append(pr[:, lab["positive"]] - pr[:, lab["negative"]])
        a.assign(tone=np.concatenate(tone) if tone else []).drop(columns="headline").to_parquet(g)
        print("scored", m, len(a), flush=True)

elif STEP == "build":
    from kairos import news, panel, shortvol as sv
    w = panel.wide(panel.load(PANEL)); D = w["c"].index; syms = list(w["c"].columns)
    cmap = pd.read_csv(ROOT / "data" / "fundamentals" / "cik_map.csv")
    cand = sv.candidates(sv.ticker_history(sorted((ROOT / "data" / "insider" / "raw").glob("*_form345.zip"))), cmap, D, syms)
    a = pd.concat([pd.read_parquet(f) for f in sorted(scored.glob("*.parquet"))]).drop_duplicates("id")
    a = a.assign(pos=news.day_of(a.created_at, D), tk=a.symbols.str.split(",")).explode("tk")
    a["tk"] = a.tk.map(sv.norm)
    F = news.features(a[["pos", "tk", "tone"]], cand, D, syms)
    long = pd.concat({k: x.stack(future_stack=True) for k, x in F.items()}, axis=1); long.index.names = ["date", "symbol"]
    long.reset_index().to_parquet(out / "features.parquet")
    m = w["in_index"].stack().reindex(long.index).fillna(False).astype(bool)
    print("articles:", a.id.nunique(), "| features:", {k: round(float(long.loc[m, k].notna().mean()), 3) for k in long.columns}, flush=True)
