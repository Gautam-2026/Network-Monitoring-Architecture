"""Read-only analytics queries for devices and alerts."""

from typing import get_args

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import (
    DeviceAlertAnalytics,
    DeviceAnalyticsResponse,
    DeviceStatus,
    DeviceStatusAnalytics,
    DeviceType,
    DeviceTypeAnalytics,
    LatestDeviceAlert,
)


class SQLAlchemyAnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_device_analytics(self) -> DeviceAnalyticsResponse:
        totals = self._session.execute(
            select(
                func.count(DeviceRow.device_id).label("total_devices"),
                func.count(
                    case((DeviceRow.status == "online", 1))
                ).label("online_devices"),
                func.count(
                    case((DeviceRow.status == "offline", 1))
                ).label("offline_devices"),
            )
        ).one()

        grouped_devices = self._session.execute(
            select(
                DeviceRow.device_type,
                DeviceRow.status,
                func.count(DeviceRow.device_id).label("device_count"),
            )
            .where(
                and_(
                    DeviceRow.device_type.in_(get_args(DeviceType)),
                    or_(
                        DeviceRow.status == get_args(DeviceStatus)[0],
                        DeviceRow.status == get_args(DeviceStatus)[1],
                    ),
                )
            )
            .group_by(DeviceRow.device_type, DeviceRow.status)
            .order_by(DeviceRow.device_type, DeviceRow.status)
        ).all()

        type_counts: dict[str, int] = {}
        status_counts: dict[str, int] = {}
        for device_type, device_status, count in grouped_devices:
            type_counts[device_type] = type_counts.get(device_type, 0) + count
            status_counts[device_status] = status_counts.get(device_status, 0) + count

        total_alerts = self._session.scalar(select(func.count(AlertRow.id)))

        alert_counts = self._session.execute(
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                func.count(AlertRow.id).label("alert_count"),
            )
            .select_from(DeviceRow)
            .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .order_by(DeviceRow.device_id)
        ).all()

        repeated_alerts = self._session.execute(
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                func.count(AlertRow.id).label("alert_count"),
            )
            .join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(DeviceRow.device_id, DeviceRow.name)
            .having(func.count(AlertRow.id) > 1)
            .order_by(func.count(AlertRow.id).desc(), DeviceRow.device_id)
        ).all()

        latest_alert_times = (
            select(
                AlertRow.device_id.label("device_id"),
                func.max(func.julianday(AlertRow.timestamp)).label(
                    "latest_timestamp"
                ),
            )
            .group_by(AlertRow.device_id)
            .subquery()
        )
        latest_alerts = self._session.execute(
            select(
                AlertRow.id,
                AlertRow.device_id,
                DeviceRow.name,
                AlertRow.message,
                AlertRow.timestamp,
            )
            .join(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
            .join(
                latest_alert_times,
                and_(
                    latest_alert_times.c.device_id == AlertRow.device_id,
                    latest_alert_times.c.latest_timestamp
                    == func.julianday(AlertRow.timestamp),
                ),
            )
            .order_by(
                func.julianday(AlertRow.timestamp).desc(),
                AlertRow.id.desc(),
            )
        ).all()

        return DeviceAnalyticsResponse(
            total_devices=totals.total_devices,
            online_devices=totals.online_devices,
            offline_devices=totals.offline_devices,
            devices_by_type=[
                DeviceTypeAnalytics(device_type=device_type, count=count)
                for device_type, count in sorted(type_counts.items())
            ],
            devices_by_status=[
                DeviceStatusAnalytics(status=device_status, count=count)
                for device_status, count in sorted(status_counts.items())
            ],
            total_alerts=total_alerts,
            alert_counts_per_device=[
                DeviceAlertAnalytics(
                    device_id=device_id, name=name, alert_count=alert_count
                )
                for device_id, name, alert_count in alert_counts
            ],
            repeated_alert_devices=[
                DeviceAlertAnalytics(
                    device_id=device_id, name=name, alert_count=alert_count
                )
                for device_id, name, alert_count in repeated_alerts
            ],
            latest_alerts=[
                LatestDeviceAlert(
                    id=alert_id,
                    device_id=device_id,
                    name=name,
                    message=message,
                    timestamp=timestamp,
                )
                for alert_id, device_id, name, message, timestamp in latest_alerts
            ],
        )
