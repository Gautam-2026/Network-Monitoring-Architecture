"""Seed or remove the marked NetPulse analytics demonstration alerts."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from app.db.models import AlertRow, DeviceRow

DEMO_MARKER = "DEMO ALERT [netpulse-analytics-demo]"


@dataclass(frozen=True)
class DemoAlert:
    device_id: str
    message: str
    timestamp: datetime


DEMO_ALERTS = (
    DemoAlert(
        device_id="RTR-101",
        message=f"{DEMO_MARKER} #1: Interface utilization warning.",
        timestamp=datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc),
    ),
    DemoAlert(
        device_id="RTR-101",
        message=f"{DEMO_MARKER} #2: Packet loss threshold exceeded.",
        timestamp=datetime(2026, 12, 4, 8, 15, tzinfo=timezone.utc),
    ),
    DemoAlert(
        device_id="SVR-102",
        message=f"{DEMO_MARKER} #3: Service health check warning.",
        timestamp=datetime(2026, 12, 4, 8, 30, tzinfo=timezone.utc),
    ),
)


def seed_demo_alerts(session: Session) -> tuple[int, ...]:
    """Insert missing marked alerts without changing existing records."""
    device_ids = {demo_alert.device_id for demo_alert in DEMO_ALERTS}
    existing_device_ids = set(
        session.scalars(
            select(DeviceRow.device_id).where(DeviceRow.device_id.in_(device_ids))
        ).all()
    )
    missing_device_ids = sorted(device_ids - existing_device_ids)
    if missing_device_ids:
        raise ValueError(
            "Cannot seed demo alerts; missing devices: "
            + ", ".join(missing_device_ids)
        )

    inserted_ids = []
    for demo_alert in DEMO_ALERTS:
        exists = session.scalar(
            select(AlertRow.id)
            .where(
                AlertRow.device_id == demo_alert.device_id,
                AlertRow.message == demo_alert.message,
            )
            .limit(1)
        )
        if exists is not None:
            continue

        row = AlertRow(
            device_id=demo_alert.device_id,
            message=demo_alert.message,
            timestamp=demo_alert.timestamp,
        )
        session.add(row)
        session.flush()
        inserted_ids.append(row.id)

    return tuple(inserted_ids)


def cleanup_demo_alerts(session: Session) -> int:
    """Delete only alerts matching the exact demo device/message pairs."""
    demo_alert_conditions = [
        and_(
            AlertRow.device_id == demo_alert.device_id,
            AlertRow.message == demo_alert.message,
        )
        for demo_alert in DEMO_ALERTS
    ]
    result = session.execute(
        delete(AlertRow).where(or_(*demo_alert_conditions))
    )
    return result.rowcount or 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="remove only alerts created by this demo seed",
    )
    args = parser.parse_args()

    with SessionLocal.begin() as session:
        if args.cleanup:
            removed = cleanup_demo_alerts(session)
            print(f"Removed {removed} demo alerts.")
        else:
            inserted_ids = seed_demo_alerts(session)
            print(
                "Inserted {0} demo alerts; alert IDs: {1}".format(
                    len(inserted_ids),
                    ", ".join(str(alert_id) for alert_id in inserted_ids)
                    or "none (already seeded)",
                )
            )


if __name__ == "__main__":
    main()
