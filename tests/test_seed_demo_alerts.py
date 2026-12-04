from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_analytics_repository import (
    SQLAlchemyAnalyticsRepository,
)
from scripts.seed_demo_alerts import (
    DEMO_ALERTS,
    cleanup_demo_alerts,
    seed_demo_alerts,
)


def add_device(session: Session, device_id: str) -> None:
    session.add(
        DeviceRow(
            device_id=device_id,
            name=f"Device {device_id}",
            device_type="router",
            ip_address="192.168.10.1",
            status="online",
        )
    )


def test_demo_seed_is_idempotent_and_visible_in_analytics(sqlite_engine):
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-101")
        add_device(session, "SVR-102")
        session.commit()

        first_inserted_ids = seed_demo_alerts(session)
        session.commit()
        second_inserted_ids = seed_demo_alerts(session)

        analytics = SQLAlchemyAnalyticsRepository(session).get_device_analytics()

    assert len(first_inserted_ids) == 3
    assert len(set(first_inserted_ids)) == 3
    assert second_inserted_ids == ()
    assert analytics.total_alerts == 3
    assert [
        (alert.device_id, alert.alert_count)
        for alert in analytics.repeated_alert_devices
    ] == [("RTR-101", 2)]
    assert {
        (alert.device_id, alert.message) for alert in analytics.latest_alerts
    } == {
        (demo_alert.device_id, demo_alert.message)
        for demo_alert in (
            DEMO_ALERTS[1],
            DEMO_ALERTS[2],
        )
    }


def test_demo_cleanup_preserves_non_demo_alerts_and_devices(sqlite_engine):
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-101")
        add_device(session, "SVR-102")
        session.add(
            AlertRow(
                device_id="RTR-101",
                message="Existing production alert",
                timestamp=datetime(2026, 12, 3, tzinfo=timezone.utc),
            )
        )
        session.add(
            AlertRow(
                device_id="RTR-101",
                message="DEMO ALERT [another-demo]: not owned by this seed",
                timestamp=datetime(2026, 12, 3, tzinfo=timezone.utc),
            )
        )
        session.commit()

        inserted_ids = seed_demo_alerts(session)
        session.commit()
        removed = cleanup_demo_alerts(session)
        session.commit()

        messages = session.scalars(
            select(AlertRow.message).order_by(AlertRow.id)
        ).all()
        device_ids = session.scalars(
            select(DeviceRow.device_id).order_by(DeviceRow.device_id)
        ).all()

    assert len(inserted_ids) == 3
    assert removed == 3
    assert messages == [
        "Existing production alert",
        "DEMO ALERT [another-demo]: not owned by this seed",
    ]
    assert device_ids == ["RTR-101", "SVR-102"]


def test_demo_seed_requires_all_referenced_devices(sqlite_engine):
    with Session(sqlite_engine) as session:
        add_device(session, "RTR-101")

        try:
            seed_demo_alerts(session)
        except ValueError as error:
            assert str(error) == "Cannot seed demo alerts; missing devices: SVR-102"
        else:
            raise AssertionError("Expected missing demo device validation.")

        assert session.scalars(select(AlertRow)).all() == []
