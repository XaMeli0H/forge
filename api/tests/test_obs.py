import json
from decimal import Decimal

import pytest

from app import obs


def _last_line(capsys) -> dict:
    out = capsys.readouterr().out
    return json.loads(out.strip().splitlines()[-1])


def test_log_event_writes_valid_json_with_fields(capsys):
    obs.log_event("test.event", count=3, ok=True, label="x")
    payload = _last_line(capsys)
    assert payload["event"] == "test.event"
    assert payload["count"] == 3
    assert payload["ok"] is True
    assert payload["label"] == "x"


def test_log_event_serializes_decimal_as_str(capsys):
    obs.log_event("test.decimal", amount=Decimal("12.50"))
    payload = _last_line(capsys)
    assert payload["amount"] == "12.50"


def test_timed_logs_duration_ms_on_success(capsys):
    with obs.timed("test.timed", foo="bar"):
        pass
    payload = _last_line(capsys)
    assert payload["event"] == "test.timed"
    assert payload["foo"] == "bar"
    assert isinstance(payload["duration_ms"], (int, float))
    assert payload["duration_ms"] >= 0
    assert payload.get("ok", True) is not False


def test_timed_allows_extra_fields_from_caller(capsys):
    with obs.timed("test.timed.extra") as ctx:
        ctx["n"] = 5
    payload = _last_line(capsys)
    assert payload["n"] == 5
    assert "duration_ms" in payload


def test_timed_logs_failure_and_reraises(capsys):
    with pytest.raises(ValueError, match="boom"):
        with obs.timed("test.timed.fail"):
            raise ValueError("boom")
    payload = _last_line(capsys)
    assert payload["event"] == "test.timed.fail"
    assert payload["ok"] is False
    assert payload["error"] == "boom"
    assert "duration_ms" in payload
