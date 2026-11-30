"""Application event hooks for device status changes."""

from datetime import datetime, timezone

from app.models import AlertResponse, DeviceStatus
from app.repositories.contracts import DeviceRepository


def create_status_change_alert(
    repository: DeviceRepository,
    device_id: str,
    previous_status: DeviceStatus,
    new_status: DeviceStatus,
) -> None:
    alert = AlertResponse(
        device_id=device_id,
        message=f"Device {device_id} changed from {previous_status} to {new_status}.",
        timestamp=datetime.now(timezone.utc),
    )
    repository.save_alert(alert)
