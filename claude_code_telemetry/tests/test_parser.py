import json

from ingestion.parser import parse_jsonl


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_jsonl(path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _make_batch(*events: dict) -> str:
    """Wrap events in a CloudWatch-style JSONL batch."""
    return json.dumps({
        "messageType": "DATA_MESSAGE",
        "logEvents": [
            {"id": str(i), "timestamp": 0, "message": json.dumps(e)}
            for i, e in enumerate(events)
        ],
    })


# ---------------------------------------------------------------------------
# TestParseJsonl
# ---------------------------------------------------------------------------

class TestParseJsonl:

    def test_yields_all_events_from_valid_file(self, tmp_path):
        jsonl_file = tmp_path / "telemetry.jsonl"
        _write_jsonl(jsonl_file, [
            _make_batch({"body": "claude_code.api_request"}),
            _make_batch({"body": "claude_code.tool_decision"}, {"body": "claude_code.user_prompt"}),
        ])

        results = list(parse_jsonl(str(jsonl_file)))

        assert len(results) == 3
        assert results[0]["body"] == "claude_code.api_request"

    def test_malformed_json_line_is_skipped(self, tmp_path):
        jsonl_file = tmp_path / "telemetry.jsonl"
        _write_jsonl(jsonl_file, [
            "this is not json",
            _make_batch({"body": "claude_code.api_request"}),
        ])

        results = list(parse_jsonl(str(jsonl_file)))

        assert len(results) == 1
        assert results[0]["body"] == "claude_code.api_request"

    def test_empty_lines_are_ignored(self, tmp_path):
        jsonl_file = tmp_path / "telemetry.jsonl"
        _write_jsonl(jsonl_file, [
            "",
            _make_batch({"body": "claude_code.user_prompt"}),
            "",
        ])

        results = list(parse_jsonl(str(jsonl_file)))

        assert len(results) == 1
