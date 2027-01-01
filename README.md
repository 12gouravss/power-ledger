# Power ledger

This is my daily data pipeline for the German power market. It keeps every version of a number and tests if the numbers can be true. Only what passes the tests gets published.

![The app: one day as a sky with the power price in it](media/app.png)

**Built with:** SQL, dbt, Databricks (Delta), DuckDB, Python, scikit-learn, LightGBM, XGBoost, GitHub Actions, Streamlit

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

Of these 78, 72 stop the build. The other 6 are deliveries where one technology is missing. They only give a warning, because SMARD itself can be days late.

My first version missed three kinds of damage. I added tests for two of them and repeated the check on other days, which is the result above. One wrong price hour still slips through, because both sources take prices from the same place.

**5. A price forecast helps, but the simple timer is hard to beat.** Prices are public only until tomorrow. So every day three models forecast the day after tomorrow, and I use their average. On 728 days they had not seen (2025 and 2026):

| For a job of four hours | Share of the possible saving | EUR per MWh |
|---|---|---|
| Copy the best hours of the day before | 89 % | 58.9 |
| Calendar timer | 91 % | 57.7 |
| **Forecast** | **96 %** | **54.9** |

The forecast pays 2.71 EUR per MWh less than the timer (95 % range 1.60 to 4.17). For a single hour it is wrong by 21.5 EUR on average. Taking the price of the day before is wrong by 30.8 EUR.

| Average miss, EUR per MWh | 2024 (to choose the model) | 2025 and 2026 (test) |
|---|---|---|
| Same as the day before | 27.8 | 30.8 |
| Linear model (ridge) | 19.5 | 22.5 |
| XGBoost | 19.1 | 22.4 |
| LightGBM | 18.8 | 22.3 |
| **Average of the three** | **18.3** | **21.5** |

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
  G --> F[forecast for the day<br/>after tomorrow] --> S
  T -- no --> X[stop, gold stays as it was]
```

- **Ledger:** a number is written only when it is new or has changed. Nothing is updated or deleted.
- **Time travel:** `dbt build --full-refresh --vars '{as_of: "2027-01-15 06:00:00"}'` rebuilds every table as it was known at that moment.
- **Incremental:** a daily run reads only new rows and the history of the numbers they touch. A test proves that daily runs and a full rebuild give the same history.
- **Clock changes:** one day a year has 23 hours and one has 25. Tables join on UTC, and a unit test covers the short day.
- **Late corrections:** the daily run reads three weeks again. On Mondays, or when it finds many corrections, it reads 400 days.
- **One source down:** the other is still collected and saved. Prices and demand from SMARD may fall four days behind before the build stops. Energy-Charts only checks SMARD, so it gives a warning after four days and stops the build after two weeks. Until then the newest days are published without the comparison.
- **One technology late:** at the end of December 2026 SMARD published no wind and solar numbers for days, while prices and demand went on. My tests stopped the daily run five times, so there were no new forecasts either. Now a late technology gives a warning and stops the build only after two weeks. The missing hours stay empty, the app says so, and the forecast uses only prices and the calendar until the numbers arrive. On 731 days this was as good as the full forecast (wrong by 21.61 instead of 21.55 EUR on average, `results/forecast_prices_only.json`).
- **Forecast without looking ahead:** a forecast may use prices only up to the day before its target, and demand and solar only up to four days before. A test changes all later numbers and checks that nothing moves. The models learn again every month in the test, and every day in the daily run.
- **Honest scoring:** each daily forecast is saved before the noon auction that sets the price, and is never changed. The app compares it with the real price later.
- **Checked every day:** when the real price is out, the app compares the four hours from the forecast with the four hours that were really cheapest, and with the calendar timer. Days without a saved forecast are filled in afterwards, clearly marked and never counted as real forecasts.
- **Sources in the open:** the app shows when each source last answered. A second run in the evening tries again.
- **A range, not only a number:** the grey band should hold the real price in 80 % of all hours. In the test it held 79 %.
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

Forecast the next open day: `uv run python -m ledger.forecast`. Repeat the test of the forecast: `uv run python -m ledger.backtest` (under a minute). On a Mac, LightGBM and XGBoost need `brew install libomp`.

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
- The forecast sees no weather forecast, so it misses sudden wind or sun. The band is wide, about 66 EUR on average.
- The test of the forecast uses the numbers as they are today, including corrections that came later. The real daily forecasts do not have this problem.
- The months of the calendar timer were learned on 2023 and 2024, so only 2025 and 2026 are a fair comparison.
- `gold` tables are replaced one after the other, so a reader could see a mix for a few seconds.
- The two sources may count some plants differently, so not every difference is a correction.

## Data

Bundesnetzagentur | SMARD.de, and Energy-Charts by Fraunhofer ISE. Both under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). I turned quarter hours into hours and combined the two sources.
