import io
import json

import pytest
import structlog

from app.logging_config import _redact_sensitive_fields


@pytest.mark.parametrize(
    "field",
    [
        "password",
        "PASSWORD",
        "token",
        "ToKeN",
        "api_key",
        "API_KEY",
        "authorization",
        "AUTHORIZATION",
        "secret",
        "SECRET",
    ],
)
def test_configured_logging_redacts_sensitive_fields(capture_app_logs, field):
    structlog.get_logger("app.test").info(
        "redaction_demo", device_id="RTRTEST", **{field: "DEMO-DO-NOT-USE"}
    )

    assert len(capture_app_logs.records) == 1
    event = json.loads(capture_app_logs.records[0].getMessage())
    assert event[field] == "***"
    assert event["device_id"] == "RTRTEST"
    assert "DEMO-DO-NOT-USE" not in capture_app_logs.text


def test_context_fields_are_redacted(capture_app_logs):
    structlog.contextvars.bind_contextvars(Token="DEMO-DO-NOT-USE")
    try:
        structlog.get_logger("app.test").info("redaction_demo", device_id="RTRTEST")
    finally:
        structlog.contextvars.unbind_contextvars("Token")

    event = json.loads(capture_app_logs.records[0].getMessage())
    assert event["Token"] == "***"
    assert event["device_id"] == "RTRTEST"
    assert "DEMO-DO-NOT-USE" not in capture_app_logs.text


def test_redaction_processor_leaves_other_fields_intact():
    output = io.StringIO()
    logger = structlog.wrap_logger(
        structlog.PrintLogger(file=output),
        processors=[_redact_sensitive_fields, structlog.processors.JSONRenderer()],
    )

    logger.info(
        "redaction_demo",
        token="DEMO-DO-NOT-USE",
        device_id="RTRTEST",
        token_hint="not-sensitive",
        metadata={"count": 1},
    )

    assert json.loads(output.getvalue()) == {
        "event": "redaction_demo",
        "token": "***",
        "device_id": "RTRTEST",
        "token_hint": "not-sensitive",
        "metadata": {"count": 1},
    }
