"""Forecast the day after tomorrow, whose prices are not public yet: python -m ledger.forecast

The daily run starts after the prices of the next day are out. So on day D the prices up to
D+1 are known, and the target is D+2. Demand, wind and solar arrive late, so the newest day
used from them is D-2. Nothing newer than that may touch a feature (see tests/test_forecast.py).
"""

import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HOURS = 24
RULE_MONTHS = range(3, 10)  # the calendar timer: midday from March to September, else night


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    return date(year, f // 31, f % 31 + 1)


def holidays(year: int) -> set:
    """The nine public holidays that all of Germany has."""
    moving = {easter(year) + timedelta(days=n) for n in (-2, 1, 39, 50)}
    return moving | {date(year, m, d) for m, d in ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26))}


def day_table(hours: pd.DataFrame, column: str) -> pd.DataFrame:
    """One row per local day, one column per clock hour. The short day gets its missing hour
    from its neighbours, the long day the average of its double hour."""
    t = hours.pivot_table(index="day_berlin", columns="hour_of_day", values=column, aggfunc="mean")
    t.index = pd.DatetimeIndex(t.index)
    t = t.reindex(columns=range(HOURS)).asfreq("D")
    return t[t.notna().sum(axis=1) >= 23].interpolate(axis=1, limit=1).asfreq("D")


def features(hours: pd.DataFrame, until=None) -> pd.DataFrame:
    """One row per hour of each target day. `level` and `spread` are the average and the
    standard deviation of the last known week. Prices are learned relative to them, because
    2026 was much more expensive than 2024."""
    price = day_table(hours, "price_eur_mwh")
    days = pd.date_range(price.index[0] + pd.Timedelta(days=8), until or price.index[-1])
    price = price.reindex(pd.date_range(price.index[0], days[-1]))

    def lag(table, n):
        return table.shift(n).reindex(days)

    week = np.stack([lag(price, n).to_numpy() for n in range(1, 8)])
    level = week.mean(axis=(0, 2))
    spread = np.maximum(week.std(axis=(0, 2)), 5)
    scaled = lambda values: ((values.T - level) / spread).T
    wide = {}  # one value per day, the same for its 24 hours
    long = {}  # one value per hour
    for n in (1, 2, 3, 7):
        long[f"price_{n}"] = scaled(lag(price, n).to_numpy())
    long["price_week"] = scaled(week.mean(axis=0))
    for n in (1, 2, 7):
        p = scaled(lag(price, n).to_numpy())
        wide |= {f"mean_{n}": p.mean(axis=1), f"low_{n}": p.min(axis=1), f"high_{n}": p.max(axis=1)}
    wide["last_hour"] = scaled(lag(price, 1).to_numpy())[:, -1]
    for name in ("residual_load_mwh", "solar_mwh"):
        t = day_table(hours, name).reindex(price.index).ffill(limit=3) / 1000
        long[name] = lag(t, 4).to_numpy()
        wide[f"{name}_day"] = lag(t, 4).mean(axis=1).to_numpy()
    free = set().union(*(holidays(y) for y in range(days[0].year, days[-1].year + 1)))
    kind = lambda d: 7 if d.date() in free else d.weekday()
    for n in (0, 1, 7):
        wide[f"kind_{n}"] = np.array([kind(d - pd.Timedelta(days=n)) for d in days])
    turn = 2 * np.pi * days.day_of_year / 365.25
    wide |= {"sin": np.sin(turn), "cos": np.cos(turn), "level": level, "spread": spread}

    out = pd.DataFrame({k: np.repeat(np.asarray(v), HOURS) for k, v in wide.items()})
    for k, v in long.items():
        out[k] = v.ravel()
    out.insert(0, "day", np.repeat(days, HOURS))
    out.insert(1, "hour", np.tile(range(HOURS), len(days)))
    out["price"] = price.reindex(days).to_numpy().ravel()
    return out


INPUTS = ["hour", *(f"price_{n}" for n in (1, 2, 3, 7)), "price_week",
          *(f"{k}_{n}" for n in (1, 2, 7) for k in ("mean", "low", "high")), "last_hour",
          "residual_load_mwh", "residual_load_mwh_day", "solar_mwh", "solar_mwh_day",
          "kind_0", "kind_1", "kind_7", "sin", "cos", "level", "spread"]
KINDS = ["kind_0", "kind_1", "kind_7"]
LATE = ["residual_load_mwh", "residual_load_mwh_day", "solar_mwh", "solar_mwh_day"]  # not always published in time


def usable(test) -> list:
    """The inputs that every row of `test` has. Without wind and solar data, prices and the calendar remain."""
    return [c for c in INPUTS if not (c in LATE and test[c].isna().any())]


def target(f):
    return (f["price"] - f["level"]) / f["spread"]


def linear(train, test, inputs=INPUTS):
    """Ridge regression, one equation per hour, that sees all 24 hours of the days before."""
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def by_day(f):
        curves = [f.pivot(index="day", columns="hour", values=c).add_prefix(c + "_h")
                  for c in ("price_1", "price_2", "price_7", "residual_load_mwh") if c not in LATE or c in inputs]
        once = f[f["hour"] == 0].set_index("day")
        kinds = [(once[k] == v).astype(float).rename(f"{k}_{v}") for k in KINDS[:2] for v in range(8)]
        daily = ["mean_1", "mean_2", "mean_7", "low_1", "high_1", "sin", "cos", "residual_load_mwh_day", "solar_mwh_day"]
        return pd.concat([*curves, once[[c for c in daily if c in inputs]], *kinds], axis=1)

    y = train.assign(y=target(train).clip(-4, 4)).pivot(index="day", columns="hour", values="y")
    model = make_pipeline(StandardScaler(), Ridge(100)).fit(by_day(train), y)
    return model.predict(by_day(test)).ravel()


def lightgbm(train, test, inputs=INPUTS):
    from lightgbm import LGBMRegressor

    model = LGBMRegressor(objective="l1", num_leaves=32, n_estimators=200, learning_rate=0.03, min_child_samples=50,
                          subsample=0.8, subsample_freq=1, colsample_bytree=0.6, random_state=7, n_jobs=1, verbose=-1)
    return model.fit(train[inputs], target(train), categorical_feature=KINDS).predict(test[inputs])


def xgboost(train, test, inputs=INPUTS):
    from xgboost import XGBRegressor

    model = XGBRegressor(objective="reg:absoluteerror", max_depth=7, n_estimators=200, learning_rate=0.03,
                         min_child_weight=20, subsample=0.8, colsample_bytree=0.6, random_state=7, n_jobs=1)
    return model.fit(train[inputs], target(train)).predict(test[inputs])


MODELS = {"linear": linear, "lightgbm": lightgbm, "xgboost": xgboost}


def predict(train, test) -> pd.DataFrame:
    """Price forecasts of the three models and of their average, in EUR per MWh."""
    inputs = usable(test)
    train = train[train[inputs].notna().all(axis=1).groupby(train["day"]).transform("all")]
    out = pd.DataFrame({n: m(train, test, inputs) * test["spread"].to_numpy() + test["level"].to_numpy()
                        for n, m in MODELS.items()}, index=test.index)
    out["average"] = out.mean(axis=1)
    return out


def four_hours(prices):
    """Average price of four hours in a row, for each possible start."""
    p = np.asarray(prices).reshape(-1, HOURS)
    return np.stack([p[:, i:i + 4].mean(axis=1) for i in range(HOURS - 3)], axis=1)


def plans(f, forecast):
    """What one MWh cost per day if a four-hour job started when each rule says."""
    real = four_hours(f["price"])
    row = np.arange(len(real))
    midday = pd.DatetimeIndex(f["day"].iloc[::HOURS]).month.isin(RULE_MONTHS)
    return pd.DataFrame({
        "any time": f["price"].to_numpy().reshape(-1, HOURS).mean(axis=1), "night": real[:, 2],
        "calendar timer": np.where(midday, real[:, 11], real[:, 2]),
        "copy the day before": real[row, four_hours(f["price_1"]).argmin(axis=1)],
        "forecast": real[row, four_hours(forecast).argmin(axis=1)], "best possible": real.min(axis=1)},
        index=f["day"].iloc[::HOURS])


def scorecard(hours: pd.DataFrame, made: pd.DataFrame, days=14) -> pd.DataFrame:
    """Every day that has a real price by now: when would the forecast have started a four-hour job, when was
    it really cheapest, and what did each plan cost? The last two weeks are filled up with days forecast
    afterwards, with models that learned only from the days before. They are marked and never mixed in."""
    f = features(hours)
    rows = []
    for day, g in f.groupby("day"):
        saved = made[made["day"] == day.date()].sort_values("hour")
        if saved.empty and day <= f["day"].max() - pd.Timedelta(days=days):
            continue
        real = len(saved) == HOURS
        guess = saved["forecast"] if real else predict(f[f["day"] < day], g)["average"]
        cost = plans(g, guess).iloc[0]
        rows.append({"day": day.date(), "saved_before": real, "planned_start": int(four_hours(guess).argmin()),
                     "best_start": int(four_hours(g["price"]).argmin()),
                     "miss": float(np.abs(g["price"].to_numpy() - np.asarray(guess)).mean()),
                     **{k.replace(" ", "_"): float(v) for k, v in cost.items()}})
    return pd.DataFrame(rows)


def still_open(day, now: datetime) -> bool:
    """Prices are set in an auction at noon the day before. After that a forecast proves nothing."""
    auction = datetime.combine(pd.Timestamp(day).date() - timedelta(days=1), datetime.min.time(), ZoneInfo("Europe/Berlin"))
    return now < auction + timedelta(hours=12)


def next_day(hours: pd.DataFrame, calibration=90) -> pd.DataFrame:
    """Forecast the first day without prices. The band is as wide as 80 % of the misses on the last
    90 days, which are left out of the training for this purpose."""
    known = day_table(hours, "price_eur_mwh").index[-1]
    f = features(hours, until=known + pd.Timedelta(days=1))
    if f.loc[f["day"] > known, LATE].isna().any(axis=None):  # then the band must come from the same smaller models
        f[LATE] = np.nan
    past, new = f[f["day"] <= known], f[f["day"] > known]
    cut = known - pd.Timedelta(days=calibration)
    recent = past[past["day"] > cut]
    if f[LATE].notna().any(axis=None):
        recent = recent[recent[LATE].notna().all(axis=1).groupby(recent["day"]).transform("all")]
    miss = (recent["price"] - predict(past[past["day"] <= cut], recent)["average"]).abs() / recent["spread"]
    width = miss.groupby(recent["hour"]).quantile(0.8).to_numpy() * new["spread"].to_numpy()
    price = predict(past, new)["average"].to_numpy()
    return pd.DataFrame({"day": new["day"].dt.date, "hour": new["hour"], "forecast": price,
                         "low": price - width, "high": price + width}).reset_index(drop=True)


def main(now=None, store=Path("data/forecast"), gold=Path("data/gold")):
    import duckdb

    now = now or datetime.now(ZoneInfo("UTC"))
    with duckdb.connect(os.getenv("LEDGER_DB", "data/ledger.duckdb"), read_only=True) as con:
        hours = con.execute("select * from gold.fct_market_hour where price_eur_mwh is not null").df()
    new = next_day(hours)
    day = new["day"].iloc[0]
    file = store / f"{day}.parquet"
    store.mkdir(parents=True, exist_ok=True)
    if file.exists():
        print(f"{day} already has a forecast. The first one counts.")
    elif not still_open(day, now):
        print(f"The prices of {day} are already set, so a forecast would prove nothing.")
    else:
        new.assign(made_at=now.replace(tzinfo=None)).to_parquet(file, index=False)
        print(f"Forecast for {day}: {new['forecast'].mean():.0f} EUR per MWh on average")
    if any(store.glob("*.parquet")):  # every forecast ever made, next to the price that came true
        made = pd.concat(pd.read_parquet(p) for p in sorted(store.glob("*.parquet")))
        real = day_table(hours, "price_eur_mwh").rename_axis("day").stack().rename("price").reset_index()
        real["day"] = real["day"].dt.date
        made.merge(real.rename(columns={"hour_of_day": "hour"}), on=["day", "hour"], how="left").to_parquet(
            gold / "forecast.parquet", index=False)
        card = scorecard(hours, made)
        card.to_parquet(gold / "scorecard.parquet", index=False)
        print(f"Scorecard: {len(card)} days, {int(card['saved_before'].sum())} of them forecast before the price was known")


if __name__ == "__main__":
    main()
