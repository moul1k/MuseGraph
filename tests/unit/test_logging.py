"""Tests for structured logging output."""

import json
import logging

from musegraph.observability.logging import JsonFormatter


def test_json_formatter_includes_structured_context() -> None:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "ready", (), None)
    record.musegraph = {"track_id": "fixture-track"}

    payload = json.loads(JsonFormatter().format(record))

    assert payload["message"] == "ready"
    assert payload["track_id"] == "fixture-track"
