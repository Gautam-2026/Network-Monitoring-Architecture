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
def client_factory(sqlite_engine, monkeypatch, capsys):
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
def test_request_id_and_rendered_json(client_factory, capsys, supplied, expected):
    headers = {"X-Request-ID": supplied} if supplied is not None else {}
    with client_factory() as client:
        response = client.get("/health", headers=headers)
        output = capsys.readouterr()

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    request_id = response.headers["X-Request-ID"]
    if expected is not None:
        assert request_id == expected
    else:
        generated = uuid.UUID(request_id)
        assert generated.version == 4
        assert generated.hex == request_id

    assert "--- Logging error ---" not in output.err, output.err
    events = [json.loads(line) for line in output.err.splitlines() if line]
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
    assert "invalid value" not in output.err


def test_rendered_json_redacts_fake_token(client_factory, capsys):
    with client_factory():
        structlog.get_logger("app.test").info(
            "redaction_demo", token="DEMO-DO-NOT-USE", device_id="RTRTEST"
        )
        output = capsys.readouterr()

    events = [json.loads(line) for line in output.err.splitlines() if line]
    assert len(events) == 1
    assert events[0]["event"] == "redaction_demo"
    assert events[0]["token"] == "***"
    assert events[0]["device_id"] == "RTRTEST"
    assert "DEMO-DO-NOT-USE" not in output.err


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
