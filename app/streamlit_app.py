"""Power ledger: when is electricity cheap in Germany, and can the numbers be trusted?"""

import json
import os
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

import altair as alt
import pandas as pd
import streamlit as st

LOCAL = Path(os.getenv("GOLD_DIR", Path(__file__).parent.parent / "data" / "gold"))
REMOTE = "https://raw.githubusercontent.com/12gouravss/power-ledger/data/data/gold/"
RESULTS = Path(__file__).parent.parent / "results"
BLUE, ORANGE, AQUA, GREY, INK = "#257de0", "#f47230", "#00b894", "#c2c2c2", "#666666"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
NAMES = {"solar": "Solar", "wind_onshore": "Wind onshore", "wind_offshore": "Wind offshore",
         "gas": "Gas", "hard_coal": "Hard coal", "lignite": "Lignite", "biomass": "Biomass",
         "load": "Demand"}

st.set_page_config("Power ledger", "⚡", layout="wide")


@st.cache_data(ttl=3600, show_spinner="Loading the newest tables")
def read(name: str):
    raw = (LOCAL / name).read_bytes() if (LOCAL / name).exists() else urlopen(REMOTE + name, timeout=30).read()
    return json.loads(raw) if name.endswith(".json") else pd.read_parquet(BytesIO(raw))


def look(chart, height=330):
    return (chart.properties(height=height)
            .configure_view(strokeWidth=0)
            .configure_axis(gridColor="#e7e7e7", domainColor="#c2c2c2", tickColor="#c2c2c2",
                            labelColor=INK, titleColor=INK, labelFontSize=12, titleFontWeight="normal")
            .configure_legend(labelColor=INK, titleColor=INK, orient="top", title=None, labelFontSize=12))


def weighted(df, columns, weight="days"):
    return {c: (df[c] * df[weight]).sum() / df[weight].sum() for c in columns}


status = read("status.json")
st.title("Power ledger")
st.markdown("When is electricity cheap in Germany, what does solar power really earn, and can the public "
            "numbers be trusted? A data pipeline collects two public sources every day, keeps every "
            "version of every number, and publishes only what passes its tests.")
a, b, c, d = st.columns(4)
a.metric("Values in the ledger", f"{status['stored_versions']:,}")
b.metric("Prices known until (UTC)", f"{pd.Timestamp(status['last_hour']):%d %b, %H:%M}")
c.metric("Last tested build (UTC)", f"{pd.Timestamp(status['built_at']):%d %b, %H:%M}")
d.metric("Corrections seen so far", f"{int(read('corrections.parquet')['corrected_values'].sum()):,}")

when, solar, two, trust, history = st.tabs(
    ["When to run", "What solar earns", "Two sources", "Can the tests be trusted?", "Corrections"])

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
    label = {"any_time": "Any time", "night": "Night, 2:00", "midday": "Midday, 11:00",
             "calendar_rule": "Calendar timer", "cheapest": "Best plan possible"}
    bars = pd.DataFrame([{"rule": label[k], "price": w[k], "share": share[k]} for k in label])
    left, right = st.columns([2, 3], gap="large")
    base = alt.Chart(bars).encode(
        y=alt.Y("rule:N", sort=None, title=None), x=alt.X("price:Q", title="EUR per MWh, since 2025"),
        tooltip=[alt.Tooltip("rule", title="Rule"), alt.Tooltip("price", title="EUR per MWh", format=".1f"),
                 alt.Tooltip("share", title="Share of possible saving", format=".0%")])
    left.altair_chart(look(
        base.mark_bar(size=22, cornerRadiusEnd=4).encode(
            color=alt.condition(alt.datum.rule == "Calendar timer", alt.value(BLUE), alt.value(GREY)))
        + base.mark_text(align="left", dx=5, color="#191919").encode(text=alt.Text("price:Q", format=".0f"))),
        width="stretch")
    by_month = pd.concat([
        pd.DataFrame({"month": MONTHS[i - 1], **weighted(g, ["night", "midday", "cheapest"])}, index=[i])
        for i, g in m.groupby("month_of_year")])
    long = by_month.melt("month", var_name="rule", value_name="price").replace(
        {"night": "Night, 2:00", "midday": "Midday, 11:00", "cheapest": "Best plan possible"})
    right.altair_chart(look(alt.Chart(long).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
        x=alt.X("month:N", sort=MONTHS, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("price:Q", title="EUR per MWh, since 2025"),
        color=alt.Color("rule:N", scale=alt.Scale(domain=["Night, 2:00", "Midday, 11:00", "Best plan possible"],
                                                 range=[BLUE, ORANGE, GREY])),
        tooltip=["month", "rule", alt.Tooltip("price", format=".1f")])), width="stretch")
    st.caption("Day-ahead wholesale prices, without grid fees and taxes. The prices are public around 1 pm the day before, so the best plan is not hindsight.")
    days = read("last_days.parquet")
    st.markdown("**The last 14 days and tomorrow, if its prices are out**")
    st.altair_chart(look(alt.Chart(days).mark_line(strokeWidth=2, color=BLUE, interpolate="step-after").encode(
        x=alt.X("hour_berlin:T", title="German time"), y=alt.Y("price_eur_mwh:Q", title="EUR per MWh"),
        tooltip=[alt.Tooltip("hour_berlin:T", format="%a %d %b %H:%M", title="Hour"),
                 alt.Tooltip("price_eur_mwh", format=".1f", title="EUR per MWh")]), 240), width="stretch")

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
    st.altair_chart(look(alt.Chart(pick).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70)).encode(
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
    st.altair_chart(look(rule + alt.Chart(g).mark_line(strokeWidth=2, color=BLUE, point=alt.OverlayMarkDef(size=45, color=BLUE)).encode(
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
    t = broken.groupby("fault", sort=False)[["standard", "all"]].agg(["sum", "count"])
    show = pd.DataFrame({
        "What went wrong": t.index,
        "Standard tests": [f"{int(x)} of {n}" for x, n in zip(t["standard"]["sum"], t["standard"]["count"])],
        "All tests": [f"{int(x)} of {n}" for x, n in zip(t["all"]["sum"], t["all"]["count"])],
        "Noticed by": [", ".join(sorted({o.replace("_", " ") for l in broken[broken.fault == k].own for o in l})) or "standard tests"
                       if t["all"]["sum"][k] else "nothing" for k in t.index]})
    st.dataframe(show, hide_index=True, width="stretch", height=36 * (len(show) + 1))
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
        k = k.sort_values("noticed_on", ascending=False)
        st.dataframe(k, hide_index=True, width="stretch")

st.divider()
st.caption("Data: Bundesnetzagentur | SMARD.de (CC BY 4.0) and Energy-Charts, Fraunhofer ISE (CC BY 4.0). "
           "Code: [github.com/12gouravss/power-ledger](https://github.com/12gouravss/power-ledger)")
