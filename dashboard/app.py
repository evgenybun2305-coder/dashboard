import os

import pandas as pd
import plotly.express as px
import psycopg2
import streamlit as st


st.set_page_config(page_title="Crypto Dashboard", layout="wide")
st.title("📊 Cryptocurrency market overview")
st.caption("Market data is refreshed by the parser service.")


def database_config():
    required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            "Database settings are incomplete. Configure the required "
            "environment variables in your deployment environment."
        )

    return {
        "host": os.environ["DB_HOST"],
        "dbname": os.environ["DB_NAME"],
        "user": os.environ["DB_USER"],
        "password": os.environ["DB_PASSWORD"],
        "connect_timeout": 5,
    }


@st.cache_data(ttl=60)
def load_data():
    query = """
        WITH latest_parse AS (
            SELECT MAX(parsed_at) AS max_time
            FROM coins
        )
        SELECT
            id,
            name,
            price,
            percent_1h,
            percent_24h,
            percent_7d
        FROM coins
        WHERE parsed_at = (SELECT max_time FROM latest_parse)
        ORDER BY id ASC
        LIMIT 20;
    """

    with psycopg2.connect(**database_config()) as connection:
        frame = pd.read_sql_query(query, connection)

    for column in ("percent_1h", "percent_24h", "percent_7d"):
        if column in frame.columns:
            frame[column] = (
                frame[column]
                .astype(str)
                .str.replace("%", "", regex=False)
                .str.replace(",", ".", regex=False)
            )
            frame[column] = pd.to_numeric(
                frame[column], errors="coerce"
            ).fillna(0)

    return frame


try:
    data = load_data()
except Exception as error:
    st.error(
        "Could not load market data. Check the deployment environment "
        f"and database availability. Error type: {type(error).__name__}."
    )
    st.stop()

if data.empty:
    st.warning("No data is available yet. Start the parser and try again.")
    st.stop()


def draw_chart(title, column):
    st.subheader(title)
    chart = px.bar(
        data,
        x="name",
        y=column,
        text_auto=".2f",
        color=data[column].apply(
            lambda value: "Growth" if value >= 0 else "Decline"
        ),
        color_discrete_map={"Growth": "#2ecc71", "Decline": "#e74c3c"},
    )
    chart.update_layout(
        showlegend=False,
        xaxis_title="Coin",
        yaxis_title="Change, %",
        xaxis={"categoryorder": "total descending"},
    )
    chart.update_xaxes(tickangle=-45)
    st.plotly_chart(chart, use_container_width=True)


first, second, third = st.columns(3)
with first:
    draw_chart("Change over 1 hour", "percent_1h")
with second:
    draw_chart("Change over 24 hours", "percent_24h")
with third:
    draw_chart("Change over 7 days", "percent_7d")

st.dataframe(data, use_container_width=True, hide_index=True)

if st.button("🔄 Refresh data"):
    load_data.clear()
    st.rerun()

st.caption("The displayed values reflect the latest successful parser batch.")
