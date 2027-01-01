"""Break a delivery on purpose and see which tests notice: python -m ledger.break_it

For each chosen day the ledger holds the 60 days before it. Then two days of SMARD data
arrive, once clean and once with each fault below. Energy-Charts always arrives clean.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb

DAYS = ["2023-09-20", "2024-01-17", "2024-06-05", "2025-01-29", "2025-08-13", "2026-06-24"]

# Each fault is SQL over `d`, the clean delivery: source, series, ts_utc, value.
COLS = "source, series, ts_utc"
FAULTS = {
    "clean delivery": "select * from d",
    "same rows delivered twice": "select * from d union all select * from d",
    "six hours missing": "select * from d where not (series = 'load' and ts_utc >= $day::timestamp + interval 8 hour and ts_utc < $day::timestamp + interval 14 hour)",
    "one series renamed": "select source, case series when 'solar' then 'photovoltaic' else series end as series, ts_utc, value from d",
    "one series missing": "select * from d where series <> 'gas'",
    "demand in GWh instead of MWh": f"select {COLS}, case series when 'load' then value / 1000 else value end as value from d",
    "price with the wrong sign": f"select {COLS}, case series when 'price' then -value else value end as value from d",
    "solar shifted by one hour": "select source, series, case series when 'solar' then ts_utc + interval 1 hour else ts_utc end as ts_utc, value from d where not (series = 'solar' and ts_utc >= $day::timestamp + interval 47 hour) union all select source, series, $day::timestamp, 0 from d where series = 'solar' and ts_utc = $day::timestamp",
    "solar shifted by six hours": f"select {COLS}, case series when 'solar' then coalesce(lag(value, 6) over (partition by series order by ts_utc), 0) else value end as value from d",
    "demand meter frozen": f"select {COLS}, case when series = 'load' and ts_utc >= $day::timestamp + interval 6 hour then first_value(value) over (partition by series order by abs(epoch(ts_utc) - epoch($day::timestamp + interval 6 hour))) else value end as value from d",
    "one wind value ten times too high": f"select {COLS}, case when series = 'wind_onshore' and ts_utc = $day::timestamp + interval 15 hour then value * 10 else value end as value from d",
    "onshore and offshore wind swapped": "select source, case series when 'wind_onshore' then 'wind_offshore' when 'wind_offshore' then 'wind_onshore' else series end as series, ts_utc, value from d",
    "solar 3 % too low": f"select {COLS}, case series when 'solar' then value * 0.97 else value end as value from d",
    "one hour of price 20 % too high": f"select {COLS}, case when series = 'price' and ts_utc = $day::timestamp + interval 18 hour then value * 1.2 else value end as value from d",
    "forecast delivered as actual": f"select {COLS}, case when series = 'solar' then (select f.value from d f where f.series = 'solar_forecast' and f.ts_utc = d.ts_utc) else value end as value from d",
}


def one_run(raw: str, day: str, fault: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        con = duckdb.connect()
        con.execute(
            f"""create table o as select source, series, ts_utc, value from read_parquet('{raw}')
                where ts_utc >= '{day}'::timestamp - interval 60 day
                  and ts_utc < '{day}'::timestamp + interval 2 day
                qualify row_number() over (partition by source, series, ts_utc order by seen_at desc) = 1"""
        )
        con.execute(f"create view d as select * from o where source = 'smard' and ts_utc >= '{day}'")
        broken = FAULTS[fault].replace("$day", f"'{day}'")
        con.execute(
            f"""copy (
                select *, '{day}'::timestamp as seen_at, 'before' as run_id from o where ts_utc < '{day}'
                union all select *, '{day}'::timestamp + interval 2 day, 'delivery'
                from o where source = 'energy_charts' and ts_utc >= '{day}'
                union all select *, '{day}'::timestamp + interval 2 day, 'delivery' from ({broken})
            ) to '{tmp}/raw.parquet' (format parquet)"""
        )
        first = con.execute(f"select ('{day}'::date - 58)::varchar").fetchone()[0]
        con.close()
        env = {**os.environ, "LEDGER_DB": f"{tmp}/x.duckdb"}
        names = {"raw_files": f"{tmp}/raw.parquet", "first_day": first}
        subprocess.run(
            [sys.executable, "-m", "dbt.cli.main", "--quiet", "build", "--no-fail-fast",
             "--exclude", "test_type:unit", "--project-dir", "dbt", "--profiles-dir", "dbt",
             "--target-path", f"{tmp}/target", "--log-path", tmp, "--vars", json.dumps(names)],
            env=env, capture_output=True, text=True,
        )
        results = json.loads(Path(tmp, "target", "run_results.json").read_text())["results"]
    problems = {r["unique_id"]: r["status"] for r in results if r["status"] in ("fail", "error", "warn")}
    return {
        "day": day,
        "fault": fault,
        # Column tests such as unique and not_null come with dbt. The others are mine.
        "basic": sorted(k.split(".")[2] for k in problems if k.startswith("test") and len(k.split(".")) == 4),
        "own": sorted(k.split(".")[2] for k in problems if k.startswith("test") and len(k.split(".")) == 3),
        "models": sorted(k.split(".")[2] for k in problems if k.startswith("model")),
        "stops": any(s != "warn" for s in problems.values()),  # a warning is shown, but the tables are published
        "ran": len(results),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--raw", default="data/raw/*.parquet")
    p.add_argument("--out", type=Path, default=Path("results/broken_deliveries.json"))
    p.add_argument("--days", nargs="*", default=DAYS)
    p.add_argument("--faults", nargs="*", default=list(FAULTS))
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    jobs = [(a.raw, d, f) for f in a.faults for d in a.days]
    with ThreadPoolExecutor(a.workers) as pool:
        runs = list(pool.map(lambda j: one_run(*j), jobs))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(runs, indent=1))
    table = defaultdict(lambda: [0, 0, 0, set()])
    for r in runs:
        t = table[r["fault"]]
        t[0] += bool(r["basic"])
        t[1] += bool(r["basic"] or r["own"] or r["models"])
        t[2] += 1
        t[3] |= set(r["own"]) | set(r["models"])
    print(f"{'fault':38}{'basic tests':>12}{'all tests':>11}  noticed by")
    for fault, (basic, everything, n, who) in table.items():
        print(f"{fault:38}{basic:>10}/{n}{everything:>9}/{n}  {', '.join(sorted(who))}")


if __name__ == "__main__":
    main()
