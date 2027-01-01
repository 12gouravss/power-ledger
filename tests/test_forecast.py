from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from ledger import forecast as fc
from ledger.backtest import band
from ledger.forecast import four_hours


@pytest.fixture(scope="module")
def hours():
    utc = pd.date_range("2025-10-01", "2026-05-01", freq="h", tz="UTC")
    local = utc.tz_convert("Europe/Berlin")
    r = np.random.default_rng(1)
    wave = np.cos((local.hour - 19) / 24 * 2 * np.pi)
    f = pd.DataFrame({"day_berlin": local.tz_localize(None).normalize(), "hour_of_day": local.hour,
                      "price_eur_mwh": 80 + 30 * wave + r.normal(0, 8, len(utc)),
                      "residual_load_mwh": 30000 + 9000 * wave + r.normal(0, 900, len(utc)),
                      "solar_mwh": np.maximum(0, -wave) * 20000})
    return f[(f["day_berlin"] > "2025-10-01") & (f["day_berlin"] < "2026-05-01")]


def test_no_feature_knows_the_future(hours):
    day = pd.Timestamp("2026-02-10")
    changed = hours.copy()
    changed.loc[changed["day_berlin"] >= day, "price_eur_mwh"] = 9999
    late = changed["day_berlin"] >= day - pd.Timedelta(days=3)
    changed.loc[late, ["residual_load_mwh", "solar_mwh"]] = 9999
    a, b = (fc.features(h).set_index("day").loc[day, fc.INPUTS] for h in (hours, changed))
    pd.testing.assert_frame_equal(a, b)


def test_the_newest_known_price_is_used(hours):
    day = pd.Timestamp("2026-02-10")
    changed = hours.copy()
    changed.loc[changed["day_berlin"] == day - pd.Timedelta(days=1), "price_eur_mwh"] += 50
    a, b = (fc.features(h).set_index("day").loc[day] for h in (hours, changed))
    assert not np.allclose(a["level"], b["level"])


def test_days_with_23_and_25_hours_get_24_columns(hours):
    t = fc.day_table(hours, "price_eur_mwh")
    assert t.shape[1] == 24
    assert t.loc[["2025-10-26", "2026-03-29"]].notna().all(axis=None)


def test_german_holidays():
    assert fc.easter(2026) == date(2026, 4, 5)
    assert {date(2026, 4, 3), date(2026, 5, 14), date(2026, 5, 25), date(2026, 10, 3)} <= fc.holidays(2026)
    assert len(fc.holidays(2026)) == 9


def test_a_forecast_after_the_auction_is_refused():
    day = date(2026, 12, 31)
    assert fc.still_open(day, datetime(2026, 12, 30, 10, 59, tzinfo=UTC))
    assert not fc.still_open(day, datetime(2026, 12, 30, 11, 0, tzinfo=UTC))


def test_next_day_has_24_hours_and_a_band_around_the_forecast(hours):
    new = fc.next_day(hours, calibration=30)
    assert new["day"].unique().tolist() == [date(2026, 5, 1)]
    assert len(new) == 24
    assert (new["low"] < new["forecast"]).all() and (new["forecast"] < new["high"]).all()
    assert new["forecast"].idxmax() in range(17, 22)  # the made-up prices peak at 19:00


def test_the_band_uses_only_earlier_days():
    n = 100
    f = pd.DataFrame({"price": np.zeros(n * 24), "spread": np.ones(n * 24)})
    forecast = pd.Series(np.ones(n * 24))
    before = band(f, forecast)
    forecast.iloc[95 * 24:96 * 24] = 1000
    after = band(f, forecast)
    np.testing.assert_array_equal(before[:96 * 24], after[:96 * 24])


def test_four_hours_in_a_row():
    prices = np.full(24, 10.0)
    prices[11:15] = 2
    assert four_hours(prices)[0].argmin() == 11
    assert four_hours(prices)[0].min() == 2


def test_the_scorecard_never_mixes_real_and_later_forecasts(hours):
    recent = hours[hours["day_berlin"] < "2026-04-30"]
    day = date(2026, 4, 28)
    saved = pd.DataFrame({"day": day, "hour": range(24), "forecast": [0.0 if h in (2, 3, 4, 5) else 50.0 for h in range(24)]})
    card = fc.scorecard(recent, saved, days=3).set_index("day")
    assert card["saved_before"].tolist() == [False, True, False]
    assert card.loc[day, "planned_start"] == 2  # exactly what was saved, not a new forecast
    assert (card["best_possible"] <= card["forecast"] + 1e-9).all()
    assert card["best_start"].between(5, 7).all()  # the made-up prices are lowest around 7:00


def test_wind_and_solar_data_that_are_days_late_do_not_stop_the_forecast(hours):
    """From 27 December 2026 SMARD published no wind and solar data for days, but prices went on."""
    late = hours.copy()
    late.loc[late["day_berlin"] > "2026-04-20", ["residual_load_mwh", "solar_mwh"]] = np.nan
    without = hours.assign(residual_load_mwh=np.nan, solar_mwh=np.nan)
    a, b = fc.next_day(late, calibration=30), fc.next_day(without, calibration=30)
    assert a["forecast"].notna().all() and (a["low"] < a["high"]).all()
    pd.testing.assert_frame_equal(a, b)  # nothing old is filled in, only prices and the calendar are used
    card = fc.scorecard(late, pd.DataFrame({"day": [], "hour": [], "forecast": []}), days=3)
    assert len(card) == 3


def test_days_with_a_gap_are_left_out_once_the_data_are_back(hours):
    gap = hours.copy()
    gap.loc[gap["day_berlin"].between("2026-04-05", "2026-04-15"), ["residual_load_mwh", "solar_mwh"]] = np.nan
    new = fc.next_day(gap, calibration=30)
    assert new[["forecast", "low", "high"]].notna().all(axis=None)
