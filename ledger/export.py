"""Copy the published tables to small files the app can read: python -m ledger.export"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import duckdb

TABLES = [
    "flexible_load_day", "calendar_rule_month", "capture_price_month", "forecast_error_day",
    "source_factor_month", "corrections", "feed_status",
]


def main(db=None, out=Path("data/gold")):
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(db or os.getenv("LEDGER_DB", "data/ledger.duckdb"), read_only=True)
    for t in TABLES:
        con.execute(f"copy (from gold.{t}) to '{(out / t).as_posix()}.parquet' (format parquet, compression zstd)")
    # The newest 14 days hour by hour, for the price picture.
    con.execute(
        f"""copy (select m.*, d.hour_berlin from gold.fct_market_hour m join gold.dim_hour d using (hour_utc)
             where m.day_berlin > (select max(day_berlin) from gold.fct_market_hour) - 14)
             to '{(out / 'last_days').as_posix()}.parquet' (format parquet)"""
    )
    # Real examples of corrections: the old number, the new one, and when it was noticed.
    con.execute(
        f"""copy (select source, series, ts_utc, value - changed_by as old_value, value as new_value, valid_from
             from audit.observation_versions where version > 1 and changed_by is not null
             qualify row_number() over (partition by series order by valid_from desc, abs(changed_by) desc) <= 8)
             to '{(out / 'correction_examples').as_posix()}.parquet' (format parquet)"""
    )
    hours, first, last = con.execute(
        "select sum(hours)::bigint, min(first_hour), max(last_hour) from gold.feed_status"
    ).fetchone()
    stored = con.execute("select count(*) from audit.observation_versions").fetchone()[0]
    con.close()
    status = {
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "stored_versions": stored, "hourly_values": hours,
        "first_hour": str(first), "last_hour": str(last),
    }
    (out / "status.json").write_text(json.dumps(status, indent=1))
    print(json.dumps(status))


if __name__ == "__main__":
    main()
