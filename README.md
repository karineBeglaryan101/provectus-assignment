# Claude Code Telemetry Analytics

A full-stack analytics platform for monitoring and analyzing Claude Code usage across an engineering organization. It ingests OpenTelemetry-style event logs, stores them in DuckDB, exposes a REST API, and serves an interactive Streamlit dashboard with ML-powered forecasting and anomaly detection.

## Architecture

```
generate_fake_data.py
        |
        v
  output/
  ├── telemetry_logs.jsonl    # CloudWatch-style batched event logs
  └── employees.csv           # Employee metadata (practice, level, location)
        |
        v
  [ingestion] ─────────────> data/telemetry.duckdb
                                      |
                          ┌───────────┴───────────┐
                          v                       v
                      [api]                 [dashboard]
                  FastAPI :8000         Streamlit :8501
```

All three services are orchestrated via Docker Compose. The ingestion job runs first; the API and dashboard start only after it completes successfully.

## Services

| Service | Description | Port |
|---|---|---|
| `ingestion` | One-shot ETL: parses JSONL + CSV, loads into DuckDB | — |
| `api` | FastAPI REST API for programmatic data access | 8000 |
| `dashboard` | Streamlit web app with interactive charts | 8501 |

## Event Types

The platform tracks five Claude Code telemetry event types:

| Event | Description |
|---|---|
| `claude_code.api_request` | Model invocations with token counts, cost, and duration |
| `claude_code.tool_decision` | Tool accept/reject decisions with source (config, user, etc.) |
| `claude_code.tool_result` | Tool execution outcomes with success status and duration |
| `claude_code.user_prompt` | User prompts (content redacted, length recorded) |
| `claude_code.api_error` | API failures with error message, status code, and retry attempt |

## Database Schema

```
employees         — email, full_name, practice, level, location
events_base       — all events: session_id, user_email, event_type, event_ts, os/terminal metadata
api_requests      — model, token counts, cost_usd, duration_ms
tool_events       — tool_name, decision, source, success, duration_ms, result_size_bytes
user_prompts      — prompt_length
api_errors        — model, error_msg, status_code, attempt, duration_ms
```

## Dashboard Tabs

- **Overview** — KPI metrics (sessions, cost, users, tokens), daily event volume, sessions-per-user histogram, peak usage heatmap (hour x day of week)
- **Cost & Tokens** — Cost by practice, model, engineering level, and location; token consumption by practice; avg cost per session; avg prompt length
- **Tools** — Top tools by usage, accept vs reject breakdown per tool
- **Predictive Analytics** — 7-day linear cost forecast with 95% prediction interval; Isolation Forest anomaly detection on API requests

## REST API Endpoints

Base URL: `http://localhost:8000`

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Health check |
| GET | `/api/summary` | KPI overview (sessions, cost, users, tokens, errors) |
| GET | `/api/cost` | Cost breakdown (`?by=practice\|model\|level\|location`) |
| GET | `/api/tokens` | Token usage (`?by=practice\|model`) |
| GET | `/api/tools` | Tool usage stats (calls, accept/reject, success rate, avg duration) |
| GET | `/api/sessions` | Sessions per user with practice and location context |
| GET | `/api/errors` | API error breakdown by type and model |

All endpoints accept optional `?date_from=YYYY-MM-DD` and `?date_to=YYYY-MM-DD` query parameters.

Interactive API docs: `http://localhost:8000/docs`

## Quickstart

### 1. Generate synthetic data

```bash
python3 generate_fake_data.py
```

This produces `output/telemetry_logs.jsonl` and `output/employees.csv` with realistic distributions derived from real Claude Code usage patterns.

**Options:**

```
--num-users     Number of synthetic users    (default: 30)
--num-sessions  Total number of sessions     (default: 500)
--days          Date range to span           (default: 30)
--output-dir    Output directory             (default: output)
--seed          Random seed for reproducibility (default: 42)
```

Example for a larger dataset:

```bash
python3 generate_fake_data.py --num-users 100 --num-sessions 5000 --days 60
```

### 2. Start all services

```bash
docker compose up --build
```

Docker Compose will:
1. Run `ingestion` to parse and load the data into `data/telemetry.duckdb`
2. Start `api` on port 8000 once ingestion completes
3. Start `dashboard` on port 8501 once ingestion completes

### 3. Access the services

- Dashboard: `http://localhost:8501`
- API docs: `http://localhost:8000/docs`

## Project Structure

```
claude_code_telemetry/
├── generate_fake_data.py     # Synthetic data generator
├── docker-compose.yml        # Service orchestration
├── output/                   # Generated input data (gitignored)
│   ├── telemetry_logs.jsonl
│   └── employees.csv
├── data/                     # DuckDB database (gitignored)
│   └── telemetry.duckdb
├── db/
│   ├── schema.py             # DuckDB table definitions
│   └── database.py
├── ingestion/
│   ├── etl.py                # ETL entry point
│   ├── parser.py             # JSONL parser
│   ├── validator.py          # Event validation and normalization
│   ├── strategies.py         # Per-event-type insert logic
│   ├── requirements.txt
│   └── Dockerfile
├── api/
│   ├── main.py               # FastAPI app and routes
│   ├── service.py            # Query logic
│   ├── repository.py         # DuckDB query helpers
│   ├── requirements.txt
│   └── Dockerfile
├── dashboard/
│   ├── app.py                # Streamlit dashboard
│   ├── ml.py                 # Forecasting and anomaly detection
│   ├── requirements.txt
│   └── Dockerfile
└── tests/
    ├── test_parser.py
    └── test_validator.py
```

## Running Tests

```bash
pytest tests/
```

## Dependencies

| Service | Key Dependencies |
|---|---|
| ingestion | `duckdb` |
| api | `fastapi`, `uvicorn`, `duckdb` |
| dashboard | `streamlit`, `plotly`, `pandas`, `scikit-learn`, `numpy`, `duckdb` |

## Notes

- The ingestion ETL is idempotent — it skips loading if the database already contains events.
- All employee data and user identifiers in the synthetic dataset are fictional.
- The dashboard caches query results via `@st.cache_data` to avoid redundant DuckDB reads.
- The anomaly detection model (Isolation Forest) flags approximately 2% of API requests as anomalous.

## Claude Code Contributions

[Claude Code](https://claude.ai/code) was used throughout the development of this project:

- **Database selection** — Evaluated storage options and recommended DuckDB as the most efficient fit for this workload: embedded, zero-config, columnar, and well-suited for analytical queries over append-only telemetry data.
- **Test authoring** — Wrote the test suites for the validator (`tests/test_validator.py`) and parser (`tests/test_parser.py`), covering edge cases, malformed input, and normalization behavior.
- **Documentation** — Assisted in writing this README, including architecture diagrams, schema descriptions, endpoint references, and quickstart instructions.
- **SQL review** — Reviewed all DuckDB queries in `api/repository.py` and `api/service.py` for correctness and efficiency.
- **Security analysis** — Audited the application for common vulnerabilities, including SQL injection risks (parameterized queries verified), input validation gaps, and path traversal exposure in file ingestion.