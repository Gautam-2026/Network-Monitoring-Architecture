import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app.main import app
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes import devices
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)
from app.services.probe import simulate_device_probe


@pytest.fixture
def isolated_repository(monkeypatch):
    repository = InMemoryDeviceRepository()
    monkeypatch.setattr(devices, "repository", repository)
    monkeypatch.setattr(devices, "device_service", DeviceService(repository))


def request(method, path, body=None):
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
