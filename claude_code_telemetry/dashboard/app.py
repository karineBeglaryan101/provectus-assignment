"""Streamlit dashboard for Claude Code telemetry analytics."""

import os
import threading
from typing import Optional

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.ml import detect_anomalies, forecast_daily_cost

DB_PATH = os.environ.get("DB_PATH", "/app/data/telemetry.duckdb")

# Shared read-only connection with a lock for Streamlit's threaded environment.
# Queries are cached by sql string via @st.cache_data.

_lock = threading.Lock()
_conn: Optional[duckdb.DuckDBPyConnection] = None


def _get_conn() -> duckdb.DuckDBPyConnection:
    global _conn
    if _conn is None:
        _conn = duckdb.connect(DB_PATH, read_only=True)
    return _conn


@st.cache_data(show_spinner=False)
def query(sql: str) -> pd.DataFrame:
    with _lock:
        return _get_conn().execute(sql).df()


# ---------------------------------------------------------------------------
# Page layout
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Claude Code Analytics", layout="wide")
st.title("Claude Code Usage Analytics")

if not os.path.exists(DB_PATH):
    st.error(f"Database not found at `{DB_PATH}`. Run the ingestion container first.")
    st.stop()

tab_overview, tab_cost, tab_tools, tab_ml = st.tabs(
    ["Overview", "Cost & Tokens", "Tools", "Predictive Analytics"]
)

# ---------------------------------------------------------------------------
# Tab 1 — Overview
# ---------------------------------------------------------------------------

with tab_overview:
    total_sessions = query(
        "SELECT COUNT(DISTINCT session_id) AS n FROM events_base"
    ).iloc[0]["n"]

    total_cost = query(
        "SELECT COALESCE(ROUND(SUM(cost_usd), 2), 0) AS n FROM api_requests"
    ).iloc[0]["n"]

    active_users = query(
        "SELECT COUNT(DISTINCT user_email) AS n FROM events_base"
    ).iloc[0]["n"]

    total_tokens = query(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n FROM api_requests"
    ).iloc[0]["n"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Sessions", f"{int(total_sessions):,}")
    c2.metric("Total Cost (USD)", f"${float(total_cost):,.2f}")
    c3.metric("Active Users", f"{int(active_users):,}")
    c4.metric("Total Tokens", f"{int(total_tokens):,}")

    st.divider()

    daily = query("""
        SELECT DATE_TRUNC('day', event_ts)::DATE AS day,
               COUNT(*) AS events
        FROM events_base
        GROUP BY 1
        ORDER BY 1
    """)
    st.plotly_chart(
        px.line(
            daily, x="day", y="events",
            title="Daily Event Volume",
            labels={"day": "Date", "events": "Events"},
        ),
        width='stretch',
    )

    st.divider()
    col1, col2 = st.columns(2)

    # Sessions per user — histogram of how many sessions each user has
    sessions_per_user = query("""
        SELECT user_email,
               COUNT(DISTINCT session_id) AS sessions
        FROM events_base
        GROUP BY user_email
    """)
    col1.plotly_chart(
        px.histogram(
            sessions_per_user, x="sessions",
            title="Sessions per User Distribution",
            labels={"sessions": "Sessions", "count": "Users"},
            nbins=20,
        ),
        width='stretch',
    )

    # Hourly heatmap — hour of day × day of week, coloured by session count
    heatmap_raw = query("""
        SELECT EXTRACT('hour' FROM event_ts)::INTEGER        AS hour,
               EXTRACT('dow'  FROM event_ts)::INTEGER        AS dow,
               COUNT(DISTINCT session_id)                    AS sessions
        FROM events_base
        GROUP BY 1, 2
        ORDER BY 1, 2
    """)
    # Pivot: rows = hours (0-23), columns = days (Sun-Sat)
    heatmap_pivot = (
        heatmap_raw
        .pivot_table(index="hour", columns="dow", values="sessions", fill_value=0)
        .rename(columns={0: "Sun", 1: "Mon", 2: "Tue", 3: "Wed",
                         4: "Thu", 5: "Fri", 6: "Sat"})
    )
    col2.plotly_chart(
        px.imshow(
            heatmap_pivot,
            title="Peak Usage: Hour × Day of Week",
            labels={"x": "Day", "y": "Hour", "color": "Sessions"},
            color_continuous_scale="Blues",
            aspect="auto",
        ),
        width='stretch',
    )

# ---------------------------------------------------------------------------
# Tab 2 — Cost & Tokens
# ---------------------------------------------------------------------------

with tab_cost:
    col1, col2 = st.columns(2)

    cost_by_practice = query("""
        SELECT e.practice,
               ROUND(SUM(a.cost_usd), 2) AS total_cost
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE e.practice != ''
        GROUP BY e.practice
        ORDER BY total_cost DESC
    """)
    col1.plotly_chart(
        px.bar(
            cost_by_practice,
            x="practice", y="total_cost",
            title="Total Cost by Practice (USD)",
            labels={"practice": "Practice", "total_cost": "Cost (USD)"},
        ),
        width='stretch',
    )

    cost_by_model = query("""
        SELECT model,
               ROUND(SUM(cost_usd), 2) AS total_cost
        FROM api_requests
        WHERE model != ''
        GROUP BY model
        ORDER BY total_cost DESC
    """)
    col2.plotly_chart(
        px.pie(
            cost_by_model,
            names="model", values="total_cost",
            title="Cost Share by Model",
        ),
        width='stretch',
    )

    tokens_by_practice = query("""
        SELECT e.practice,
               SUM(a.input_tokens)  AS input_tokens,
               SUM(a.output_tokens) AS output_tokens
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE e.practice != ''
        GROUP BY e.practice
        ORDER BY (SUM(a.input_tokens) + SUM(a.output_tokens)) DESC
    """)
    melted = tokens_by_practice.melt(
        id_vars="practice",
        value_vars=["input_tokens", "output_tokens"],
        var_name="token_type",
        value_name="tokens",
    )
    st.plotly_chart(
        px.bar(
            melted,
            x="practice", y="tokens", color="token_type",
            barmode="stack",
            title="Token Consumption by Practice",
            labels={"practice": "Practice", "tokens": "Tokens", "token_type": "Type"},
        ),
        width='stretch',
    )

    st.divider()
    col1, col2 = st.columns(2)

    # Cost by level — sorted L1 → L10 numerically
    cost_by_level = query("""
        SELECT emp.level,
               ROUND(SUM(a.cost_usd), 2) AS total_cost
        FROM api_requests a
        JOIN events_base e  ON a.event_id  = e.event_id
        JOIN employees  emp ON e.user_email = emp.email
        WHERE emp.level != ''
        GROUP BY emp.level
        ORDER BY CAST(SUBSTRING(emp.level, 2) AS INTEGER)
    """)
    col1.plotly_chart(
        px.bar(
            cost_by_level, x="level", y="total_cost",
            title="Total Cost by Engineering Level (USD)",
            labels={"level": "Engineering Level", "total_cost": "Cost (USD)"},
        ),
        width='stretch',
    )

    # Cost by location
    cost_by_location = query("""
        SELECT emp.location,
               ROUND(SUM(a.cost_usd), 2) AS total_cost
        FROM api_requests a
        JOIN events_base e  ON a.event_id  = e.event_id
        JOIN employees  emp ON e.user_email = emp.email
        WHERE emp.location != ''
        GROUP BY emp.location
        ORDER BY total_cost DESC
    """)
    col2.plotly_chart(
        px.bar(
            cost_by_location, x="location", y="total_cost",
            title="Total Cost by Location (USD)",
            labels={"location": "Location", "total_cost": "Cost (USD)"},
        ),
        width='stretch',
    )

    col1, col2 = st.columns(2)

    # Avg cost per session by practice
    avg_cost_per_session = query("""
        SELECT e.practice,
               ROUND(SUM(a.cost_usd) / COUNT(DISTINCT e.session_id), 4) AS avg_cost
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE e.practice != ''
        GROUP BY e.practice
        ORDER BY avg_cost DESC
    """)
    col1.plotly_chart(
        px.bar(
            avg_cost_per_session, x="practice", y="avg_cost",
            title="Avg Cost per Session by Practice (USD)",
            labels={"practice": "Practice", "avg_cost": "Avg Cost (USD)"},
        ),
        width='stretch',
    )

    # Avg prompt length by practice
    avg_prompt = query("""
        SELECT e.practice,
               ROUND(AVG(p.prompt_length), 0) AS avg_prompt_length
        FROM user_prompts p
        JOIN events_base e ON p.event_id = e.event_id
        WHERE e.practice != ''
        GROUP BY e.practice
        ORDER BY avg_prompt_length DESC
    """)
    col2.plotly_chart(
        px.bar(
            avg_prompt, x="practice", y="avg_prompt_length",
            title="Avg Prompt Length by Practice (chars)",
            labels={"practice": "Practice", "avg_prompt_length": "Avg Length (chars)"},
        ),
        width='stretch',
    )

# ---------------------------------------------------------------------------
# Tab 3 — Tools
# ---------------------------------------------------------------------------

with tab_tools:
    col1, col2 = st.columns(2)

    tool_counts = query("""
        SELECT tool_name, COUNT(*) AS uses
        FROM tool_events
        WHERE tool_name != ''
        GROUP BY tool_name
        ORDER BY uses DESC
        LIMIT 15
    """)
    col1.plotly_chart(
        px.bar(
            tool_counts,
            x="uses", y="tool_name",
            orientation="h",
            title="Top Tools by Usage",
            labels={"tool_name": "Tool", "uses": "Uses"},
        ),
        width='stretch',
    )

    accept_reject = query("""
        SELECT tool_name,
               SUM(CASE WHEN decision = 'accept' THEN 1 ELSE 0 END) AS accepted,
               SUM(CASE WHEN decision = 'reject' THEN 1 ELSE 0 END) AS rejected
        FROM tool_events
        WHERE decision IS NOT NULL AND tool_name != ''
        GROUP BY tool_name
        ORDER BY (accepted + rejected) DESC
        LIMIT 12
    """)
    melted_ar = accept_reject.melt(
        id_vars="tool_name",
        value_vars=["accepted", "rejected"],
        var_name="decision",
        value_name="count",
    )
    col2.plotly_chart(
        px.bar(
            melted_ar,
            x="tool_name", y="count", color="decision",
            barmode="group",
            title="Tool Accept vs Reject",
            labels={"tool_name": "Tool", "count": "Count", "decision": "Decision"},
        ),
        width='stretch',
    )

# ---------------------------------------------------------------------------
# Tab 4 — Predictive Analytics
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Running forecast ...")
def get_forecast() -> pd.DataFrame:
    daily = query("""
        SELECT DATE_TRUNC('day', event_ts)::DATE AS day,
               ROUND(SUM(a.cost_usd), 4)         AS daily_cost
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        GROUP BY 1
        ORDER BY 1
    """)
    return forecast_daily_cost(daily, days_ahead=7)


@st.cache_data(show_spinner="Running anomaly detection ...")
def get_anomalies() -> pd.DataFrame:
    df = query("""
        SELECT a.cost_usd,
               a.input_tokens,
               a.output_tokens,
               a.duration_ms,
               a.model,
               e.user_email,
               e.practice,
               e.event_ts::VARCHAR AS event_ts
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE a.cost_usd > 0
          AND a.duration_ms > 0
    """)
    return detect_anomalies(df, contamination=0.02)


with tab_ml:
    st.subheader("Cost Forecast — 7-day Linear Trend")
    st.caption(
        "Linear regression fitted on historical daily cost. "
        "Dashed line = trend continuation. Shaded band = 95% prediction interval."
    )

    fdf = get_forecast()
    hist = fdf[~fdf["is_forecast"]]
    future = fdf[fdf["is_forecast"]]

    fig_forecast = go.Figure()

    # Confidence band (draw first so it sits behind the lines)
    fig_forecast.add_trace(go.Scatter(
        x=list(fdf["day"]) + list(fdf["day"])[::-1],
        y=list(fdf["upper"]) + list(fdf["lower"])[::-1],
        fill="toself",
        fillcolor="rgba(239,85,59,0.12)",
        line=dict(color="rgba(0,0,0,0)"),
        name="95% Prediction Band",
        hoverinfo="skip",
    ))
    # Actual historical cost
    fig_forecast.add_trace(go.Scatter(
        x=hist["day"], y=hist["daily_cost"],
        name="Actual Daily Cost",
        mode="lines",
        line=dict(color="#636EFA", width=2),
    ))
    # Trend line across full range
    fig_forecast.add_trace(go.Scatter(
        x=fdf["day"], y=fdf["trend"],
        name="Trend / Forecast",
        mode="lines",
        line=dict(color="#EF553B", dash="dash", width=2),
    ))
    # Mark the forecast start
    fig_forecast.add_vline(
        x=str(hist["day"].max()),
        line_dash="dot",
        line_color="gray",
    )
    fig_forecast.add_annotation(
        x=str(hist["day"].max()),
        y=1, yref="paper",
        text="Forecast start",
        showarrow=False,
        xanchor="left",
        font=dict(color="gray", size=11),
    )
    fig_forecast.update_layout(
        xaxis_title="Date", yaxis_title="Cost (USD)",
        legend=dict(orientation="h", y=-0.2),
    )
    st.plotly_chart(fig_forecast, width='stretch')

    st.divider()
    st.subheader("Anomaly Detection — API Requests (Isolation Forest)")
    st.caption(
        "Isolation Forest trained on cost, token counts, and duration per API call. "
        "~2% of requests flagged as anomalies (red). Normal requests sampled for clarity."
    )

    adf = get_anomalies()
    anomalies = adf[adf["anomaly"]]
    normal_sample = adf[~adf["anomaly"]].sample(
        min(4000, (~adf["anomaly"]).sum()), random_state=42
    )
    viz = pd.concat([normal_sample, anomalies])
    viz["Type"] = viz["anomaly"].map({True: "Anomaly", False: "Normal"})

    col1, col2 = st.columns(2)

    col1.plotly_chart(
        px.scatter(
            viz, x="cost_usd", y="output_tokens", color="Type",
            color_discrete_map={"Normal": "#636EFA", "Anomaly": "#EF553B"},
            opacity=0.5,
            title="Cost vs Output Tokens",
            labels={"cost_usd": "Cost (USD)", "output_tokens": "Output Tokens"},
            hover_data=["model", "practice"],
        ),
        width='stretch',
    )

    col2.plotly_chart(
        px.histogram(
            adf, x="cost_usd", color="anomaly",
            color_discrete_map={True: "#EF553B", False: "#636EFA"},
            barmode="overlay", opacity=0.7, nbins=60,
            title="Cost Distribution: Normal vs Anomaly",
            labels={"cost_usd": "Cost (USD)", "anomaly": "Anomaly"},
        ),
        width='stretch',
    )

    st.markdown(f"**{len(anomalies):,} anomalous requests detected** out of {len(adf):,} total")
    st.dataframe(
        anomalies.sort_values("cost_usd", ascending=False)
        [["event_ts", "user_email", "practice", "model", "cost_usd", "output_tokens", "duration_ms"]]
        .head(10)
        .reset_index(drop=True),
        width='stretch',
    )
