"""The slow, important ones: run dbt for real on a small ledger."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime

import duckdb

from ledger.store import append

HOUR = 3600
START = 1767225600  # 2026-01-01 00:00 UTC


def dbt(tmp, *args, **variables):
    names = {"raw_files": f"{tmp}/raw/*.parquet", "first_day": "2026-01-01", **variables}
    run = subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "--quiet", *args, "--project-dir", "dbt",
         "--profiles-dir", "dbt", "--target-path", f"{tmp}/target", "--log-path", str(tmp),
         "--vars", json.dumps(names)],
        env={**os.environ, "LEDGER_DB": f"{tmp}/x.duckdb"}, capture_output=True, text=True,
    )
    assert run.returncode == 0, run.stdout[-3000:]


def versions(tmp):
    con = duckdb.connect(f"{tmp}/x.duckdb", read_only=True)
    try:
        return con.execute(
            "select series, ts_utc, value, valid_from, valid_to, version, changed_by "
            "from audit.observation_versions order by all"
        ).fetchall()
    finally:
        con.close()


def test_daily_runs_give_the_same_history_as_a_rebuild(tmp_path):
    build = ("run", "--select", "+hourly_values")
    day = lambda d: datetime(2026, 1, d, tzinfo=UTC)
    dbt(tmp_path, "seed")
    first = [("gas", START + i * HOUR, 5000.0 + i) for i in range(48)]
    append(tmp_path / "raw", "smard", first, day(3))
    dbt(tmp_path, *build)
    # Day two: one new hour, one correction. Day three: that correction is corrected again.
    append(tmp_path / "raw", "smard", [*first[:-1], ("gas", START + 47 * HOUR, 9.0),
                                       ("gas", START + 48 * HOUR, 7.0)], day(4))
    dbt(tmp_path, *build)
    append(tmp_path / "raw", "smard", [("gas", START + 47 * HOUR, 11.0)], day(5))
    dbt(tmp_path, *build)
    daily = versions(tmp_path)
    assert len(daily) == 51
    dbt(tmp_path, *build, "--full-refresh")
    assert versions(tmp_path) == daily

    # Go back: on the evening of day four the number was 9, not 11.
    dbt(tmp_path, *build, "--full-refresh", as_of="2026-01-04 12:00:00")
    con = duckdb.connect(f"{tmp_path}/x.duckdb", read_only=True)
    known = con.execute(
        "select value from audit.hourly_values where hour_utc = '2026-01-02 23:00:00'"
    ).fetchall()
    con.close()
    assert known == [(9.0,)]
