"""Service layer — orchestrates repository calls and shapes response data."""

from typing import Optional

import duckdb

from api import repository


def get_summary(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> dict:
    raw = repository.fetch_summary(conn, date_from, date_to)
    base, cost, errors = raw["base"], raw["cost"], raw["errors"]
    return {
        "total_sessions": base[0],
        "active_users":   base[1],
        "total_cost_usd": float(cost[0]),
        "total_tokens":   int(cost[1]),
        "total_errors":   errors[0],
    }


def get_cost(
    conn: duckdb.DuckDBPyConnection,
    by: str,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[dict]:
    rows = repository.fetch_cost(conn, by, date_from, date_to)
    return [{"group": r[0], "total_cost_usd": float(r[1]), "requests": r[2]} for r in rows]


def get_tokens(
    conn: duckdb.DuckDBPyConnection,
    by: str,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[dict]:
    rows = repository.fetch_tokens(conn, by, date_from, date_to)
    return [
        {
            "group":                 r[0],
            "input_tokens":          int(r[1]),
            "output_tokens":         int(r[2]),
            "cache_read_tokens":     int(r[3]),
            "cache_creation_tokens": int(r[4]),
        }
        for r in rows
    ]


def get_tools(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[dict]:
    rows = repository.fetch_tools(conn, date_from, date_to)
    return [
        {
            "tool_name":        r[0],
            "total":            r[1],
            "accepted":         r[2],
            "rejected":         r[3],
            "success_rate_pct": float(r[4]) if r[4] is not None else None,
            "avg_duration_ms":  float(r[5]) if r[5] is not None else None,
        }
        for r in rows
    ]


def get_sessions(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[dict]:
    rows = repository.fetch_sessions(conn, date_from, date_to)
    return [
        {
            "user_email":   r[0],
            "practice":     r[1],
            "level":        r[2],
            "location":     r[3],
            "sessions":     r[4],
            "total_events": r[5],
        }
        for r in rows
    ]


def get_errors(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[dict]:
    rows = repository.fetch_errors(conn, date_from, date_to)
    return [
        {
            "error_msg":   r[0],
            "status_code": r[1],
            "model":       r[2],
            "occurrences": r[3],
            "avg_attempt": float(r[4]) if r[4] is not None else None,
        }
        for r in rows
    ]
