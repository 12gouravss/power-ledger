"""Read the two public sources. Every reader yields (series, unix_seconds, value)."""

import time
from dataclasses import dataclass

import httpx

SMARD = "https://www.smard.de/app/chart_data"
ENERGY_CHARTS = "https://api.energy-charts.info"


@dataclass(frozen=True)
class Series:
    name: str
    filter_id: int
    region: str = "DE"


# SMARD's own filter numbers. Energy values are MWh per interval, prices EUR/MWh.
SMARD_SERIES = [
    Series("price", 4169, "DE-LU"),
    Series("load", 410),
    Series("solar", 4068),
    Series("wind_onshore", 4067),
    Series("wind_offshore", 1225),
    Series("biomass", 4066),
    Series("hydro", 1226),
    Series("other_renewable", 1228),
    Series("lignite", 1223),
    Series("hard_coal", 4069),
    Series("gas", 4071),
    Series("pumped_storage", 4070),
    Series("other_conventional", 1227),
    Series("solar_forecast", 125),
    Series("wind_onshore_forecast", 123),
    Series("wind_offshore_forecast", 3791),
]


def get_json(client: httpx.Client, url: str, params=None, tries: int = 4):
    """GET with patience: waits longer after each failure and obeys Retry-After."""
    for attempt in range(tries):
        try:
            r = client.get(url, params=params)
            if r.status_code == 429 or r.status_code >= 500:
                raise httpx.HTTPStatusError("busy", request=r.request, response=r)
            r.raise_for_status()
            return r.json()
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            response = getattr(e, "response", None)
            if response is not None and response.status_code < 500 and response.status_code != 429:
                raise
            if attempt == tries - 1:
                raise
            asked = response.headers.get("retry-after", "") if response is not None else ""
            time.sleep(min(float(asked) if asked.isdigit() else 2**attempt, 90))


def smard_chunks(client, series: Series, resolution: str = "hour") -> list[int]:
    """Start times (ms) of the weekly files SMARD offers for one series."""
    url = f"{SMARD}/{series.filter_id}/{series.region}/index_{resolution}.json"
    return sorted(get_json(client, url)["timestamps"])


def smard_chunk(client, series: Series, start_ms: int, resolution: str = "hour"):
    f, r = series.filter_id, series.region
    body = get_json(client, f"{SMARD}/{f}/{r}/{f}_{r}_{resolution}_{start_ms}.json")
    return [(series.name, ms // 1000, v) for ms, v in body["series"]]


# The same quantities at Fraunhofer ISE's Energy-Charts: average MW per 15 minutes.
ENERGY_CHARTS_SERIES = {
    "Load": "load",
    "Solar": "solar",
    "Wind onshore": "wind_onshore",
    "Wind offshore": "wind_offshore",
    "Fossil brown coal / lignite": "lignite",
    "Fossil hard coal": "hard_coal",
    "Fossil gas": "gas",
    "Biomass": "biomass",
}


def energy_charts_period(client, start: str, end: str):
    """Both days are included. The free API allows about two calls a minute."""
    params = {"country": "de", "start": start, "end": end}
    body = get_json(client, f"{ENERGY_CHARTS}/public_power", params)
    found = {p["name"]: p["data"] for p in body["production_types"]}
    missing = set(ENERGY_CHARTS_SERIES) - set(found)
    if missing:
        raise ValueError(f"Energy-Charts no longer sends: {sorted(missing)}")
    return [
        (ours, unix, value)
        for theirs, ours in ENERGY_CHARTS_SERIES.items()
        for unix, value in zip(body["unix_seconds"], found[theirs], strict=True)
    ]
