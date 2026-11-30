from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.orm import Session

from app.models import AlertResponse, DeviceCreate
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


def device(device_id="RTR-101"):
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
    )


def test_service_works_with_sqlalchemy_repository(sqlite_engine):
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        assert repository.list_devices() == []
        assert repository.get_device("missing") is None
        assert repository.update_status("missing", "offline") is None

        original = service.register(device())
        assert service.get(original.device_id) == original
        assert service.list() == [original]
        with pytest.raises(DeviceAlreadyExistsError):
            service.register(device())
        with pytest.raises(DeviceNotFoundError):
            service.get("missing")
        with pytest.raises(DeviceNotFoundError):
            service.update_status("missing", "offline")

        assert service.update_status(original.device_id, "offline").status == "offline"
        assert original.status == "online"
        service.update_status(original.device_id, "offline")
        alerts = repository.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].message == "Device RTR-101 changed from online to offline."
        assert alerts[0].timestamp.utcoffset() == timedelta(0)
        service.update_status(original.device_id, "online")
        service.update_status(original.device_id, "online")
        alerts = repository.list_alerts()
        assert [alert.message for alert in alerts] == [
            "Device RTR-101 changed from online to offline.",
            "Device RTR-101 changed from offline to online.",
        ]
        session.commit()

    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        stored = repository.get_device("RTR-101")
        assert stored is not None
        assert stored.status == "online"
        assert repository.list_alerts() == alerts


def test_returned_device_is_independent_from_stored_row(sqlite_engine):
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        service.register(device("FIRST"))
        service.register(device("SECOND"))

        found = repository.get_device("FIRST")
        assert found is not None
        found.name = "Changed locally"
        stored = repository.get_device("FIRST")
        assert stored is not None
        assert stored.name == "Branch Router"
        assert {item.device_id for item in repository.list_devices()} == {
            "FIRST",
            "SECOND",
        }


def test_repository_does_not_commit_devices_or_alerts(sqlite_engine):
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        service.register(device())
        service.update_status("RTR-101", "offline")
        assert len(repository.list_devices()) == 1
        assert len(repository.list_alerts()) == 1
        session.rollback()

    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.list_devices() == []
        assert repository.list_alerts() == []


def test_repository_reads_pending_inserts_without_autoflush(sqlite_engine):
    with Session(sqlite_engine, autoflush=False) as session:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        service.register(device())
        assert service.get("RTR-101").device_id == "RTR-101"
        service.update_status("RTR-101", "offline")
        assert len(repository.list_alerts()) == 1
        session.rollback()


@pytest.mark.parametrize(
    "timestamp",
    [
        datetime(2026, 11, 30, 5, 6, 7, 123456, tzinfo=timezone.utc),
        datetime(
            2026,
            11,
            30,
            10,
            36,
            7,
            123456,
            tzinfo=timezone(timedelta(hours=5, minutes=30)),
        ),
        datetime(2026, 11, 30, 5, 6, 7, 123456),
    ],
)
def test_alert_timestamp_round_trips_without_losing_timezone(sqlite_engine, timestamp):
    alert = AlertResponse(
        device_id="RTR-101", message="status changed", timestamp=timestamp
    )
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert repository.save_alert(alert) == alert
        session.commit()

    with Session(sqlite_engine) as session:
        stored = SQLAlchemyDeviceRepository(session).list_alerts()
        assert len(stored) == 1
        assert stored[0].device_id == alert.device_id
        assert stored[0].message == alert.message
        assert stored[0].timestamp.isoformat() == timestamp.isoformat()
