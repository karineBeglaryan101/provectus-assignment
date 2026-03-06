"""
Claude Code Analytics — REST API

Endpoints
---------
GET /                       health check
GET /api/summary            KPI overview
GET /api/cost               cost breakdown  (?by=practice|model|level|location)
GET /api/tokens             token usage     (?by=practice)
GET /api/tools              tool usage stats
GET /api/sessions           sessions per user
GET /api/errors             API error breakdown

All endpoints accept optional ?date_from=YYYY-MM-DD and ?date_to=YYYY-MM-DD
query parameters to filter the date range.

Interactive docs at http://localhost:8000/docs
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

import duckdb
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api import service

logger = logging.getLogger(__name__)

DB_PATH = os.environ.get("DB_PATH", "/app/data/telemetry.duckdb")


# ---------------------------------------------------------------------------
# DB dependency — one read-only connection per request
# ---------------------------------------------------------------------------

def get_db() -> duckdb.DuckDBPyConnection:
    if not os.path.exists(DB_PATH):
        raise HTTPException(status_code=503, detail=f"Database not ready at {DB_PATH}")
    conn = duckdb.connect(DB_PATH, read_only=True)
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.path.exists(DB_PATH):
        conn = duckdb.connect(DB_PATH, read_only=True)
        conn.close()
        logger.info("DB connection verified: %s", DB_PATH)
    else:
        logger.warning("DB not found at %s", DB_PATH)
    yield


app = FastAPI(
    title="Claude Code Analytics API",
    description="Programmatic access to Claude Code telemetry analytics.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", tags=["Health"])
def health():
    return {"status": "ok", "db": DB_PATH}


@app.get("/api/summary", tags=["Metrics"])
def summary(
    date_from: Optional[str] = Query(None, example="2025-12-01"),
    date_to:   Optional[str] = Query(None, example="2026-01-31"),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """Overall KPI metrics: sessions, cost, users, tokens, errors."""
    return service.get_summary(conn, date_from, date_to)


@app.get("/api/cost", tags=["Metrics"])
def cost(
    by:        str           = Query("practice", enum=["practice", "model", "level", "location"]),
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """Total cost grouped by practice, model, engineering level, or location."""
    return service.get_cost(conn, by, date_from, date_to)


@app.get("/api/tokens", tags=["Metrics"])
def tokens(
    by:        str           = Query("practice", enum=["practice", "model"]),
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """Token consumption grouped by practice or model."""
    return service.get_tokens(conn, by, date_from, date_to)


@app.get("/api/tools", tags=["Metrics"])
def tools(
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """Tool usage: total calls, accept/reject counts, success rate, avg duration."""
    return service.get_tools(conn, date_from, date_to)


@app.get("/api/sessions", tags=["Metrics"])
def sessions(
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """Sessions per user with practice and location context."""
    return service.get_sessions(conn, date_from, date_to)


@app.get("/api/errors", tags=["Metrics"])
def errors(
    date_from: Optional[str] = Query(None),
    date_to:   Optional[str] = Query(None),
    conn: duckdb.DuckDBPyConnection = Depends(get_db),
):
    """API error breakdown by type and model."""
    return service.get_errors(conn, date_from, date_to)
