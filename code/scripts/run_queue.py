"""Run the sector-3 experiments in order: screen each (or full, when the null is already cached), and run the
full gate for every screen that looks promising. Resumable: finished scorecards are skipped, null runs are cached.
usage: run_queue.py ROOT CODE OUT"""
import glob, json, os, subprocess, sys
ROOT, CODE, OUT = sys.argv[1:4]
FULL_NOW = ["e1_stagger", "e2a_buffer40"]                       # same model as lgbm_default: its 30-run null is cached
SCREEN = ["e4_features_v2", "e3_market_target", "e5b_lgbm_reg", "e5a_ridge", "e2b_h10", "e2c_h5"]

def card(name, mode):
    fs = sorted(glob.glob(f"{OUT}/scorecards/*_{name}.json"))
    cs = [json.load(open(f)) for f in fs]
    cs = [c for c in cs if c["mode"] == ("full" if mode == "full" else "screen")]
    return cs[-1] if cs else None

def run(name, mode):
    if card(name, mode): print("skip (done)", name, mode, flush=True); return card(name, mode)
    log = f"{OUT}/_logs_gate/{mode}_{name}.log"
    with open(log, "w") as fh:
        subprocess.run([sys.executable, f"{CODE}/scripts/run_gate.py", ROOT, CODE, OUT, mode, name], stdout=fh, stderr=subprocess.STDOUT, cwd=CODE)
    c = card(name, mode); print(name, mode, c["verdict"] if c else "NO SCORECARD (see log)", flush=True); return c

os.makedirs(f"{OUT}/_logs_gate", exist_ok=True)
for n in FULL_NOW: run(n, "full")
for n in SCREEN:
    c = run(n, "screen")
    if c and c["verdict"].startswith("SCREEN: looks promising"): run(n, "full")
print("QUEUE DONE", flush=True)
