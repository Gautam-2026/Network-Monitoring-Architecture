import asyncio
from unittest.mock import Mock

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session, sessionmaker

import app.main as main
from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService


def test_startup_creates_device_and_alert_tables(empty_sqlite_engine, monkeypatch):
    monkeypatch.setattr(main, "engine", empty_sqlite_engine)

    async def start_app():
        async with main.lifespan(main.app):
            inspector = inspect(empty_sqlite_engine)
            assert set(inspector.get_table_names()) == {"devices", "alerts"}
            assert {column["name"] for column in inspector.get_columns("devices")} == {
                "device_id", "name", "device_type", "ip_address", "status"
            }
            assert {column["name"] for column in inspector.get_columns("alerts")} == {
                "id", "device_id", "message", "timestamp"
            }

    asyncio.run(start_app())


def test_session_commits_success_and_rolls_back_failure(sqlite_engine, monkeypatch):
    factory = sessionmaker(bind=sqlite_engine)
    monkeypatch.setattr(database, "SessionLocal", factory)

    successful = database.get_session()
    session = next(successful)
    session.add(
        DeviceRow(
            device_id="saved",
            name="Router",
            device_type="router",
            ip_address="192.168.10.1",
            status="online",
        )
    )
    with pytest.raises(StopIteration):
        next(successful)

    failed = database.get_session()
    session = next(failed)
    session.add(
        DeviceRow(
            device_id="rolled-back",
            name="Router",
            device_type="router",
            ip_address="192.168.10.2",
            status="online",
        )
    )
    session.flush()
    with pytest.raises(ValueError, match="request failed"):
        failed.throw(ValueError("request failed"))

    with factory() as verification:
        assert verification.scalars(select(DeviceRow.device_id)).all() == ["saved"]


def test_session_closes_on_success_and_failure(monkeypatch):
    session = Mock(spec=Session)
    monkeypatch.setattr(database, "SessionLocal", lambda: session)

    successful = database.get_session()
    assert next(successful) is session
    with pytest.raises(StopIteration):
        next(successful)
    session.commit.assert_called_once_with()
    session.rollback.assert_not_called()
    session.close.assert_called_once_with()

    session.reset_mock()
    failed_request = database.get_session()
    next(failed_request)
    with pytest.raises(ValueError, match="request failed"):
        failed_request.throw(ValueError("request failed"))
    session.commit.assert_not_called()
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()

    session.reset_mock()
    session.commit.side_effect = RuntimeError("commit failed")
    failed = database.get_session()
    next(failed)
    with pytest.raises(RuntimeError, match="commit failed"):
        next(failed)
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_status_and_alert_roll_back_together(sqlite_engine, monkeypatch):
    factory = sessionmaker(bind=sqlite_engine)
    monkeypatch.setattr(database, "SessionLocal", factory)

    setup = database.get_session()
    next(setup).add(
        DeviceRow(
            device_id="RTR-101",
            name="Router",
            device_type="router",
            ip_address="192.168.10.1",
            status="online",
        )
    )
    with pytest.raises(StopIteration):
        next(setup)

    transaction = database.get_session()
    session = next(transaction)
    service = DeviceService(SQLAlchemyDeviceRepository(session))
    service.update_status("RTR-101", "offline")
    session.flush()
    assert session.scalar(select(DeviceRow.status)) == "offline"
    alerts = session.scalars(select(AlertRow)).all()
    assert len(alerts) == 1
    assert alerts[0].message == "Device RTR-101 changed from online to offline."

    with pytest.raises(RuntimeError, match="failure after staging"):
        transaction.throw(RuntimeError("failure after staging"))

    with factory() as verification:
        assert verification.scalar(select(DeviceRow.status)) == "online"
        assert verification.scalars(select(AlertRow)).all() == []
