import json
import logging
import uuid
from datetime import datetime, timedelta

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import app.main as main
from app.db.database import get_session
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository


@pytest.fixture
def client_factory(sqlite_engine, monkeypatch):
    session_factory = sessionmaker(bind=sqlite_engine)
    app_logger = logging.getLogger("app")
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", app_logger.level)
    monkeypatch.setattr(app_logger, "propagate", app_logger.propagate)
    monkeypatch.setattr(main, "engine", sqlite_engine)
    original_overrides = main.app.dependency_overrides.copy()

    def override_get_session():
        session = session_factory()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    main.app.dependency_overrides[get_session] = override_get_session
    try:
        yield lambda: TestClient(main.app)
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(original_overrides)
        for handler in app_logger.handlers:
            handler.close()


@pytest.mark.parametrize(
    ("supplied", "expected"),
    [
        (None, None),
        ("client_123-ID", "client_123-ID"),
        ("invalid value", None),
        ("x" * 65, None),
    ],
)
def test_request_id_and_rendered_json(client_factory, caplog, supplied, expected):
    caplog.set_level(logging.INFO, logger="app")
    caplog.clear()
    headers = {"X-Request-ID": supplied} if supplied is not None else {}
    with client_factory() as client:
        response = client.get("/health", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    request_id = response.headers["X-Request-ID"]
    if expected is not None:
        assert request_id == expected
    else:
        generated = uuid.UUID(request_id)
        assert generated.version == 4
        assert generated.hex == request_id

    events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name.startswith("app")
    ]
    assert len(events) == 1
    event = events[0]
    assert event["event"] == "request_completed"
    assert event["level"] == "info"
    assert (
        datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).utcoffset()
        == timedelta(0)
    )
    assert event["request_id"] == request_id
    assert event["method"] == "GET"
    assert event["path"] == "/health"
    assert event["status_code"] == 200
    assert event["duration_ms"] >= 0
    assert "invalid value" not in caplog.text


def test_rendered_json_redacts_fake_token(client_factory, caplog):
    caplog.set_level(logging.INFO, logger="app")
    with client_factory():
        caplog.clear()
        structlog.get_logger("app.test").info(
            "redaction_demo", token="DEMO-DO-NOT-USE", device_id="RTRTEST"
        )

    events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "app.test"
    ]
    assert len(events) == 1
    assert events[0]["event"] == "redaction_demo"
    assert events[0]["token"] == "***"
    assert events[0]["device_id"] == "RTRTEST"
    assert "DEMO-DO-NOT-USE" not in caplog.text


def test_device_registration_alert_persistence_and_errors(client_factory, sqlite_engine):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    with client_factory() as client:
        created = client.post("/devices", json=device)
        assert created.status_code == 201
        assert created.json() == {**device, "status": "online"}

        duplicate = client.post("/devices", json=device)
        assert duplicate.status_code == 409
        assert duplicate.json() == {"detail": "Device 'RTR-101' is already registered."}

        missing = client.get("/devices/missing")
        assert missing.status_code == 404
        assert missing.json() == {"detail": "Device 'missing' was not found."}

        for _ in range(2):
            response = client.patch("/devices/RTR-101/status", json={"status": "offline"})
            assert response.status_code == 200
            assert response.json() == {**device, "status": "offline"}

        alerts = client.get("/alerts")
        assert alerts.status_code == 200
        assert len(alerts.json()) == 1
        alert = alerts.json()[0]
        assert set(alert) == {"device_id", "message", "timestamp"}
        assert alert["device_id"] == "RTR-101"
        assert alert["message"] == "Device RTR-101 changed from online to offline."

    with Session(sqlite_engine) as session:
        stored_device = session.get(DeviceRow, "RTR-101")
        stored_alerts = session.scalars(select(AlertRow)).all()
        assert stored_device is not None
        assert stored_device.status == "offline"
        assert len(stored_alerts) == 1
        assert stored_alerts[0].device_id == "RTR-101"
        assert stored_alerts[0].message == "Device RTR-101 changed from online to offline."


@pytest.mark.parametrize(
    ("invalid_device", "missing_field"),
    [
        ({"name": ""}, None),
        ({"name": "   "}, None),
        ({"device_type": "firewall"}, None),
        ({"ip_address": "999.1.1.1"}, None),
        ({"ip_address": "2001:db8::1"}, None),
        ({}, "device_id"),
        ({}, "name"),
        ({}, "device_type"),
        ({}, "ip_address"),
    ],
)
def test_device_registration_rejects_invalid_fields(
    client_factory, sqlite_engine, invalid_device, missing_field
):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    if missing_field is not None:
        device.pop(missing_field)
    device.update(invalid_device)

    with client_factory() as client:
        response = client.post("/devices", json=device)

    assert response.status_code == 422
    with Session(sqlite_engine) as session:
        assert session.scalars(select(DeviceRow)).all() == []


def test_device_list_filters_sorts_and_paginates(client_factory):
    devices = [
        {
            "device_id": "SW-2",
            "name": "Floor Switch",
            "device_type": "switch",
            "ip_address": "192.168.10.2",
            "status": "offline",
        },
        {
            "device_id": "RTR-1",
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "online",
        },
        {
            "device_id": "SRV-1",
            "name": "Metrics Server",
            "device_type": "server",
            "ip_address": "192.168.10.3",
            "status": "offline",
        },
    ]
    with client_factory() as client:
        for device in devices:
            assert client.post("/devices", json=device).status_code == 201

        all_devices = client.get("/devices")
        assert all_devices.status_code == 200
        assert [device["device_id"] for device in all_devices.json()] == [
            "RTR-1",
            "SRV-1",
            "SW-2",
        ]

        filtered = client.get("/devices?status=offline&device_type=server")
        assert [device["device_id"] for device in filtered.json()] == ["SRV-1"]
        searched = client.get("/devices?search=FLOOR")
        assert [device["device_id"] for device in searched.json()] == ["SW-2"]

        page = client.get("/devices?limit=1&offset=1")
        assert [device["device_id"] for device in page.json()] == ["SRV-1"]


def test_device_list_combines_search_and_filters_and_returns_empty_list(
    client_factory,
):
    devices = [
        {
            "device_id": "RTR-OFFLINE",
            "name": "Branch Router Offline",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "offline",
        },
        {
            "device_id": "RTR-ONLINE",
            "name": "Branch Router Online",
            "device_type": "router",
            "ip_address": "192.168.10.2",
            "status": "online",
        },
        {
            "device_id": "SW-OFFLINE",
            "name": "Branch Switch Offline",
            "device_type": "switch",
            "ip_address": "192.168.10.3",
            "status": "offline",
        },
    ]
    with client_factory() as client:
        for device in devices:
            assert client.post("/devices", json=device).status_code == 201

        response = client.get(
            "/devices?search=BRANCH&status=offline&device_type=router"
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)
        assert response.json() == [devices[0]]

        empty = client.get("/devices?search=no-such-device")
        assert empty.status_code == 200
        assert empty.json() == []


def test_device_list_offset_uses_default_page_size_and_validates_queries(
    client_factory,
):
    from app.routes.devices import DEFAULT_PAGE_SIZE

    with client_factory() as client:
        for index in range(DEFAULT_PAGE_SIZE + 2):
            device = {
                "device_id": "DEVICE-{0:02d}".format(index),
                "name": "Test Device {0}".format(index),
                "device_type": "server",
                "ip_address": "192.168.10.1",
            }
            assert client.post("/devices", json=device).status_code == 201

        response = client.get("/devices?offset=1")
        assert response.status_code == 200
        assert len(response.json()) == DEFAULT_PAGE_SIZE

        for query in ("limit=0", "limit=101", "offset=-1"):
            invalid = client.get(
                "/devices?" + query, headers={"X-Request-ID": "query-check"}
            )
            assert invalid.status_code == 422
            assert invalid.headers["X-Request-ID"] == "query-check"


def test_session_override_rolls_back_failed_update(
    client_factory, sqlite_engine, monkeypatch
):
    device = {
        "device_id": "RTR-101",
        "name": "Branch Router",
        "device_type": "router",
        "ip_address": "192.168.10.1",
    }
    def fail_save_alert(self, alert):
        self._session.flush()
        raise RuntimeError("test alert failure")

    with client_factory() as client:
        assert client.post("/devices", json=device).status_code == 201
        monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_save_alert)
        with pytest.raises(RuntimeError, match="test alert failure"):
            client.patch("/devices/RTR-101/status", json={"status": "offline"})

    with Session(sqlite_engine) as session:
        stored_device = session.get(DeviceRow, "RTR-101")
        assert stored_device is not None
        assert stored_device.status == "online"
        assert session.scalars(select(AlertRow)).all() == []
