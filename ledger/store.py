"""The ledger: an append-only store that keeps every version of every number.

A row is written only when a value is new or has changed. Nothing is ever
updated or deleted, so "what did we know on Monday?" always has an answer.
"""

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pyarrow as pa

SCHEMA = pa.schema(
    [
        ("source", pa.string()),
        ("series", pa.string()),
        ("ts_utc", pa.timestamp("us")),
        ("value", pa.float64()),
        ("seen_at", pa.timestamp("us")),
        ("run_id", pa.string()),
    ]
)


def _naive(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(tzinfo=None)


def _compare(folder: Path, source: str, rows, seen_at: datetime):
    """Put the rows that differ from the newest known version in a table called delta."""
    run_id = seen_at.strftime("%Y%m%dT%H%M%SZ")
    seen = _naive(seen_at)
    latest = {}
    for series, unix, value in rows:  # the last answer wins inside one run
        latest[(series, unix)] = value
    incoming = pa.Table.from_pylist(
        [
            {
                "source": source,
                "series": s,
                "ts_utc": datetime.fromtimestamp(u, UTC).replace(tzinfo=None),
                "value": None if v is None else float(v),
                "seen_at": seen,
                "run_id": run_id,
            }
            for (s, u), v in latest.items()
        ],
        schema=SCHEMA,
    )

    con = duckdb.connect()
    con.execute("set timezone='UTC'")
    con.register("incoming", incoming)
    old = sorted(str(p) for p in folder.glob(f"{source}_*.parquet"))
    if old:
        con.execute(
            """create temp table known as
               select series, ts_utc, value from read_parquet($files)
               qualify row_number() over (partition by series, ts_utc order by seen_at desc) = 1""",
            {"files": old},
        )
    else:
        con.execute("create temp table known (series varchar, ts_utc timestamp, value double)")

    # A blank is stored only when it takes back a number we had before.
    con.execute(
        """create temp table delta as
           select i.*, k.series is not null as is_known
           from incoming i left join known k using (series, ts_utc)
           where (k.series is null and i.value is not null)
              or (k.series is not null and i.value is distinct from k.value)"""
    )
    new, revised = con.execute(
        "select count(*) filter (not is_known), count(*) filter (is_known) from delta"
    ).fetchone()
    return con, {"run_id": run_id, "received": len(latest), "new": new, "revised": revised}


def count_changes(folder: Path, found: dict) -> int:
    """How many known numbers would change. Writes nothing."""
    now = datetime.now(UTC)
    return sum(_compare(folder, source, rows, now)[1]["revised"] for source, rows in found.items())


def append(folder: Path, source: str, rows, seen_at: datetime) -> dict:
    """Write only what is new or different, as one new file."""
    folder.mkdir(parents=True, exist_ok=True)
    con, result = _compare(folder, source, rows, seen_at)
    out = folder / f"{source}_{result['run_id']}.parquet"
    if out.exists():
        raise FileExistsError(f"{out.name} exists. The ledger is append-only.")
    if result["new"] or result["revised"]:
        con.execute(
            f"""copy (select * exclude is_known from delta order by series, ts_utc)
                to '{out.as_posix()}' (format parquet, compression zstd)"""
        )
    con.close()
    return result
