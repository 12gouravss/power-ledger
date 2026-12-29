from datetime import UTC, datetime

import httpx

from ledger.ingest import collect_smard
from ledger.sources import SMARD_SERIES

WEEK = 7 * 24 * 3600 * 1000
START = 1767225600000


def test_reads_only_the_weeks_it_needs_and_retries():
    calls = {"files": 0, "failed": False}

    def answer(request):
        if "index_" in request.url.path:
            return httpx.Response(200, json={"timestamps": [START, START + WEEK]})
        if not calls["failed"]:
            calls["failed"] = True
            return httpx.Response(503)
        calls["files"] += 1
        start = int(request.url.path.split("_")[-1].removesuffix(".json"))
        return httpx.Response(200, json={"series": [[start, 1.5], [start + 3600000, None]]})

    client = httpx.Client(transport=httpx.MockTransport(answer))
    since = datetime.fromtimestamp((START + WEEK) / 1000, UTC)
    rows = collect_smard(since, client, workers=1)
    assert calls["files"] == len(SMARD_SERIES)
    assert len(rows) == 2 * len(SMARD_SERIES)
