"""Strategy pattern for inserting telemetry events into DuckDB."""

from abc import ABC, abstractmethod
from typing import Optional

import duckdb


# ---------------------------------------------------------------------------
# Abstract strategy
# ---------------------------------------------------------------------------

class EventInsertStrategy(ABC):
    """Base class for event-type-specific DB inserters."""

    @abstractmethod
    def insert_batch(
        self,
        conn: duckdb.DuckDBPyConnection,
        events: list[dict],
    ) -> None:
        pass


# ---------------------------------------------------------------------------
# Concrete strategies
# ---------------------------------------------------------------------------

class ApiRequestStrategy(EventInsertStrategy):
    """Inserts claude_code.api_request events into the api_requests table."""

    def insert_batch(self, conn: duckdb.DuckDBPyConnection, events: list[dict]) -> None:
        rows = [
            (
                e["event_id"],
                e["model"],
                e["input_tokens"],
                e["output_tokens"],
                e["cache_read_tokens"],
                e["cache_creation_tokens"],
                e["cost_usd"],
                e["duration_ms"],
            )
            for e in events
        ]
        conn.executemany("INSERT INTO api_requests VALUES (?,?,?,?,?,?,?,?)", rows)


class ToolEventStrategy(EventInsertStrategy):
    """Inserts tool_decision and tool_result events into the tool_events table."""

    def insert_batch(self, conn: duckdb.DuckDBPyConnection, events: list[dict]) -> None:
        rows = [
            (
                e["event_id"],
                e.get("tool_name", ""),
                e.get("decision"),
                e.get("source"),
                e.get("success"),       # already coerced to bool | None by validator
                e.get("duration_ms"),
                e.get("result_size_bytes"),
            )
            for e in events
        ]
        conn.executemany("INSERT INTO tool_events VALUES (?,?,?,?,?,?,?)", rows)


class UserPromptStrategy(EventInsertStrategy):
    """Inserts claude_code.user_prompt events into the user_prompts table."""

    def insert_batch(self, conn: duckdb.DuckDBPyConnection, events: list[dict]) -> None:
        rows = [(e["event_id"], e["prompt_length"]) for e in events]
        conn.executemany("INSERT INTO user_prompts VALUES (?,?)", rows)


class ApiErrorStrategy(EventInsertStrategy):
    """Inserts claude_code.api_error events into the api_errors table."""

    def insert_batch(self, conn: duckdb.DuckDBPyConnection, events: list[dict]) -> None:
        rows = [
            (
                e["event_id"],
                e["model"],
                e["error_msg"],
                e["status_code"],
                e.get("attempt"),
                e.get("duration_ms"),
            )
            for e in events
        ]
        conn.executemany("INSERT INTO api_errors VALUES (?,?,?,?,?,?)", rows)


class UnknownEventStrategy(EventInsertStrategy):
    """Silently skips event types with no dedicated table."""

    def insert_batch(self, conn: duckdb.DuckDBPyConnection, events: list[dict]) -> None:
        pass


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------

class EventInserter:
    """Dispatches insert calls to the right strategy based on event body type."""

    _STRATEGIES: dict[str, EventInsertStrategy] = {
        "claude_code.api_request":   ApiRequestStrategy(),
        "claude_code.tool_decision": ToolEventStrategy(),
        "claude_code.tool_result":   ToolEventStrategy(),
        "claude_code.user_prompt":   UserPromptStrategy(),
        "claude_code.api_error":     ApiErrorStrategy(),
    }
    _FALLBACK: EventInsertStrategy = UnknownEventStrategy()

    def insert(
        self,
        conn: duckdb.DuckDBPyConnection,
        body: str,
        events: list[dict],
    ) -> None:
        strategy = self._STRATEGIES.get(body, self._FALLBACK)
        strategy.insert_batch(conn, events)
