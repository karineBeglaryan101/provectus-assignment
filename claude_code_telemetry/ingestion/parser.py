import json
import logging
from typing import Iterator

logger = logging.getLogger(__name__)


def parse_jsonl(filepath: str) -> Iterator[dict]:
    """Yield individual events from CloudWatch JSONL batches.

    File format: one JSON object per line, each line is a CloudWatch batch.
    Each batch contains a list of logEvents.
    Each logEvent.message is itself a JSON string (double-nested).
    """
    with open(filepath, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            try:
                batch = json.loads(line)
            except json.JSONDecodeError as exc:
                logger.warning("line %d: cannot parse batch — %s", line_num, exc)
                continue

            for log_event in batch.get("logEvents", []):
                try:
                    event = json.loads(log_event["message"])
                    yield event
                except (json.JSONDecodeError, KeyError) as exc:
                    logger.warning("line %d: cannot parse logEvent — %s", line_num, exc)
