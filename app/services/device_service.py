"""Device business rules and orchestration."""

from app.events import create_offline_alert
from app.models import DeviceCreate, DeviceResponse, DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository


class DeviceAlreadyExistsError(Exception):
    """Raised when a device ID is already registered."""


class DeviceNotFoundError(Exception):
    """Raised when a requested device does not exist."""


class DeviceService:
    def __init__(self, repository: InMemoryDeviceRepository) -> None:
        self._repository = repository

    def register(self, device: DeviceCreate) -> DeviceResponse:
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(
                f"Device '{device.device_id}' is already registered."
            )

        response = DeviceResponse(
            device_id=device.device_id,
            name=device.name,
            device_type=device.device_type,
            ip_address=device.ip_address,
            status=device.status,
        )
        return self._repository.add_device(response)

    def list(self) -> list[DeviceResponse]:
        return self._repository.list_devices()

    def get(self, device_id: str) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Device '{device_id}' was not found.")
        return device

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse:
        existing_device = self._repository.get_device(device_id)
        if existing_device is None:
            raise DeviceNotFoundError(f"Device '{device_id}' was not found.")

        updated_device = self._repository.update_status(device_id, status)
        if updated_device is None:
            raise DeviceNotFoundError(f"Device '{device_id}' was not found.")

        if existing_device.status == "online" and status == "offline":
            create_offline_alert(self._repository, device_id)

        return updated_device
