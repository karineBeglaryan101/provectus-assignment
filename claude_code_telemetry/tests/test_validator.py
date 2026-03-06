from datetime import datetime, timezone

import pytest

from ingestion.validator import _parse_ts, _safe_int, validate_event


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _api_request_event(**attr_overrides) -> dict:
    """Minimal valid claude_code.api_request event."""
    attrs = {
        "event.timestamp": "2025-01-15T10:00:00.000Z",
        "session.id": "sess-abc",
        "user.email": "alice@example.com",
        "organization.id": "org-1",
        "terminal.type": "vscode",
        "model": "claude-sonnet-4-6",
        "input_tokens": "100",
        "output_tokens": "50",
        "cache_read_tokens": "0",
        "cache_creation_tokens": "0",
        "cost_usd": "0.005",
        "duration_ms": "1200",
    }
    attrs.update(attr_overrides)
    return {
        "body": "claude_code.api_request",
        "attributes": attrs,
        "scope": {"version": "2.1.0"},
        "resource": {"os.type": "darwin", "host.arch": "arm64", "user.practice": "Platform Engineering"},
    }


def _tool_event(success: str = "true") -> dict:
    """Minimal valid claude_code.tool_decision event."""
    return {
        "body": "claude_code.tool_decision",
        "attributes": {
            "event.timestamp": "2025-01-15T10:00:00.000Z",
            "session.id": "sess-abc",
            "user.email": "bob@example.com",
            "tool_name": "Read",
            "decision": "accept",
            "source": "config",
            "success": success,
            "duration_ms": "34",
        },
        "scope": {"version": "2.1.0"},
        "resource": {"os.type": "darwin", "host.arch": "arm64", "user.practice": ""},
    }


# ---------------------------------------------------------------------------
# TestValidateEvent
# ---------------------------------------------------------------------------

class TestValidateEvent:

    def test_valid_api_request_returns_cleaned_dict(self):
        result = validate_event(_api_request_event())

        assert result is not None
        assert result["user_email"] == "alice@example.com"
        assert result["input_tokens"] == 100
        assert result["cost_usd"] == pytest.approx(0.005)

    def test_missing_required_field_returns_none(self):
        event = _api_request_event()
        del event["attributes"]["session.id"]

        assert validate_event(event) is None

    def test_empty_body_returns_none(self):
        event = _api_request_event()
        event["body"] = ""

        assert validate_event(event) is None

    def test_invalid_timestamp_returns_none(self):
        assert validate_event(_api_request_event(**{"event.timestamp": "not-a-date"})) is None

    def test_non_numeric_tokens_returns_none(self):
        assert validate_event(_api_request_event(**{"input_tokens": "abc"})) is None

    def test_unknown_body_returns_base_fields_only(self):
        event = _api_request_event()
        event["body"] = "claude_code.unknown_type"

        result = validate_event(event)

        assert result is not None
        assert result["body"] == "claude_code.unknown_type"
        assert "input_tokens" not in result


# ---------------------------------------------------------------------------
# TestValidateToolEvent — success string coercion
# ---------------------------------------------------------------------------

class TestValidateToolEvent:

    def test_success_string_true_coerced_to_bool_true(self):
        result = validate_event(_tool_event(success="true"))

        assert result["success"] is True

    def test_success_string_false_coerced_to_bool_false(self):
        result = validate_event(_tool_event(success="false"))

        assert result["success"] is False

    def test_unknown_success_value_coerced_to_none(self):
        result = validate_event(_tool_event(success="maybe"))

        assert result["success"] is None


# ---------------------------------------------------------------------------
# TestParseTs
# ---------------------------------------------------------------------------

class TestParseTs:

    def test_valid_timestamp_parsed_as_utc_datetime(self):
        result = _parse_ts("2025-01-15T10:30:00.123Z")

        assert result == datetime(2025, 1, 15, 10, 30, 0, 123_000, tzinfo=timezone.utc)

    def test_invalid_format_returns_none(self):
        assert _parse_ts("2025-01-15") is None


# ---------------------------------------------------------------------------
# TestSafeInt
# ---------------------------------------------------------------------------

class TestSafeInt:

    def test_numeric_string_converted_to_int(self):
        assert _safe_int("42") == 42

    def test_none_input_returns_none(self):
        assert _safe_int(None) is None

    def test_non_numeric_string_returns_none(self):
        assert _safe_int("abc") is None
