"""Interactive Streamlit dashboard for India Air Quality readings (Neon PostgreSQL).

Run locally:
    streamlit run app.py
"""

from datetime import date

import pandas as pd
import plotly.express as px
import psycopg
import streamlit as st

from src.config import require_database_url

IST_TIMEZONE = "Asia/Kolkata"
CACHE_TTL_SECONDS = 600  # Cache database results for 10 minutes to reduce Neon reads


st.set_page_config(
    page_title="India Air Quality Dashboard",
    page_icon="🌫️",
    layout="wide",
)


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_filter_options() -> dict:
    """Load distinct pollutants and the available date range from Neon."""
    db_url = require_database_url(direct=False)
    with psycopg.connect(db_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT pollutant_id
                FROM air_quality_readings
                ORDER BY pollutant_id;
                """
            )
            pollutants = [row[0] for row in cur.fetchall()]

            cur.execute(
                """
                SELECT
                    MIN((last_update AT TIME ZONE 'Asia/Kolkata')::date),
                    MAX((last_update AT TIME ZONE 'Asia/Kolkata')::date),
                    MAX(last_update),
                    COUNT(*)
                FROM air_quality_readings;
                """
            )
            min_date, max_date, latest_ts, total_rows = cur.fetchone()

    return {
        "pollutants": pollutants,
        "min_date": min_date,
        "max_date": max_date,
        "latest_ts": latest_ts,
        "total_rows": total_rows,
    }


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_readings(pollutant: str, start_date: date, end_date: date) -> pd.DataFrame:
    """Fetch only the needed columns for the selected pollutant and date range."""
    db_url = require_database_url(direct=False)
    query = """
        SELECT
            state,
            city,
            station,
            last_update,
            latitude,
            longitude,
            pollutant_id,
            min_value,
            max_value,
            avg_value
        FROM air_quality_readings
        WHERE pollutant_id = %s
          AND (last_update AT TIME ZONE 'Asia/Kolkata')::date BETWEEN %s AND %s
        ORDER BY last_update DESC, state, city, station;
    """
    with psycopg.connect(db_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (pollutant, start_date, end_date))
            rows = cur.fetchall()
            columns = [desc[0] for desc in cur.description]

    df = pd.DataFrame(rows, columns=columns)
    if not df.empty:
        df["last_update_ist"] = pd.to_datetime(df["last_update"], utc=True).dt.tz_convert(IST_TIMEZONE)
        df["reading_date"] = df["last_update_ist"].dt.date
    return df


def render_header(latest_ts, total_rows: int) -> None:
    """Show the dashboard title, freshness info, and a manual refresh button."""
    title_col, refresh_col = st.columns([5, 1])
    with title_col:
        st.title("India Air Quality Dashboard")
        if latest_ts is not None:
            latest_ist = pd.Timestamp(latest_ts).tz_convert(IST_TIMEZONE)
            st.caption(
                f"Live CPCB data from data.gov.in · Stored in Neon PostgreSQL · "
                f"Latest reading: **{latest_ist.strftime('%d %b %Y, %I:%M %p IST')}** · "
                f"Total stored rows: **{total_rows:,}**"
            )
        else:
            st.caption("Live CPCB data from data.gov.in · Stored in Neon PostgreSQL")

    with refresh_col:
        st.write("")
        if st.button("Refresh data", width="stretch"):
            st.cache_data.clear()
            st.rerun()


def main() -> None:
    try:
        meta = load_filter_options()
    except Exception:
        st.error(
            "Could not connect to Neon PostgreSQL. "
            "Check that DATABASE_URL is set in your .env file and your internet/DNS can reach Neon."
        )
        return

    if not meta["pollutants"] or meta["min_date"] is None:
        st.warning("No readings found in Neon yet. Run `python -m src.pipeline` first.")
        return

    render_header(meta["latest_ts"], meta["total_rows"])

    # --- Sidebar Filters ---
    st.sidebar.header("Filters")

    default_index = meta["pollutants"].index("PM2.5") if "PM2.5" in meta["pollutants"] else 0
    selected_pollutant = st.sidebar.selectbox(
        "Pollutant",
        options=meta["pollutants"],
        index=default_index,
    )

    date_selection = st.sidebar.date_input(
        "Date range (IST)",
        value=(meta["min_date"], meta["max_date"]),
        min_value=meta["min_date"],
        max_value=meta["max_date"],
    )
    if isinstance(date_selection, tuple) and len(date_selection) == 2:
        start_date, end_date = date_selection
    elif isinstance(date_selection, tuple) and len(date_selection) == 1:
        start_date = end_date = date_selection[0]
    else:
        start_date = end_date = date_selection

    df = load_readings(selected_pollutant, start_date, end_date)
    if df.empty:
        st.info("No readings match this pollutant and date range.")
        return

    all_states = sorted(df["state"].dropna().unique().tolist())
    selected_states = st.sidebar.multiselect("State / UT", options=all_states, placeholder="All states")
    if selected_states:
        df = df[df["state"].isin(selected_states)]

    all_cities = sorted(df["city"].dropna().unique().tolist())
    selected_cities = st.sidebar.multiselect("City", options=all_cities, placeholder="All cities")
    if selected_cities:
        df = df[df["city"].isin(selected_cities)]

    all_stations = sorted(df["station"].dropna().unique().tolist())
    selected_stations = st.sidebar.multiselect("Station", options=all_stations, placeholder="All stations")
    if selected_stations:
        df = df[df["station"].isin(selected_stations)]

    if df.empty:
        st.info("No rows match the selected filters.")
        return

    # --- KPI Summary Cards ---
    avg_val = df["avg_value"].mean()
    min_val = df["min_value"].min()
    max_val = df["max_value"].max()
    station_count = df["station"].nunique()
    city_count = df["city"].nunique()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Average {selected_pollutant}", f"{avg_val:.1f}" if pd.notna(avg_val) else "—")
    k2.metric("Lowest Reading (min)", f"{min_val:.1f}" if pd.notna(min_val) else "—")
    k3.metric("Highest Reading (max)", f"{max_val:.1f}" if pd.notna(max_val) else "—")
    k4.metric("Stations / Cities", f"{station_count} / {city_count}")

    st.caption(
        "Note: Values are CPCB pollutant sub-index/concentration readings reported by data.gov.in "
        "for the selected filters."
    )

    # --- Tabs ---
    overview_tab, trends_tab, table_tab = st.tabs(["Overview & Map", "Trends Over Time", "Data Table"])

    with overview_tab:
        chart_col, map_col = st.columns([1, 1])

        with chart_col:
            st.subheader(f"Top 15 Cities by Avg {selected_pollutant}")
            city_avg = (
                df.groupby(["city", "state"], as_index=False)["avg_value"]
                .mean()
                .dropna(subset=["avg_value"])
                .sort_values("avg_value", ascending=False)
                .head(15)
                .sort_values("avg_value", ascending=True)
            )
            if not city_avg.empty:
                city_avg["label"] = city_avg["city"] + " (" + city_avg["state"] + ")"
                bar_fig = px.bar(
                    city_avg,
                    x="avg_value",
                    y="label",
                    orientation="h",
                    color="avg_value",
                    color_continuous_scale="YlOrRd",
                    labels={"avg_value": f"Avg {selected_pollutant}", "label": ""},
                )
                bar_fig.update_layout(
                    height=460,
                    margin=dict(l=10, r=10, t=10, b=10),
                    coloraxis_showscale=False,
                )
                st.plotly_chart(bar_fig, width="stretch")
            else:
                st.info("No numeric average values available for the chart.")

        with map_col:
            st.subheader("Monitoring Stations Map")
            map_df = (
                df.dropna(subset=["latitude", "longitude", "avg_value"])
                .groupby(["station", "city", "state", "latitude", "longitude"], as_index=False)["avg_value"]
                .mean()
            )
            if not map_df.empty:
                map_fig = px.scatter_map(
                    map_df,
                    lat="latitude",
                    lon="longitude",
                    color="avg_value",
                    size="avg_value",
                    size_max=18,
                    color_continuous_scale="YlOrRd",
                    hover_name="station",
                    hover_data={"city": True, "state": True, "avg_value": ":.1f", "latitude": False, "longitude": False},
                    zoom=3.8,
                    center={"lat": 22.5, "lon": 79.0},
                    map_style="open-street-map",
                    labels={"avg_value": f"Avg {selected_pollutant}"},
                )
                map_fig.update_layout(height=460, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(map_fig, width="stretch")
            else:
                st.info("No station coordinates available for the map.")

    with trends_tab:
        st.subheader(f"Average {selected_pollutant} Over Time (IST)")
        trend_df = (
            df.groupby("last_update_ist", as_index=False)["avg_value"]
            .mean()
            .dropna(subset=["avg_value"])
            .sort_values("last_update_ist")
        )
        if len(trend_df) <= 1:
            st.info(
                "Only one snapshot is stored so far. Once the daily GitHub Actions job runs "
                "over multiple days, this chart will show your trend line automatically!"
            )
        if not trend_df.empty:
            line_fig = px.line(
                trend_df,
                x="last_update_ist",
                y="avg_value",
                markers=True,
                labels={"last_update_ist": "Time (IST)", "avg_value": f"Avg {selected_pollutant}"},
            )
            line_fig.update_layout(height=400, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(line_fig, width="stretch")

    with table_tab:
        st.subheader("Filtered Readings")
        display_df = df[
            ["last_update_ist", "state", "city", "station", "pollutant_id", "min_value", "max_value", "avg_value"]
        ].copy()
        display_df["last_update_ist"] = display_df["last_update_ist"].dt.strftime("%Y-%m-%d %H:%M IST")
        display_df = display_df.rename(
            columns={
                "last_update_ist": "Updated (IST)",
                "state": "State",
                "city": "City",
                "station": "Station",
                "pollutant_id": "Pollutant",
                "min_value": "Min",
                "max_value": "Max",
                "avg_value": "Avg",
            }
        )
        st.dataframe(display_df, width="stretch", hide_index=True)

        csv_bytes = display_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Download filtered CSV",
            data=csv_bytes,
            file_name=f"india_aqi_{selected_pollutant.lower()}_{start_date}_{end_date}.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()
