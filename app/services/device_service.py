"""Device business rules and orchestration."""

from collections.abc import Callable
from functools import partial

import structlog

from app.events import create_status_change_alert
from app.logging_config import device_id_digest
from app.models import (
    DeviceCreate,
    DeviceResponse,
    DeviceStatus,
    DeviceSummary,
    DeviceType,
)
from app.repositories.contracts import DeviceRepository

logger = structlog.get_logger(__name__)


class DeviceError(Exception):
    def __init__(self, message: str, *, device_id: str | None = None) -> None:
        super().__init__(message)
        self.device_id = device_id


class DeviceAlreadyExistsError(DeviceError):
    """Raised when a device ID is already registered."""


class DeviceNotFoundError(DeviceError):
    """Raised when a requested device does not exist."""


def _device_not_found(device_id: str) -> DeviceNotFoundError:
    return DeviceNotFoundError(
        f"Device '{device_id}' was not found.", device_id=device_id
    )


class DeviceService:
    def __init__(
        self,
        repository: DeviceRepository,
        schedule_log: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._repository = repository
        self._schedule_log = schedule_log

    def _log_event(self, event: str, device_id: str) -> None:
        log = partial(logger.info, event, device_id=device_id_digest(device_id))
        if self._schedule_log is None:
            log()
        else:
            self._schedule_log(log)

    def register(self, device: DeviceCreate) -> DeviceResponse:
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(
                f"Device '{device.device_id}' is already registered.",
                device_id=device.device_id,
            )

        response = DeviceResponse(
            device_id=device.device_id,
            name=device.name,
            device_type=device.device_type,
            ip_address=device.ip_address,
            status=device.status,
        )
        return self._repository.add_device(response)

    def list(
        self,
        *,
        status: DeviceStatus | None = None,
        device_type: DeviceType | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[DeviceResponse]:
        devices = self._repository.list_devices()
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [
                device for device in devices if device.device_type == device_type
            ]
        if search:
            term = search.casefold()
            devices = [
                device
                for device in devices
                if term
                in " ".join(
                    (
                        device.device_id,
                        device.name,
                        device.device_type,
                        str(device.ip_address),
                        device.status,
                    )
                ).casefold()
            ]

        devices.sort(key=lambda device: device.device_id)
        if limit is None:
            return devices[offset:]
        return devices[offset : offset + limit]

    def get_device_summary(self) -> DeviceSummary:
        devices = self._repository.list_devices()
        status_counts: dict[DeviceStatus, int] = {"online": 0, "offline": 0}
        device_types: set[DeviceType] = set()
        for device in devices:
            status_counts[device.status] += 1
            device_types.add(device.device_type)

        return DeviceSummary(
            total_devices=len(devices),
            online_count=status_counts["online"],
            offline_count=status_counts["offline"],
            device_types=sorted(device_types),
        )

    def get(self, device_id: str) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise _device_not_found(device_id)
        return device

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse:
        existing_device = self._repository.get_device(device_id)
        if existing_device is None:
            raise _device_not_found(device_id)

        updated_device = self._repository.update_status(device_id, status)
        if updated_device is None:
            raise _device_not_found(device_id)

        if existing_device.status != status:
            create_status_change_alert(
                self._repository, device_id, existing_device.status, status
            )
            self._log_event("device_status_changed", device_id)
            if existing_device.status == "online" and status == "offline":
                self._log_event("offline_alert_created", device_id)

        return updated_device
