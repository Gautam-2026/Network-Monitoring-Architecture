from datetime import timedelta
import json

import pytest
from starlette.routing import Match

from app.models import DeviceCreate, DeviceStatus
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.devices import get_device, get_device_summary, router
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


def test_disappearing_device_status_update_raises_not_found(
    repository_and_service, monkeypatch
):
    repository, service = repository_and_service
    service.register(make_device())
    monkeypatch.setattr(repository, "update_status", lambda device_id, status: None)
    with pytest.raises(DeviceNotFoundError) as error:
        service.update_status("RTR-101", "offline")

    assert error.value.device_id == "RTR-101"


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


def test_service_status_events_without_request_context(
    repository_and_service, capture_app_logs
):
    _, service = repository_and_service
    service.register(make_device())

    service.update_status("RTR-101", "offline")

    events = [json.loads(record.getMessage()) for record in capture_app_logs.records]
    assert [event["event"] for event in events] == [
        "device_status_changed",
        "offline_alert_created",
    ]
    assert all("request_id" not in event for event in events)


def test_repeated_offline_update_does_not_create_another_alert(
    repository_and_service,
):
    repository, service = repository_and_service
    service.register(make_device())
    service.update_status("RTR-101", "offline")

    service.update_status("RTR-101", "offline")

    assert len(repository.list_alerts()) == 1


@pytest.mark.parametrize(
    ("initial_status", "new_status", "expected_message"),
    [
        ("online", "offline", "Device RTR-101 changed from online to offline."),
        ("offline", "online", "Device RTR-101 changed from offline to online."),
        ("online", "online", None),
        ("offline", "offline", None),
    ],
)
def test_status_transition_alerts(
    repository_and_service, initial_status, new_status, expected_message
):
    repository, service = repository_and_service
    service.register(make_device(status=initial_status))
    assert repository.list_alerts() == []

    updated = service.update_status("RTR-101", new_status)

    assert updated.status == new_status
    assert service.get("RTR-101").status == new_status
    alerts = repository.list_alerts()
    if expected_message is None:
        assert alerts == []
    else:
        assert len(alerts) == 1
        assert alerts[0].device_id == "RTR-101"
        assert alerts[0].message == expected_message
        assert alerts[0].timestamp.utcoffset() == timedelta(0)


def test_multiple_status_changes_create_one_alert_per_transition(repository_and_service):
    repository, service = repository_and_service
    service.register(make_device())

    for status in ("offline", "offline", "online", "online", "offline"):
        service.update_status("RTR-101", status)

    assert [alert.message for alert in repository.list_alerts()] == [
        "Device RTR-101 changed from online to offline.",
        "Device RTR-101 changed from offline to online.",
        "Device RTR-101 changed from online to offline.",
    ]


@pytest.mark.parametrize("status", ["online", "offline"])
def test_missing_device_status_update_does_not_create_alert(
    repository_and_service, status
):
    repository, service = repository_and_service

    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", status)

    assert repository.list_alerts() == []


def test_summary_for_empty_repository(repository_and_service):
    _, service = repository_and_service

    assert service.get_device_summary().model_dump() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }


def test_summary_counts_and_sorts_unique_device_types(repository_and_service):
    _, service = repository_and_service
    for device_id, device_type, status in [
        ("SW-1", "switch", "offline"),
        ("RTR-1", "router", "online"),
        ("SRV-1", "server", "offline"),
        ("RTR-2", "router", "online"),
    ]:
        service.register(
            DeviceCreate(
                device_id=device_id,
                name=device_id,
                device_type=device_type,
                ip_address="192.168.10.1",
                status=status,
            )
        )

    assert service.get_device_summary().model_dump() == {
        "total_devices": 4,
        "online_count": 2,
        "offline_count": 2,
        "device_types": ["router", "server", "switch"],
    }

    service.update_status("SW-1", "online")
    assert service.get_device_summary().model_dump() == {
        "total_devices": 4,
        "online_count": 3,
        "offline_count": 1,
        "device_types": ["router", "server", "switch"],
    }


@pytest.mark.parametrize(
    ("path", "endpoint"),
    [
        ("/devices/summary", get_device_summary),
        ("/devices/RTR-101", get_device),
    ],
)
def test_device_route_matching(path, endpoint):
    scope = {"type": "http", "path": path, "method": "GET"}
    route = next(
        route for route in router.routes if route.matches(scope)[0] == Match.FULL
    )
    assert route.endpoint is endpoint
