from datetime import datetime, timezone
from typing import Optional

_REQUIRED_COMMON = {"event.timestamp", "session.id", "user.email"}


def validate_event(raw: dict) -> Optional[dict]:
    """Validate and coerce a raw event. Returns a cleaned dict or None if invalid."""
    attrs = raw.get("attributes", {})
    resource = raw.get("resource", {})
    body = raw.get("body", "")

    if not body:
        return None

    if not _REQUIRED_COMMON.issubset(attrs.keys()):
        return None

    event_ts = _parse_ts(attrs["event.timestamp"])
    if event_ts is None:
        return None

    base = {
        "body": body,
        "event_ts": event_ts,
        "session_id": attrs["session.id"],
        "user_email": attrs["user.email"],
        "org_id": attrs.get("organization.id", ""),
        "terminal_type": attrs.get("terminal.type", ""),
        "service_version": raw.get("scope", {}).get("version", ""),
        "os_type": resource.get("os.type", ""),
        "host_arch": resource.get("host.arch", ""),
        "practice": resource.get("user.practice", ""),
    }

    if body == "claude_code.api_request":
        extra = _validate_api_request(attrs)
    elif body in ("claude_code.tool_decision", "claude_code.tool_result"):
        extra = _validate_tool_event(attrs)
    elif body == "claude_code.user_prompt":
        extra = _validate_user_prompt(attrs)
    elif body == "claude_code.api_error":
        extra = _validate_api_error(attrs)
    else:
        extra = {}  # unknown type — keep base fields, skip type-specific table

    if extra is None:
        return None  # type-specific validation failed

    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# Per-event-type validators
# ---------------------------------------------------------------------------

def _validate_api_request(attrs: dict) -> Optional[dict]:
    try:
        return {
            "model": attrs.get("model", ""),
            "input_tokens": int(attrs.get("input_tokens", 0)),
            "output_tokens": int(attrs.get("output_tokens", 0)),
            "cache_read_tokens": int(attrs.get("cache_read_tokens", 0)),
            "cache_creation_tokens": int(attrs.get("cache_creation_tokens", 0)),
            "cost_usd": float(attrs.get("cost_usd", 0.0)),
            "duration_ms": int(attrs.get("duration_ms", 0)),
        }
    except (ValueError, TypeError):
        return None


def _validate_tool_event(attrs: dict) -> Optional[dict]:
    success_raw = attrs.get("success")
    if success_raw == "true":
        success = True
    elif success_raw == "false":
        success = False
    else:
        success = None

    return {
        "tool_name": attrs.get("tool_name", ""),
        "decision": attrs.get("decision"),
        "source": attrs.get("source"),
        "success": success,
        "duration_ms": _safe_int(attrs.get("duration_ms")),
        "result_size_bytes": _safe_int(attrs.get("tool_result_size_bytes")),
    }


def _validate_user_prompt(attrs: dict) -> Optional[dict]:
    try:
        return {"prompt_length": int(attrs.get("prompt_length", 0))}
    except (ValueError, TypeError):
        return None


def _validate_api_error(attrs: dict) -> dict:
    return {
        "model": attrs.get("model", ""),
        "error_msg": attrs.get("error", ""),
        "status_code": attrs.get("status_code", ""),
        "attempt": _safe_int(attrs.get("attempt")),
        "duration_ms": _safe_int(attrs.get("duration_ms")),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_ts(ts_str: str) -> Optional[datetime]:
    try:
        return datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
            tzinfo=timezone.utc
        )
    except (ValueError, TypeError):
        return None


def _safe_int(val) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None
