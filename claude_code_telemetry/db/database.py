import duckdb


def get_connection(db_path: str) -> duckdb.DuckDBPyConnection:
    """Open a read-write connection to the DuckDB file."""
    return duckdb.connect(db_path)


def get_readonly_connection(db_path: str) -> duckdb.DuckDBPyConnection:
    """Open a read-only connection (safe for concurrent readers)."""
    return duckdb.connect(db_path, read_only=True)
