# Kairos frozen research data (read-only)
Used by the paper-trading job (.github/workflows/paper.yml on main). Never updated in place: the job refetches every
day after the panel's last date (2026-11-27) from Alpaca on each run.
- data/panel/daily_v4.parquet: panel v4.2 (sha1 prefix 3aebf1e6), 2016-01-04 to 2026-11-27
- data/fundamentals/facts.parquet, cik_map.csv: SEC company facts as built 2026-12-04
