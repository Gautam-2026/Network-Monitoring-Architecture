from typing import Annotated

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.db.dependencies import get_device_repository, get_device_service
from app.logging_config import device_id_digest
from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceProbeResponse,
    DeviceResponse,
    DeviceSummary,
    StatusUpdate,
)
from app.repositories.contracts import DeviceRepository
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter()
logger = structlog.get_logger(__name__)
DeviceServiceDependency = Annotated[DeviceService, Depends(get_device_service)]
DeviceRepositoryDependency = Annotated[DeviceRepository, Depends(get_device_repository)]


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "A device with this ID is already registered."
        }
    },
)
def create_device(
    device: DeviceCreate,
    device_service: DeviceServiceDependency,
    background_tasks: BackgroundTasks,
) -> DeviceResponse:
    logger.info(
        "device_registration_requested", device_id=device_id_digest(device.device_id)
    )
    registered = device_service.register(device)
    background_tasks.add_task(
        logger.info,
        "device_registered",
        device_id=device_id_digest(registered.device_id),
    )
    return registered


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(device_service: DeviceServiceDependency) -> list[DeviceResponse]:
    return device_service.list()


@router.get("/devices/summary", response_model=DeviceSummary)
def get_device_summary(device_service: DeviceServiceDependency) -> DeviceSummary:
    return device_service.get_device_summary()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "The device was not found."}
    },
)
def get_device(device_id: str, device_service: DeviceServiceDependency) -> DeviceResponse:
    return device_service.get(device_id)


@router.get(
    "/devices/{device_id}/probe",
    response_model=DeviceProbeResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "The device was not found."}
    },
)
async def probe_device(
    device_id: str, device_service: DeviceServiceDependency
) -> dict[str, str | bool]:
    device_service.get(device_id)
    return await simulate_device_probe(device_id)


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={
        status.HTTP_404_NOT_FOUND: {"description": "The device was not found."}
    },
)
def update_device_status(
    device_id: str, update: StatusUpdate, device_service: DeviceServiceDependency
) -> DeviceResponse:
    return device_service.update_status(device_id, update.status)


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(repository: DeviceRepositoryDependency) -> list[AlertResponse]:
    return repository.list_alerts()


@router.get("/health", response_model=dict[str, str])
def health() -> dict[str, str]:
    return {"status": "ok"}
