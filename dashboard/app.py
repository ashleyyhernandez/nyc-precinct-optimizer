"""NYC Precinct Optimizer dashboard.

Run from the project folder:   streamlit run dashboard/app.py
The small files in dashboard/data/ are made by notebooks/05_maps_and_dashboard_data.ipynb.
"""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "data"
BLUE, LIGHT, RED = "#2f6fb0", "#a9c5e1", "#c0392b"
ALL_BOROUGHS, ALL_OFFENSES, ALL_PRECINCTS = "All boroughs", "All offenses", "All precincts"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MEASURES = {   # label: (column, number format)
    "Complaints": ("complaints", ",.0f"),
    "Complaints per square mile": ("per_sq_mile", ",.0f"),
    "Share that are felonies": ("felony_share", ".1%"),
}

st.set_page_config(page_title="NYC Precinct Optimizer", page_icon=":material/map:", layout="wide")


@st.cache_data
def load():
    shapes = json.loads((DATA / "precincts.geojson").read_text())
    info = pd.DataFrame([f["properties"] for f in shapes["features"]])
    return (shapes, info, pd.read_parquet(DATA / "monthly.parquet"), pd.read_parquet(DATA / "hourly.parquet"),
            pd.read_csv(DATA / "weekly.csv", parse_dates=["week"]))


shapes, info, monthly, hourly, weekly = load()


# ---------------------------------------------------------------- Choices
def clicked_map():
    """Clicking a precinct on the map also changes the Precinct menu."""
    picked = st.session_state.map.selection.get("pick", [])
    if picked:
        st.session_state.precinct = int(picked[0]["precinct"])


def changed_borough():
    st.session_state.precinct = ALL_PRECINCTS


st.title("NYC Precinct Optimizer")
st.markdown("Where NYPD complaints were concentrated in 2025. **Click a precinct on the map** to look closer.")

a, b, c, d = st.columns(4)
borough = a.selectbox("Borough", [ALL_BOROUGHS] + sorted(info["borough"].unique()), key="borough", on_change=changed_borough)
in_borough = info if borough == ALL_BOROUGHS else info[info["borough"] == borough]
precinct = b.selectbox("Precinct", [ALL_PRECINCTS] + sorted(in_borough["precinct"]), key="precinct")
offense_names = monthly.groupby("offense")["complaints"].sum().sort_values(ascending=False).index.drop("All other offenses")
offense = c.selectbox("Offense", [ALL_OFFENSES] + list(offense_names) + ["All other offenses"])
measure = d.selectbox("Color the map by", list(MEASURES))
column, fmt = MEASURES[measure]


def choose(table):
    """Keep only the rows that match the offense and borough menus."""
    if offense != ALL_OFFENSES:
        table = table[table["offense"] == offense]
    return table[table["precinct"].isin(in_borough["precinct"])]


month_rows, hour_rows = choose(monthly), choose(hourly)
by_precinct = in_borough.merge(month_rows.groupby("precinct")[["complaints", "felonies"]].sum().reset_index(),
                               on="precinct", how="left").fillna({"complaints": 0, "felonies": 0})
by_precinct["per_sq_mile"] = by_precinct["complaints"] / by_precinct["sq_miles"]
by_precinct["felony_share"] = by_precinct["felonies"] / by_precinct["complaints"].where(by_precinct["complaints"] > 0)

explore, forecast_tab, about = st.tabs(["Explore", "Forecast", "About the data"])

# ---------------------------------------------------------------- Explore
with explore:
    one = precinct != ALL_PRECINCTS
    focus = by_precinct[by_precinct["precinct"] == precinct] if one else by_precinct
    place = f"Precinct {precinct}" if one else borough if borough != ALL_BOROUGHS else "New York City"
    total, felonies, area = focus["complaints"].sum(), focus["felonies"].sum(), focus["sq_miles"].sum()

    st.subheader(place if offense == ALL_OFFENSES else f"{place}: {offense.lower()}")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Complaints", f"{total:,.0f}")
    k2.metric("Per square mile", f"{total / area:,.0f}")
    k3.metric("Share that are felonies", f"{felonies / total:.1%}" if total else "None")
    if one:
        k4.metric("Concern score rank", f"{int(focus['oes_rank'].iloc[0])} of {len(info)}",
                  help="Uses all offenses. 1 means the highest concern. See About the data.")
    else:
        k4.metric("Precincts", f"{len(focus)}")

    left, right = st.columns([3, 2], gap="large")
    with left:
        values = by_precinct.set_index("precinct")
        features = [{**f, "precinct": f["properties"]["precinct"], "borough": f["properties"]["borough"],
                     **values.loc[f["properties"]["precinct"], ["complaints", "per_sq_mile", "felony_share"]].astype(object)
                     .where(lambda s: s.notna(), None).to_dict()}
                    for f in shapes["features"] if f["properties"]["precinct"] in values.index]
        pick = alt.selection_point(name="pick", fields=["precinct"], on="click", empty=False)
        # Streamlit drops map shapes unless each layer has its own named data
        def shape_layer(name, rows):
            return alt.Chart(alt.InlineData(name=name, values=rows))

        areas = shape_layer("precincts", features).mark_geoshape(stroke="white", strokeWidth=0.7, cursor="pointer").encode(
            color=alt.Color(f"{column}:Q", scale=alt.Scale(scheme="blues", type="sqrt" if column == "per_sq_mile" else "linear"),
                            legend=alt.Legend(title=None, format=fmt, orient="top", gradientLength=260)),
            tooltip=[alt.Tooltip("precinct:O", title="Precinct"), alt.Tooltip("borough:N", title="Borough"),
                     alt.Tooltip("complaints:Q", title="Complaints", format=",.0f"),
                     alt.Tooltip("per_sq_mile:Q", title="Per square mile", format=",.0f"),
                     alt.Tooltip("felony_share:Q", title="Felonies", format=".1%")]).add_params(pick)
        outline = shape_layer("chosen", [f for f in features if f["precinct"] == precinct]).mark_geoshape(
            fill=None, stroke=RED, strokeWidth=3)
        # Midtown is so dense that an even color scale would make everywhere else look the same,
        # so the density map uses a square-root scale (the legend shows the real values)
        st.markdown(f"**{measure} by precinct**")
        # validate=False: checking every point of every border would make each click slow
        spec = (areas + outline).project("mercator").properties(height=520).to_dict(validate=False)
        spec.pop("config", None)
        st.vega_lite_chart(spec, width="stretch", key="map", on_select=clicked_map, selection_mode="pick")

    with right:
        top = by_precinct[by_precinct["complaints"] > 0].nlargest(10, column).assign(
            name=lambda t: t["precinct"].astype(str) + "  " + t["borough"], chosen=lambda t: t["precinct"] == precinct)
        st.markdown(f"**Highest {len(top)} precincts: {measure.lower()}**")
        bars = alt.Chart(top).encode(
            y=alt.Y("name:N", sort=list(top["name"]), title=None, axis=alt.Axis(labelLimit=200, ticks=False, domain=False)),
            x=alt.X(f"{column}:Q", title=None, axis=None, scale=alt.Scale(domain=[0, float(top[column].max()) * 1.18])))
        st.altair_chart((bars.mark_bar(height=20, cornerRadiusEnd=3).encode(
            color=alt.condition("datum.chosen", alt.value(RED), alt.value(BLUE)))
            + bars.mark_text(align="left", dx=5).encode(text=alt.Text(f"{column}:Q", format=fmt))
        ).properties(height=430), width="stretch")
        if measure == "Share that are felonies":
            st.caption("Small counts can make this share jump around. Check the number of complaints on the map.")

    if one:
        month_rows, hour_rows = (t[t["precinct"] == precinct] for t in (month_rows, hour_rows))
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("**Complaints reported each month**")
        m = month_rows.groupby("month")["complaints"].sum().reindex(range(1, 13), fill_value=0).reset_index()
        m["name"] = pd.to_datetime(m["month"], format="%m").dt.strftime("%b")
        st.altair_chart(alt.Chart(m).mark_bar(color=BLUE, cornerRadiusEnd=3).encode(
            x=alt.X("name:N", sort=list(m["name"]), title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("complaints:Q", title=None, axis=alt.Axis(format=",.0f", tickCount=5)),
            tooltip=[alt.Tooltip("name:N", title="Month"), alt.Tooltip("complaints:Q", title="Complaints", format=",.0f")]
        ).properties(height=280), width="stretch")
    with right:
        st.markdown("**When they happened**")
        h = (hour_rows.groupby(["day_of_week", "hour"])["complaints"].sum()
             .reindex(pd.MultiIndex.from_product([DAYS, range(24)], names=["day_of_week", "hour"]), fill_value=0).reset_index())
        st.altair_chart(alt.Chart(h).mark_rect(stroke="white", strokeWidth=1).encode(
            x=alt.X("hour:O", title="Hour of day (0 is midnight)", axis=alt.Axis(labelAngle=0, values=list(range(0, 24, 3)))),
            y=alt.Y("day_of_week:N", sort=DAYS, title=None),
            color=alt.Color("complaints:Q", scale=alt.Scale(scheme="blues"), legend=None),
            tooltip=[alt.Tooltip("day_of_week:N", title="Day"), alt.Tooltip("hour:O", title="Hour"),
                     alt.Tooltip("complaints:Q", title="Complaints", format=",.0f")]
        ).properties(height=280), width="stretch")
        st.caption("Midnight and noon may look busier than they were, because uncertain times are often recorded that way.")

    if offense == ALL_OFFENSES:
        st.markdown(f"**Most common offenses: {place}**")
        o = month_rows.groupby("offense")["complaints"].sum().drop("All other offenses", errors="ignore").nlargest(8).reset_index()
        o["share"] = o["complaints"] / total
        bars = alt.Chart(o).encode(y=alt.Y("offense:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220, ticks=False, domain=False)),
                                   x=alt.X("complaints:Q", title=None, axis=None, scale=alt.Scale(domain=[0, float(o["complaints"].max()) * 1.12])))
        st.altair_chart((bars.mark_bar(color=BLUE, height=18, cornerRadiusEnd=3) + bars.mark_text(align="left", dx=5).encode(
            text=alt.Text("complaints:Q", format=",.0f"))).properties(height=250), width="stretch")

    with st.expander("See the numbers as a table"):
        st.dataframe(by_precinct.sort_values(column, ascending=False)[
            ["precinct", "borough", "complaints", "per_sq_mile", "felony_share", "oes", "oes_rank"]],
            hide_index=True, width="stretch", column_config={
                "precinct": "Precinct", "borough": "Borough",
                "complaints": st.column_config.NumberColumn("Complaints", format="localized"),
                "per_sq_mile": st.column_config.NumberColumn("Per square mile", format="%.0f"),
                "felony_share": st.column_config.NumberColumn("Felony share", format="percent"),
                "oes": st.column_config.NumberColumn("Concern score", format="%.1f"), "oes_rank": "Score rank"})

# ---------------------------------------------------------------- Forecast
with forecast_tab:
    w = weekly.assign(borough=weekly["boro_nm"].str.title())
    if borough != ALL_BOROUGHS:
        w = w[w["borough"] == borough]
    w = w.groupby(["week", "period"])["complaints"].sum().reset_index()
    past, after = w[w["period"] == "2025"], w[w["period"] == "after"]
    predicted = past["complaints"].tail(4).mean()
    miss = (after["complaints"] - predicted).abs().mean() / after["complaints"].mean()

    st.subheader(f"Weekly complaints: {borough if borough != ALL_BOROUGHS else 'New York City'}")
    st.markdown("The forecast is the average of the last four full weeks of 2025. It is compared with what really happened next. "
                "Only the Borough menu changes this page.")
    k1, k2, k3 = st.columns(3)
    k1.metric("Forecast per week", f"{predicted:,.0f}")
    k2.metric("Actual per week", f"{after['complaints'].mean():,.0f}")
    k3.metric("Average weekly miss", f"{miss:.1%}")

    lines = pd.concat([past.assign(series="Actual, 2025"), after.assign(series="Actual, after the forecast"),
                       after.assign(series="Forecast", complaints=predicted)])
    order = ["Actual, 2025", "Actual, after the forecast", "Forecast"]
    st.altair_chart(alt.Chart(lines).mark_line(strokeWidth=2.5).encode(
        x=alt.X("week:T", title=None, axis=alt.Axis(format="%b %Y", tickCount=7)),
        y=alt.Y("complaints:Q", title="Complaints reported per week", axis=alt.Axis(format=",.0f")),
        color=alt.Color("series:N", sort=order, scale=alt.Scale(domain=order, range=[LIGHT, "#1f3a5f", RED]),
                        legend=alt.Legend(title=None, orient="top", labelLimit=300)),
        strokeDash=alt.StrokeDash("series:N", sort=order, scale=alt.Scale(domain=order, range=[[1, 0], [1, 0], [6, 4]]), legend=None),
        tooltip=[alt.Tooltip("week:T", title="Week of", format="%b %d, %Y"), alt.Tooltip("series:N", title="Line"),
                 alt.Tooltip("complaints:Q", title="Complaints", format=",.0f")]
    ).properties(height=380), width="stretch")

# ---------------------------------------------------------------- About
with about:
    st.markdown(f"""
**The data.** All {monthly['complaints'].sum():,} NYPD complaints reported in 2025 with a known borough, from
[NYC Open Data](https://data.cityofnewyork.us/Public-Safety/NYPD-Complaint-Data-Historic/qgea-i56i). Precinct boundaries
come from the Department of City Planning.

**Concern score.** 40% complaint volume + 40% felony rate + 20% completion rate. The weights are a judgment call, and in
practice the score mostly follows volume.

**Read these numbers with care**
- They show what was **reported** to police, not all crime. Reporting and policing differ from place to place.
- They are not adjusted for how many people live, work or visit in a precinct. Midtown's Precinct 14 is busy partly
  because so many people pass through it.
- Counting per square mile adjusts for size, but not for how crowded a place is.

**Code and methods:** [github.com/ashleyyhernandez/nyc-precinct-optimizer](https://github.com/ashleyyhernandez/nyc-precinct-optimizer)
""")
