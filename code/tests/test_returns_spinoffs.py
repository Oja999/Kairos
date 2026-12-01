"""spinoff_value: Alpaca duplicates count once; a hand-verified row replaces Alpaca's rows for that symbol-day."""
import os, sys, tempfile
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import kairos.returns as R


def test_spinoff_dedupe_and_replace():
    ca = tempfile.mkdtemp()
    pd.DataFrame([dict(source_symbol="XRX", ex_date="2026-02-09", new_symbol="XRXDW", new_rate=0.5, source_rate=1)] * 2 +
                 [dict(source_symbol="AIV", ex_date="2020-12-15", new_symbol="AIRC.WI", new_rate=1, source_rate=1),
                  dict(source_symbol="ABC", ex_date="2020-01-02", new_symbol="KID", new_rate=1, source_rate=4)]).to_parquet(f"{ca}/spin_offs.parquet")
    pd.DataFrame([dict(source_symbol="AIV", ex_date="2020-12-15", new_symbol="AIRC", new_rate=1, source_rate=1, child_close_override=37.95),
                  dict(source_symbol="XRX", ex_date="2026-02-09", new_symbol="XRXDW", new_rate=1, source_rate=2, child_close_override=0.16)]).to_csv(f"{ca}/manual_spin_offs.csv", index=False)
    bars = pd.DataFrame(dict(symbol=["ABC", "AIV", "XRX", "KID", "AIRC.WI"], c=[10, 5.04, 2.11, 8.0, 99.0],
                             date=pd.to_datetime(["2020-01-02", "2020-12-15", "2026-02-09", "2020-01-02", "2020-12-15"])))
    v = R.spinoff_value(bars, ca)
    assert abs(v[("XRX", pd.Timestamp("2026-02-09"))] - 0.08) < 1e-12
    assert abs(v[("AIV", pd.Timestamp("2020-12-15"))] - 37.95) < 1e-12
    assert abs(v[("ABC", pd.Timestamp("2020-01-02"))] - 2.0) < 1e-12


if __name__ == "__main__":
    test_spinoff_dedupe_and_replace(); print("ok test_spinoff_dedupe_and_replace")
