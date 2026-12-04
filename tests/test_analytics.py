import logging
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

import app.main as main
from app.db.database import get_session
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_analytics_repository import (
    SQLAlchemyAnalyticsRepository,
)


def add_device(
    session: Session,
    device_id: str,
    *,
    device_type: str = "router",
    status: str = "online",
) -> None:
    session.add(
        DeviceRow(
            device_id=device_id,
            name=f"Device {device_id}",
            device_type=device_type,
            ip_address="192.168.10.1",
            status=status,
        )
    )


def add_alert(
    session: Session, device_id: str, message: str, timestamp: datetime
) -> None:
    session.add(
        AlertRow(device_id=device_id, message=message, timestamp=timestamp)
    )


@pytest.fixture
def analytics_client(sqlite_engine, monkeypatch):
    session_factory = sessionmaker(bind=sqlite_engine)
    app_logger = logging.getLogger("app")
    monkeypatch.setattr(app_logger, "handlers", [])
    monkeypatch.setattr(app_logger, "level", app_logger.level)
    monkeypatch.setattr(app_logger, "propagate", app_logger.propagate)
    original_overrides = main.app.dependency_overrides.copy()
    monkeypatch.setattr(main, "engine", sqlite_engine)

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
        with TestClient(main.app) as client:
            yield client
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(original_overrides)
        for handler in app_logger.handlers:
            handler.close()


def test_analytics_grouped_totals_by_device_type_and_status(sqlite_engine):
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-ONLINE", device_type="router")
        add_device(
            session, "RTR-OFFLINE", device_type="router", status="offline"
        )
        add_device(session, "SW-OFFLINE", device_type="switch", status="offline")
        add_device(session, "SRV-ONLINE", device_type="server")

        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_devices == 4
    assert result.online_devices == 2
    assert result.offline_devices == 2
    assert [item.model_dump() for item in result.devices_by_type] == [
        {"count": 2, "device_type": "router"},
        {"count": 1, "device_type": "server"},
        {"count": 1, "device_type": "switch"},
    ]
    assert [item.model_dump() for item in result.devices_by_status] == [
        {"count": 2, "status": "offline"},
        {"count": 2, "status": "online"},
    ]


def test_alert_count_left_join_includes_devices_without_alerts(sqlite_engine):
    timestamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-WITH-ALERTS")
        add_device(session, "RTR-NO-ALERTS")
        add_alert(session, "RTR-WITH-ALERTS", "first", timestamp)
        add_alert(session, "RTR-WITH-ALERTS", "second", timestamp)
        add_alert(session, "orphan-alert", "orphan", timestamp)

        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_alerts == 3
    assert [
        (item.device_id, item.alert_count)
        for item in result.alert_counts_per_device
    ] == [("RTR-NO-ALERTS", 0), ("RTR-WITH-ALERTS", 2)]


def test_repeated_alert_query_uses_known_devices_and_count_threshold(sqlite_engine):
    timestamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-REPEATED")
        add_device(session, "RTR-SINGLE")
        add_device(session, "RTR-NONE")
        add_alert(session, "RTR-REPEATED", "first", timestamp)
        add_alert(session, "RTR-REPEATED", "second", timestamp)
        add_alert(session, "RTR-SINGLE", "single", timestamp)
        add_alert(session, "orphan-alert", "orphan one", timestamp)
        add_alert(session, "orphan-alert", "orphan two", timestamp)

        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_alerts == 5
    assert [
        (item.device_id, item.alert_count)
        for item in result.repeated_alert_devices
    ] == [("RTR-REPEATED", 2)]


def test_latest_alerts_are_chronological_per_device(sqlite_engine):
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-LATEST")
        add_device(session, "SW-LATEST", device_type="switch")
        add_alert(
            session,
            "RTR-LATEST",
            "earlier in UTC",
            datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=2))),
        )
        add_alert(
            session,
            "RTR-LATEST",
            "latest in UTC",
            datetime(2026, 12, 1, 8, 30, tzinfo=timezone.utc),
        )
        add_alert(
            session,
            "SW-LATEST",
            "switch latest",
            datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc),
        )

        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert [
        (item.device_id, item.message) for item in result.latest_alerts
    ] == [
        ("RTR-LATEST", "latest in UTC"),
        ("SW-LATEST", "switch latest"),
    ]


def test_analytics_empty_database_returns_zero_totals_and_empty_groups(sqlite_engine):
    with Session(sqlite_engine) as session:
        result = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert result.total_devices == 0
    assert result.online_devices == 0
    assert result.offline_devices == 0
    assert result.devices_by_type == []
    assert result.devices_by_status == []
    assert result.total_alerts == 0
    assert result.alert_counts_per_device == []
    assert result.repeated_alert_devices == []
    assert result.latest_alerts == []


def test_analytics_endpoint_returns_report_and_does_not_change_records(
    analytics_client, sqlite_engine
):
    devices = [
        {
            "device_id": "RTR-101",
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
        },
        {
            "device_id": "SRV-201",
            "name": "Metrics Server",
            "device_type": "server",
            "ip_address": "192.168.10.2",
        },
    ]
    for device in devices:
        assert analytics_client.post("/devices", json=device).status_code == 201
    assert (
        analytics_client.patch(
            "/devices/RTR-101/status", json={"status": "offline"}
        ).status_code
        == 200
    )

    with Session(sqlite_engine) as session:
        before = (
            session.scalar(select(func.count(DeviceRow.device_id))),
            session.scalar(select(func.count(AlertRow.id))),
            session.scalar(select(DeviceRow.status).where(DeviceRow.device_id == "RTR-101")),
        )

    response = analytics_client.get(
        "/analytics/devices", headers={"X-Request-ID": "analytics-check"}
    )
    payload = response.json()

    with Session(sqlite_engine) as session:
        after = (
            session.scalar(select(func.count(DeviceRow.device_id))),
            session.scalar(select(func.count(AlertRow.id))),
            session.scalar(select(DeviceRow.status).where(DeviceRow.device_id == "RTR-101")),
        )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-check"
    assert payload == {
        "total_devices": 2,
        "online_devices": 1,
        "offline_devices": 1,
        "devices_by_type": [
            {"device_type": "router", "count": 1},
            {"device_type": "server", "count": 1},
        ],
        "devices_by_status": [
            {"status": "offline", "count": 1},
            {"status": "online", "count": 1},
        ],
        "total_alerts": 1,
        "alert_counts_per_device": [
            {"device_id": "RTR-101", "name": "Branch Router", "alert_count": 1},
            {"device_id": "SRV-201", "name": "Metrics Server", "alert_count": 0},
        ],
        "repeated_alert_devices": [],
        "latest_alerts": [
            {
                "id": 1,
                "device_id": "RTR-101",
                "name": "Branch Router",
                "message": "Device RTR-101 changed from online to offline.",
                "timestamp": payload["latest_alerts"][0]["timestamp"],
            }
        ],
    }
    assert datetime.fromisoformat(payload["latest_alerts"][0]["timestamp"])
    assert before == after
