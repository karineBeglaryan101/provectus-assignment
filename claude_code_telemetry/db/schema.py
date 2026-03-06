import duckdb


def create_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Create all tables. Safe to call multiple times (IF NOT EXISTS)."""

    conn.execute("""
        CREATE TABLE IF NOT EXISTS employees (
            email       VARCHAR PRIMARY KEY,
            full_name   VARCHAR,
            practice    VARCHAR,
            level       VARCHAR,
            location    VARCHAR
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS events_base (
            event_id        BIGINT PRIMARY KEY,
            session_id      VARCHAR NOT NULL,
            user_email      VARCHAR NOT NULL,
            event_type      VARCHAR NOT NULL,
            event_ts        TIMESTAMPTZ NOT NULL,
            org_id          VARCHAR,
            terminal_type   VARCHAR,
            service_version VARCHAR,
            os_type         VARCHAR,
            host_arch       VARCHAR,
            practice        VARCHAR
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS api_requests (
            event_id              BIGINT PRIMARY KEY,
            model                 VARCHAR,
            input_tokens          INTEGER,
            output_tokens         INTEGER,
            cache_read_tokens     INTEGER,
            cache_creation_tokens INTEGER,
            cost_usd              DOUBLE,
            duration_ms           INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS tool_events (
            event_id          BIGINT PRIMARY KEY,
            tool_name         VARCHAR,
            decision          VARCHAR,
            source            VARCHAR,
            success           BOOLEAN,
            duration_ms       INTEGER,
            result_size_bytes INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS user_prompts (
            event_id      BIGINT PRIMARY KEY,
            prompt_length INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS api_errors (
            event_id    BIGINT PRIMARY KEY,
            model       VARCHAR,
            error_msg   VARCHAR,
            status_code VARCHAR,
            attempt     INTEGER,
            duration_ms INTEGER
        )
    """)
