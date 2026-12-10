"""Ventory Streamlit command center (Docker stack). Reads Iceberg gold + dbt marts via Trino and
auto-refreshes so the digital menu reacts to every ML engine cycle.

    streamlit run streamlit_app/app.py
"""
from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Ventory Yield Engine", page_icon="🥗", layout="wide")

st.markdown(
    """
    <style>
      .stApp { background: #090D14; color: #F8FAFC; }
      [data-testid="stMetricValue"] { font-family: 'JetBrains Mono', monospace; color: #6EE7B7; }
      .promo { border: 1px solid #059669; background: #0A201A; border-radius: 12px; padding: 14px; }
      .hidden { border: 1px solid #334155; background: #0F172A; border-radius: 12px; padding: 14px; opacity: .45; }
      .active { border: 1px solid #1E293B; background: #0F172A; border-radius: 12px; padding: 14px; }
      .badge { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 6px; background: #10B981; color: #022C22; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def connection():
    import trino

    return trino.dbapi.connect(host=os.environ.get("TRINO_HOST", "localhost"), port=int(os.environ.get("TRINO_PORT", "8080")),
                               user="streamlit", catalog="iceberg")


def q(sql: str) -> pd.DataFrame:
    try:
        cur = connection().cursor()
        cur.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
    except Exception as exc:  # tables not created yet
        st.caption(f"⏳ waiting for data: {exc.__class__.__name__}")
        return pd.DataFrame()


st.title("Ventory Yield Engine")
st.caption("Kafka → Spark Structured Streaming → Iceberg on MinIO → dbt → LightGBM / Prophet → menu optimiser")

refresh = st.sidebar.slider("Auto-refresh (seconds)", 3, 60, 5)


@st.fragment(run_every=refresh)
def dashboard() -> None:
    vel = q("""select * from marts.fct_hourly_sales_velocity
               where event_hour > (select max(event_hour) from marts.fct_hourly_sales_velocity) - interval '24' hour""")
    dep = q("""select * from marts.fct_inventory_depletion
               where event_hour > (select max(event_hour) from marts.fct_inventory_depletion) - interval '24' hour""")
    menu = q("""select * from (select *, row_number() over (partition by item_id order by decided_at desc) rn
                from gold.menu_decisions) where rn = 1 order by priority desc""")
    fc = q("""select * from (select *, row_number() over (partition by ingredient_id order by forecast_at desc) rn
              from gold.stockout_forecasts) where rn = 1 order by stockout_risk desc""")
    anomalies = q("select * from gold.anomalies order by detected_at desc limit 20")

    c = st.columns(5)
    c[0].metric("Revenue (24h)", f"${vel['net_revenue'].sum():,.0f}" if len(vel) else "-")
    c[1].metric("Units sold (24h)", f"{int(vel['units_sold'].sum()):,}" if len(vel) else "-")
    c[2].metric("Inventory variance", f"${dep['variance_value'].sum():,.0f}" if len(dep) else "-")
    c[3].metric("Promoted dishes", int((menu["state"] == "PROMOTED").sum()) if len(menu) else 0)
    c[4].metric("Anomalies", len(anomalies))

    tab_dash, tab_menu, tab_inv = st.tabs(["Real-time analytics", "Digital menu", "Stockout forecasts"])
    with tab_dash:
        if len(vel):
            hourly = vel.groupby("event_hour", as_index=False)["net_revenue"].sum()
            st.plotly_chart(px.area(hourly, x="event_hour", y="net_revenue", title="Hourly sales velocity",
                                    template="plotly_dark", color_discrete_sequence=["#10B981"]), use_container_width=True)
        if len(dep):
            st.plotly_chart(px.line(dep, x="event_hour", y="closing_on_hand", color="ingredient_name",
                                    title="Inventory depletion", template="plotly_dark"), use_container_width=True)
        if len(anomalies):
            st.subheader("Anomaly feed")
            st.dataframe(anomalies, use_container_width=True, hide_index=True)
    with tab_menu:
        if not len(menu):
            st.info("Waiting for the first ML engine cycle…")
        cols = st.columns(3)
        for i, row in enumerate(menu.itertuples()):
            cls = {"PROMOTED": "promo", "HIDDEN": "hidden", "SOLD_OUT": "hidden"}.get(row.state, "active")
            badge = f"<span class='badge'>-{int(row.discount * 100)}% SPOILAGE SAVER</span>" if row.state == "PROMOTED" else row.state
            cols[i % 3].markdown(
                f"<div class='{cls}'><div>{badge}</div><h4>{row.item_id.replace('_', ' ').title()}</h4>"
                f"<b>${row.final_price:.2f}</b><p style='font-size:12px;color:#94A3B8'>{row.reason}</p></div>",
                unsafe_allow_html=True)
    with tab_inv:
        if len(fc):
            st.dataframe(fc.drop(columns=["rn"]), use_container_width=True, hide_index=True)


dashboard()
