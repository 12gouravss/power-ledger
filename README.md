# Power ledger

A daily data pipeline for the German power market. It keeps every version of every number, tests whether the numbers can be true, and publishes only what passes.

![The app: one day as a sky with the power price in it](media/app.png)

**Built with:** SQL, dbt, Databricks (Delta), DuckDB, Python, GitHub Actions, Streamlit

## Why I built it

Public power data is corrected for months after it first appears. If a pipeline overwrites the old numbers, nobody can explain later why a report said something else. I wanted a pipeline that remembers, and tests that find wrong data and not only missing data.

## What I found

**1. From March to September the cheap hours are at midday, not at night.** Take a machine that needs four hours in a row. Since January 2025:

| When it runs | EUR per MWh | Share of the possible saving |
|---|---|---|
| Any time | 109.9 | 0 % |
| Night, 2:00 | 102.9 | 12 % |
| Midday, 11:00 | 65.2 | 78 % |
| **Calendar timer** (midday March to September, else night) | **57.7** | **91 %** |
| Best plan possible | 52.4 | 100 % |

I picked the months of the calendar timer from 2023 and 2024 only and judged it on 2025 and 2026. These are wholesale prices without grid fees and taxes.

**2. Solar power sells for about half of the average price.** It earned 76 % of the average price in 2023 and 52 % in 2026. In 2026, 20 % of all solar power was made in hours with a price below zero.

**3. Two public sources draw the same curve with different totals.** SMARD and Energy-Charts differ by one factor per month. It is almost the same for every day of that month and close to 1 in the newest months. For gas in 2024 the totals differ by about 30 %. One known reason is that Fraunhofer ISE [corrects its data with monthly statistics](https://www.ise.fraunhofer.de/en/press-media/press-releases/2026/german-public-electricity-generation-in-2025-wind-and-solar-power-take-the-lead.html) that arrive later.

**4. Standard tests are not enough.** I damaged 84 deliveries in 14 different ways, for example solar shifted by one hour or demand in the wrong unit.

| | Noticed |
|---|---|
| Standard tests (not empty, unique, known names) | 12 of 84 |
| All tests, with tests about meaning | 78 of 84 |

My first version missed three kinds of damage. I added tests for two of them and repeated the check on other days, which is the result above. One wrong price hour still slips through, because both sources take prices from the same place.

## How it works

```mermaid
flowchart LR
  A[SMARD] --> L[(Ledger<br/>append only)]
  B[Energy-Charts] --> L
  L --> V[observation_versions<br/>valid_from, valid_to]
  V --> H[hourly_values<br/>impossible values held back]
  H --> M[marts]
  M --> T{all tests pass?}
  T -- yes --> G[gold tables] --> S[Streamlit app]
  T -- no --> X[stop, gold stays as it was]
```

- **Ledger:** a number is written only when it is new or has changed. Nothing is updated or deleted.
- **Time travel:** `dbt build --full-refresh --vars '{as_of: "2027-01-15 06:00:00"}'` rebuilds every table as it was known at that moment.
- **Incremental:** a daily run reads only new rows and the history of the numbers they touch. A test proves that daily runs and a full rebuild give the same history.
- **Clock changes:** one day a year has 23 hours and one has 25. Tables join on UTC, and a unit test covers the short day.
- **Late corrections:** the daily run reads three weeks again. On Mondays, or when it finds many corrections, it reads 400 days.
- **One source down:** the other is still collected and saved. A test fails when a feed falls more than four days behind.
- **Write, audit, publish:** models are built and tested in one schema and copied to `gold` only after all tests passed.

## Run it

You need [uv](https://docs.astral.sh/uv/). The first download takes about a minute.

```bash
git clone https://github.com/12gouravss/power-ledger && cd power-ledger
export UV_PYTHON=3.12
uv sync
uv run python -m ledger.ingest --since 2022-12-31
uv run dbt build --project-dir dbt --profiles-dir dbt
uv run dbt run-operation publish --project-dir dbt --profiles-dir dbt
uv run python -m ledger.export
uv run --with-requirements app/requirements.txt streamlit run app/streamlit_app.py
```

Tests: `uv run pytest`. The broken deliveries: `uv run python -m ledger.break_it` (about two minutes).

### On Databricks

The same dbt project runs on Databricks. The raw files travel with the bundle, so the workspace needs no internet access. This works with the free edition's serverless compute.

```bash
bash databricks/run.sh https://<your-workspace>.cloud.databricks.com
```

The job loads the files with `COPY INTO`, runs `dbt build`, and publishes to `workspace.power_gold` only when all tests pass.

**Status:** The job ran on 29 December 2026 in a free Databricks workspace. It loaded 1,679,818 rows, built all models, passed all tests and published, in under three minutes. I start this job by hand; the daily run uses DuckDB in GitHub Actions. On open-source Spark 4.3 with Delta, I also checked that the results are the same as on DuckDB.

## Limits

- The ledger started on 29 December 2026. Corrections before that day are not in it.
- I chose the faults and set the limits of the tests so that real days since 2023 pass. The first false alarm came on the first day: SMARD corrected solar for 25 December by 2.7 % while Energy-Charts could not be reached. Now a corrected day gets three days before the two sources are compared, so a wrong correction can stay unnoticed for that long.
- `gold` tables are replaced one after the other, so a reader could see a mix for a few seconds.
- The two sources may count some plants differently, so not every difference is a correction.

## Data

Bundesnetzagentur | SMARD.de, and Energy-Charts by Fraunhofer ISE. Both under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). I turned quarter hours into hours and combined the two sources.
