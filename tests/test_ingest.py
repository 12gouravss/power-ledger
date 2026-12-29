import json
from datetime import UTC, datetime, timezone

import httpx

from ledger import ingest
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


def test_one_source_down_does_not_stop_the_other(monkeypatch, capsys):
    def down(*args):
        raise httpx.ConnectError("reset")

    monkeypatch.setattr(ingest, "collect_smard", lambda since: [("load", 1767225600, 5.0)])
    monkeypatch.setattr(ingest, "collect_energy_charts", down)
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert ingest.collect(now, now) == {"smard": [("load", 1767225600, 5.0)]}
    assert "energy_charts could not be read" in capsys.readouterr().err


def test_the_last_answer_of_a_silent_source_is_remembered(tmp_path):
    file = tmp_path / "sources.json"
    first, later = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 2, tzinfo=UTC)
    ingest.note_sources({"smard": [], "energy_charts": []}, first, file)
    ingest.note_sources({"smard": []}, later, file)
    now = json.loads(file.read_text())
    assert now["smard"]["answered"] == now["smard"]["asked"] == "2026-01-02T00:00:00+00:00"
    assert now["energy_charts"] == {"asked": "2026-01-02T00:00:00+00:00", "answered": "2026-01-01T00:00:00+00:00"}
