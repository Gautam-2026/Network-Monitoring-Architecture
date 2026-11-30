from datetime import timedelta

import pytest

from app.models import DeviceCreate, DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def repository_and_service():
    repository = InMemoryDeviceRepository()
    return repository, DeviceService(repository)


def make_device(
    device_id: str = "RTR-101", status: DeviceStatus = "online"
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        status=status,
    )


def test_register_device(repository_and_service):
    _, service = repository_and_service

    registered = service.register(make_device())

    assert registered.device_id == "RTR-101"
    assert registered.status == "online"
    assert service.get("RTR-101") == registered
    assert service.list() == [registered]


def test_duplicate_registration_raises(repository_and_service):
    _, service = repository_and_service
    service.register(make_device())

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())


def test_missing_device_raises(repository_and_service):
    _, service = repository_and_service

    with pytest.raises(DeviceNotFoundError):
        service.get("missing")

    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", "offline")


def test_initial_offline_registration_does_not_create_alert(repository_and_service):
    repository, service = repository_and_service

    service.register(make_device(status="offline"))

    assert repository.list_alerts() == []


def test_online_to_offline_creates_one_alert(repository_and_service):
    repository, service = repository_and_service
    service.register(make_device())

    updated = service.update_status("RTR-101", "offline")

    alerts = repository.list_alerts()
    assert updated.status == "offline"
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert alerts[0].timestamp.utcoffset() == timedelta(0)


def test_repeated_offline_update_does_not_create_another_alert(
    repository_and_service,
):
    repository, service = repository_and_service
    service.register(make_device())
    service.update_status("RTR-101", "offline")

    service.update_status("RTR-101", "offline")

    assert len(repository.list_alerts()) == 1
