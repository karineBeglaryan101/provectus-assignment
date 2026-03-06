"""Data access layer — all SQL lives here."""

from typing import Optional

import duckdb


def _date_filter(date_from: Optional[str], date_to: Optional[str]) -> tuple[str, list]:
    clauses: list[str] = []
    params: list[str] = []
    if date_from:
        clauses.append("e.event_ts >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("e.event_ts < ?")
        params.append(f"{date_to} 23:59:59")
    clause = ("AND " + " AND ".join(clauses)) if clauses else ""
    return clause, params


def fetch_summary(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> dict:
    date_clause, params = _date_filter(date_from, date_to)

    base = conn.execute(f"""
        SELECT COUNT(DISTINCT e.session_id) AS total_sessions,
               COUNT(DISTINCT e.user_email) AS active_users
        FROM events_base e
        WHERE 1=1 {date_clause}
    """, params).fetchone()

    cost = conn.execute(f"""
        SELECT COALESCE(ROUND(SUM(a.cost_usd), 2), 0)             AS total_cost_usd,
               COALESCE(SUM(a.input_tokens + a.output_tokens), 0) AS total_tokens
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE 1=1 {date_clause}
    """, params).fetchone()

    errors = conn.execute(f"""
        SELECT COUNT(*) AS total_errors
        FROM api_errors ae
        JOIN events_base e ON ae.event_id = e.event_id
        WHERE 1=1 {date_clause}
    """, params).fetchone()

    return {"base": base, "cost": cost, "errors": errors}


def fetch_cost(
    conn: duckdb.DuckDBPyConnection,
    by: str,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[tuple]:
    date_clause, params = _date_filter(date_from, date_to)

    if by == "model":
        sql = f"""
            SELECT a.model AS group_key,
                   ROUND(SUM(a.cost_usd), 4) AS total_cost_usd,
                   COUNT(*)                   AS requests
            FROM api_requests a
            JOIN events_base e ON a.event_id = e.event_id
            WHERE a.model != '' {date_clause}
            GROUP BY a.model
            ORDER BY total_cost_usd DESC
        """
    elif by == "level":
        sql = f"""
            SELECT emp.level AS group_key,
                   ROUND(SUM(a.cost_usd), 4) AS total_cost_usd,
                   COUNT(*)                   AS requests
            FROM api_requests a
            JOIN events_base e  ON a.event_id  = e.event_id
            JOIN employees  emp ON e.user_email = emp.email
            WHERE emp.level != '' {date_clause}
            GROUP BY emp.level
            ORDER BY CAST(SUBSTRING(emp.level, 2) AS INTEGER)
        """
    elif by == "location":
        sql = f"""
            SELECT emp.location AS group_key,
                   ROUND(SUM(a.cost_usd), 4) AS total_cost_usd,
                   COUNT(*)                   AS requests
            FROM api_requests a
            JOIN events_base e  ON a.event_id  = e.event_id
            JOIN employees  emp ON e.user_email = emp.email
            WHERE emp.location != '' {date_clause}
            GROUP BY emp.location
            ORDER BY total_cost_usd DESC
        """
    else:  # practice
        sql = f"""
            SELECT e.practice AS group_key,
                   ROUND(SUM(a.cost_usd), 4) AS total_cost_usd,
                   COUNT(*)                   AS requests
            FROM api_requests a
            JOIN events_base e ON a.event_id = e.event_id
            WHERE e.practice != '' {date_clause}
            GROUP BY e.practice
            ORDER BY total_cost_usd DESC
        """

    return conn.execute(sql, params).fetchall()


def fetch_tokens(
    conn: duckdb.DuckDBPyConnection,
    by: str,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[tuple]:
    date_clause, params = _date_filter(date_from, date_to)
    group_col = "a.model" if by == "model" else "e.practice"

    return conn.execute(f"""
        SELECT {group_col}                   AS group_key,
               SUM(a.input_tokens)           AS input_tokens,
               SUM(a.output_tokens)          AS output_tokens,
               SUM(a.cache_read_tokens)      AS cache_read_tokens,
               SUM(a.cache_creation_tokens)  AS cache_creation_tokens
        FROM api_requests a
        JOIN events_base e ON a.event_id = e.event_id
        WHERE {group_col} != '' {date_clause}
        GROUP BY {group_col}
        ORDER BY (input_tokens + output_tokens) DESC
    """, params).fetchall()


def fetch_tools(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[tuple]:
    date_clause, params = _date_filter(date_from, date_to)

    return conn.execute(f"""
        SELECT t.tool_name,
               COUNT(*)                                                      AS total,
               SUM(CASE WHEN t.decision = 'accept' THEN 1 ELSE 0 END)       AS accepted,
               SUM(CASE WHEN t.decision = 'reject' THEN 1 ELSE 0 END)       AS rejected,
               ROUND(AVG(CASE WHEN t.success IS NOT NULL
                              THEN CAST(t.success AS INTEGER) END) * 100, 1) AS success_rate_pct,
               ROUND(AVG(t.duration_ms), 0)                                  AS avg_duration_ms
        FROM tool_events t
        JOIN events_base e ON t.event_id = e.event_id
        WHERE t.tool_name != '' {date_clause}
        GROUP BY t.tool_name
        ORDER BY total DESC
    """, params).fetchall()


def fetch_sessions(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[tuple]:
    date_clause, params = _date_filter(date_from, date_to)

    return conn.execute(f"""
        SELECT e.user_email,
               emp.practice,
               emp.level,
               emp.location,
               COUNT(DISTINCT e.session_id) AS sessions,
               COUNT(*)                     AS total_events
        FROM events_base e
        JOIN employees emp ON e.user_email = emp.email
        WHERE 1=1 {date_clause}
        GROUP BY e.user_email, emp.practice, emp.level, emp.location
        ORDER BY sessions DESC
    """, params).fetchall()


def fetch_errors(
    conn: duckdb.DuckDBPyConnection,
    date_from: Optional[str],
    date_to: Optional[str],
) -> list[tuple]:
    date_clause, params = _date_filter(date_from, date_to)

    return conn.execute(f"""
        SELECT ae.error_msg,
               ae.status_code,
               ae.model,
               COUNT(*) AS occurrences,
               ROUND(AVG(ae.attempt), 2) AS avg_attempt
        FROM api_errors ae
        JOIN events_base e ON ae.event_id = e.event_id
        WHERE 1=1 {date_clause}
        GROUP BY ae.error_msg, ae.status_code, ae.model
        ORDER BY occurrences DESC
    """, params).fetchall()
