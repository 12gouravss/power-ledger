"""Power ledger: when is electricity cheap in Germany, and can the numbers be trusted?"""

import json
import os
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import altair as alt
import pandas as pd
import streamlit as st

import look as ui

LOCAL = Path(os.getenv("GOLD_DIR", Path(__file__).parent.parent / "data" / "gold"))
REMOTE = "https://raw.githubusercontent.com/12gouravss/power-ledger/data/data/gold/"
RESULTS = Path(__file__).parent.parent / "results"
BLUE, ORANGE, AQUA, GREY, INK = "#23385F", "#E08A00", "#0B8A7A", "#9DB4C2", "#3E5368"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NAMES = {"solar": "Solar", "wind_onshore": "Wind onshore", "wind_offshore": "Wind offshore",
         "gas": "Gas", "hard_coal": "Hard coal", "lignite": "Lignite", "biomass": "Biomass",
         "load": "Demand"}

st.set_page_config("Power ledger", "⚡", layout="wide")


@st.cache_data(ttl=3600, show_spinner="Loading the newest tables")
def read(name: str):
    raw = (LOCAL / name).read_bytes() if (LOCAL / name).exists() else urlopen(REMOTE + name, timeout=30).read()
    return json.loads(raw) if name.endswith(".json") else pd.read_parquet(BytesIO(raw))


def style(chart, height=330):
    return (chart.properties(height=height, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(gridColor="#D5E4EB", domainColor="#8CA3B1", tickColor="#8CA3B1", labelFont="Barlow", titleFont="Barlow",
                            labelColor=INK, titleColor=INK, labelFontSize=12, titleFontWeight="normal")
            .configure_legend(labelColor=INK, titleColor=INK, orient="top", title=None, labelFontSize=12))


def weighted(df, columns, weight="days"):
    return {c: (df[c] * df[weight]).sum() / df[weight].sum() for c in columns}


st.html(ui.CSS)
status = read("status.json")
st.html('<div class="pl-top"><b>Power ledger</b><span>German electricity: when it is cheap, what solar earns, '
        'and whether the public numbers can be trusted.</span></div>')
hours = read("last_days.parquet").sort_values("hour_utc")
hours["day"] = pd.to_datetime(hours["day_berlin"]).dt.date
full = [k for k, g in hours.groupby("day") if len(g) >= 23]
picture = st.container()
day = st.select_slider("Pick a day", full, value=full[-1], format_func=lambda x: f"{x:%a %d %b}")
g = hours[hours["day"] == day]
picture.html(ui.hero(g["price_eur_mwh"].tolist(), g["hour_of_day"].tolist(), f"{day:%A, %d %B %Y}"))
st.html(ui.facts([
    ("values in the ledger", f"{status['stored_versions']:,}"),
    ("corrections noticed", f"{int(read('corrections.parquet')['corrected_values'].sum()):,}"),
    ("prices known until (UTC)", f"{pd.Timestamp(status['last_hour']):%d %b, %H:%M}"),
    ("last build that passed all tests (UTC)", f"{pd.Timestamp(status['built_at']):%d %b, %H:%M}")]))

try:
    asked = read("sources.json")
except OSError:
    asked = {}
st.html(ui.sources([(name, asked[k]["answered"] == asked[k]["asked"], asked[k]["answered"])
                    for k, name in (("smard", "SMARD"), ("energy_charts", "Energy-Charts")) if k in asked]))
ends = read("feed_status.parquet").query("source == 'smard'").set_index("series")["last_hour"]
missing = [s for s in ends.index if s in NAMES and s != "price" and ends["load"] - ends[s] > pd.Timedelta(hours=36)]
if missing:
    st.info(f"SMARD has published no newer numbers for {', '.join(NAMES[s].lower() for s in missing)} since "
            f"{min(ends[s] for s in missing):%d %B, %H:%M} UTC. The missing hours stay empty, and "
            "until they arrive the forecast uses only prices and the calendar.")

when, ahead, solar, two, trust, history = st.tabs(
    ["When to run", "Forecast", "What solar earns", "Two sources", "Can the tests be trusted?", "Corrections"])

with when:
    m = read("calendar_rule_month.parquet")
    w = weighted(m, ["any_time", "night", "midday", "calendar_rule", "cheapest"])
    possible = w["any_time"] - w["cheapest"]
    share = {k: (w["any_time"] - w[k]) / possible for k in w}
    st.subheader("From March to September the cheap hours are at midday, not at night")
    st.markdown(
        f"Take a job that needs four hours in a row, such as charging or cooling. Since January 2025 the "
        f"old rule, start at 2:00, got **{share['night']:.0%}** of the saving that was possible. "
        f"Starting at 11:00 got **{share['midday']:.0%}**. A timer that uses midday from March to "
        f"September and night in the other months got **{share['calendar_rule']:.0%}**, without any "
        f"smart software. I picked its months from 2023 and 2024 only, so it had to prove itself on new years.")
    st.html(ui.months([(MONTHS[i - 1], g["rule"].iloc[0], weighted(g, ["calendar_rule"])["calendar_rule"])
                       for i, g in m.groupby("month_of_year")]))
    st.caption("The calendar timer: start time and average price per MWh since 2025. Yellow months run at midday, blue months at night.")
    st.markdown("**Share of the possible saving, and the price paid**")
    names = {"night": "Night, 2:00", "midday": "Midday, 11:00", "calendar_rule": "Calendar timer", "cheapest": "Best plan possible"}
    st.html(ui.rules([(n, share[k], w[k], k == "calendar_rule") for k, n in names.items()]))
    by_month = pd.concat([
        pd.DataFrame({"month": MONTHS[i - 1], **weighted(g, ["night", "midday", "cheapest"])}, index=[i])
        for i, g in m.groupby("month_of_year")])
    long = by_month.melt("month", var_name="rule", value_name="price").replace(
        {"night": "Night, 2:00", "midday": "Midday, 11:00", "cheapest": "Best plan possible"})
    st.altair_chart(style(alt.Chart(long).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
        x=alt.X("month:N", sort=MONTHS, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("price:Q", title="EUR per MWh, since 2025"),
        color=alt.Color("rule:N", scale=alt.Scale(domain=["Night, 2:00", "Midday, 11:00", "Best plan possible"],
                                                 range=[BLUE, ORANGE, GREY])),
        tooltip=["month", "rule", alt.Tooltip("price", format=".1f")])), width="stretch")
    st.caption("Day-ahead wholesale prices, without grid fees and taxes. The prices are public around 1 pm the day before, so the best plan is not hindsight.")

with ahead:
    b = json.loads((RESULTS / "forecast.json").read_text())
    t = b["test"]
    share, paid, extra = t["share_of_saving"], t["price_paid"], t["saved_against"]["calendar timer"]
    st.subheader("The day after tomorrow has no price yet, so I forecast it")
    try:
        p = read("forecast.parquet").sort_values(["day", "hour"])
    except OSError:
        p = None
        st.info("The first forecast arrives with the next daily run.")
    if p is not None:
        newest = p["day"].max()
        n = p[p["day"] == newest]
        blocks = n["forecast"].rolling(4).mean().shift(-3)
        start = int(n["hour"].loc[blocks.idxmin()])
        st.markdown(f"**{pd.Timestamp(newest):%A, %d %B %Y}:** about {n['forecast'].mean():.0f} € per MWh on average. "
                    f"The cheapest four hours are probably {ui.clock(start)} to {ui.clock(start + 4)}.")
        base = alt.Chart(n).encode(x=alt.X("hour:Q", title="Hour of the day", scale=alt.Scale(domain=[0, 23], nice=False),
                                           axis=alt.Axis(values=list(range(0, 24, 3)), labelExpr="datum.value + ':00'", grid=False)))
        tips = ["hour", alt.Tooltip("forecast", format=".0f"), alt.Tooltip("low", format=".0f"), alt.Tooltip("high", format=".0f")]
        lines = [base.mark_area(color=GREY, opacity=0.45).encode(y=alt.Y("low:Q", title="EUR per MWh"), y2="high:Q", tooltip=tips),
                 base.mark_line(color=BLUE, strokeWidth=2.5).encode(y="forecast:Q", tooltip=tips)]
        if n["price"].notna().any():
            lines.append(base.mark_line(color=ORANGE, strokeWidth=2.5).encode(y="price:Q"))
        st.altair_chart(style(alt.layer(*lines)), width="stretch")
        st.caption("Blue: the forecast. Grey: the range that should hold the real price in 8 of 10 hours."
                   + (" Orange: the real price." if len(lines) == 3 else ""))
    st.markdown("**Does it help? Share of the possible saving for a four-hour job, "
                f"{t['days']} days that the models had not seen**")
    show = {"night": "Night, 2:00", "copy the day before": "Copy the day before", "calendar timer": "Calendar timer",
            "forecast": "My forecast", "best possible": "Best plan possible"}
    st.html(ui.rules([(name, share[k], paid[k], k == "forecast") for k, name in show.items()]))
    st.markdown(
        f"The forecast is the average of a linear model, LightGBM and XGBoost. It pays {extra['eur']:.2f} € per MWh less than "
        f"the calendar timer (95 % range {extra['range'][0]:.2f} to {extra['range'][1]:.2f} €). So the timer is already good, "
        f"and the models add a small but real gain. A price for a single hour is wrong by {t['miss_eur_mwh']['average']:.0f} € "
        f"on average, because the models see no weather forecast.")
    try:
        card = read("scorecard.parquet").sort_values("day", ascending=False)
    except OSError:
        card = pd.DataFrame()
    if len(card):
        st.subheader("Checked every day against the real cheapest hours")
        real = card[card["saved_before"]]
        if len(real):
            gain = (real["calendar_timer"] - real["forecast"]).mean()
            st.markdown(f"**{len(real)} real {'forecast' if len(real) == 1 else 'forecasts'} so far.** On average the plan cost {real['forecast'].mean():.0f} € per MWh. The best "
                        f"possible was {real['best_possible'].mean():.0f} €, and the calendar timer cost {real['calendar_timer'].mean():.0f} € "
                        f"({abs(gain):.1f} € {'more' if gain >= 0 else 'less'} than the plan).")
        st.html(ui.scorecard([(f"{pd.Timestamp(r.day):%a %d %b}", ui.clock(r.planned_start), ui.clock(r.best_start),
                               r.forecast, r.calendar_timer, r.best_possible, r.saved_before) for r in card.head(14).itertuples()]))
        st.caption("Start of the four hours, and what they cost in EUR per MWh. Filled dot: the forecast was saved before the price was known "
                   "and never changed. Empty dot: forecast afterwards, with models that learned only from the days before.")

with solar:
    e = read("capture_price_month.parquet")
    e["year"] = pd.to_datetime(e["month_berlin"]).dt.year.astype(str)
    y = e.groupby(["series", "year"], as_index=False).agg(
        value=("value_eur", "sum"), sold=("sold_mwh", "sum"), below=("sold_below_zero_mwh", "sum"))
    prices = read("flexible_load_day.parquet")
    prices["year"] = pd.to_datetime(prices["day_berlin"]).dt.year.astype(str)
    y = y.merge(prices.groupby("year", as_index=False)["any_time"].mean(), on="year")
    y["earned"] = y["value"] / y["sold"]
    y["ratio"] = y["earned"] / y["any_time"]
    y["technology"] = y["series"].map(NAMES)
    s = y[y.series == "solar"].set_index("year")
    first, last = s.index[0], s.index[-1]
    st.subheader("Solar power sells for about half of the average price")
    st.markdown(
        f"When the sun shines, every solar roof sells at the same time and the price falls. In {first} solar "
        f"earned **{s.ratio[first]:.0%}** of the average price, in {last} **{s.ratio[last]:.0%}**. "
        f"In {last}, **{s.below[last] / s.sold[last]:.0%}** of all solar power was made in hours with a price "
        f"below zero. This is also why midday is now the cheap time.")
    pick = y[y.series.isin(["solar", "wind_onshore", "gas"])]
    st.altair_chart(style(alt.Chart(pick).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70)).encode(
        x=alt.X("year:N", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("ratio:Q", title="Earned price as share of the average", axis=alt.Axis(format="%")),
        color=alt.Color("technology:N", scale=alt.Scale(domain=["Solar", "Wind onshore", "Gas"],
                                                        range=[ORANGE, BLUE, AQUA])),
        tooltip=["technology", "year", alt.Tooltip("ratio", format=".0%", title="Share of average"),
                 alt.Tooltip("earned", format=".1f", title="EUR per MWh")])), width="stretch")
    st.caption("Market value only, without subsidies.")

with two:
    f = read("source_factor_month.parquet")
    f["month"] = pd.to_datetime(f["month_berlin"])
    st.subheader("Two public sources, one curve, different totals")
    st.markdown(
        "SMARD (Bundesnetzagentur) and Energy-Charts (Fraunhofer ISE) both show what German power plants made. "
        "Day by day they draw the same curve. But in older months one is larger by a factor that is the same "
        "for every day of the month, and in the newest months the factor is close to 1. My pipeline found this "
        "by comparing them. One known reason: Fraunhofer ISE [corrects its data](https://www.ise.fraunhofer.de/en/press-media/press-releases/2026/german-public-electricity-generation-in-2025-wind-and-solar-power-take-the-lead.html) "
        "with monthly statistics that arrive much later. The two may also count some plants differently.")
    options = [k for k in ["gas", "solar", "hard_coal", "wind_onshore", "biomass", "lignite", "wind_offshore", "load"]]
    choice = st.selectbox("Compare", options, format_func=NAMES.get)
    g = f[f.series == choice]
    rule = alt.Chart(pd.DataFrame({"y": [1]})).mark_rule(color="#c2c2c2").encode(y="y:Q")
    st.altair_chart(style(rule + alt.Chart(g).mark_line(strokeWidth=2, color=BLUE, point=alt.OverlayMarkDef(size=45, color=BLUE)).encode(
        x=alt.X("month:T", title=None), y=alt.Y("factor:Q", title="SMARD divided by Energy-Charts", scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("month:T", format="%b %Y"), alt.Tooltip("factor", format=".3f"),
                 alt.Tooltip("spread", format=".4f", title="Spread between days")])), width="stretch")
    reach = read("feed_status.parquet").groupby("source")["last_hour"].max()
    st.caption(f"Data until (UTC): SMARD {reach['smard']:%d %b %Y %H:%M}, Energy-Charts {reach['energy_charts']:%d %b %Y %H:%M}. "
               "If one source is down for a while, the other keeps running.")
    st.markdown("What it means: always write down the source and the day you read it. "
                "For gas in 2024 the two differ by about 30 %.")

with trust:
    file = RESULTS / "broken_deliveries.json"
    r = pd.DataFrame(json.loads(file.read_text()))
    r["standard"] = r["basic"].map(bool)
    r["all"] = r["standard"] | r["own"].map(bool) | r["models"].map(bool)
    broken = r[r.fault != "clean delivery"]
    st.subheader("I broke the data on purpose")
    st.markdown(
        f"A green test run only means something if the tests can fail. So I damaged {len(broken)} deliveries in "
        f"{broken.fault.nunique()} different ways. Standard tests (not empty, unique, known names) noticed "
        f"**{broken.standard.mean():.0%}**. With tests about meaning, such as no sun at night, the pipeline "
        f"noticed **{broken['all'].mean():.0%}**.")
    rows = []
    for fault, g in broken.groupby("fault", sort=False):
        who = sorted({name.replace("_", " ") for names in g.own for name in names})
        rows.append((fault, list(g["standard"]), list(g["all"]),
                     ", ".join(who) or ("standard tests" if g["standard"].any() else "nothing")))
    st.html(ui.fuses(rows))
    st.caption("Limits of this check: I chose the faults myself. A first round on other days missed three kinds, "
               "I added tests for two of them, and this table is the second round. The limits of the tests were set "
               "so that real days since 2023 pass, so false alarms can only show up in the daily runs from now on. "
               "One wrong price hour still slips through, because both sources take prices from the same place.")

with history:
    k = read("corrections.parquet")
    st.subheader("Every number that changed after it was published")
    st.markdown("Public numbers are corrected for months. If a pipeline overwrites them, nobody can check an old report. "
                "This one keeps both, so the report can be rebuilt with exactly the numbers it was made from.")
    if k.empty:
        st.info("The ledger started on 29 December 2026 and has seen no correction yet. They will show up here.")
    else:
        try:
            e = read("correction_examples.parquet").sort_values("valid_from", ascending=False)
            st.html(ui.corrections([
                (NAMES.get(r.series, r.series), f"{r.ts_utc:%d %b, %H:%M}", r.old_value, r.new_value, f"{r.valid_from:%d %b}")
                for r in e.head(16).itertuples()]))
            st.caption("The largest recent corrections of each series.")
        except OSError:
            pass  # the examples arrive with the next daily run
        with st.expander("All corrections by day and series"):
            st.dataframe(k.sort_values("noticed_on", ascending=False), hide_index=True, width="stretch")

st.divider()
st.caption("Data: Bundesnetzagentur | SMARD.de (CC BY 4.0) and Energy-Charts, Fraunhofer ISE (CC BY 4.0). "
           "Code: [github.com/12gouravss/power-ledger](https://github.com/12gouravss/power-ledger)")
