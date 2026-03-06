"""ML helpers: cost forecasting and anomaly detection."""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression


def forecast_daily_cost(df: pd.DataFrame, days_ahead: int = 7) -> pd.DataFrame:
    """Fit a linear trend on historical daily cost and project it forward.

    Expects columns: day, daily_cost. Adds: trend, lower, upper, is_forecast.
    """
    df = df.copy().sort_values("day").reset_index(drop=True)
    df["day_idx"] = np.arange(len(df))

    X = df["day_idx"].values.reshape(-1, 1)
    y = df["daily_cost"].values

    model = LinearRegression()
    model.fit(X, y)

    margin = 1.96 * np.std(y - model.predict(X))

    df["trend"] = model.predict(X)
    df["lower"] = df["trend"] - margin
    df["upper"] = df["trend"] + margin
    df["is_forecast"] = False

    # Future rows
    last_idx = int(df["day_idx"].max())
    last_day = pd.Timestamp(df["day"].max())
    future_idx = np.arange(last_idx + 1, last_idx + days_ahead + 1)
    future_days = pd.date_range(
        start=last_day + pd.Timedelta(days=1), periods=days_ahead
    ).date

    future_trend = model.predict(future_idx.reshape(-1, 1))
    future_df = pd.DataFrame({
        "day":         future_days,
        "daily_cost":  np.nan,
        "day_idx":     future_idx,
        "trend":       future_trend,
        "lower":       future_trend - margin,
        "upper":       future_trend + margin,
        "is_forecast": True,
    })

    return pd.concat([df, future_df], ignore_index=True)


def detect_anomalies(df: pd.DataFrame, contamination: float = 0.02) -> pd.DataFrame:
    """Flag anomalous API requests using Isolation Forest. Adds an anomaly (bool) column."""
    features = ["cost_usd", "input_tokens", "output_tokens", "duration_ms"]
    X = df[features].fillna(0).values

    model = IsolationForest(contamination=contamination, random_state=42, n_jobs=-1)
    labels = model.fit_predict(X)  # -1 = anomaly, 1 = normal

    result = df.copy()
    result["anomaly"] = labels == -1
    return result
