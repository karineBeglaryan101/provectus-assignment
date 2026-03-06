"""ETL entry point. Parses JSONL + CSV from INPUT_DIR and loads into DuckDB. Skips if DB is already populated."""

import csv
import logging
import os
from collections import defaultdict

import duckdb

from db.schema import create_schema
from ingestion.parser import parse_jsonl
from ingestion.validator import validate_event
from ingestion.strategies import EventInserter

logger = logging.getLogger(__name__)

DATA_DIR = os.environ.get("DATA_DIR", "/app/data")
INPUT_DIR = os.environ.get("INPUT_DIR", "/app/output")

DB_PATH = os.path.join(DATA_DIR, "telemetry.duckdb")
JSONL_PATH = os.path.join(INPUT_DIR, "telemetry_logs.jsonl")
CSV_PATH = os.path.join(INPUT_DIR, "employees.csv")

FLUSH_EVERY = 10_000  # insert to DB in batches of this size
MAX_EVENTS = int(os.environ.get("MAX_EVENTS", 150_000))  # 0 = unlimited


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_employees(conn: duckdb.DuckDBPyConnection, csv_path: str) -> None:
    logger.info("Loading employees from %s ...", csv_path)
    with open(csv_path, newline="", encoding="utf-8") as f:
        rows = [
            (r["email"], r["full_name"], r["practice"], r["level"], r["location"])
            for r in csv.DictReader(f)
        ]
    conn.executemany("INSERT INTO employees VALUES (?,?,?,?,?)", rows)
    logger.info("%d employees loaded", len(rows))


def _flush(
    conn: duckdb.DuckDBPyConnection,
    base_rows: list[tuple],
    batches: dict[str, list[dict]],
    inserter: EventInserter,
) -> None:
    """Write accumulated rows to events_base and each type-specific table."""
    conn.executemany(
        "INSERT INTO events_base VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        base_rows,
    )
    for body, events in batches.items():
        inserter.insert(conn, body, events)


# ---------------------------------------------------------------------------
# Main ETL
# ---------------------------------------------------------------------------

def _remove_stale_lock(db_path: str) -> None:
    """Remove leftover .wal lock file from a previously killed process."""
    for suffix in (".wal",):
        stale = db_path + suffix
        if os.path.exists(stale):
            os.remove(stale)
            logger.warning("Removed stale lock file: %s", stale)


def run_etl() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    logger.info("ETL starting — DB path: %s", DB_PATH)

    _remove_stale_lock(DB_PATH)

    logger.info("Opening DuckDB connection ...")
    conn = duckdb.connect(DB_PATH)
    logger.info("Connection open. Creating schema ...")
    create_schema(conn)

    # Idempotency guard: skip if DB is already populated
    existing = conn.execute("SELECT COUNT(*) FROM events_base").fetchone()[0]
    if existing > 0:
        logger.info("DB already contains %d events — skipping ETL.", existing)
        conn.close()
        return

    inserter = EventInserter()
    base_rows: list[tuple] = []
    batches: dict[str, list[dict]] = defaultdict(list)
    event_id = 1
    total = 0
    skipped = 0

    _load_employees(conn, CSV_PATH)

    logger.info("Parsing %s (limit: %s) ...", JSONL_PATH, MAX_EVENTS or "unlimited")
    for raw in parse_jsonl(JSONL_PATH):
        if MAX_EVENTS and total >= MAX_EVENTS:
            logger.info("Reached MAX_EVENTS limit (%d) — stopping ingestion.", MAX_EVENTS)
            break
        cleaned = validate_event(raw)
        if cleaned is None:
            skipped += 1
            continue

        cleaned["event_id"] = event_id
        event_id += 1
        total += 1

        base_rows.append((
            cleaned["event_id"],
            cleaned["session_id"],
            cleaned["user_email"],
            cleaned["body"],        # stored as event_type
            cleaned["event_ts"],
            cleaned["org_id"],
            cleaned["terminal_type"],
            cleaned["service_version"],
            cleaned["os_type"],
            cleaned["host_arch"],
            cleaned["practice"],
        ))

        batches[cleaned["body"]].append(cleaned)

        if total % FLUSH_EVERY == 0:
            _flush(conn, base_rows, batches, inserter)
            base_rows = []
            batches = defaultdict(list)
            logger.info("%d events processed ...", total)

    if base_rows:
        _flush(conn, base_rows, batches, inserter)

    conn.close()
    logger.info("ETL complete: %d events loaded, %d skipped.", total, skipped)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_etl()
