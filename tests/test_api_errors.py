import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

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


def request(method, path, body=None, on_response_start=None):
    messages = []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-type", b"application/json")],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }

    async def receive():
        return {
            "type": "http.request",
            "body": json.dumps(body).encode() if body is not None else b"",
            "more_body": False,
        }

    async def send(message):
        if message["type"] == "http.response.start" and on_response_start:
            on_response_start(message)
        messages.append(message)

    asyncio.run(app(scope, receive, send))
    start = next(
        message for message in messages if message["type"] == "http.response.start"
    )
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return start["status"], json.loads(response_body)


def test_domain_errors_have_app_handlers():
    assert DeviceAlreadyExistsError in app.exception_handlers
    assert DeviceNotFoundError in app.exception_handlers


def test_duplicate_device_error_response(isolated_repository):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201
    assert request("POST", "/devices", device) == (
        409,
        {"detail": "Device 'RTR-101' is already registered."},
    )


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
    status_code, response = request(
        "PATCH", "/devices/missing/status", {"status": "unknown"}
    )
    assert status_code == 422
    assert response["detail"][0]["loc"] == ["body", "status"]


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


def test_alert_failure_rolls_back_status_change(isolated_repository, monkeypatch):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    assert request("POST", "/devices", device)[0] == 201

    def fail_save_alert(self, alert):
        self._session.flush()
        raise RuntimeError("alert save failed")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_save_alert)
    with pytest.raises(RuntimeError, match="alert save failed"):
        request("PATCH", "/devices/RTR-101/status", {"status": "offline"})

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
