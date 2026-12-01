import asyncio
import hashlib
import io
import json
import logging
import re
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import structlog
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from starlette.requests import Request
from starlette.responses import Response

import app.main as main
from app.main import app
from app.db import database
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes import devices
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
)
from app.services.probe import simulate_device_probe


@pytest.fixture
def isolated_repository(sqlite_engine, monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
    return sqlite_engine


async def async_request(
    method, path, body=None, on_response_start=None, headers=None, query_string=b""
):
    messages = []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query_string,
        "root_path": "",
        "headers": [(b"content-type", b"application/json")] + (headers or []),
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }

    received = False

    async def receive():
        nonlocal received
        if not received:
            received = True
            return {
                "type": "http.request",
                "body": json.dumps(body).encode() if body is not None else b"",
                "more_body": False,
            }
        await asyncio.Event().wait()

    async def send(message):
        if message["type"] == "http.response.start" and on_response_start:
            on_response_start(message)
        messages.append(message)

    await app(scope, receive, send)
    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return start["status"], json.loads(response_body)


def request(method, path, body=None, on_response_start=None, headers=None, query_string=b""):
    return asyncio.run(
        async_request(method, path, body, on_response_start, headers, query_string)
    )


@pytest.mark.parametrize(
    ("method", "path", "body", "expected_status", "expected_path"),
    [
        ("GET", "/health", None, 200, "/health"),
        ("GET", "/devices/missing-token", None, 404, "/devices/{device_id}"),
        ("GET", "/unknown-path", None, 404, "/unknown-path"),
        ("POST", "/devices", {"password": "body-secret"}, 422, "/devices"),
    ],
)
def test_request_completed_fields_and_privacy(
    isolated_repository, capture_app_logs, monkeypatch,
    method, path, body, expected_status, expected_path,
):
    clock = iter([100.0, 100.0125])
    monkeypatch.setattr(main, "time", SimpleNamespace(perf_counter=lambda: next(clock)))

    status_code, _ = request(
        method,
        path,
        body,
        headers=[(b"x-request-id", b"duration-test")],
        query_string=b"token=query-secret",
    )

    assert status_code == expected_status
    events = [json.loads(record.getMessage()) for record in capture_app_logs.records]
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(completed) == 1
    event = completed[0]
    assert event["level"] == "info"
    assert event["request_id"] == "duration-test"
    assert event["method"] == method
    assert event["path"] == expected_path
    assert event["status_code"] == expected_status
    assert event["duration_ms"] == pytest.approx(12.5)
    assert "query-secret" not in capture_app_logs.text
    assert "body-secret" not in capture_app_logs.text
    assert "missing-token" not in capture_app_logs.text


@pytest.mark.parametrize(
    ("method", "path", "body", "status_code", "error_type"),
    [
        ("GET", "/devices/sensitive-id", None, 404, "DeviceNotFoundError"),
        (
            "POST",
            "/devices",
            {
                "device_id": "sensitive-id",
                "name": "password-secret",
                "device_type": "router",
                "ip_address": "192.168.10.1",
            },
            409,
            "DeviceAlreadyExistsError",
        ),
    ],
)
def test_domain_error_logs_one_safe_warning(
    isolated_repository, capture_app_logs, method, path, body, status_code, error_type
):
    if body is not None:
        assert request("POST", "/devices", body)[0] == 201
        capture_app_logs.clear()
    assert request(
        method, path, body, headers=[(b"x-request-id", b"domain-error")]
    )[0] == status_code

    warnings = [
        json.loads(record.getMessage())
        for record in capture_app_logs.records
        if record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    assert warnings[0]["event"] == "device_request_error"
    assert warnings[0]["error_type"] == error_type
    assert warnings[0]["device_id"] == hashlib.sha256(b"sensitive-id").hexdigest()
    assert warnings[0]["request_id"] == "domain-error"
    assert "sensitive-id" not in capture_app_logs.text
    assert "password-secret" not in capture_app_logs.text


def test_unexpected_error_logs_safe_stack_and_one_completion(
    isolated_repository, monkeypatch, capture_app_logs
):
    def unavailable():
        raise RuntimeError("postgresql://admin:secret-password@host/db?token=secret-token")

    monkeypatch.setattr(database, "SessionLocal", unavailable)
    with pytest.raises(RuntimeError):
        request(
            "GET",
            "/health",
            headers=[(b"x-request-id", b"failed-request")],
            query_string=b"token=query-secret",
        )

    events = [json.loads(record.getMessage()) for record in capture_app_logs.records]
    assert [event["event"] for event in events] == ["request_failed", "request_completed"]
    failure, completed = events
    assert failure["level"] == "error"
    assert failure["error_type"] == "RuntimeError"
    assert failure["request_id"] == "failed-request"
    assert any(frame["function"] == "unavailable" for frame in failure["stack_trace"])
    assert all(set(frame) == {"file", "line", "function"} for frame in failure["stack_trace"])
    assert completed["status_code"] == 500
    assert completed["path"] == "/health"
    assert completed["request_id"] == "failed-request"
    for secret in ("secret-password", "secret-token", "postgresql://", "query-secret"):
        assert secret not in capture_app_logs.text


@pytest.mark.parametrize(
    "supplied_id",
    [b"A", b"Abc_123-xyz", b"a" * 64, b"", b"a" * 65, b"bad id", b"bad\r\nid", b"\xe9"],
)
def test_request_id_validation_and_response(isolated_repository, supplied_id):
    starts = []
    assert request(
        "GET",
        "/health",
        headers=[(b"x-request-id", supplied_id)],
        on_response_start=starts.append,
    ) == (200, {"status": "ok"})
    request_id = dict(starts[0]["headers"])[b"x-request-id"].decode()
    if re.fullmatch(rb"[A-Za-z0-9_-]{1,64}", supplied_id):
        assert request_id == supplied_id.decode()
    else:
        assert re.fullmatch(r"[a-f0-9]{32}", request_id)


def test_missing_request_id_is_generated(isolated_repository):
    starts = []
    request("GET", "/health", on_response_start=starts.append)
    request_id = dict(starts[0]["headers"])[b"x-request-id"].decode()
    assert re.fullmatch(r"[a-f0-9]{32}", request_id)


def test_request_id_correlates_registration_and_not_found_logs(
    isolated_repository, capture_app_logs
):
    starts = []
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request(
        "POST",
        "/devices",
        device,
        on_response_start=starts.append,
        headers=[(b"x-request-id", b"register-1")],
    )[0] == 201
    assert request(
        "GET",
        "/devices/missing",
        on_response_start=starts.append,
        headers=[(b"x-request-id", b"invalid secret")],
    )[0] == 404

    ids = [dict(start["headers"])[b"x-request-id"].decode() for start in starts]
    assert ids[0] == "register-1"
    assert re.fullmatch(r"[a-f0-9]{32}", ids[1])
    events = [
        event
        for record in capture_app_logs.records
        if (event := json.loads(record.getMessage()))["event"] != "request_completed"
    ]
    assert [(event["event"], event["request_id"]) for event in events] == [
        ("device_registration_requested", ids[0]),
        ("device_registered", ids[0]),
        ("device_request_error", ids[1]),
    ]
    assert "invalid secret" not in capture_app_logs.text


def test_concurrent_requests_keep_ids_isolated(isolated_repository, capture_app_logs):
    starts = {}

    async def run_requests():
        return await asyncio.gather(
            *(
                async_request(
                    "GET",
                    f"/devices/missing-{i}",
                    on_response_start=lambda message, i=i: starts.__setitem__(i, message),
                    headers=[(b"x-request-id", f"request-{i}".encode())],
                )
                for i in range(10)
            )
        )

    assert all(status == 404 for status, _ in asyncio.run(run_requests()))
    for i, start in starts.items():
        assert dict(start["headers"])[b"x-request-id"] == f"request-{i}".encode()
    assert len(starts) == 10
    events = [
        event
        for record in capture_app_logs.records
        if (event := json.loads(record.getMessage()))["event"] == "device_request_error"
    ]
    assert len(events) == 10
    assert {
        (event["request_id"], event["device_id"]) for event in events
    } == {
        (f"request-{i}", hashlib.sha256(f"missing-{i}".encode()).hexdigest())
        for i in range(10)
    }


@pytest.mark.parametrize("raise_error", [False, True])
def test_request_context_is_cleared_on_exit(raise_error):
    async def exercise():
        structlog.contextvars.bind_contextvars(stale="secret")
        request = Request(
            {
                "type": "http",
                "method": "GET",
                "path": "/",
                "headers": [(b"x-request-id", b"current-id")],
            }
        )

        async def call_next(request):
            assert structlog.contextvars.get_contextvars() == {"request_id": "current-id"}
            if raise_error:
                raise RuntimeError("failure")
            return Response()

        if raise_error:
            with pytest.raises(RuntimeError, match="failure"):
                await main.request_id_middleware(request, call_next)
        else:
            response = await main.request_id_middleware(request, call_next)
            assert response.headers["X-Request-ID"] == "current-id"
        assert structlog.contextvars.get_contextvars() == {}

    asyncio.run(exercise())


def test_unhandled_error_response_has_request_id(isolated_repository, monkeypatch):
    def unavailable():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(database, "SessionLocal", unavailable)
    starts = []
    with pytest.raises(RuntimeError, match="database unavailable"):
        request(
            "GET",
            "/health",
            on_response_start=starts.append,
            headers=[(b"x-request-id", b"error-id")],
        )
    assert starts[0]["status"] == 500
    assert dict(starts[0]["headers"])[b"x-request-id"] == b"error-id"


def test_domain_errors_have_app_handlers():
    assert DeviceAlreadyExistsError in app.exception_handlers
    assert DeviceNotFoundError in app.exception_handlers


def test_logging_setup_at_startup_preserves_uvicorn_handlers(sqlite_engine, monkeypatch):
    app_logger = logging.getLogger("app")
    root_logger = logging.getLogger()
    uvicorn_logger = logging.getLogger("uvicorn.error")
    uvicorn_handler = logging.NullHandler()
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(root_logger, "handlers", [])
    monkeypatch.setattr(uvicorn_logger, "handlers", [uvicorn_handler])
    monkeypatch.setattr(app_logger, "level", app_logger.level)
    monkeypatch.setattr(app_logger, "propagate", app_logger.propagate)
    monkeypatch.setattr(main, "engine", sqlite_engine)

    async def start_twice():
        async with main.lifespan(app):
            pass
        async with main.lifespan(app):
            pass

    try:
        asyncio.run(start_twice())
        assert app_logger.level == logging.INFO
        assert len(app_logger.handlers) == 1
        assert uvicorn_logger.handlers == [uvicorn_handler]
    finally:
        for handler in app_logger.handlers:
            handler.close()
        uvicorn_handler.close()


def test_logging_setup_does_not_duplicate_lines_with_root_handler(monkeypatch):
    app_logger = logging.getLogger("app")
    root_logger = logging.getLogger()
    app_output = io.StringIO()
    root_output = io.StringIO()
    root_handler = logging.StreamHandler(root_output)
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", app_logger.level)
    monkeypatch.setattr(app_logger, "propagate", app_logger.propagate)
    monkeypatch.setattr(root_logger, "handlers", [root_handler])
    monkeypatch.setattr(sys, "stderr", app_output)
    try:
        main.configure_logging()
        main.configure_logging()
        structlog.get_logger("app.test").info("test_event", device_id="safe-id")
        lines = app_output.getvalue().splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0])["event"] == "test_event"
        assert root_output.getvalue() == ""
        assert len(app_logger.handlers) == 1
        assert root_logger.handlers == [root_handler]
        assert app_logger.level == logging.INFO
    finally:
        for handler in app_logger.handlers:
            handler.close()
        root_handler.close()


def test_device_events_log_only_digested_ids(isolated_repository, capture_app_logs):
    caplog = capture_app_logs
    device_id = "secret-token-123"
    digest = hashlib.sha256(device_id.encode()).hexdigest()
    device = {
        "device_id": device_id,
        "name": "password-secret",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    caplog.set_level(logging.INFO, logger="app")

    structlog.contextvars.bind_contextvars(password="context-secret")
    try:
        assert request("POST", "/devices", device)[0] == 201
        assert request("POST", "/devices", device)[0] == 409
        for path in ("/devices/missing-token", "/devices/missing-token/probe"):
            assert request("GET", path)[0] == 404
        assert (
            request("PATCH", "/devices/missing-token/status", {"status": "online"})[0]
            == 404
        )
    finally:
        structlog.contextvars.unbind_contextvars("password")

    records = [record for record in caplog.records if record.name.startswith("app.")]
    missing_digest = hashlib.sha256(b"missing-token").hexdigest()
    events = [
        event
        for record in records
        if (event := json.loads(record.getMessage()))["event"] != "request_completed"
    ]
    assert [(event["event"], event["level"], event["device_id"]) for event in events] == [
        ("device_registration_requested", "info", digest),
        ("device_registered", "info", digest),
        ("device_registration_requested", "info", digest),
        ("device_request_error", "warning", digest),
        *[("device_request_error", "warning", missing_digest)] * 3,
    ]
    for event in events:
        assert set(event) in (
            {"event", "level", "timestamp", "device_id", "request_id"},
            {"event", "level", "timestamp", "device_id", "request_id", "error_type"},
        )
        timestamp = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
        assert timestamp.utcoffset() == timezone.utc.utcoffset(timestamp)
    assert "secret-token-123" not in caplog.text
    assert "missing-token" not in caplog.text
    assert "password-secret" not in caplog.text
    assert "context-secret" not in caplog.text
    assert "192.168.10.1" not in caplog.text


def test_status_transition_events_and_request_context(isolated_repository, capture_app_logs):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    capture_app_logs.clear()
    for status, request_id in [
        ("offline", "offline-1"),
        ("offline", "unchanged-1"),
        ("online", "online-1"),
    ]:
        assert request(
            "PATCH",
            "/devices/RTR-101/status",
            {"status": status},
            headers=[(b"x-request-id", request_id.encode())],
        )[0] == 200

    events = [
        event
        for record in capture_app_logs.records
        if (event := json.loads(record.getMessage()))["event"] != "request_completed"
    ]
    digest = hashlib.sha256(b"RTR-101").hexdigest()
    assert [
        (event["event"], event["device_id"], event["request_id"], event["level"])
        for event in events
    ] == [
        ("device_status_changed", digest, "offline-1", "info"),
        ("offline_alert_created", digest, "offline-1", "info"),
        ("device_status_changed", digest, "online-1", "info"),
    ]
    assert len(request("GET", "/alerts")[1]) == 2


def test_failed_status_commit_does_not_log_success(
    isolated_repository, monkeypatch, capture_app_logs
):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    capture_app_logs.clear()
    session_factory = database.SessionLocal

    class FailingSession(Session):
        def commit(self):
            raise RuntimeError("commit failed")

    monkeypatch.setattr(
        database,
        "SessionLocal",
        sessionmaker(bind=isolated_repository, class_=FailingSession),
    )
    with pytest.raises(RuntimeError, match="commit failed"):
        request("PATCH", "/devices/RTR-101/status", {"status": "offline"})

    events = [json.loads(record.getMessage())["event"] for record in capture_app_logs.records]
    assert events == ["request_failed", "request_completed"]
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    assert request("GET", "/devices/RTR-101")[1]["status"] == "online"
    assert request("GET", "/alerts") == (200, [])


def test_failed_registration_commit_does_not_log_success(
    isolated_repository, monkeypatch, capture_app_logs
):
    caplog = capture_app_logs
    class FailingSession(Session):
        def commit(self):
            raise RuntimeError("commit failed")

    monkeypatch.setattr(
        database,
        "SessionLocal",
        sessionmaker(bind=isolated_repository, class_=FailingSession),
    )
    caplog.set_level(logging.INFO, logger="app")
    with pytest.raises(RuntimeError, match="commit failed"):
        request(
            "POST",
            "/devices",
            {
                "device_id": "RTR-101",
                "name": "Branch Router",
                "device_type": "router",
                "ip_address": "192.168.10.1",
            },
        )
    assert not any(
        "device_registered" in record.getMessage() for record in caplog.records
    )
    assert [json.loads(record.getMessage())["event"] for record in caplog.records] == [
        "device_registration_requested", "request_failed", "request_completed"
    ]


def test_duplicate_device_error_response(isolated_repository):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    starts = []
    assert request(
        "POST",
        "/devices",
        device,
        on_response_start=starts.append,
        headers=[(b"x-request-id", b"duplicate-1")],
    ) == (
        409,
        {"detail": "Device 'RTR-101' is already registered."},
    )
    assert dict(starts[0]["headers"])[b"x-request-id"] == b"duplicate-1"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/devices/missing", None),
        ("PATCH", "/devices/missing/status", {"status": "online"}),
    ],
)
def test_missing_device_error_response(isolated_repository, method, path, body):
    assert request(method, path, body) == (
        404,
        {"detail": "Device 'missing' was not found."},
    )


def test_invalid_status_remains_a_validation_error(isolated_repository):
    starts = []
    status_code, response = request(
        "PATCH",
        "/devices/missing/status",
        {"status": "unknown"},
        on_response_start=starts.append,
        headers=[(b"x-request-id", b"invalid-status")],
    )
    assert status_code == 422
    assert response["detail"][0]["loc"] == ["body", "status"]
    assert dict(starts[0]["headers"])[b"x-request-id"] == b"invalid-status"


def test_simulated_probe_waits_and_returns_fixed_result(monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr("app.services.probe.asyncio.sleep", sleep)

    result = asyncio.run(simulate_device_probe("RTR-101"))

    sleep.assert_awaited_once_with(0.2)
    assert result == {"device_id": "RTR-101", "reachable": True, "simulated": True}


@pytest.mark.parametrize("initial_status", ["online", "offline"])
def test_probe_does_not_change_device_or_alerts(isolated_repository, initial_status):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
        "status": "online",
    }
    assert request("POST", "/devices", device)[0] == 201
    if initial_status == "offline":
        assert (
            request("PATCH", "/devices/RTR-101/status", {"status": "offline"})[0]
            == 200
        )

    before_device = request("GET", "/devices/RTR-101")
    before_alerts = request("GET", "/alerts")

    assert request("GET", "/devices/RTR-101/probe") == (
        200,
        {"device_id": "RTR-101", "reachable": True, "simulated": True},
    )
    assert request("GET", "/devices/RTR-101") == before_device
    assert request("GET", "/alerts") == before_alerts


def test_probe_missing_device_does_not_run_simulation(isolated_repository, monkeypatch):
    probe = AsyncMock()
    monkeypatch.setattr(devices, "simulate_device_probe", probe)

    assert request("GET", "/devices/missing/probe") == (
        404,
        {"detail": "Device 'missing' was not found."},
    )
    probe.assert_not_awaited()


@pytest.mark.parametrize(
    ("path", "expected_status", "transaction_step"),
    [
        ("/health", 200, "commit"),
        ("/devices/missing", 404, "rollback"),
    ],
)
def test_session_finishes_before_response(
    isolated_repository, monkeypatch, path, expected_status, transaction_step
):
    events = []

    class TestSession(Session):
        def commit(self):
            events.append("commit")
            return super().commit()

        def rollback(self):
            events.append("rollback")
            return super().rollback()

        def close(self):
            events.append("close")
            return super().close()

    monkeypatch.setattr(
        database,
        "SessionLocal",
        sessionmaker(bind=isolated_repository, class_=TestSession),
    )
    status_code, _ = request(
        "GET", path, on_response_start=lambda message: events.append("response")
    )

    assert status_code == expected_status
    assert events == [transaction_step, "close", "response"]


def test_commit_failure_does_not_send_success(isolated_repository, monkeypatch):
    events = []

    class FailingSession:
        def commit(self):
            events.append("commit")
            raise RuntimeError("commit failed")

        def rollback(self):
            events.append("rollback")

        def close(self):
            events.append("close")

    monkeypatch.setattr(database, "SessionLocal", FailingSession)
    with pytest.raises(RuntimeError, match="commit failed"):
        request(
            "GET",
            "/health",
            on_response_start=lambda message: events.append(message["status"]),
        )

    assert events == ["commit", "rollback", "close", 500]


def test_one_session_per_request(isolated_repository, monkeypatch):
    factory = database.SessionLocal
    sessions = []

    def tracked_session():
        session = factory()
        sessions.append(session)
        return session

    monkeypatch.setattr(database, "SessionLocal", tracked_session)
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    assert len(sessions) == 1
    sessions.clear()
    assert request("PATCH", "/devices/RTR-101/status", {"status": "offline"})[0] == 200
    assert len(sessions) == 1
    sessions.clear()
    assert request("GET", "/alerts")[0] == 200
    assert len(sessions) == 1


def test_database_failure_does_not_fall_back_to_memory(
    isolated_repository, monkeypatch
):
    def unavailable():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(database, "SessionLocal", unavailable)
    responses = []
    with pytest.raises(RuntimeError, match="database unavailable"):
        request(
            "GET",
            "/devices",
            on_response_start=lambda message: responses.append(message["status"]),
        )
    assert responses == [500]


def test_device_list_summary_and_repeated_offline_update(isolated_repository):
    assert request("GET", "/devices/summary") == (
        200,
        {
            "total_devices": 0,
            "online_count": 0,
            "offline_count": 0,
            "device_types": [],
        },
    )
    for device_id, device_type, status in [
        ("SW-101", "switch", "offline"),
        ("RTR-101", "router", "online"),
        ("RTR-102", "router", "online"),
    ]:
        assert request(
            "POST",
            "/devices",
            {
                "device_id": device_id,
                "name": device_id,
                "device_type": device_type,
                "ip_address": "192.168.10.1",
                "status": status,
            },
        )[0] == 201

    status_code, devices_list = request("GET", "/devices")
    assert status_code == 200
    assert {item["device_id"] for item in devices_list} == {
        "SW-101", "RTR-101", "RTR-102"
    }
    assert request("GET", "/devices/summary") == (
        200,
        {
            "total_devices": 3,
            "online_count": 2,
            "offline_count": 1,
            "device_types": ["router", "switch"],
        },
    )
    for _ in range(2):
        assert (
            request("PATCH", "/devices/RTR-101/status", {"status": "offline"})[0]
            == 200
        )
    assert request("GET", "/devices/RTR-101")[1]["status"] == "offline"
    status_code, alerts = request("GET", "/alerts")
    assert status_code == 200
    assert len(alerts) == 1
    assert alerts[0]["message"] == "Device RTR-101 changed from online to offline."


def test_alert_failure_rolls_back_status_change(
    isolated_repository, monkeypatch, capture_app_logs
):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    capture_app_logs.clear()

    def fail_save_alert(self, alert):
        self._session.flush()
        raise RuntimeError("alert save failed")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_save_alert)
    with pytest.raises(RuntimeError, match="alert save failed"):
        request("PATCH", "/devices/RTR-101/status", {"status": "offline"})

    assert [json.loads(record.getMessage())["event"] for record in capture_app_logs.records] == [
        "request_failed", "request_completed"
    ]
    assert request("GET", "/devices/RTR-101")[1]["status"] == "online"
    assert request("GET", "/alerts") == (200, [])


def test_devices_and_alerts_survive_database_restart(sqlite_engine, sqlite_url, monkeypatch):
    async def start_app():
        async with main.lifespan(app):
            pass

    first_engine = sqlite_engine
    monkeypatch.setattr(main, "engine", first_engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=first_engine))
    try:
        asyncio.run(start_app())
        device = {
            "device_id": "RTR-101",
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
        }
        assert request("POST", "/devices", device)[0] == 201
        assert (
            request("PATCH", "/devices/RTR-101/status", {"status": "offline"})[0]
            == 200
        )
    finally:
        first_engine.dispose()

    second_engine = create_engine(
        sqlite_url, connect_args={"check_same_thread": False}
    )
    monkeypatch.setattr(main, "engine", second_engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=second_engine))
    try:
        asyncio.run(start_app())
        assert request("GET", "/devices/RTR-101")[1]["status"] == "offline"
        assert request("GET", "/devices/summary") == (
            200,
            {
                "total_devices": 1,
                "online_count": 0,
                "offline_count": 1,
                "device_types": ["router"],
            },
        )
        status_code, alerts = request("GET", "/alerts")
        assert status_code == 200
        assert len(alerts) == 1
        assert alerts[0]["message"] == "Device RTR-101 changed from online to offline."
        assert alerts[0]["timestamp"].endswith("Z")
        assert request("GET", "/devices/RTR-101/probe") == (
            200,
            {"device_id": "RTR-101", "reachable": True, "simulated": True},
        )
        assert request("GET", "/alerts")[1] == alerts
    finally:
        second_engine.dispose()
