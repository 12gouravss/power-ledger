"""Would the forecast have helped? python -m ledger.backtest  (about a minute)
With --prices-only it asks how much is lost on days when wind and solar data are late.

The settings and the choice of the model use 2024 only. 2025 and 2026 are the test. For every month the
models learn again from all days that were over by then, as they would have in real life.
"""

import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ledger.forecast import HOURS, LATE, features, plans, predict

RESULTS = Path("results/forecast.json")
BAND = 0.8


def month(job):
    f, start = job
    end = start + pd.DateOffset(months=1)
    test = f[(f["day"] >= start) & (f["day"] < end)]
    return pd.concat([test, predict(f[f["day"] < start], test)], axis=1)


def month_twice(job):
    f, start = job
    return month(job).assign(prices_only=month((f.assign(**dict.fromkeys(LATE, np.nan)), start))["average"])


def prices_only():
    """The test days again, once with all inputs and once without wind, solar and demand."""
    con = duckdb.connect(os.getenv("LEDGER_DB", "data/ledger.duckdb"), read_only=True)
    f = features(con.execute("select * from gold.fct_market_hour").df())
    f = f[f[LATE].notna().all(axis=1).groupby(f["day"]).transform("all")]
    os.environ["OMP_NUM_THREADS"] = "1"
    starts = pd.date_range("2025-01-01", f["day"].max(), freq="MS")
    with ProcessPoolExecutor(os.cpu_count(), mp_context=get_context("spawn")) as pool:
        f = pd.concat(pool.map(month_twice, [(f[f["day"] < s + pd.DateOffset(months=1)], s) for s in starts]))
    out = {"days": len(f) // HOURS, "first": str(f["day"].min().date()), "last": str(f["day"].max().date())}
    for name, column in (("all_inputs", "average"), ("prices_only", "prices_only")):
        out[name] = {"miss_eur_mwh": round(float((f["price"] - f[column]).abs().mean()), 2),
                     "price_paid": round(float(plans(f, f[column])["forecast"].mean()), 2)}
    Path("results/forecast_prices_only.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def simple_rules(f):
    """What anyone can do without a model."""
    old = lambda n: f[f"price_{n}"] * f["spread"] + f["level"]
    normal = f["kind_0"].isin([1, 2, 3, 4])  # Tuesday to Friday look like the day before
    return pd.DataFrame({"same as last week": old(7), "same as the day before": old(1),
                         "day before or last week": np.where(normal, old(1), old(7))})


def band(f, forecast, days=90):
    """Width of the band from the misses of the last 90 days, per hour of the day."""
    miss = ((f["price"] - forecast).abs() / f["spread"]).to_numpy().reshape(-1, HOURS)
    width = pd.DataFrame(miss).rolling(days).quantile(BAND).shift(1).to_numpy().ravel()
    return width * f["spread"].to_numpy()


def by_weeks(daily, times=4000):
    """95 % range of an average, drawing whole weeks, because neighbouring days are alike."""
    d = np.asarray(daily)
    weeks = [d[i:i + 7] for i in range(0, len(d), 7)]
    s, n = np.array([w.sum() for w in weeks]), np.array([len(w) for w in weeks])
    pick = np.random.default_rng(7).integers(0, len(weeks), (times, len(weeks)))
    return [round(float(x), 2) for x in np.quantile(s[pick].sum(1) / n[pick].sum(1), [0.025, 0.975])]


def judge(f, chosen):
    rules = simple_rules(f)
    everything = pd.concat([rules, f[["linear", "lightgbm", "xgboost", "average"]]], axis=1)
    miss = everything.rsub(f["price"], axis=0).abs()
    cost = plans(f, f[chosen])
    average = cost.mean()
    possible = average["any time"] - average["best possible"]
    best_rule = miss[rules.columns].mean().idxmin()
    day = lambda s: s.to_numpy().reshape(-1, HOURS).mean(axis=1)
    return {
        "days": len(cost), "first": str(cost.index[0].date()), "last": str(cost.index[-1].date()),
        "miss_eur_mwh": miss.mean().round(2).to_dict(), "best_simple_rule": best_rule,
        "smaller_miss_than_best_rule": {"eur": round(float((miss[best_rule] - miss[chosen]).mean()), 2),
                                        "range": by_weeks(day(miss[best_rule] - miss[chosen]))},
        "price_paid": average.round(2).to_dict(),
        "share_of_saving": ((average["any time"] - average) / possible).round(3).to_dict(),
        "saved_against": {rule: {"eur": round(float((cost[rule] - cost["forecast"]).mean()), 2),
                                 "range": by_weeks(cost[rule] - cost["forecast"])}
                          for rule in ("calendar timer", "copy the day before")},
    }


def main():
    con = duckdb.connect(os.getenv("LEDGER_DB", "data/ledger.duckdb"), read_only=True)
    f = features(con.execute("select * from gold.fct_market_hour").df())
    starts = pd.date_range("2024-01-01", f["day"].max(), freq="MS")
    os.environ["OMP_NUM_THREADS"] = "1"  # one process per core, so no model starts threads of its own
    with ProcessPoolExecutor(os.cpu_count(), mp_context=get_context("spawn")) as pool:
        f = pd.concat(pool.map(month, [(f[f["day"] < s + pd.DateOffset(months=1)], s) for s in starts]))
    chosen = (f[f["day"] < "2025"][["linear", "lightgbm", "xgboost", "average"]]
              .rsub(f["price"], axis=0).abs().mean().idxmin())
    f["width"] = band(f, f[chosen])
    test = f[f["day"] >= "2025"]
    inside = (test["price"] - test[chosen]).abs() <= test["width"]
    out = {"chosen_on_2024": chosen, "choice_2024": judge(f[f["day"] < "2025"], chosen), "test": judge(test, chosen),
           "test_by_year": {y: judge(g, chosen) for y, g in test.groupby(test["day"].dt.year.astype(str))},
           "band": {"promised": BAND, "inside": round(float(inside.mean()), 3),
                    "average_width_eur": round(float(2 * test["width"].mean()), 1)}}
    RESULTS.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return f


if __name__ == "__main__":
    prices_only() if "--prices-only" in sys.argv else main()
