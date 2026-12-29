"""Collect new numbers: python -m ledger.ingest --since 2023-01-01"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from ledger.sources import SMARD_SERIES, energy_charts_period, smard_chunk, smard_chunks
from ledger.store import append, count_changes

WEEK_MS = 7 * 24 * 3600 * 1000


def collect_smard(since: datetime, client=None, workers: int = 8):
    client = client or httpx.Client(timeout=httpx.Timeout(30, connect=15), headers={"user-agent": "power-ledger"})
    since_ms = int(since.timestamp() * 1000)
    with ThreadPoolExecutor(workers) as pool:
        lists = pool.map(lambda s: (s, smard_chunks(client, s)), SMARD_SERIES)
        jobs = [(s, c) for s, chunks in lists for c in chunks if c + WEEK_MS > since_ms]
        parts = list(pool.map(lambda j: smard_chunk(client, *j), jobs))
    return [row for part in parts for row in part if row[1] * 1000 >= since_ms]


def collect_energy_charts(since: datetime, until: datetime, client=None):
    client = client or httpx.Client(timeout=httpx.Timeout(60, connect=15), headers={"user-agent": "power-ledger"})
    rows = []
    for year in range(since.year, until.year + 1):
        start = max(since.date().isoformat(), f"{year}-01-01")
        end = min(until.date().isoformat(), f"{year}-12-31")
        rows += energy_charts_period(client, start, end)
    return rows


def newest_file(raw: Path, source: str) -> str | None:
    """When the newest saved file of a source was read. The time is part of the file name."""
    names = sorted(p.stem.rsplit("_", 1)[1] for p in raw.glob(f"{source}_*.parquet"))
    return datetime.strptime(names[-1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).isoformat() if names else None


def note_sources(found: dict, now: datetime, file=Path("data/gold/sources.json"), raw=Path("data/raw")):
    """When each source was asked and when it last answered, so the app can say it openly."""
    old = json.loads(file.read_text()) if file.exists() else {}
    stamp = now.isoformat(timespec="seconds")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({s: {"asked": stamp, "answered": stamp if s in found else old.get(s, {}).get("answered") or newest_file(raw, s)}
                                for s in ("smard", "energy_charts")}, indent=1) + "\n")


def collect(since: datetime, now: datetime) -> dict:
    """Read both sources at the same time. If one is down, the other still counts."""
    jobs = {"smard": (collect_smard, since), "energy_charts": (collect_energy_charts, since, now)}
    found = {}
    with ThreadPoolExecutor(len(jobs)) as pool:
        running = {source: pool.submit(*job) for source, job in jobs.items()}
        for source, job in running.items():
            try:
                found[source] = job.result()
            except (httpx.HTTPError, ValueError, KeyError) as e:
                print(f"WARNING {source} could not be read: {type(e).__name__}: {e}", file=sys.stderr)
    return found


def save(out: Path, found: dict, now: datetime) -> int:
    revised = 0
    for source, rows in found.items():
        result = append(out, source, rows, now)
        revised += result["revised"]
        print(json.dumps({"source": source, **result}))
    return revised


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--since", help="first day, for example 2023-01-01")
    p.add_argument("--out", type=Path, default=Path("data/raw"))
    a = p.parse_args()
    now = datetime.now(UTC)
    if a.since:
        save(a.out, collect(datetime.fromisoformat(a.since).replace(tzinfo=UTC), now), now)
        return
    # Whole months are corrected long after they end. So every Monday, or as soon as a short
    # run finds many corrections, read more than a year again instead of three weeks.
    found = collect(now - timedelta(days=21), now)
    if now.weekday() == 0 or count_changes(a.out, found) > 100:
        found = collect(now - timedelta(days=400), now)
    save(a.out, found, now)
    note_sources(found, now, raw=a.out)
    if not found:
        sys.exit("No source could be read.")


if __name__ == "__main__":
    main()
