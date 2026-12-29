from datetime import UTC, datetime, timedelta

import duckdb
import pytest

from ledger.store import append

T0 = datetime(2026, 1, 1, tzinfo=UTC)
HOUR = 1767225600


def test_only_changes_are_written(tmp_path):
    first = append(tmp_path, "smard", [("price", HOUR, 10.0), ("price", HOUR + 3600, None)], T0)
    assert (first["new"], first["revised"]) == (1, 0)  # a blank that was never a number is not news
    same = append(tmp_path, "smard", [("price", HOUR, 10.0)], T0 + timedelta(days=1))
    assert (same["new"], same["revised"]) == (0, 0)
    assert len(list(tmp_path.glob("*.parquet"))) == 1


def test_a_correction_keeps_the_old_number(tmp_path):
    append(tmp_path, "smard", [("solar", HOUR, 5.0)], T0)
    assert append(tmp_path, "smard", [("solar", HOUR, 6.0)], T0 + timedelta(days=1))["revised"] == 1
    assert append(tmp_path, "smard", [("solar", HOUR, None)], T0 + timedelta(days=2))["revised"] == 1
    rows = duckdb.sql(f"select value from '{tmp_path}/*.parquet' order by seen_at").fetchall()
    assert rows == [(5.0,), (6.0,), (None,)]


def test_the_ledger_is_never_overwritten(tmp_path):
    append(tmp_path, "smard", [("solar", HOUR, 5.0)], T0)
    with pytest.raises(FileExistsError):
        append(tmp_path, "smard", [("solar", HOUR, 9.0)], T0)
